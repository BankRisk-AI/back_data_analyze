"""Receiving files: size limit, immutable storage, duplicate checks and the registration of an import with a pending job."""
from __future__ import annotations

import os
from dataclasses import dataclass

from app.core.config import get_max_upload_bytes
from app.core.database import connect
from app.modules.eba_ingest.application.edition_guard import check_upload
from app.modules.eba_ingest.config import DEFAULT_MAX_BYTES  # noqa: F401 (re-exported for callers)
from app.modules.eba_ingest.domain import DuplicateFile, IngestError
from app.modules.eba_ingest.domain.services.file_detector import classify_name
from app.modules.eba_ingest.infrastructure.database import repositories as repo
from app.modules.eba_ingest.infrastructure.storage.storage import store


@dataclass(frozen=True)
class StoredFile:
    name: str
    sha256: str
    size_bytes: int
    path: str
    encoding: str


def encoding_label(name: str, detected: str) -> str:
    """The encoding shown to users: workbooks are 'xlsx'; csv files are 'utf-8' or 'cp1252'."""
    return "xlsx" if name.lower().endswith(".xlsx") else detected


def remove_files(paths: list[str]) -> None:
    for p in paths:
        try:
            os.chmod(p, 0o644)
            os.remove(p)
        except OSError:
            pass


def store_files(paths, storage_dir: str, max_bytes: int, say=None) -> tuple[list[StoredFile], list[str]]:
    """Stores every file (hash and encoding in one pass). Returns the stored files and the copies created by THIS call.
    On any failure the copies created here are removed before the error propagates."""
    say = say or (lambda message: None)
    stored: list[StoredFile] = []
    created_now: list[str] = []
    try:
        for p in [str(p) for p in paths]:
            name = os.path.basename(p)
            say(f"storing {name}")
            sha, size, final, enc, created = store(p, storage_dir, max_bytes, detect_encoding=p.lower().endswith(".csv"))
            if created:
                created_now.append(final)
            stored.append(StoredFile(name, sha, size, final, encoding_label(name, enc)))
        if len({s.sha256 for s in stored}) != len(stored):
            raise DuplicateFile("the same file was selected twice")
    except Exception:
        remove_files(created_now)
        raise
    return stored, created_now


@dataclass(frozen=True)
class Reload:
    """Explicit, audited re-import of an edition whose files are all loaded and unchanged (see docs/design/ingest_reload.md).
    Use only after an importer fix, then rebuild the panel."""
    edition: str
    reason: str


def check_before_registering(cur, stored: list[StoredFile], user_id: int | None, edition_label: str | None = None,
                             reload: Reload | None = None) -> int | None:
    """Refuse unknown users and files already loaded (same sha256). A `reload` is the ONLY exception: it names its
    edition, needs a reason, and applies only when the new files are exactly the files (same names and sha256) of the
    newest loaded import of that edition and of no other edition. Returns the import id being replaced (or None)."""
    if user_id is not None and not repo.user_exists(cur, user_id):
        raise IngestError(f"user {user_id} does not exist")
    if reload is None:
        duplicate = repo.find_loaded_duplicate(cur, [s.sha256 for s in stored])
        if duplicate:
            raise DuplicateFile(f"{duplicate[0]} was already loaded in import {duplicate[1]} (same sha256)")
        return None
    if not (reload.reason or "").strip():
        raise IngestError("a reload needs a reason")
    if not reload.edition or edition_label != reload.edition:
        raise IngestError(f"a reload names its edition: edition_label {edition_label!r} != {reload.edition!r}")
    current = repo.current_loaded_import(cur, reload.edition)
    if current is None:
        raise IngestError(f"edition {reload.edition} has no loaded import to reload")
    replaced, loaded_files = current
    new_files = {s.name: s.sha256 for s in stored}
    if new_files != loaded_files:
        raise DuplicateFile(f"reload of {reload.edition}: the files differ from import {replaced} "
                            f"(a reload needs every file of the edition, unchanged)")
    other = repo.find_loaded_duplicate(cur, list(new_files.values()), except_import=replaced)
    if other:
        raise DuplicateFile(f"{other[0]} was already loaded in import {other[1]} (same sha256)")
    return replaced


def register_reload(cur, import_id: int, replaced: int | None, reload: Reload | None, stored: list[StoredFile]) -> None:
    """Remember the reload with the import (decision_log); the load writes the audit_log entry."""
    if reload is not None and replaced is not None:
        repo.log_reload_request(cur, import_id, {"edition": reload.edition, "reason": reload.reason.strip(),
                                                 "replaces_import": replaced,
                                                 "file_sha256": {s.name: s.sha256 for s in stored}})


def register_files(cur, import_id: int, stored: list[StoredFile]) -> None:
    for s in stored:
        repo.add_source_file(cur, import_id, s.name, s.size_bytes, s.sha256, classify_name(s.name) or "unrecognised", s.encoding, s.path)


def enqueue_import(paths, storage_dir: str, user_id: int | None = None, edition_label: str | None = None,
                   max_bytes: int | None = None, schema: str = "public", reload: Reload | None = None) -> int:
    """Stores the files, registers an import and queues a 'stage' job. The worker does the reading (see staging_service)."""
    max_bytes = max_bytes or get_max_upload_bytes()
    check_upload(edition_label)                                   # DAT-01: before any file is stored
    stored, created_now = store_files(paths, storage_dir, max_bytes)
    conn = None
    try:
        conn = connect(schema)
        with conn.cursor() as cur:
            replaced = check_before_registering(cur, stored, user_id, edition_label, reload)
            import_id = repo.create_import(cur, user_id, edition_label)
            register_files(cur, import_id, stored)
            register_reload(cur, import_id, replaced, reload, stored)
            repo.enqueue_job(cur, import_id)
        conn.commit()
        return import_id
    except Exception:
        if conn:
            conn.rollback()
        remove_files(created_now)
        raise
    finally:
        if conn:
            conn.close()

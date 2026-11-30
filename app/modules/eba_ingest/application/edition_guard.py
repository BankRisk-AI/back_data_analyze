"""The edition allowlist from config/editions.yaml and the checks applied before data are written (DAT-01)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_jurisdiction
from app.core.config.settings import PROJECT_ROOT
from app.modules.eba_ingest.domain import edition_policy
from app.modules.eba_ingest.domain.edition_policy import Allowlist

ENV_FILE = "EBA_EDITIONS_FILE"       # tests point it at a longer list (fixture labels); never set in production


def editions_file() -> Path:
    return Path(os.environ.get(ENV_FILE) or PROJECT_ROOT / "config" / "editions.yaml")


@lru_cache(maxsize=8)
def _read(path: str, mtime: float) -> Allowlist:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return {name: frozenset(str(e) for e in (spec or {}).get("editions", [])) for name, spec in (data.get("jurisdictions") or {}).items()}


def allowlist() -> Allowlist:
    path = editions_file()
    return _read(str(path), path.stat().st_mtime)


def check_upload(label: str | None) -> None:
    """At upload or staging: a label that is given must be known and fit the database; no label is allowed (staging writes no facts)."""
    if label and label.strip():
        edition_policy.check_for_database(label, allowlist(), get_jurisdiction())


def check_load(label: str | None) -> str:
    """Before a load writes anything: the label is required, known, and of this database's jurisdiction."""
    return edition_policy.check_for_database(label, allowlist(), get_jurisdiction())


def check_supersede(new_edition: str | None, old_edition: str | None) -> None:
    edition_policy.check_supersede(new_edition, old_edition, allowlist())

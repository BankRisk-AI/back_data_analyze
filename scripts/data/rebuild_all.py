"""Rebuild the whole database from the raw EBA files with one command (AUD-5, docs/design/rebuild_from_raw.md).

    python -m scripts.data.rebuild_all --target test [--log FILE] [--time-budget MINUTES]
    python -m scripts.data.rebuild_all --target test --resume
    DATABASE_URL=postgresql://.../eba_rebuild python -m scripts.data.rebuild_all --target prod --confirm-prod

Steps (each recorded in the table `rebuild_state`: step, started, finished, rows): migrations, reference_data
(item dictionary; dimension files checked, never written), edition:2015 ... edition:2025 (fixed order), seeds,
panel (build_panel with hooks: the rules hook evaluates the active profile), rules (alerts checked, evaluated if
missing). `--resume` continues after the last finished step (an unfinished edition is discarded and loaded again).
Without --resume the database must hold no application rows; a database named `eba` needs --confirm-prod.
config/ is never modified: a changed file stops the run. Every step prints a timestamped line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from scripts.common import (
    EDITIONS,
    init_all_modules,
    select_target,
    target_summary,
)

PRODUCTION_DATABASE = "eba"
REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "config"


STATE_TABLE = "rebuild_state"


def refusal(database: str, confirm_prod: bool, filled_tables: list[str], resume: bool = False) -> str | None:
    """Why the rebuild must not start, or None. `filled_tables` excludes schema_migrations and rebuild_state; a
    rebuild_state with rows counts as filled unless --resume."""
    if database == PRODUCTION_DATABASE and not confirm_prod:
        return f"refusing: the database is named {PRODUCTION_DATABASE!r}; pass --confirm-prod to rebuild it"
    if filled_tables and not resume:
        return (f"refusing: database {database!r} is not empty ({', '.join(filled_tables)}); "
                "rebuild needs an empty database (or --resume of an unfinished rebuild)")
    return None


def check_target(confirm_prod: bool, resume: bool = False) -> str:
    """Name of the connected database; SystemExit when `refusal` says so (read-only queries only)."""
    import psycopg2
    from psycopg2 import sql
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            name = cur.fetchone()[0]
            filled = []
            if name != PRODUCTION_DATABASE or confirm_prod:
                cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations' ORDER BY 1")
                for (table,) in cur.fetchall():
                    cur.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {})").format(sql.Identifier(table)))
                    if cur.fetchone()[0]:
                        filled.append(table)
    finally:
        conn.close()
    reason = refusal(name, confirm_prod, filled, resume)
    if reason:
        raise SystemExit(reason)
    return name


def _tree_hashes(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def reference_data(raw: Path) -> dict:
    """Item dictionary into the database; dimension files regenerated in a scratch copy and required byte-identical."""
    from app.core.config import get_schema
    from app.core.dictionary import build_dictionary
    from app.core.dimensions import build_dimensions
    report = REPO / "docs" / "design" / "item_dictionary_report.md"
    report_before = report.read_bytes() if report.exists() else None
    counts = build_dictionary(raw, get_schema())
    if report_before is None:
        report.unlink(missing_ok=True)
    elif report.read_bytes() != report_before:            # a derived document of the repository: left as it was
        changed = True
        report.write_bytes(report_before)
        counts = {**counts, "dictionary_report_differs": changed}
    with tempfile.TemporaryDirectory(prefix="dimensions_") as scratch:
        copy = Path(scratch) / "dimensions"
        shutil.copytree(CONFIG / "dimensions", copy)       # keeps the hand-written `proofs`
        build_dimensions(os.path.relpath(raw), copy)         # the `source:` lines hold the path as given (relative)
        if _tree_hashes(copy) != _tree_hashes(CONFIG / "dimensions"):
            raise SystemExit("dimension files generated from the raw files differ from config/dimensions; "
                             "review and commit them first (this command never writes config/)")
    return dict(counts)


def import_edition_step(raw: Path, label: str) -> int:
    """Stage, validate and load one edition; returns the fact rows loaded."""
    from scripts.common import make_import_worker
    from scripts.data.import_data import import_edition
    discard_unfinished(label)
    import_edition(make_import_worker(), raw / label, label)
    return _scalar("""SELECT (SELECT count(*) FROM fact_oth f JOIN dataset_version v USING (version_id) JOIN import_batch i USING (import_id) WHERE i.edition_label = %(e)s)
                      + (SELECT count(*) FROM fact_cre f JOIN dataset_version v USING (version_id) JOIN import_batch i USING (import_id) WHERE i.edition_label = %(e)s)
                      + (SELECT count(*) FROM fact_mrk f JOIN dataset_version v USING (version_id) JOIN import_batch i USING (import_id) WHERE i.edition_label = %(e)s)
                      + (SELECT count(*) FROM fact_sov f JOIN dataset_version v USING (version_id) JOIN import_batch i USING (import_id) WHERE i.edition_label = %(e)s)""",
                   {"e": label})


def _scalar(query: str, params=None):
    from app.core.config import get_schema
    from app.core.database import connect
    conn = connect(get_schema())
    try:
        with conn, conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchone()[0]
    finally:
        conn.close()


def discard_unfinished(label: str) -> None:
    """A failed or interrupted import of this edition (never loaded) is removed so the step can start clean."""
    from app.core.config import get_schema
    from app.core.database import connect
    conn = connect(get_schema())
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT import_id FROM import_batch WHERE edition_label = %s AND status <> 'loaded'", (label,))
            ids = [row[0] for row in cur.fetchall()]
            for import_id in ids:
                cur.execute("SELECT file_id FROM source_file WHERE import_id = %s", (import_id,))
                for (file_id,) in cur.fetchall():
                    cur.execute(f'DROP TABLE IF EXISTS staging."f{int(file_id)}"')
                for table in ("job", "decision_log", "source_file"):
                    cur.execute(f"DELETE FROM {table} WHERE import_id = %s", (import_id,))
                cur.execute("DELETE FROM import_batch WHERE import_id = %s", (import_id,))
    finally:
        conn.close()


def seed_state(raw: Path, timings: dict) -> dict:
    """State that is not derived from the raw files and is not intentionally empty (docs/design/rebuild_from_raw.md §3).

    All of it lives in config files read at run time (owner data decisions, bank crosswalk, specialist institutions,
    rule profiles); it is validated here and the rebuild itself is recorded in audit_log. users, ML registry, alert
    history and jobs start empty by design."""
    import yaml
    from app.core.config import get_schema, get_user_id
    from app.core.database import connect
    from app.modules.eba_rules.public import active_profile_name
    from psycopg2.extras import Json
    for name in ("data_decisions.yaml", "bank_crosswalk.yaml", "specialist_institutions.yaml"):
        yaml.safe_load((CONFIG / name).read_text(encoding="utf-8"))
    profile = active_profile_name()
    conn = connect(get_schema())
    try:
        with conn, conn.cursor() as cur:
            cur.execute("INSERT INTO audit_log(user_id, action, entity, detail) VALUES (%s,'rebuild_from_raw','database',%s)",
                        (get_user_id(), Json({"editions": list(EDITIONS), "raw_directory": raw.name,
                                              "active_profile": profile, "config_sha256": _tree_hashes(CONFIG)})))
    finally:
        conn.close()
    return {"audit": "rebuild_from_raw", "active_profile": profile}


def build_panel_step() -> int:
    """build_panel with the registered hooks (the rules hook evaluates the active profile, the ML hook queues score jobs
    only for a champion: none in a fresh database)."""
    from app.core.config import get_schema
    from app.core.database import connect
    from app.core.hooks import register_module_hooks
    from app.core.panel import build_panel
    from app.modules import MODULES
    register_module_hooks(MODULES)
    conn = connect(get_schema())
    try:
        return build_panel(conn, dimensions_root=CONFIG / "dimensions", dictionary_root=CONFIG)
    finally:
        conn.close()


def rules_step() -> int:
    """The active profile has an alert for every panel row (evaluated here when the hook did not)."""
    from app.core.config import get_schema
    from app.core.database import connect
    from app.modules.eba_rules.public import active_profile_name, evaluate_panel
    profile = active_profile_name()
    count = lambda: _scalar("SELECT count(*) FROM alert WHERE profile_name = %s", (profile,))      # noqa: E731
    panel = _scalar(f"SELECT rows FROM {STATE_TABLE} WHERE step = %s", ("panel",))   # rows written by the panel step
    if panel and count() < panel:
        conn = connect(get_schema())
        try:
            evaluate_panel(conn, profile)
        finally:
            conn.close()
    if count() != panel:
        raise SystemExit(f"alerts of profile {profile}: {count()} for {panel} panel rows")
    return count()


STATE_DDL = f"""CREATE TABLE IF NOT EXISTS {STATE_TABLE} (step text PRIMARY KEY, started timestamptz NOT NULL,
                finished timestamptz, rows bigint)"""


def _state(action: str, step: str, rows: int | None = None):
    from app.core.config import get_schema
    from app.core.database import connect
    conn = connect(get_schema())
    try:
        with conn, conn.cursor() as cur:
            cur.execute(STATE_DDL)
            if action == "start":
                cur.execute(f"INSERT INTO {STATE_TABLE}(step, started) VALUES (%s, now()) "
                            f"ON CONFLICT (step) DO UPDATE SET started = now(), finished = NULL, rows = NULL", (step,))
            elif action == "finish":
                cur.execute(f"UPDATE {STATE_TABLE} SET finished = now(), rows = %s WHERE step = %s", (rows, step))
            else:
                cur.execute(f"SELECT step FROM {STATE_TABLE} WHERE finished IS NOT NULL")
                return {row[0] for row in cur.fetchall()}
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Rebuild the database from the raw EBA files (empty database, or --resume)")
    p.add_argument("--target", choices=("test", "prod"), required=True)
    p.add_argument("--raw", default="eba_prepared", help="directory with one folder per edition")
    p.add_argument("--confirm-prod", action="store_true", help="needed for a database named 'eba'")
    p.add_argument("--resume", action="store_true", help="continue an unfinished rebuild after its last finished step")
    p.add_argument("--time-budget", type=float, help="stop cleanly between steps after this many minutes (resume later)")
    p.add_argument("--log", help="also append the progress lines to this file")
    p.add_argument("--report", help="write the step timings and rows as JSON")
    a = p.parse_args(argv)
    raw = Path(a.raw).resolve()
    missing = [e for e in EDITIONS if not (raw / e).is_dir()]
    if missing:
        raise SystemExit(f"missing edition folders in {raw}: {', '.join(missing)}")
    target, _ = select_target(a.target, owner=True)          # DDL / TRUNCATE: the owner role
    database = check_target(a.confirm_prod, a.resume)
    config_before = _tree_hashes(CONFIG)
    started_at = time.perf_counter()

    def say(message: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} [{round((time.perf_counter() - started_at) / 60, 1):>5} min] {message}"
        print(line, flush=True)
        if a.log:
            with open(a.log, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")

    steps = [("migrations", init_all_modules), ("reference_data", lambda: reference_data(raw))]
    steps += [(f"edition:{label}", (lambda label=label: import_edition_step(raw, label))) for label in EDITIONS]
    steps += [("seeds", lambda: seed_state(raw, {})), ("panel", build_panel_step), ("rules", rules_step)]
    init_all_modules()                                  # the state table needs the schema (idempotent)
    done = _state("done", "") if a.resume else set()
    report: dict[str, object] = {"database": database, "steps": {}}
    for name, function in steps:
        if name in done:
            say(f"{name}: already finished, skipped")
            continue
        if a.time_budget and (time.perf_counter() - started_at) / 60 > a.time_budget:
            say(f"time budget of {a.time_budget} min used; stopped before {name}; continue with --resume")
            return 3
        _state("start", name)
        say(f"{name}: start")
        began = time.perf_counter()
        result = function()
        rows = result if isinstance(result, int) else None
        if isinstance(result, dict):
            rows = sum(v for v in result.values() if isinstance(v, int))
        _state("finish", name, rows)
        seconds = round(time.perf_counter() - began, 1)
        report["steps"][name] = {"seconds": seconds, "rows": rows}
        say(f"{name}: done in {seconds} s, rows={rows}")
    if _tree_hashes(CONFIG) != config_before:
        raise SystemExit("config/ was modified during the rebuild (not allowed)")
    report["total_seconds"] = round(time.perf_counter() - started_at, 1)
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    say(target_summary(target, f"rebuilt total_seconds={report['total_seconds']}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

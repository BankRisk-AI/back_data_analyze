"""Load the converted BNM files into the BNM database with the existing importer, then build the panel.

    python -m scripts.bnm.load_bnm --input /scratch/bnm_import --storage /scratch/bnm_storage [--recreate]

Only the database eba_bnm is ever used (scripts/bnm/guard.py). The panel is built with run_hooks=False: no rule
evaluation of the EU profile and no ML scoring is triggered.
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import yaml

from scripts.bnm import guard

REPO = Path(__file__).resolve().parents[2]


def recreate_schema(conn) -> None:
    """Empty the public schema of eba_bnm (checked to be eba_bnm first)."""
    with conn.cursor() as cur:
        guard.verify_connection(cur)
        cur.execute("DROP SCHEMA public CASCADE")
        cur.execute("CREATE SCHEMA public")
    conn.commit()


def panel_counts(cur, banks_cfg: dict) -> dict:
    """Panel rows per bank and per regime (old <= 2018Q2, basel3 later), read through the single panel reader."""
    from app.core.panel_reader import load_panel
    names = {b["lei"]: b["id"] for b in banks_cfg["banks"]}
    cur.execute("SELECT bank_id, btrim(lei) FROM bank")
    bank_of = {bank_id: names.get(lei, lei) for bank_id, lei in cur.fetchall()}
    per_bank: dict[str, dict] = {}
    for row in load_panel(cur).rows:
        regime = "old" if row["period"] <= date(2018, 6, 30) else "basel3"
        entry = per_bank.setdefault(bank_of[row["bank_id"]], {"old": 0, "basel3": 0, "cet1": 0, "total": 0, "npl": 0, "leverage": 0})
        entry[regime] += 1
        entry["cet1"] += row["cet1_ratio"] is not None
        entry["total"] += row["total_capital_ratio"] is not None
        entry["npl"] += row["npl_ratio"] is not None
        entry["leverage"] += row["leverage_ratio"] is not None
    return dict(sorted(per_bank.items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load converted BNM files into eba_bnm")
    parser.add_argument("--input", required=True, help="converter output directory (scratch, outside the repo)")
    parser.add_argument("--storage", required=True, help="scratch storage directory for the importer")
    parser.add_argument("--recreate", action="store_true", help="drop and recreate the public schema of eba_bnm first")
    args = parser.parse_args(argv)
    name = guard.select_bnm_database(str(Path(args.storage).resolve()), owner=True)      # DDL, staging and the load: the owner role
    from app.core.database import connect
    from scripts.common import init_all_modules, make_import_worker
    from scripts.data.import_data import import_edition
    conn = connect("public")
    try:
        with conn.cursor() as cur:
            guard.verify_connection(cur)
        if args.recreate:
            recreate_schema(conn)
        init_all_modules()
        print(f"database={name} migrated")
        import_edition(make_import_worker(), Path(args.input), "BNM")
        from app.core.panel import build_panel
        rows = build_panel(conn, "config/dimensions", "config", run_hooks=False)
        print(f"panel rows built: {rows}")
        with conn.cursor() as cur:
            counts = panel_counts(cur, yaml.safe_load((REPO / "config/bnm/banks.yaml").read_text(encoding="utf-8")))
        print(json.dumps(counts, indent=1))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

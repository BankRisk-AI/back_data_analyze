"""Apply scripts/db/grants.sql to one database (plain SQL, idempotent), as the owner role.

    python -m scripts.db.apply_grants postgresql://eba_owner:...@host/eba

Used by the container migration task (no psql in the image). The URL is an argument only for the container command line; it is never printed.
"""
from __future__ import annotations

import sys
from pathlib import Path

import psycopg2

GRANTS = Path(__file__).with_name("grants.sql")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m scripts.db.apply_grants <owner database url>", file=sys.stderr)
        return 2
    conn = psycopg2.connect(args[0])
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(GRANTS.read_text(encoding="utf-8"))
            cur.execute("SELECT current_database()")
            print(f"grants applied to {cur.fetchone()[0]}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

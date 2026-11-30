"""Database guard of the BNM scripts: they only ever talk to the BNM database (BNM_DATABASE_URL, eba_bnm).

Refused names: eba, eba_archive_t3, eba_prepared, eba_test, and any database that DATABASE_URL or TEST_DATABASE_URL of
.env points to. The check runs on the URL before a connection and again on current_database() after it.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

FORBIDDEN_DATABASES = frozenset({"eba", "eba_archive_t3", "eba_prepared", "eba_test"})
BNM_DATABASE = "eba_bnm"
REPO = Path(__file__).resolve().parents[2]


class ForbiddenDatabase(SystemExit):
    """A BNM script was pointed at a database it must never open."""


def database_name(url: str) -> str:
    return urlparse(url).path.lstrip("/")


def check_database_name(name: str, other_urls: tuple[str, ...] = ()) -> str:
    """Return the name when it is acceptable; raise ForbiddenDatabase otherwise."""
    lowered = (name or "").strip().lower()
    if not lowered:
        raise ForbiddenDatabase("the BNM database URL has no database name")
    forbidden = FORBIDDEN_DATABASES | {database_name(u).lower() for u in other_urls if u}
    if lowered in forbidden:
        raise ForbiddenDatabase(f"refused: database {name!r} is not the BNM database")
    if lowered != BNM_DATABASE:
        raise ForbiddenDatabase(f"refused: the BNM scripts only use {BNM_DATABASE!r}, not {name!r}")
    return name


def select_bnm_database(scratch_storage: str) -> str:
    """Load .env, check BNM_DATABASE_URL, and point DATABASE_URL / schema / storage at it. Prints no secret."""
    from dotenv import dotenv_values
    values = dotenv_values(REPO / ".env")
    url = os.environ.get("BNM_DATABASE_URL") or values.get("BNM_DATABASE_URL")
    if not url:
        raise ForbiddenDatabase("BNM_DATABASE_URL is not configured in .env")
    others = tuple(filter(None, (values.get("DATABASE_URL"), values.get("TEST_DATABASE_URL"),
                                 os.environ.get("DATABASE_URL"), os.environ.get("TEST_DATABASE_URL"))))
    name = check_database_name(database_name(url), tuple(u for u in others if database_name(u) != BNM_DATABASE))
    os.environ["DATABASE_URL"] = url
    os.environ["EBA_SCHEMA"] = "public"
    os.environ["EBA_STORAGE"] = scratch_storage
    return name


def verify_connection(cur) -> str:
    """After connecting: the server must report the BNM database."""
    cur.execute("SELECT current_database()")
    name = cur.fetchone()[0]
    check_database_name(name)
    return name

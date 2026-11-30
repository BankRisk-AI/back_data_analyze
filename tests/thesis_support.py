"""Thesis regression tests read the thesis databases READ-ONLY: THESIS_DATABASE_URL (eba_archive_t3: the T3 panel) and
THESIS_T7_DATABASE_URL (eba: the T-7 panel). Both are unset by default and the tests skip. Every connection made while a
thesis database is selected is read-only (PGOPTIONS default_transaction_read_only=on); the test databases are never touched."""
import os
from pathlib import Path
from urllib.parse import urlparse

import psycopg2
import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {"eba_test"}                      # the disposable test database is not a thesis database


def thesis_url(name: str, expected_database: str) -> str:
    """The URL of an environment/.env setting, or skip; refuses a URL that does not name the expected database."""
    url = os.environ.get(name) or dotenv_values(ROOT / ".env").get(name)
    if not url:
        pytest.skip(f"{name} is not set (read-only thesis database)")
    named = urlparse(url).path.lstrip("/")
    if named in FORBIDDEN or named != expected_database:
        pytest.fail(f"{name} names database {named!r}, expected {expected_database!r}")
    return url


def select_read_only(monkeypatch, url: str, expected_database: str) -> None:
    """Point the application's connections at `url`, read-only, and prove it (SHOW + a refused write)."""
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("PGOPTIONS", "-c default_transaction_read_only=on")
    monkeypatch.setenv("EBA_SCHEMA", "public")
    from app.core.database import connect
    conn = connect("public")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('default_transaction_read_only')")
            database, read_only = cur.fetchone()
            assert (database, read_only) == (expected_database, "on")
            with pytest.raises(psycopg2.errors.ReadOnlySqlTransaction):
                cur.execute("CREATE TEMP TABLE thesis_write_probe(x int)")
    finally:
        conn.rollback()
        conn.close()

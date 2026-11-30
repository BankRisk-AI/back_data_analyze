"""Local-only tests: real EBA files (real_files/) and the PostgreSQL test database (database/).

Database rules (the only place where a database is touched):
- TEST_DATABASE_URL (environment or .env) is required; without it every test that needs the database is
  skipped. DATABASE_URL is never used and never read here.
- Before anything is modified, the database name must be exactly `eba_test`; otherwise the session aborts.
- During a test the application's DATABASE_URL points at the test database; it is restored afterwards.
"""
import os
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import psycopg2
import pytest
from app.core.database import init_database
from dotenv import dotenv_values
from psycopg2 import sql

PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ENV = dotenv_values(PROJECT_ROOT / ".env")
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL") or _ENV.get("TEST_DATABASE_URL")                  # the application role (eba_app)
# The owner role (eba_owner) of eba_test: setup, migrations, TRUNCATE cleanup. Without it the suite runs in single-role mode (legacy).
TEST_MIGRATION_DATABASE_URL = os.getenv("TEST_MIGRATION_DATABASE_URL") or _ENV.get("TEST_MIGRATION_DATABASE_URL")
OWNER_DATABASE_URL = TEST_MIGRATION_DATABASE_URL or TEST_DATABASE_URL
GRANTS_SQL = PROJECT_ROOT / "scripts" / "db" / "grants.sql"
REQUIRED_DATABASE = "eba_test"
NO_DB_REASON = "no test database (TEST_DATABASE_URL not set)"
SCHEMA = "public"


def pytest_collection_modifyitems(items):
    """Every test below this folder carries the data_processing marker."""
    for item in items:
        if "data_processing" in item.path.parts:
            item.add_marker(pytest.mark.data_processing)


def _abort(message: str) -> None:
    pytest.exit(f"SAFETY ABORT: {message}", returncode=2)


def _verify_test_database(url: str) -> None:
    """Abort unless the URL names, and the server confirms, the database `eba_test`."""
    named = urlparse(url).path.lstrip("/")
    if named != REQUIRED_DATABASE:
        _abort(f"TEST_DATABASE_URL names database '{named}', not '{REQUIRED_DATABASE}'.")
    try:
        conn = psycopg2.connect(url)
    except Exception as exc:
        _abort(f"cannot connect to TEST_DATABASE_URL: {exc}")
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            actual = cur.fetchone()[0]
    finally:
        conn.close()
    if actual != REQUIRED_DATABASE:
        _abort(f"TEST_DATABASE_URL resolves to '{actual}', not '{REQUIRED_DATABASE}'.")


@pytest.fixture(scope="session")
def database_url():
    """The verified test database, reset once per session (schemas recreated, migrations applied)."""
    if not TEST_DATABASE_URL:
        pytest.skip(NO_DB_REASON)
    _verify_test_database(TEST_DATABASE_URL)          # nothing is modified before this passes
    _verify_test_database(OWNER_DATABASE_URL)
    conn = psycopg2.connect(OWNER_DATABASE_URL)       # DDL: the owner role
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS staging CASCADE")
            cur.execute("DROP SCHEMA IF EXISTS public CASCADE")
            cur.execute("CREATE SCHEMA public")
            cur.execute("CREATE SCHEMA staging")
    finally:
        conn.close()
    with _application_database(OWNER_DATABASE_URL):
        init_database(SCHEMA)                         # migrations as the owner
    if TEST_MIGRATION_DATABASE_URL:                   # role mode: the application role gets exactly what production gives it
        grants = psycopg2.connect(OWNER_DATABASE_URL)
        grants.autocommit = True
        try:
            grants.cursor().execute(GRANTS_SQL.read_text(encoding="utf-8"))
        finally:
            grants.close()
    yield TEST_DATABASE_URL                           # the tests themselves run as the application role


@pytest.fixture(scope="session")
def role_urls(database_url):
    """URLs of the three roles on eba_test (role mode only): application, owner, BNM read-only."""
    ro = os.getenv("TEST_BNM_RO_DATABASE_URL") or _ENV.get("TEST_BNM_RO_DATABASE_URL")
    if not (TEST_MIGRATION_DATABASE_URL and ro):
        pytest.skip("role mode needs TEST_MIGRATION_DATABASE_URL and TEST_BNM_RO_DATABASE_URL (docs/ops/db_roles.md)")
    _verify_test_database(ro)
    return SimpleNamespace(app=TEST_DATABASE_URL, owner=TEST_MIGRATION_DATABASE_URL, bnm_ro=ro)


@contextmanager
def _application_database(url: str):
    """Point the application's DATABASE_URL at the test database only while it is needed, then restore it."""
    previous = {key: os.environ.get(key) for key in ("DATABASE_URL", "MIGRATION_DATABASE_URL")}
    os.environ["DATABASE_URL"] = url
    os.environ["MIGRATION_DATABASE_URL"] = OWNER_DATABASE_URL        # the application's migrator and maintenance use the owner role
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _empty_test_database(cur) -> None:
    """Leave eba_test without application rows (everything except the migration ledger)."""
    cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = %s AND tablename <> 'schema_migrations'", (SCHEMA,))
    tables = [name for (name,) in cur.fetchall()]
    if tables:
        cur.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY CASCADE").format(
            sql.SQL(", ").join(sql.Identifier(name) for name in tables)))


@pytest.fixture()
def db(database_url, tmp_path):
    """Clean application data and temporary storage for one test (cursor, connection, paths)."""
    admin_conn = psycopg2.connect(OWNER_DATABASE_URL)       # the owner role: setup and cleanup only (TRUNCATE, DDL)
    admin_conn.autocommit = True
    admin = admin_conn.cursor()
    admin.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(SCHEMA)))
    admin.execute("SET eba.allow_audit_truncate = 'on'")       # SEC-02: the one switch that lets the trigger pass, owner sessions only
    admin.execute("""TRUNCATE audit_log, decision_log, job, source_file, import_batch, app_user RESTART IDENTITY CASCADE""")
    admin.execute("INSERT INTO app_user(username, password_hash, role) VALUES ('admin', 'x', 'admin')")
    admin.execute("DROP SCHEMA IF EXISTS staging CASCADE")
    admin.execute("CREATE SCHEMA staging")
    conn = psycopg2.connect(database_url)                   # the test itself: the application role
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(SCHEMA)))
    helper = SimpleNamespace(cur=cur, conn=conn, admin=admin, database_url=database_url, storage=str(tmp_path / "storage"),
                             dir=tmp_path, schema=SCHEMA)
    helper.bearer = lambda role="admin", username=None: bearer(helper, role, username)       # Authorization header of a logged-in user
    helper.login_as = lambda role="admin", username=None: login_as(helper, role, username)      # the Session of a real login
    with _application_database(database_url):
        try:
            yield helper
        finally:
            _empty_test_database(admin)               # AUD-3: no rows left in eba_test after a test
            admin.execute("DROP SCHEMA IF EXISTS staging CASCADE")
            admin.execute("CREATE SCHEMA staging")
    cur.close()
    conn.close()
    admin.close()
    admin_conn.close()


# ---- authentication helpers (STAGE-6) -------------------------------------------------------------------------------
TEST_PASSWORD = "correct-horse-battery-1"


@pytest.fixture(scope="session", autouse=True)
def _cheap_argon2():
    """argon2id with the minimum cost: the tests hash many passwords."""
    from app.modules.auth.application.config import (
        override_settings,
        reset_settings,
    )
    override_settings(argon2_memory_kib=8, argon2_time_cost=1, argon2_parallelism=1)
    yield
    reset_settings()


@pytest.fixture(scope="session", autouse=True)
def _test_edition_allowlist():
    """The importer's edition allowlist (config/editions.yaml) plus the fixture labels of these tests (DAT-01)."""
    previous = {k: os.environ.get(k) for k in ("EBA_EDITIONS_FILE", "EBA_JURISDICTION")}
    os.environ["EBA_EDITIONS_FILE"] = str(PROJECT_ROOT / "tests" / "data" / "editions_test.yaml")
    os.environ.pop("EBA_JURISDICTION", None)                   # default: eu
    yield
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def login_as(db, role: str = "admin", username: str | None = None):
    """A real login (argon2 + refresh token family) of a test user; returns the Session. 'admin' is the user the db fixture creates."""
    from app.modules.auth.application import passwords, sessions
    username = username or ("admin" if role == "admin" else "analyst")
    db.cur.execute("SELECT 1 FROM app_user WHERE username = %s", (username,))
    if db.cur.fetchone():
        db.cur.execute("UPDATE app_user SET password_hash = %s, role = %s WHERE username = %s", (passwords.hash_password(TEST_PASSWORD), role, username))
    else:
        db.cur.execute("INSERT INTO app_user(username, password_hash, role) VALUES (%s, %s, %s)", (username, passwords.hash_password(TEST_PASSWORD), role))
    return sessions.login(db.schema, username, TEST_PASSWORD)


def bearer(db, role: str = "admin", username: str | None = None) -> dict:
    return {"Authorization": f"Bearer {login_as(db, role, username).access.token}"}

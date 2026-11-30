"""FIX-B (SEC-01, SEC-02): least-privilege roles on eba_test. The whole suite runs as eba_app; eba_owner is only for setup and cleanup;
eba_bnm_ro can only read. Needs the role setup of docs/ops/db_roles.md applied to eba_test (TEST_MIGRATION_DATABASE_URL, TEST_BNM_RO_DATABASE_URL)."""
import logging
from contextlib import contextmanager

import psycopg2
import pytest
from app.core.database import connect, migrate
from app.core.database.role_check import (
    DatabaseRoleError,
    enforce_least_privilege,
)


@contextmanager
def session(url, setup=None):
    conn = psycopg2.connect(url)
    conn.autocommit = True
    try:
        cur = conn.cursor()
        if setup:
            cur.execute(setup)
        yield cur
    finally:
        conn.close()


def outcome(url, statement, setup=None):
    """'ok' or the first line of the database error."""
    with session(url, setup) as cur:
        try:
            cur.execute(statement)
            return "ok"
        except psycopg2.Error as exc:
            return exc.pgerror.splitlines()[0].replace("ERROR:  ", "")


def denied(text):
    return text.startswith(("permission denied", "must be owner", "cannot execute")) or "read-only" in text


# ---- the application role ---------------------------------------------------------------------------------------------------------
def test_the_application_role_is_not_a_superuser_nor_an_owner(role_urls):
    with session(role_urls.app) as cur:
        cur.execute("SELECT rolsuper, rolcreaterole, rolcreatedb, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        assert cur.fetchone() == (False, False, False, False)
        cur.execute("SELECT count(*) FROM pg_tables WHERE schemaname IN ('public', 'staging') AND tableowner = current_user")
        assert cur.fetchone()[0] == 0                           # no table of public, and none left in staging


@pytest.mark.parametrize("statement", ["UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log", "TRUNCATE audit_log",
                                       "TRUNCATE audit_log, job CASCADE"])
def test_the_application_role_cannot_change_or_clear_the_audit_log(role_urls, statement):
    assert denied(outcome(role_urls.app, statement)), outcome(role_urls.app, statement)
    # the session switch does not help: the privilege is missing, the trigger is only the second barrier
    assert denied(outcome(role_urls.app, statement, setup="SET eba.allow_audit_truncate = 'on'"))


def test_the_application_role_can_read_and_append_to_the_audit_log(role_urls):
    assert outcome(role_urls.app, "SELECT count(*) FROM audit_log") == "ok"
    assert outcome(role_urls.app, "INSERT INTO audit_log(action) VALUES ('role test')") == "ok"
    assert outcome(role_urls.app, "SELECT nextval('audit_log_audit_id_seq')") == "ok"


@pytest.mark.parametrize("statement", [
    "TRUNCATE job", "TRUNCATE bank CASCADE", "CREATE TABLE public.t_denied(x int)", "ALTER TABLE bank ADD COLUMN z int",
    "DROP TABLE bank", "CREATE INDEX i_denied ON bank (name)", "DROP TRIGGER audit_log_no_truncate ON audit_log",
    "ALTER TABLE audit_log DISABLE TRIGGER ALL", "INSERT INTO schema_migrations(version) VALUES ('x')",
    "CREATE ROLE intruder", "CREATE SCHEMA intruder", "DROP SCHEMA staging CASCADE", "ALTER FUNCTION audit_log_no_truncate() OWNER TO eba_app",
])
def test_the_application_role_cannot_run_ddl_or_truncate(role_urls, statement):
    result = outcome(role_urls.app, statement)
    assert denied(result), f"{statement!r} gave {result!r}"


def test_the_application_role_cannot_grant_anything(role_urls):
    outcome(role_urls.app, "GRANT ALL ON bank TO PUBLIC")                      # PostgreSQL only warns: "no privileges were granted"
    with session(role_urls.owner) as cur:
        cur.execute("SELECT relacl::text FROM pg_class WHERE oid = 'public.bank'::regclass")
        entries = cur.fetchone()[0].strip("{}").split(",")
        assert not [entry for entry in entries if entry.startswith("=")]            # an entry without a role name is PUBLIC


def test_the_application_role_can_do_the_work_of_the_application(role_urls):
    assert outcome(role_urls.app, "INSERT INTO import_batch(status) VALUES ('uploaded')") == "ok"
    assert outcome(role_urls.app, "UPDATE import_batch SET status = 'rejected' WHERE status = 'uploaded'") == "ok"
    assert outcome(role_urls.app, "DELETE FROM import_batch") == "ok"
    assert outcome(role_urls.app, "SELECT count(*) FROM schema_migrations") == "ok"
    with session(role_urls.app) as cur:                         # staging tables: created and dropped by the importer at run time
        cur.execute("CREATE TABLE staging.f_roles_test (x int)")
        cur.execute("INSERT INTO staging.f_roles_test VALUES (1)")
        cur.execute("DROP TABLE staging.f_roles_test")
        cur.execute("CREATE TEMP TABLE tmp_role_test (x int)")      # the load uses temporary tables


# ---- the owner role -------------------------------------------------------------------------------------------------------------
def test_the_owner_runs_migrations_and_owns_the_objects(role_urls, db):
    assert migrate("public") == []                                # as eba_owner (MIGRATION_DATABASE_URL), nothing pending
    with session(role_urls.owner) as cur:
        cur.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner <> current_user")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT pg_get_userbyid(datdba) = current_user FROM pg_database WHERE datname = current_database()")
        assert cur.fetchone()[0] is True


def test_the_audit_log_trigger_refuses_truncate_until_the_owner_session_says_so(role_urls):
    with session(role_urls.owner) as cur:
        cur.execute("INSERT INTO audit_log(action) VALUES ('trigger probe')")
        with pytest.raises(psycopg2.Error, match="append-only"):
            cur.execute("TRUNCATE audit_log")
        with pytest.raises(psycopg2.Error, match="append-only"):
            cur.execute("SET eba.allow_audit_truncate = 'off'; TRUNCATE audit_log")
        cur.execute("SET eba.allow_audit_truncate = 'on'")
        cur.execute("TRUNCATE audit_log")
        cur.execute("SELECT count(*) FROM audit_log")
        assert cur.fetchone()[0] == 0


def test_the_connect_helper_picks_the_role(role_urls, db):
    conn = connect("public")
    owner = connect("public", owner=True)
    try:
        for connection, expected in ((conn, "eba_app"), (owner, "eba_owner")):
            with connection.cursor() as cur:
                cur.execute("SELECT current_user")
                assert cur.fetchone()[0] == expected
    finally:
        conn.close()
        owner.close()
    with pytest.raises(ValueError):
        connect("public", allow_audit_truncate=True)               # only an owner connection may carry the switch


# ---- the BNM read-only role -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("statement", [
    "INSERT INTO bank(lei) VALUES ('x')", "UPDATE bank SET name = 'x'", "DELETE FROM panel_row", "TRUNCATE panel_row",
    "CREATE TABLE public.t_denied(x int)", "DROP TABLE bank", "SELECT count(*) FROM app_user", "SELECT count(*) FROM audit_log",
    "SELECT count(*) FROM refresh_token", "SELECT count(*) FROM job",
])
def test_the_bnm_read_only_role_cannot_write_and_sees_only_what_the_view_reads(role_urls, statement):
    result = outcome(role_urls.bnm_ro, statement)
    assert denied(result), f"{statement!r} gave {result!r}"


def test_the_bnm_read_only_role_reads_what_the_view_reads(role_urls):
    for table in ("bank", "dataset_version", "panel_row"):
        assert outcome(role_urls.bnm_ro, f"SELECT count(*) FROM {table}") == "ok"
    with session(role_urls.bnm_ro) as cur:
        cur.execute("SHOW default_transaction_read_only")
        assert cur.fetchone()[0] == "on"


# ---- start-up check -------------------------------------------------------------------------------------------------------------
def test_the_startup_check_accepts_the_application_role_and_refuses_the_owner_in_production(role_urls, caplog):
    app = psycopg2.connect(role_urls.app)
    owner = psycopg2.connect(role_urls.owner)
    try:
        assert enforce_least_privilege(app, "production") == []
        with pytest.raises(DatabaseRoleError, match="owns"):
            enforce_least_privilege(owner, "production")
        with caplog.at_level(logging.WARNING):
            problems = enforce_least_privilege(owner, "development")        # tolerated outside production, with a warning
        assert problems and "too powerful" in caplog.text
    finally:
        app.close()
        owner.close()

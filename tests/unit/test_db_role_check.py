"""FIX-B: the start-up role check (no database: a fake cursor) and the shape of the SQL scripts."""
import logging
import re
from pathlib import Path

import pytest
from app.core.database.role_check import (
    DatabaseRoleError,
    enforce_least_privilege,
    role_problems,
)

ROOT = Path(__file__).resolve().parents[2]


class FakeCursor:
    def __init__(self, role):
        self.role, self.last = role, None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, *a):
        self.last = sql

    def fetchone(self):
        if "pg_roles" in self.last:
            return (self.role["name"], self.role["super"], self.role["createrole"], self.role["createdb"])
        return (self.role["owned"],)


class FakeConn:
    def __init__(self, **role):
        self.role = {"name": "r", "super": False, "createrole": False, "createdb": False, "owned": 0, **role}

    def cursor(self):
        return FakeCursor(self.role)

    def rollback(self):
        pass


def test_a_least_privilege_role_has_no_problem():
    assert role_problems(FakeConn().cursor()) == []
    assert enforce_least_privilege(FakeConn(), "production") == []


@pytest.mark.parametrize("role, text", [({"super": True}, "superuser"), ({"owned": 3}, "owns 3 table"), ({"createdb": True}, "create roles or databases"),
                                        ({"createrole": True}, "create roles or databases")])
def test_a_powerful_role_is_refused_in_production_and_tolerated_in_development(role, text, caplog):
    with pytest.raises(DatabaseRoleError, match=text):
        enforce_least_privilege(FakeConn(**role), "production")
    with caplog.at_level(logging.WARNING):
        assert enforce_least_privilege(FakeConn(**role), "development")
    assert "too powerful" in caplog.text


def test_the_default_environment_is_production(monkeypatch):
    from app.core.config import get_environment
    monkeypatch.delenv("EBA_ENV", raising=False)
    assert get_environment() == "production"                 # so a missing setting refuses a superuser/owner role


def test_grants_script_is_plain_sql_without_the_dangerous_grants():
    text = (ROOT / "scripts/db/grants.sql").read_text(encoding="utf-8")
    assert not re.search(r"^\s*\\", text, re.M), "grants.sql is run through psycopg2 by the tests: no psql meta-commands"
    assert "GRANT SELECT, INSERT ON TABLE public.audit_log TO eba_app" in text and "REVOKE ALL ON TABLE public.audit_log FROM eba_app" in text
    assert not re.search(r"GRANT[^;]*\b(TRUNCATE|ALL PRIVILEGES|TRIGGER|REFERENCES)\b[^;]*TO eba_app", text, re.I)
    assert "eba_bnm_ro" in text and "'bank', 'dataset_version', 'panel_row'" in text


def test_roles_and_transfer_scripts_never_reassign_and_hold_no_password():
    for name in ("roles.sql", "transfer_ownership.sql", "grants.sql"):
        text = (ROOT / "scripts/db" / name).read_text(encoding="utf-8")
        assert not re.search(r"REASSIGN\s+OWNED\s+BY\s+postgres", re.sub(r"--[^\n]*", "", text), re.I)
        assert not re.search(r"PASSWORD\s+'", text, re.I)               # passwords only as psql variables (:'name') or \password
    transfer = (ROOT / "scripts/db/transfer_ownership.sql").read_text(encoding="utf-8")
    assert "REASSIGN" not in re.sub(r"--[^\n]*", "", transfer) and "'public', 'staging'" in transfer
    assert "ALTER TABLE %I.%I OWNER TO eba_app" in transfer           # staging tables belong to the application role (it drops them)


def test_the_truncate_trigger_migration_exists():
    text = (ROOT / "app/core/database/migrations/core/017_audit_log_no_truncate.sql").read_text(encoding="utf-8")
    assert "BEFORE TRUNCATE ON audit_log" in text and "FOR EACH STATEMENT" in text and "eba.allow_audit_truncate" in text

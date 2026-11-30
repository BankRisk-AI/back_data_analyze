"""PostgreSQL connection management."""

import psycopg2
from app.core.config import get_database_url, get_migration_database_url
from psycopg2 import sql

ALLOW_AUDIT_TRUNCATE = "eba.allow_audit_truncate"


def connect(schema: str = "public", owner: bool = False, allow_audit_truncate: bool = False):
    """Create a PostgreSQL connection.

    owner=True connects with MIGRATION_DATABASE_URL (the owner role: DDL, TRUNCATE; migrations and maintenance only); the default is
    DATABASE_URL, the application role. allow_audit_truncate=True (owner connections only) sets `eba.allow_audit_truncate = on` for the
    session, the one switch that lets the append-only trigger of migration 017 pass a clearing of the audit trail (test cleanup, never the app).
    """
    if allow_audit_truncate and not owner:
        raise ValueError("allow_audit_truncate needs an owner connection")
    conn = psycopg2.connect(get_migration_database_url() if owner else get_database_url())
    conn.autocommit = False

    try:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("SET search_path TO {}, public").format(
                    sql.Identifier(schema)
                )
            )
            if allow_audit_truncate:
                cur.execute(f"SET {ALLOW_AUDIT_TRUNCATE} = 'on'")
        conn.commit()

        return conn

    except Exception:
        conn.rollback()
        conn.close()
        raise

"""Start-up check of the database role the application runs as (BACKEND-AUDIT-1 SEC-01).

The application and the worker must connect as a least-privilege role (eba_app): not a superuser, not the owner of the tables it
reads and writes. In production (EBA_ENV=production, the default) a violation stops the start; in development it is a warning."""
from __future__ import annotations

from app.core.logging import get_logger

logger = get_logger(__name__)


class DatabaseRoleError(RuntimeError):
    """The application is connected with a role that is too powerful for production."""


def role_problems(cur) -> list[str]:
    """What is wrong with the connected role (empty list = fine)."""
    cur.execute("SELECT current_user, rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = current_user")
    user, superuser, createrole, createdb = cur.fetchone()
    problems = []
    if superuser:
        problems.append(f"role {user} is a superuser")
    if createrole or createdb:
        problems.append(f"role {user} can create roles or databases")
    cur.execute("SELECT count(*) FROM pg_tables WHERE schemaname = current_schema() AND tableowner = current_user")
    owned = cur.fetchone()[0]
    if owned:
        problems.append(f"role {user} owns {owned} table(s) of the application schema (an owner can TRUNCATE, ALTER and DROP them)")
    return problems


def enforce_least_privilege(conn, environment: str) -> list[str]:
    """Check the connection; raise DatabaseRoleError in production, log a warning otherwise. Returns the problems found."""
    with conn.cursor() as cur:
        problems = role_problems(cur)
    conn.rollback()
    if problems:
        message = "; ".join(problems) + " (use the eba_app role for DATABASE_URL, see docs/ops/db_roles.md)"
        if environment == "production":
            raise DatabaseRoleError("refusing to start: " + message)
        logger.warning("database role is too powerful (tolerated outside production): %s", message)
    return problems

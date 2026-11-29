"""Audit trail: one audit_log row per admin action, per login outcome and per refused request."""
from __future__ import annotations

from app.core.database import connect
from app.modules.auth.infrastructure import repository as repo


def record(schema: str, user_id: int | None, request_id: str | None, action: str, entity: str | None = None, entity_id=None,
           detail: dict | None = None, outcome: str = "success") -> None:
    """Own transaction (the row is kept even when the action around it fails)."""
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            repo.insert_audit(cur, user_id, request_id, action, entity, entity_id, detail, outcome)
    finally:
        conn.close()

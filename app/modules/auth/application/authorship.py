"""Authors of jobs: a job started by a route records the user and source 'user'; hooks leave created_by NULL, source 'system'."""
from __future__ import annotations

from app.core.database import connect


def mark_job_author(schema: str, user_id: int, job_ids: list[int] | None = None, import_id: int | None = None, kind: str | None = None) -> int:
    """Marks pending jobs of the given ids (or of an import, optionally one kind) as started by `user_id`."""
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            if job_ids:
                cur.execute("UPDATE job SET created_by = %s, source = 'user' WHERE job_id = ANY(%s) AND source = 'system'", (user_id, list(job_ids)))
            elif import_id is not None:
                cur.execute("UPDATE job SET created_by = %s, source = 'user' WHERE import_id = %s AND source = 'system' AND status = 'pending'"
                            + (" AND kind = %s" if kind else ""), (user_id, import_id) + ((kind,) if kind else ()))
            else:
                return 0
            return cur.rowcount
    finally:
        conn.close()

"""After-panel-rebuild hook: queue one score_panel job (it rescores every champion and evaluation model)."""
from __future__ import annotations


def queue_score_jobs(conn, event) -> None:
    """One `score_panel` job when there is a model to score; the worker replaces the predictions of each champion/evaluation model."""
    with conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT count(*) FROM ml_model WHERE status='champion'
                           OR (model_card->>'role'='evaluation model' AND status<>'archived')""")
            if not cur.fetchone()[0]:
                return
            cur.execute("INSERT INTO import_batch(status) VALUES ('uploaded') RETURNING import_id")
            import_id = cur.fetchone()[0]
            cur.execute("INSERT INTO job(import_id,kind,status,message) VALUES (%s,'score_panel','pending','score_panel')", (import_id,))

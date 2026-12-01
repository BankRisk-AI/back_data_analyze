"""T7-MODELS: register the T-7 LR and RF evaluation models (data/ml/T7_eval, read only) and score the panel for both.

    python -m scripts.ml.register_t7_eval --dir data/ml/T7_eval [--skip-score]

Writes to the database in DATABASE_URL only through the app services (registry import, score_panel jobs run by the worker code).
The models are protected and never champion; the champion (thesis-T7-final-xgb) must already be registered.
"""
from __future__ import annotations

import argparse
import json


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dir", required=True, help="data/ml/T7_eval (read only)")
    p.add_argument("--skip-score", action="store_true")
    p.add_argument("--refresh-card", action="store_true", help="rewrite the registry cards of the registered models (no scoring)")
    a = p.parse_args(argv)
    from app.core.config import get_schema
    from app.core.database import connect
    from app.core.worker import Worker
    from app.modules.eba_ml.application.hooks import queue_score_jobs
    from app.modules.eba_ml.application.registry_t7_eval import import_t7_eval, refresh_t7_eval_cards
    from app.worker import build_registry
    with connect(get_schema()) as conn:
        if a.refresh_card:
            print(json.dumps({"card_refreshed": refresh_t7_eval_cards(conn, a.dir)}))
            return
        ids = import_t7_eval(conn, a.dir)
    print(json.dumps({"registered": ids}))
    if a.skip_score:
        return
    conn = connect(get_schema())
    try:
        queue_score_jobs(conn, None)
    finally:
        conn.close()
    worker = Worker(build_registry(), poll_interval=0.1, stale_after=900, max_attempts=1, schema=get_schema())
    while worker.process_one():
        pass


if __name__ == "__main__":
    main()

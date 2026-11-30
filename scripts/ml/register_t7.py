"""T7-REG: register the final T-7 model, make it champion (same service as the admin route), score the panel.

    python -m scripts.ml.register_t7 --dir data/ml/T7_final --validation data/ml/current/T7/validation_threshold.json [--refresh-card] [--skip-score]

Writes to the database in DATABASE_URL only through the app services (registry import, promote_model, score_panel job).
data/ml/T7_final is read only: its sha256 files are verified first. Prints the evidence as JSON.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Register and score the final T-7 model")
    p.add_argument("--dir", required=True, help="the T-7 bundle (read only), data/ml/T7_final")
    p.add_argument("--validation", required=True, help="validation_threshold.json from scripts.ml.t7.oof_rerun (data/ml/current/T7)")
    p.add_argument("--refresh-card", action="store_true", help="rewrite the card of the registered model (operating point) instead of registering")
    p.add_argument("--skip-score", action="store_true")
    a = p.parse_args(argv)
    from app.core.config import get_schema
    from app.core.database import connect
    from app.core.worker import Worker
    from app.modules.eba_ml.application import service
    from app.modules.eba_ml.application.hooks import queue_score_jobs
    from app.modules.eba_ml.application.registry_t7 import import_t7_final, refresh_t7_card, verify_bundle
    from app.worker import build_registry
    card, _, manifest = verify_bundle(Path(a.dir))
    print(json.dumps({"model_sha256": card["model_sha256"], "dataset_sha256": manifest["sha256"]}))
    with connect(get_schema()) as conn:
        model_id = refresh_t7_card(conn, a.dir, a.validation) if a.refresh_card else import_t7_final(conn, a.dir, a.validation)
    print("registered" if not a.refresh_card else "card refreshed", "model_id", model_id)
    if not a.refresh_card:
        print(json.dumps(service.promote_model(model_id)))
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

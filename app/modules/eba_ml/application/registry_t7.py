"""Registration of the final T-7 model (data/ml/T7_final, read only) in the eba_ml registry."""
from __future__ import annotations

import csv
import hashlib
import json
import platform
from pathlib import Path

import numpy as np

from app.modules.eba_ml.infrastructure.artifacts import ArtifactStore

MODEL_NAME = "thesis-T7-final-xgb"
FEATURE_SET = "t7_final"
GRID = "semiannual"
TOP_SHARE = 0.10
DESIGN = "T-7 final"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_bundle(directory: Path) -> tuple[dict, dict, dict]:
    """(card, results, manifest) after checking the model and dataset sha256 against the card and manifest."""
    card = json.loads((directory / "model_card.json").read_text(encoding="utf-8"))
    results = json.loads((directory / "results.json").read_text(encoding="utf-8"))
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if sha256_file(directory / card["model_file"]) != card["model_sha256"]:
        raise RuntimeError("model.joblib does not match model_sha256 of the model card")
    raw = (directory / manifest["file"]).read_bytes()
    lf = raw.replace(b"\r\n", b"\n")
    # the manifest hashes the file as written by csv.writer (CRLF); a checkout may hold the same rows with LF endings
    if manifest["sha256"] not in (hashlib.sha256(raw).hexdigest(), hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()):
        raise RuntimeError("dataset.csv does not match the sha256 of manifest.json")
    manifest["file_sha256"] = hashlib.sha256(raw).hexdigest()
    return card, results, manifest


def operating_threshold(model, card: dict, directory: Path, results: dict) -> dict:
    """Cut-off of the top 10% of scores on the pooled test rows, checked against recall/precision in results.json."""
    rows = [r for r in csv.DictReader((directory / "dataset.csv").open(encoding="utf-8")) if r["split"] == "test"]
    names = card["features"]
    x = np.array([[float(r[f]) if r[f] != "" else np.nan for f in names] for r in rows])
    y = np.array([int(r["event"]) for r in rows])
    scores = model.predict_proba(x)[:, 1]
    k = max(1, int(np.ceil(TOP_SHARE * len(y))))
    cut = float(np.sort(scores)[::-1][k - 1])
    alerts = scores >= cut
    expected = results["candidates"][card["model"]]
    got = {"alerts": int(alerts.sum()), "caught": int(y[alerts].sum()),
           "precision": float(y[alerts].sum() / alerts.sum()), "recall": float(y[alerts].sum() / y.sum())}
    if (got["alerts"] != k or abs(got["precision"] - expected["precision_top10"]) > 1e-9
            or abs(got["recall"] - expected["recall_top10"]) > 1e-9):
        raise RuntimeError(f"top-10% threshold does not reproduce results.json: {got}")
    return {"threshold": cut, "test_rows": len(y), "test_events": int(y.sum()), **got}


def import_t7_final(conn, directory: str | Path = "data/ml/T7_final") -> int:
    """Register the T-7 final model (status 'validated', protected). Idempotent: returns the model_id."""
    import joblib
    directory = Path(directory)
    card, results, manifest = verify_bundle(directory)
    payload = (directory / card["model_file"]).read_bytes()
    model = joblib.load(directory / card["model_file"])
    op = operating_threshold(model, card, directory, results)
    label = card["label_spec"]["name"]
    model_card = {
        "design": DESIGN, "design_full": card["design"], "format": "joblib", "algorithm": card["model"],
        "feature_set": FEATURE_SET, "features": card["features"], "label": label, "label_spec": card["label_spec"],
        "grid": GRID, "hyperparameters": card["hyperparameters"], "seeds": card["seeds"],
        "cv_scores": card["cv_scores"], "test_metrics": card["test_metrics_with_ci"],
        "training": card["training"], "model_sha256": card["model_sha256"], "dataset_sha256": manifest["sha256"],
        "panel_hash": card["panel_hash"], "git_head": card["git_head"], "config_sha256": card["config_sha256"],
        "operating_point": op["threshold"], "operating_point_rule": "top 10% of the pooled test scores (2022-2024)",
        "operating_point_check": op, "top_alert_share": TOP_SHARE, "source": str(directory),
        "note": "post-hoc design; the pre-specified result stays T3 (thesis-T3-primary-lr)",
        "python": platform.python_version(),
    }
    store = ArtifactStore()
    with conn.cursor() as cur:
        cur.execute("SELECT model_id FROM ml_model WHERE name=%s", (MODEL_NAME,))
        existing = cur.fetchone()
        if existing:
            return existing[0]
        sha = store.put(payload, model_card)
        if sha != card["model_sha256"]:
            raise RuntimeError("stored artifact sha256 differs from the model card")
        config = {"design": DESIGN, "label": label, "grid": GRID, "feature_set": FEATURE_SET,
                  "features": card["features"], "seed": card["seeds"]["model"]}
        content_hash = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
        cur.execute("""INSERT INTO ml_dataset (target,grid,feature_set,panel_hash,content_hash,manifest,row_count,status,protected)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,'ready',true) RETURNING dataset_id""",
                    (label, GRID, FEATURE_SET, card["panel_hash"], content_hash,
                     json.dumps({"dataset_sha256": manifest["sha256"], "columns": manifest["columns"],
                                 "protected": True}), manifest["rows"]))
        dataset_id = cur.fetchone()[0]
        cur.execute("""INSERT INTO ml_experiment (dataset_id,config,seed,folds,budget,status,progress,metrics,artifact_refs,protected)
                       VALUES (%s,%s,%s,%s,%s,'completed',100,%s,%s,true) RETURNING experiment_id""",
                    (dataset_id, json.dumps(config), card["seeds"]["model"], json.dumps([2016, 2017, 2018, 2019, 2020]),
                     1, json.dumps({"cv": card["cv_scores"], "test": card["test_metrics_with_ci"]}),
                     json.dumps({"bundle": str(directory), "model_sha256": card["model_sha256"]})))
        experiment_id = cur.fetchone()[0]
        cur.execute("""INSERT INTO ml_model (experiment_id,name,target,grid,algorithm,hyperparameters,artifact_sha256,
                                             model_card,status,protected)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'validated',true) RETURNING model_id""",
                    (experiment_id, MODEL_NAME, label, GRID, card["model"], json.dumps(card["hyperparameters"]),
                     sha, json.dumps(model_card)))
        model_id = cur.fetchone()[0]
        cur.execute("INSERT INTO audit_log(action,entity,entity_id,detail) VALUES ('create','ml_model',%s,%s)",
                    (str(model_id), json.dumps({"design": DESIGN, "name": MODEL_NAME, "model_sha256": sha,
                                                "dataset_sha256": manifest["sha256"], "protected": True})))
    return model_id

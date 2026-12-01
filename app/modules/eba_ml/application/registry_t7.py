"""Registration of the final T-7 model (data/ml/T7_final, read only) in the eba_ml registry."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import platform
from pathlib import Path

from app.modules.eba_ml.infrastructure.artifacts import ArtifactStore

MODEL_NAME = "thesis-T7-final-xgb"
FEATURE_SET = "t7_final"
GRID = "semiannual"
TOP_SHARE = 0.10
OPERATING_NAME = "operating_point_validation_f2"   # fixed-threshold mode (F2-optimal on the out-of-fold validation predictions)
DEFAULT_MODE = "top_10pct_per_period"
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
    manifest["training_period"] = training_period(raw)
    return card, results, manifest


def training_period(raw: bytes) -> dict:
    """First and last period (ISO dates) of the training rows (`split == train`) of dataset.csv."""
    periods = [r["period"] for r in csv.DictReader(io.StringIO(raw.decode("utf-8"))) if r["split"] == "train"]
    if not periods:
        raise RuntimeError("dataset.csv has no training rows")
    return {"start": min(periods), "end": max(periods)}


def load_validation_threshold(path: Path, card: dict) -> dict:
    """The validation operating point written by `scripts.ml.t7.oof_rerun` (file under data/ml/current/T7), after its own checks.

    The threshold is the F2-optimal cut on the out-of-fold validation predictions 2016-2020; the test rows play no part in it.
    The file must say that the two OOF runs were identical and that the refit equals the stored model."""
    path = Path(path)
    raw = path.read_bytes()
    value = json.loads(raw)
    checks = value["checks"]
    if value["design"] != card["design"] or value["hyperparameters"] != card["hyperparameters"]:
        raise RuntimeError("validation_threshold.json belongs to another model design or hyperparameters")
    if not (checks["oof_runs_identical"] and checks["refit_equals_stored_model"]):
        raise RuntimeError("validation_threshold.json: the deterministic re-run did not reproduce the stored model")
    if not 0.0 < float(value["threshold"]) < 1.0:
        raise RuntimeError("validation threshold out of range")
    return {"name": OPERATING_NAME, "threshold": float(value["threshold"]), "f2_oof": value["f2_oof"], "oof_rows": value["oof_rows"],
            "oof_events": value["oof_events"], "source": value["source"], "source_file": path.name,
            "source_sha256": hashlib.sha256(raw).hexdigest(), "test": value["test"]}


def _model_card(card: dict, manifest: dict, directory: Path, operating: dict) -> dict:
    return {
        "design": DESIGN, "design_full": card["design"], "format": "joblib", "algorithm": card["model"],
        "feature_set": FEATURE_SET, "features": card["features"], "label": card["label_spec"]["name"], "label_spec": card["label_spec"],
        "grid": GRID, "hyperparameters": card["hyperparameters"], "seeds": card["seeds"],
        "cv_scores": card["cv_scores"], "test_metrics": card["test_metrics_with_ci"],
        "training": {**card["training"], **manifest["training_period"]}, "model_sha256": card["model_sha256"], "dataset_sha256": manifest["sha256"],
        "dataset_file_sha256": manifest["file_sha256"],
        "panel_hash": card["panel_hash"], "git_head": card["git_head"], "config_sha256": card["config_sha256"],
        "default_alert_mode": DEFAULT_MODE, "top_alert_share": TOP_SHARE,
        "operating_point": operating["threshold"], "operating_point_name": operating["name"],
        "operating_point_source": operating["source"], "operating_point_source_file": operating["source_file"],
        "operating_point_source_sha256": operating["source_sha256"],
        "operating_point_validation": {"f2_oof": operating["f2_oof"], "oof_rows": operating["oof_rows"], "oof_events": operating["oof_events"]},
        "operating_point_test": operating["test"], "source": str(directory),
        "note": "post-hoc design; the pre-specified result stays T3 (thesis-T3-primary-lr)",
        "python": platform.python_version(),
    }


def refresh_t7_card(conn, directory: str | Path, validation_file: str | Path) -> int:
    """Rewrite the model card of the registered T-7 model (database row and artifact folder); the model itself is not touched."""
    directory = Path(directory)
    card, _, manifest = verify_bundle(directory)
    operating = load_validation_threshold(Path(validation_file), card)
    model_card = _model_card(card, manifest, directory, operating)
    with conn.cursor() as cur:
        cur.execute("SELECT model_id, artifact_sha256 FROM ml_model WHERE name=%s FOR UPDATE", (MODEL_NAME,))
        row = cur.fetchone()
        if not row:
            raise RuntimeError(f"{MODEL_NAME} is not registered")
        model_id, sha = row
        ArtifactStore().update_card(sha, model_card)
        cur.execute("UPDATE ml_model SET model_card=%s WHERE model_id=%s", (json.dumps(model_card), model_id))
        cur.execute("INSERT INTO audit_log(action,entity,entity_id,detail) VALUES ('update','ml_model',%s,%s)",
                    (str(model_id), json.dumps({"model_card": "operating point replaced by the validation F2 threshold",
                                                "operating_point": operating["threshold"], "source_sha256": operating["source_sha256"]})))
    return model_id


def import_t7_final(conn, directory: str | Path, validation_file: str | Path) -> int:
    """Register the T-7 final model (status 'validated', protected). Idempotent: returns the model_id."""
    directory = Path(directory)
    card, _, manifest = verify_bundle(directory)
    payload = (directory / card["model_file"]).read_bytes()
    operating = load_validation_threshold(Path(validation_file), card)
    label = card["label_spec"]["name"]
    model_card = _model_card(card, manifest, directory, operating)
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

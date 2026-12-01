"""Registration of the T-7 evaluation models (LR, RF of the post-hoc design, data/ml/T7_eval/<algorithm>/) in the eba_ml registry.

They share the dataset and experiment of the registered T-7 champion, are protected, never champion, and are scored in the default alert
mode only (they have no validation operating point)."""
from __future__ import annotations

import json
from pathlib import Path

from app.modules.eba_ml.application import registry_t7 as t7
from app.modules.eba_ml.infrastructure.artifacts import ArtifactStore

ROLE = "evaluation model"
ALGORITHMS = {"LR": "thesis-T7-eval-lr", "RF": "thesis-T7-eval-rf"}


def verify_eval_folder(folder: Path) -> dict:
    """The card of one evaluation model after checking model.joblib against the card sha256."""
    card = json.loads((folder / "model_card.json").read_text(encoding="utf-8"))
    if card.get("role") != ROLE:
        raise RuntimeError(f"{folder}: not an evaluation model card")
    if t7.sha256_file(folder / card["model_file"]) != card["model_sha256"]:
        raise RuntimeError(f"{folder}: model.joblib does not match model_sha256 of the model card")
    return card


def _registry_card(card: dict, champion_card: dict, folder: Path) -> dict:
    """Same fields as the champion's card; operating point fields are null (no fixed-threshold mode); role added."""
    out = dict(champion_card)
    out.update({
        "algorithm": card["model"], "role": ROLE, "hyperparameters": card["hyperparameters"],
        "cv_scores": card["cv_scores"], "test_metrics": card["test_metrics_with_ci"], "model_sha256": card["model_sha256"],
        "source": str(folder),
        "operating_point": None, "operating_point_name": None, "operating_point_source": None, "operating_point_source_file": None,
        "operating_point_source_sha256": None, "operating_point_validation": None, "operating_point_test": None,
        "note": card["note"]})
    return out


def refresh_t7_eval_cards(conn, directory: str | Path) -> dict[str, int]:
    """Rewrite the registry cards of the registered evaluation models from the champion's current card (database row and artifact
    folder); the models, their files in data/ml/T7_eval and their predictions are not touched."""
    directory = Path(directory)
    ids: dict[str, int] = {}
    store = ArtifactStore()
    with conn.cursor() as cur:
        cur.execute("SELECT model_card FROM ml_model WHERE name=%s", (t7.MODEL_NAME,))
        champion = cur.fetchone()
        if not champion:
            raise RuntimeError(f"{t7.MODEL_NAME} must be registered first")
        for algorithm, name in ALGORITHMS.items():
            folder = directory / algorithm.lower()
            card = verify_eval_folder(folder)
            cur.execute("SELECT model_id, artifact_sha256 FROM ml_model WHERE name=%s FOR UPDATE", (name,))
            row = cur.fetchone()
            if not row:
                raise RuntimeError(f"{name} is not registered")
            model_id, sha = row
            registry_card = _registry_card(card, champion[0], folder)
            store.update_card(sha, registry_card)
            cur.execute("UPDATE ml_model SET model_card=%s WHERE model_id=%s", (json.dumps(registry_card), model_id))
            cur.execute("INSERT INTO audit_log(action,entity,entity_id,detail) VALUES ('update','ml_model',%s,%s)",
                        (str(model_id), json.dumps({"model_card": "registry card rewritten (training period)", "role": ROLE})))
            ids[algorithm] = model_id
    return ids


def import_t7_eval(conn, directory: str | Path) -> dict[str, int]:
    """Register LR and RF (status 'validated', protected, not champion). Idempotent: returns {algorithm: model_id}."""
    directory = Path(directory)
    ids: dict[str, int] = {}
    store = ArtifactStore()
    with conn.cursor() as cur:
        cur.execute("SELECT experiment_id, target, grid, model_card FROM ml_model WHERE name=%s", (t7.MODEL_NAME,))
        champion = cur.fetchone()
        if not champion:
            raise RuntimeError(f"{t7.MODEL_NAME} must be registered first")
        experiment_id, label, grid, champion_card = champion
        for algorithm, name in ALGORITHMS.items():
            folder = directory / algorithm.lower()
            card = verify_eval_folder(folder)
            if card["model"] != algorithm:
                raise RuntimeError(f"{folder}: card is for {card['model']}")
            cur.execute("SELECT model_id FROM ml_model WHERE name=%s", (name,))
            existing = cur.fetchone()
            if existing:
                ids[algorithm] = existing[0]
                continue
            registry_card = _registry_card(card, champion_card, folder)
            sha = store.put((folder / card["model_file"]).read_bytes(), registry_card)
            if sha != card["model_sha256"]:
                raise RuntimeError("stored artifact sha256 differs from the model card")
            cur.execute("""INSERT INTO ml_model (experiment_id,name,target,grid,algorithm,hyperparameters,artifact_sha256,
                                                 model_card,status,protected)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'validated',true) RETURNING model_id""",
                        (experiment_id, name, label, grid, algorithm, json.dumps(card["hyperparameters"]), sha, json.dumps(registry_card)))
            ids[algorithm] = cur.fetchone()[0]
            cur.execute("INSERT INTO audit_log(action,entity,entity_id,detail) VALUES ('create','ml_model',%s,%s)",
                        (str(ids[algorithm]), json.dumps({"design": t7.DESIGN, "name": name, "role": ROLE, "model_sha256": sha,
                                                          "protected": True, "champion": False})))
    return ids

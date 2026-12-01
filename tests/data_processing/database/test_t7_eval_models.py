"""T7-MODELS: the T-7 LR and RF evaluation models: registered protected, never champion, hashes match, scored in the default mode only."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.core.worker import Job
from app.modules.eba_ml.application import service
from app.modules.eba_ml.application.hooks import queue_score_jobs
from app.modules.eba_ml.application.registry_t7 import MODEL_NAME, import_t7_final, sha256_file
from app.modules.eba_ml.application.registry_t7_eval import ALGORITHMS, import_t7_eval
from app.modules.eba_ml.application.worker_handlers import _score
from app.modules.eba_ml.domain.exceptions import ProtectedModelError

from ml_synthetic import clear_panel, seed_panel
from t7_support import BUNDLE, validation_file

EVAL = Path(__file__).resolve().parents[3] / "data" / "ml" / "T7_eval"


@pytest.fixture()
def evaluation(db, monkeypatch, tmp_path):
    monkeypatch.setenv("EBA_STORAGE", db.storage)
    db.import_id = seed_panel(db.cur)
    db.champion_id = import_t7_final(db.conn, BUNDLE, validation_file(tmp_path, 0.2))
    service.promote_model(db.champion_id)
    db.ids = import_t7_eval(db.conn, EVAL)
    yield db
    db.admin.execute("TRUNCATE ml_prediction, ml_model, ml_experiment, ml_dataset CASCADE")
    clear_panel(db.cur, db.admin)


def _run_score_job(db) -> None:
    db.cur.execute("INSERT INTO job(import_id,kind,message) VALUES (%s,'score_panel','score_panel') RETURNING job_id", (db.import_id,))
    _score(Job(job_id=db.cur.fetchone()[0], import_id=db.import_id, kind="score_panel", schema=db.schema), lambda message, percent: None)


@pytest.mark.parametrize("algorithm", sorted(ALGORITHMS))
def test_evaluation_model_is_protected_not_champion_and_hashes_match(evaluation, algorithm):
    model_id = evaluation.ids[algorithm]
    evaluation.cur.execute("SELECT name,status,protected,artifact_sha256,model_card FROM ml_model WHERE model_id=%s", (model_id,))
    name, status, protected, sha, card = evaluation.cur.fetchone()
    folder = EVAL / algorithm.lower()
    file_card = json.loads((folder / "model_card.json").read_text())
    assert name == ALGORITHMS[algorithm] and (status, protected) == ("validated", True)
    assert sha == sha256_file(folder / "model.joblib") == file_card["model_sha256"] == card["model_sha256"]
    assert (folder / "model.sha256").read_text().split()[0] == sha
    assert card["role"] == "evaluation model" and card["design"] == "T-7 final" and card["algorithm"] == algorithm
    assert card["default_alert_mode"] == "top_10pct_per_period" and card["operating_point"] is None
    assert card["dataset_sha256"] == json.loads((BUNDLE / "manifest.json").read_text())["sha256"]
    assert card["training"] == {"rows": 1375, "events": 64, "start": "2014-12-31", "end": "2020-12-31"}
    assert import_t7_eval(evaluation.conn, EVAL)[algorithm] == model_id                       # idempotent
    with pytest.raises(ProtectedModelError):
        service.archive_model(model_id)


def test_refreshing_the_cards_keeps_models_files_and_hashes_and_the_api_returns_the_typed_row(evaluation):
    from app.main import create_app
    from app.modules.eba_ml.application.registry_t7_eval import refresh_t7_eval_cards
    from fastapi.testclient import TestClient
    evaluation.cur.execute("SELECT model_id,artifact_sha256 FROM ml_model ORDER BY 1")
    before = evaluation.cur.fetchall()
    assert refresh_t7_eval_cards(evaluation.conn, EVAL) == evaluation.ids
    evaluation.cur.execute("SELECT model_id,artifact_sha256 FROM ml_model ORDER BY 1")
    assert evaluation.cur.fetchall() == before
    http = TestClient(create_app(schema=evaluation.schema), headers=evaluation.bearer("user"))
    body = http.get(f"/api/ml/models/{evaluation.ids['LR']}").json()
    assert set(body) == {"model_id", "experiment_id", "name", "target", "grid", "algorithm", "hyperparameters", "artifact_sha256",
                         "model_card", "status", "protected", "created_at"}
    card = body["model_card"]
    assert card["role"] == "evaluation model" and card["training"]["start"] == "2014-12-31" and card["training"]["end"] == "2020-12-31"
    assert card["test_metrics"]["ci_bank"]["roc_auc"] and card["default_alert_mode"] == "top_10pct_per_period"
    assert http.get(f"/api/ml/models/{evaluation.champion_id}").json()["model_card"]["operating_point_name"] == "operating_point_validation_f2"


def test_champion_is_unchanged_and_only_one(evaluation):
    evaluation.cur.execute("SELECT model_id FROM ml_model WHERE status='champion'")
    assert evaluation.cur.fetchall() == [(evaluation.champion_id,)]
    evaluation.cur.execute("SELECT name FROM ml_model WHERE model_id=%s", (evaluation.champion_id,))
    assert evaluation.cur.fetchone()[0] == MODEL_NAME
    evaluation.cur.execute("SELECT count(*) FROM ml_model WHERE name=ANY(%s) AND status='champion'", (list(ALGORITHMS.values()),))
    assert evaluation.cur.fetchone()[0] == 0


def test_scoring_writes_the_default_mode_only_for_evaluation_models(evaluation):
    _run_score_job(evaluation)
    for model_id in evaluation.ids.values():
        evaluation.cur.execute("SELECT threshold_setting,count(*),sum(alert::int),count(shap) FROM ml_prediction WHERE model_id=%s GROUP BY 1", (model_id,))
        rows = evaluation.cur.fetchall()
        assert [r[0] for r in rows] == ["top_10pct_per_period"] and rows[0][1] > 0 and rows[0][2] > 0 and rows[0][3] == rows[0][1]
    evaluation.cur.execute("SELECT count(DISTINCT threshold_setting) FROM ml_prediction WHERE model_id=%s", (evaluation.champion_id,))
    assert evaluation.cur.fetchone()[0] == 2                                                   # the champion keeps both modes


def test_panel_hook_queues_one_job_for_champion_and_evaluation_models(evaluation):
    evaluation.cur.execute("SELECT count(*) FROM job WHERE kind='score_panel'")
    before = evaluation.cur.fetchone()[0]
    queue_score_jobs(evaluation.conn, None)
    evaluation.cur.execute("SELECT count(*) FROM job WHERE kind='score_panel'")
    assert evaluation.cur.fetchone()[0] == before + 1


def test_evaluation_folder_is_a_protected_path_and_written_once():
    from app.core.protected import is_protected
    assert is_protected(EVAL) and is_protected(EVAL / "lr" / "model.joblib")
    from scripts.ml.t7 import eval_models
    with pytest.raises(SystemExit):
        eval_models.write(BUNDLE, EVAL, {"LR": {}}, {})

"""T-7 registry and score_panel on the synthetic panel of eba_test: registration, protection, champion, modes, SHAP top 5, byte-identical reruns."""
from __future__ import annotations

import hashlib
import json
import math

import pytest
from app.core.worker import Job
from app.modules.eba_ml.application import service
from app.modules.eba_ml.application.registry_t7 import MODEL_NAME, import_t7_final, refresh_t7_card
from app.modules.eba_ml.application.worker_handlers import _score
from app.modules.eba_ml.domain.exceptions import ProtectedModelError

from ml_synthetic import clear_panel, seed_panel
from t7_support import BUNDLE, validation_file

THRESHOLD = 0.2


@pytest.fixture()
def t7(db, monkeypatch, tmp_path):
    monkeypatch.setenv("EBA_STORAGE", db.storage)
    db.import_id = seed_panel(db.cur)
    db.validation = validation_file(tmp_path, THRESHOLD)
    db.model_id = import_t7_final(db.conn, BUNDLE, db.validation)
    yield db
    db.admin.execute("TRUNCATE ml_prediction, ml_model, ml_experiment, ml_dataset CASCADE")
    clear_panel(db.cur, db.admin)


def _score_run(db) -> None:
    db.cur.execute("INSERT INTO job(import_id,kind,message) VALUES (%s,'score_panel',%s) RETURNING job_id", (db.import_id, f"model={db.model_id}"))
    _score(Job(job_id=db.cur.fetchone()[0], import_id=db.import_id, kind="score_panel", schema=db.schema), lambda message, percent: None)


def _rows(db):
    db.cur.execute("SELECT bank_id,period_end,threshold_setting,probability,alert,shap FROM ml_prediction WHERE model_id=%s "
                   "ORDER BY threshold_setting,period_end,bank_id", (db.model_id,))
    return db.cur.fetchall()


def _fingerprint(rows) -> str:
    """Probabilities as exact hex floats, alerts and the SHAP json: identical runs give an identical digest."""
    text = "\n".join(f"{b}|{p}|{m}|{pr.hex()}|{a}|{json.dumps(s, sort_keys=True)}" for b, p, m, pr, a, s in rows)
    return hashlib.sha256(text.encode()).hexdigest()


def test_registration_is_protected_champion_ready_and_audited(t7):
    t7.cur.execute("SELECT status,protected,artifact_sha256,model_card FROM ml_model WHERE model_id=%s", (t7.model_id,))
    status, protected, sha, card = t7.cur.fetchone()
    assert (status, protected) == ("validated", True)
    assert sha == json.loads((BUNDLE / "model_card.json").read_text())["model_sha256"] == card["model_sha256"]
    assert card["operating_point"] == THRESHOLD and card["operating_point_name"] == "operating_point_validation_f2"
    assert card["default_alert_mode"] == "top_10pct_per_period" and "0.117752" not in json.dumps(card)
    assert card["operating_point_test"]["alerts"] == 37 and len(card["operating_point_source_sha256"]) == 64
    assert import_t7_final(t7.conn, BUNDLE, t7.validation) == t7.model_id                      # idempotent
    service.promote_model(t7.model_id)
    with pytest.raises(ProtectedModelError):
        service.archive_model(t7.model_id)
    t7.cur.execute("SELECT action FROM audit_log WHERE entity='ml_model' AND entity_id=%s ORDER BY 1", (str(t7.model_id),))
    assert [a for (a,) in t7.cur.fetchall()] == ["create", "promote"]
    t7.cur.execute("SELECT status FROM ml_model WHERE model_id=%s", (t7.model_id,))
    assert t7.cur.fetchone()[0] == "champion"


def test_refresh_card_replaces_the_operating_point_without_touching_the_model(t7, tmp_path):
    (tmp_path / "x").mkdir()
    other = validation_file(tmp_path / "x", 0.31)
    assert refresh_t7_card(t7.conn, BUNDLE, other) == t7.model_id
    t7.cur.execute("SELECT model_card->>'operating_point', artifact_sha256 FROM ml_model WHERE model_id=%s", (t7.model_id,))
    value, sha = t7.cur.fetchone()
    assert float(value) == 0.31 and sha == json.loads((BUNDLE / "model_card.json").read_text())["model_sha256"]
    from app.modules.eba_ml.infrastructure.artifacts import ArtifactStore
    assert ArtifactStore().card(sha)["operating_point"] == 0.31


def test_score_panel_row_counts_modes_alerts_and_shap_top5(t7):
    service.promote_model(t7.model_id)
    _score_run(t7)
    rows = _rows(t7)
    t7.cur.execute("""SELECT count(*) FROM panel_row p JOIN dataset_version v USING(version_id)
                      WHERE v.is_active AND extract(month from v.period_end) IN (6,12)""")
    expected = t7.cur.fetchone()[0]
    modes = {}
    for r in rows:
        modes.setdefault(r[2], []).append(r)
    assert set(modes) == {"operating_point_validation_f2", "top_10pct_per_period"}       # no operating_point_f2, no r0_breach
    assert all(len(v) == expected for v in modes.values())
    fixed = modes["operating_point_validation_f2"]
    assert all(r[4] == (r[3] >= THRESHOLD) for r in fixed)
    by_period: dict = {}
    for r in modes["top_10pct_per_period"]:
        by_period.setdefault(r[1], []).append(r)
    for period, members in by_period.items():
        assert sum(r[4] for r in members) == max(1, math.ceil(0.10 * len(members))), period
        flagged = sorted(r[3] for r in members if r[4])
        assert not [r for r in members if not r[4] and r[3] > flagged[0]]                # alerts are the highest probabilities
    card_features = json.loads((BUNDLE / "model_card.json").read_text())["features"]
    for r in rows:
        assert len(r[5]) == 5 and {e["feature"] for e in r[5]} <= set(card_features) and all({"feature", "value", "shap"} <= set(e) for e in r[5])
        assert [abs(e["shap"]) for e in r[5]] == sorted((abs(e["shap"]) for e in r[5]), reverse=True)
    t7.cur.execute("SELECT action, detail FROM audit_log WHERE action='score_panel' ORDER BY 1")
    assert t7.cur.fetchone()[1]["operating_mode"] == "operating_point_validation_f2"


def test_two_scoring_runs_are_byte_identical(t7):
    _score_run(t7)
    first = _fingerprint(_rows(t7))
    _score_run(t7)
    assert _fingerprint(_rows(t7)) == first


def test_the_default_prediction_listing_shows_the_default_mode_only(t7):
    service.promote_model(t7.model_id)
    _score_run(t7)
    modes = {r["threshold_setting"] for r in service.list_predictions(1, 50, True)["items"]}
    assert modes == {"top_10pct_per_period"}
    fixed = service.list_predictions(1, 50, True, "operating_point_validation_f2")["items"]
    assert fixed and {r["threshold_setting"] for r in fixed} == {"operating_point_validation_f2"}


def test_the_model_name_is_the_documented_one(t7):
    t7.cur.execute("SELECT name FROM ml_model WHERE model_id=%s", (t7.model_id,))
    assert t7.cur.fetchone()[0] == MODEL_NAME == "thesis-T7-final-xgb"

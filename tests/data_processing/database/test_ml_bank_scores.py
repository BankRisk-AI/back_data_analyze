"""Per-bank ML score routes: GET /api/ml/banks/{bank_id}/scores and /history (read only, login required, Problem+JSON errors)."""
from __future__ import annotations

import json
from datetime import date

import pytest
from app.core.worker import Job
from app.main import create_app
from app.modules.eba_ml.application import service
from app.modules.eba_ml.application.bank_scores import contributions, percentile
from app.modules.eba_ml.application.registry_t7 import import_t7_final
from app.modules.eba_ml.application.registry_t7_eval import import_t7_eval
from app.modules.eba_ml.application.worker_handlers import _score
from fastapi.testclient import TestClient
from test_t7_eval_models import EVAL

from ml_synthetic import clear_panel, seed_panel
from t7_support import BUNDLE, validation_file

DEFAULT = "top_10pct_per_period"


@pytest.fixture()
def scored(db, monkeypatch, tmp_path):
    monkeypatch.setenv("EBA_STORAGE", db.storage)
    db.import_id = seed_panel(db.cur)
    db.cur.execute("SELECT bank_id FROM bank WHERE lei LIKE 'SYNTHETICBANK%' ORDER BY bank_id")
    db.banks = [r[0] for r in db.cur.fetchall()]
    # the last synthetic bank is a specialist institution (never scored); an eleventh bank has no panel row at all
    db.cur.execute("""UPDATE panel_row SET flags='{"cet1_ratio": ["specialist_institution"]}' WHERE bank_id=%s""", (db.banks[-1],))
    db.cur.execute("INSERT INTO bank(lei, name) VALUES ('SYNTHETICBANK9999999','no panel') RETURNING bank_id")
    db.no_panel_bank = db.cur.fetchone()[0]
    db.champion_id = import_t7_final(db.conn, BUNDLE, validation_file(tmp_path, 0.2))
    service.promote_model(db.champion_id)
    db.ids = import_t7_eval(db.conn, EVAL)
    db.cur.execute("INSERT INTO job(import_id,kind,message) VALUES (%s,'score_panel','score_panel') RETURNING job_id", (db.import_id,))
    _score(Job(job_id=db.cur.fetchone()[0], import_id=db.import_id, kind="score_panel", schema=db.schema), lambda message, percent: None)
    db.client = TestClient(create_app(schema=db.schema), headers=db.bearer("user"))
    yield db
    db.admin.execute("TRUNCATE ml_prediction, ml_model, ml_experiment, ml_dataset CASCADE")
    clear_panel(db.cur, db.admin)


def _scored_bank(db, model_id: int) -> tuple[int, date]:
    db.cur.execute("SELECT bank_id,max(period_end) FROM ml_prediction WHERE model_id=%s AND threshold_setting=%s GROUP BY bank_id ORDER BY bank_id LIMIT 1",
                   (model_id, DEFAULT))
    return db.cur.fetchone()


def _by_name(body: dict) -> dict:
    return {m["algorithm"]: m for m in body["models"]}


def test_champion_and_lr_entries_match_the_stored_predictions(scored):
    bank, latest = _scored_bank(scored, scored.champion_id)
    body = scored.client.get(f"/api/ml/banks/{bank}/scores", params={"period": latest.strftime("%Y-%m")}).json()
    assert body["bank_id"] == bank and body["period_end"] == latest.isoformat() and body["no_score_reason"] is None
    models = _by_name(body)
    assert set(models) == {"XGB", "LR", "RF"} and [m["role"] for m in body["models"]][0] == "champion"
    assert models["LR"]["role"] == models["RF"]["role"] == "evaluation model"
    for algorithm, model_id in (("XGB", scored.champion_id), ("LR", scored.ids["LR"])):
        entry = models[algorithm]
        scored.cur.execute("SELECT threshold_setting,probability,alert,shap FROM ml_prediction WHERE model_id=%s AND bank_id=%s AND period_end=%s",
                           (model_id, bank, latest))
        stored = {s: (p, a, shap) for s, p, a, shap in scored.cur.fetchall()}
        scored.cur.execute("SELECT name,status,model_card FROM ml_model WHERE model_id=%s", (model_id,))
        name, status, card = scored.cur.fetchone()
        assert (entry["model_id"], entry["name"], entry["status"], entry["design"]) == (model_id, name, status, card["design"])
        assert entry["score"] == stored[DEFAULT][0]
        assert {a["setting"]: a["alert"] for a in entry["alerts"]} == {s: v[1] for s, v in stored.items()}
        assert entry["alerts"][0]["setting"] == DEFAULT and entry["alerts"][0]["top_share"] == 0.1
        assert [(c["feature"], c["value"], c["contribution"]) for c in entry["contributions"]] == \
            [(i["feature"], i["value"], i["shap"]) for i in stored[DEFAULT][2]] and len(entry["contributions"]) <= 5
        for key in ("roc_auc", "pr_auc", "recall_top10", "precision_top10", "base_rate", "n_events"):
            assert entry["test_metrics"][key] == card["test_metrics"][key]
        assert entry["test_metrics"]["ci_bank"]["roc_auc"] == card["test_metrics"]["ci_bank"]["roc_auc"]
    fixed = next(a for a in models["XGB"]["alerts"] if a["setting"] == "operating_point_validation_f2")
    assert fixed["threshold"] == 0.2 and fixed["note"].startswith("chosen on validation; test recall ")
    assert [a["setting"] for a in models["LR"]["alerts"]] == [DEFAULT]          # evaluation models have no fixed threshold


def test_rank_n_scored_and_percentile_agree_with_a_direct_sql_count(scored):
    bank, latest = _scored_bank(scored, scored.champion_id)
    body = scored.client.get(f"/api/ml/banks/{bank}/scores", params={"period": latest.strftime("%Y-%m")}).json()
    for entry in body["models"]:
        scored.cur.execute("SELECT count(*) FILTER (WHERE probability > %s), count(*) FROM ml_prediction WHERE model_id=%s AND period_end=%s AND threshold_setting=%s",
                           (entry["score"], entry["model_id"], latest, DEFAULT))
        higher, n = scored.cur.fetchone()
        assert (entry["rank"], entry["n_scored"]) == (higher + 1, n)
        assert entry["percentile"] == pytest.approx(100.0 * (n - entry["rank"]) / (n - 1))
        assert 0.0 <= entry["percentile"] <= 100.0
    assert percentile(1, 1) == 100.0 and percentile(1, 5) == 100.0 and percentile(5, 5) == 0.0


def test_default_period_is_the_latest_scored_period_of_the_bank(scored):
    bank, latest = _scored_bank(scored, scored.champion_id)
    default = scored.client.get(f"/api/ml/banks/{bank}/scores").json()
    explicit = scored.client.get(f"/api/ml/banks/{bank}/scores", params={"period": latest.strftime("%Y-%m")}).json()
    assert default == explicit and default["period_end"] == latest.isoformat()
    scored.cur.execute("SELECT min(period_end) FROM ml_prediction WHERE bank_id=%s", (bank,))
    earlier = scored.cur.fetchone()[0]
    assert earlier < latest
    assert scored.client.get(f"/api/ml/banks/{bank}/scores", params={"period": earlier.strftime("%Y-%m")}).json()["period_end"] == earlier.isoformat()


def test_no_score_reasons(scored):
    specialist = scored.client.get(f"/api/ml/banks/{scored.banks[-1]}/scores").json()
    assert specialist["no_score_reason"]["code"] == "specialist_institution" and all(m["score"] is None for m in specialist["models"])
    assert all(m["alerts"] == [] and m["contributions"] == [] and m["rank"] is None for m in specialist["models"])
    bank, _ = _scored_bank(scored, scored.champion_id)
    off_period = scored.client.get(f"/api/ml/banks/{bank}/scores", params={"period": "2020-05"}).json()
    assert off_period["period_end"] == "2020-05-31" and off_period["no_score_reason"]["code"] == "not_a_scoring_period"
    no_panel = scored.client.get(f"/api/ml/banks/{scored.no_panel_bank}/scores", params={"period": "2020-06"}).json()
    assert no_panel["no_score_reason"]["code"] == "no_panel_row"


def test_history_of_the_champion_by_default_and_of_a_chosen_model(scored):
    bank, _ = _scored_bank(scored, scored.champion_id)
    for query, model_id, role in (({}, scored.champion_id, "champion"), ({"model_id": scored.ids["LR"]}, scored.ids["LR"], "evaluation model")):
        body = scored.client.get(f"/api/ml/banks/{bank}/history", params=query).json()
        assert body["bank_id"] == bank and body["model"]["model_id"] == model_id and body["model"]["role"] == role
        scored.cur.execute("SELECT period_end,probability FROM ml_prediction WHERE model_id=%s AND bank_id=%s AND threshold_setting=%s ORDER BY period_end",
                           (model_id, bank, DEFAULT))
        stored = scored.cur.fetchall()
        assert [(p["period_end"], p["score"]) for p in body["periods"]] == [(d.isoformat(), s) for d, s in stored] and len(stored) > 1
        for period in body["periods"]:
            scored.cur.execute("SELECT count(*) FILTER (WHERE probability > %s), count(*) FROM ml_prediction WHERE model_id=%s AND period_end=%s AND threshold_setting=%s",
                               (period["score"], model_id, period["period_end"], DEFAULT))
            higher, n = scored.cur.fetchone()
            assert (period["rank"], period["n_scored"]) == (higher + 1, n)
            scored.cur.execute("SELECT threshold_setting,alert FROM ml_prediction WHERE model_id=%s AND bank_id=%s AND period_end=%s",
                               (model_id, bank, period["period_end"]))
            assert {a["setting"]: a["alert"] for a in period["alerts"]} == dict(scored.cur.fetchall())


def test_errors_are_problem_json_and_login_is_required(scored):
    anonymous = TestClient(create_app(schema=scored.schema))
    for url in ("/api/ml/banks/1/scores", "/api/ml/banks/1/history"):
        assert anonymous.get(url).status_code == 401
    unknown = scored.client.get("/api/ml/banks/99999999/scores")
    assert unknown.status_code == 404 and unknown.headers["content-type"].startswith("application/problem+json")
    assert scored.client.get("/api/ml/banks/99999999/history").status_code == 404
    bank, _ = _scored_bank(scored, scored.champion_id)
    assert scored.client.get(f"/api/ml/banks/{bank}/history", params={"model_id": 99999}).status_code == 404
    for bad in ("2020-13", "202012", "abc"):
        assert scored.client.get(f"/api/ml/banks/{bank}/scores", params={"period": bad}).status_code == 422
    assert scored.client.get("/api/ml/banks/abc/scores").status_code == 422


def test_the_routes_write_nothing(scored):
    bank, _ = _scored_bank(scored, scored.champion_id)

    def state():
        scored.cur.execute("SELECT (SELECT count(*) FROM ml_prediction),(SELECT count(*) FROM audit_log),(SELECT count(*) FROM job),(SELECT count(*) FROM ml_model)")
        return scored.cur.fetchone()
    before = state()
    scored.client.get(f"/api/ml/banks/{bank}/scores")
    scored.client.get(f"/api/ml/banks/{bank}/history")
    assert state() == before


def test_contributions_split_the_variant_suffix_and_flag_missing_indicators():
    out = contributions([{"feature": "npl_ratio:rank", "value": 0.9, "shap": 0.4},
                         {"feature": "sovereign_hhi:raw:missing", "value": None, "shap": -0.1},
                         {"feature": "total_capital_ratio:rz", "value": -0.3, "shap": 0.2}])
    assert [(c["base_indicator"], c["is_missing_indicator"]) for c in out] == [("npl_ratio", False), ("sovereign_hhi", True), ("total_capital_ratio", False)]
    assert out[1]["value"] is None and out[1]["contribution"] == -0.1 and contributions(None) == [] and json.dumps(out)

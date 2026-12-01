"""BE-API-2: the OpenAPI schemas of the ML registry rows, the BNM units and the documented problem codes."""
from __future__ import annotations

import json
from pathlib import Path

from app.main import create_app
from app.modules.eba_ml.application.registry_t7 import training_period, verify_bundle

SPEC = json.loads(json.dumps(create_app(schema="public").openapi()))
SCHEMAS = SPEC["components"]["schemas"]
BUNDLE = Path(__file__).resolve().parents[2] / "data" / "ml" / "T7_final"


def test_the_model_row_documents_every_column_and_the_card_its_fields():
    row = SCHEMAS["ModelRow"]
    assert set(row["properties"]) == {"model_id", "experiment_id", "name", "target", "grid", "algorithm", "hyperparameters", "artifact_sha256",
                                      "model_card", "status", "protected", "created_at"}
    assert "additionalProperties" not in row and {"model_id", "experiment_id", "name", "status", "protected", "created_at"} <= set(row["required"])
    card = SCHEMAS["ModelCard"]["properties"]
    for field in ("design", "default_alert_mode", "top_alert_share", "features", "label_spec", "test_metrics", "cv_scores", "operating_point",
                  "operating_point_name", "operating_point_source", "operating_point_source_sha256", "operating_point_validation",
                  "operating_point_test", "role", "training", "seeds", "hyperparameters", "model_sha256", "dataset_sha256", "panel_hash", "git_head"):
        assert field in card, field
    assert {"start", "end", "rows", "events"} <= set(SCHEMAS["TrainingInfo"]["properties"])
    assert {"roc_auc", "pr_auc", "recall_top10", "precision_top10", "base_rate", "ci_bank", "ci_country", "n_events"} <= set(SCHEMAS["TestMetricsFull"]["properties"])


def test_the_experiment_row_is_typed_and_lists_use_the_same_rows():
    row = SCHEMAS["ExperimentRow"]
    assert set(row["properties"]) == {"experiment_id", "dataset_id", "config", "seed", "folds", "budget", "status", "progress", "metrics",
                                      "artifact_refs", "created_at", "updated_at", "protected", "created_by"}
    assert "additionalProperties" not in row
    assert {"grid", "label", "features", "design", "algorithms"} <= set(SCHEMAS["ExperimentConfig"]["properties"])
    assert SCHEMAS["PagedModels"]["properties"]["items"]["items"]["$ref"].endswith("/ModelRow")
    assert SCHEMAS["PagedExperiments"]["properties"]["items"]["items"]["$ref"].endswith("/ExperimentRow")
    get = SPEC["paths"]["/api/ml/experiments/{experiment_id}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert get["$ref"].endswith("/ExperimentRow")


def test_units_are_documented_for_bnm_and_ml_fields():
    assert "FRACTION" in SCHEMAS["Indicators"]["description"]
    for field in ("total_capital_ratio", "npl_ratio", "lcr"):
        assert "Fraction" in SCHEMAS["Indicators"]["properties"][field]["description"]
    assert "FRACTION" in SCHEMAS["RegulatoryLevel"]["properties"]["level"]["description"]
    assert "ratio" in SCHEMAS["ModelCard"]["properties"]["top_alert_share"]["description"].lower() or "fraction" in SCHEMAS["ModelCard"]["properties"]["top_alert_share"]["description"].lower()
    assert "PERCENT" in SCHEMAS["ModelScore"]["properties"]["percentile"]["description"]
    assert "fraction" in SCHEMAS["ModelScore"]["properties"]["score"]["description"]
    assert "Percent" in SCHEMAS["ExperimentRow"]["properties"]["progress"]["description"]


def test_the_licence_withdrawal_has_a_full_date_and_a_source_url():
    props = SCHEMAS["LicenceWithdrawal"]["properties"]
    assert set(props) == {"year", "date", "note", "source_url"} and "source" not in props


def test_bnm_no_data_is_documented_on_the_routes_that_answer_it():
    for path in ("/api/bnm/status", "/api/bnm/banks/{bank_id}/quarters/{period}"):
        assert "bnm-no-data" in SPEC["paths"][path]["get"]["responses"]["404"]["description"], path
    assert "/api/bnm/periods" in SPEC["paths"] and "minima" in SCHEMAS["SeriesPoint"]["properties"]


def test_the_t7_cards_get_the_training_period_from_the_training_rows():
    raw = (BUNDLE / "dataset.csv").read_bytes()
    assert training_period(raw) == {"start": "2014-12-31", "end": "2020-12-31"}
    card, _, manifest = verify_bundle(BUNDLE)
    assert manifest["training_period"] == {"start": "2014-12-31", "end": "2020-12-31"} and card["training"]["rows"] == 1375

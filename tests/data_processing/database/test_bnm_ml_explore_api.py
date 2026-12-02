"""GET /api/bnm/banks/{id}/ml-explore with a logged-in user on the app (fixture run files; eba_test only for the user)."""
import pytest
from app.main import create_app
from app.modules.bnm_view.application.ml_explore import MlExplore
from app.modules.bnm_view.domain.model import BnmUnavailable
from app.modules.bnm_view.infrastructure import ml_explore_files as files
from app.modules.bnm_view.presentation.router import get_ml_explore
from fastapi.testclient import TestClient
from tests.bnm_ml_fixture import build_ml_run

PROBLEM = "application/problem+json"


@pytest.fixture()
def http(db, tmp_path):
    data = files.load(build_ml_run(tmp_path / "root"))
    app = create_app(schema=db.schema)
    app.dependency_overrides[get_ml_explore] = lambda: MlExplore(lambda: data, {"bank_a", "bank_b", "bank_c"})
    return TestClient(app, raise_server_exceptions=False, headers=db.bearer("user", "analyst")), app


def test_a_plain_user_reads_the_scores_with_the_experimental_label(http):
    client, _ = http
    response = client.get("/api/bnm/banks/bank_a/ml-explore")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"label", "threshold", "model", "bank_id", "rows", "cases", "run"}
    assert body["label"] == "experimental, EU model, not validated on Moldova" and body["model"] == "thesis-T7-final-xgb"
    assert body["threshold"] == pytest.approx(0.17282, abs=1e-6)
    assert set(body["rows"][0]) == {"period", "score", "rank", "banks_in_period", "above_threshold", "band_min", "band_max", "features_present", "regime"}
    assert body["rows"][1]["regime"]["case_id"] == "a_regime" and body["rows"][0]["regime"] is None
    assert set(body["run"]) == {"model_sha256", "git_head"}
    assert body["cases"][0]["source_url"].startswith("https://www.bnm.md/")


def test_unknown_bank_and_bank_without_rows_are_404_problem_json(http):
    client, _ = http
    unknown = client.get("/api/bnm/banks/nope/ml-explore")
    assert unknown.status_code == 404 and unknown.headers["content-type"].startswith(PROBLEM) and unknown.json()["type"].endswith("not-found")
    empty = client.get("/api/bnm/banks/bank_c/ml-explore")
    assert empty.status_code == 404 and empty.headers["content-type"].startswith(PROBLEM) and empty.json()["type"].endswith("bnm-no-data")


@pytest.mark.parametrize("error,status,kind", [(BnmUnavailable("run folder missing"), 503, "bnm-unavailable"),
                                               (files.BnmMlIntegrity("sha256 differs"), 409, "bnm-ml-integrity")])
def test_run_problems_are_problem_json(http, error, status, kind):
    client, app = http

    def broken():
        raise error
    app.dependency_overrides[get_ml_explore] = lambda: MlExplore(broken)
    response = client.get("/api/bnm/banks/bank_a/ml-explore")
    assert response.status_code == status and response.headers["content-type"].startswith(PROBLEM) and response.json()["type"].endswith(kind)


def test_the_route_is_read_only(http):
    client, _ = http
    assert client.post("/api/bnm/banks/bank_a/ml-explore").status_code == 405
    assert client.delete("/api/bnm/banks/bank_a/ml-explore").status_code == 405

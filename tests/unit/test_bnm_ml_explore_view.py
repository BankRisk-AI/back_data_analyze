"""BNM-ML-2a: GET /api/bnm/banks/{id}/ml-explore on a fixture run (no database), integrity checks, authentication, strict schema, real run."""
import re
from pathlib import Path

import pytest
from app.core.config.settings import PROJECT_ROOT
from app.core.exceptions import NotFoundError
from app.modules.bnm_view.application.ml_explore import MlExplore
from app.modules.bnm_view.domain.model import BnmNoData, BnmUnavailable
from app.modules.bnm_view.infrastructure import ml_explore_files as files
from app.modules.bnm_view.presentation.ml_schemas import LABEL, MlExploreResponse
from tests.bnm_ml_fixture import SOURCE, build_ml_run


@pytest.fixture()
def root(tmp_path):
    return build_ml_run(tmp_path / "root")


@pytest.fixture()
def view(root):
    data = files.load(root)
    return MlExplore(lambda: data, {"bank_a", "bank_b", "bank_c"})


def test_rows_carry_rank_band_features_present_and_regime(view):
    body = MlExploreResponse.model_validate(view.bank("bank_a"))                       # strict model: validates and rejects extras
    assert body.label == LABEL == "experimental, EU model, not validated on Moldova" and body.model == "thesis-T7-final-xgb"
    assert body.threshold == pytest.approx(0.172820, abs=1e-6)
    first, second = body.rows
    assert (first.period, second.period) == ("2016Q2", "2016Q4")
    assert (first.rank, first.banks_in_period, first.above_threshold) == (1, 2, True)
    assert first.features_present == 5 and second.features_present == 6                 # sovereign missing everywhere, roe vol missing once
    assert first.regime is None and second.regime.case_id == "a_regime" and str(second.regime.start) == "2016-10-20"
    assert first.band_min == pytest.approx(0.30) and first.band_max == pytest.approx(0.50)         # S3 adds 0.2 for bank_a


def test_band_covers_the_primary_score_and_all_variants(view):
    rows = view.bank("bank_b")["rows"]
    for r in rows:
        assert r["band_min"] < r["score"] == r["band_max"]                              # variants only lower bank_b's score
        assert r["band_min"] == pytest.approx(r["score"] - 0.06)


def test_cases_of_the_bank_come_from_cases_csv_with_the_bnm_source(view):
    body = view.bank("bank_a")
    case, = body["cases"]
    assert case["case_id"] == "a_regime" and case["source_url"] == SOURCE and case["label"] == "not labelled"
    assert [r["phase"] for r in case["rows"]] == ["pre_start", "in_regime"]
    assert case["rows"][0]["comparison_median"] is None and case["rows"][0]["comparison_note"] == "no comparison group"
    assert case["rows"][1]["score_minus_comparison_median"] == pytest.approx(0.26)
    assert view.bank("bank_b")["cases"] == []


def test_no_raw_feature_value_is_exposed(view):
    text = repr(view.bank("bank_a"))
    assert "0.123456789" not in text
    assert not any(k in text for k in ("sovereign_hhi", "roe_annualised", "npl_ratio:", "loan_growth"))


def test_run_block_has_model_hash_and_git_head_only(view, root):
    run = view.bank("bank_a")["run"]
    assert run["model_sha256"] == files.load(root).run["model"]["sha256"] and run["git_head"] == "f" * 40
    assert set(run) == {"model_sha256", "git_head"}                                       # no file time: mtime is not provenance


def test_unknown_bank_is_not_found_and_a_bank_without_rows_has_no_data(view):
    with pytest.raises(NotFoundError) as unknown:
        view.bank("nope")
    assert unknown.value.kind == "not-found"
    with pytest.raises(BnmNoData) as empty:
        view.bank("bank_c")                                                              # in the registry, no exploratory rows
    assert empty.value.status == 404 and empty.value.kind == "bnm-no-data"


@pytest.mark.parametrize("victim", ["data/ml/T7_final/model.joblib", "bnm_data/drsb1.xlsx", "config/bnm/ml_cases.yaml"])
def test_a_changed_file_fails_the_hash_check(root, victim):
    (root / victim).write_bytes((root / victim).read_bytes() + b" changed")
    with pytest.raises(files.BnmMlIntegrity) as err:
        files.load(root)
    assert err.value.status == 409 and err.value.kind == "bnm-ml-integrity"


def test_a_row_count_that_differs_from_run_json_fails(root):
    run = root / "data/bnm/ml_explore/scores.csv"
    lines = run.read_text(encoding="utf-8").splitlines()
    run.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(files.BnmMlIntegrity):
        files.load(root)


def test_a_missing_run_or_missing_input_is_unavailable(tmp_path, root):
    with pytest.raises(BnmUnavailable):
        files.load(tmp_path / "empty")
    (root / "bnm_data/drsb1.xlsx").unlink()
    with pytest.raises(BnmUnavailable):
        files.load(root)


def test_the_run_is_read_once(root):
    calls = []
    real = files.load

    def counting():
        calls.append(1)
        return real(root)
    cache = {}

    def loader():
        if "d" not in cache:
            cache["d"] = counting()
        return cache["d"]
    ml = MlExplore(loader, {"bank_a"})
    ml.bank("bank_a")
    ml.bank("bank_a")
    assert len(calls) == 1
    assert files.cached.cache_info().maxsize == 1                                        # the real run is cached per process


def test_the_new_code_never_writes():
    pattern = re.compile(r"\b(INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|DROP\s+|ALTER\s+TABLE|TRUNCATE)\b|write_text|write_bytes|open\([^)]*[\"'][wax]", re.I)
    for name in ("infrastructure/ml_explore_files.py", "application/ml_explore.py", "presentation/ml_schemas.py"):
        assert not pattern.search((PROJECT_ROOT / "app/modules/bnm_view" / name).read_text(encoding="utf-8")), name


def test_the_route_needs_a_login():
    from app.main import create_app
    from fastapi.testclient import TestClient
    response = TestClient(create_app(schema="public"), raise_server_exceptions=False).get("/api/bnm/banks/maib/ml-explore")
    assert response.status_code == 401


@pytest.mark.skipif(not (Path(PROJECT_ROOT) / "data/bnm/ml_explore/run.json").exists(), reason="BNM-ML-1 run not present")
def test_the_real_run_verifies_and_serves_every_bank():
    data = files.load()
    assert set(data.scores) == {"maib", "comertbank", "eurocreditbank", "energbank", "eximbank", "fincombank", "otp", "moldindconbank", "procredit",
                                "victoriabank", "bcr", "banca_economii", "banca_sociala", "unibank"}
    ml = MlExplore(lambda: data)
    for bank in data.scores:
        MlExploreResponse.model_validate(ml.bank(bank))
    assert len(ml.bank("energbank")["rows"]) == 22 and ml.bank("unibank")["rows"][0]["period"] == "2015Q2"
    energ = ml.bank("energbank")["cases"][0]
    assert energ["label"] == "inconclusive" and energ["pre_start_rows"] == 8 and energ["source_url"].startswith("https://www.bnm.md/")

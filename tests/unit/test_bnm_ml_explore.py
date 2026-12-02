"""BNM-ML-1: adapter, computation rules, write-once run folder, protected path (no database, no model)."""
import re
from datetime import date

import numpy as np
import pytest
import yaml
from app.core import protected
from app.core.panel import growth_rate
from app.core.protected import ProtectedPathError, assert_writable, is_protected
from app.modules.eba_ml.domain.t7_features import INDICATORS
from scripts.bnm import ml_explore as mx

ROOT = protected.PROJECT_ROOT
BANKS = ["b1", "b2", "b3", "b4", "b5", "b6"]


def panel(periods, npl=None):
    rows = []
    for p in periods:
        for i, b in enumerate(BANKS):
            rows.append({"bank_id": i + 1, "period": p, "total_capital_ratio": 0.15 + 0.01 * i,
                         "npl_ratio": (npl or (lambda p, i: 0.05 + 0.01 * i))(p, i), "loan_growth_yoy": None})
    return rows


def adapt(periods, npl=None, roe=None, loans=None):
    ids = {i + 1: b for i, b in enumerate(BANKS)}
    roe = roe if roe is not None else {(b, p): 0.05 + 0.01 * i for p in periods for i, b in enumerate(BANKS)}
    return mx.build_rows(panel(periods, npl), ids, roe, loans or {})


def test_adapter_rows_have_every_indicator_key_and_no_sovereign():
    periods = [date(2020, 6, 30)]
    rows = adapt(periods)
    for r in rows:
        assert set(INDICATORS) <= set(r)
        assert r["sovereign_hhi"] is None and r["is_specialist"] is False
        assert r["bank_id"] in BANKS and r["roe_annualised"] is not None
        assert r["cet1_ratio"] is None and r["stage2_share"] is None
    keys, X = mx.feature_table(rows)
    assert np.isnan(X[:, mx.SOVEREIGN_COL]).all()                      # missing for every row
    assert not np.isnan(X[:, mx.FEATURES.index("total_capital_ratio:rz")]).any()


def test_no_npl_break_for_bnm_but_the_s2_break_blocks_volatility():
    eu_break_periods = [date(2019, 6, 30), date(2019, 12, 31), date(2020, 6, 30)]       # spans the EU break of 2020-06-30
    keys, X = mx.feature_table(adapt(eu_break_periods))
    col = mx.FEATURES.index("npl_ratio:vol")
    assert not np.isnan(X[[k[1] == date(2020, 6, 30) for k in keys], col]).any()        # BNM: nothing blocked
    crisis = [date(2015, 6, 30), date(2015, 12, 31), date(2016, 6, 30)]
    keys, X = mx.feature_table(adapt(crisis))
    keys2, X2 = mx.feature_table(adapt(crisis), mx.NPL_BREAK_S2)
    last = [k[1] == date(2016, 6, 30) for k in keys]
    assert not np.isnan(X[last, col]).any() and np.isnan(X2[last, col]).all()           # S2 blocks vol across 2016Q1-Q2


def test_loan_growth_is_the_panel_formula_without_series_break():
    loans = {("b1", date(2020, 6, 30)): 110.0, ("b1", date(2019, 6, 30)): 100.0,
             ("b2", date(2020, 12, 31)): 90.0, ("b2", date(2019, 12, 31)): 100.0,
             ("b3", date(2020, 6, 30)): 5.0}
    assert mx.loan_growth_yoy(loans, "b1", date(2020, 6, 30)) == pytest.approx(growth_rate(110.0, 100.0))
    assert mx.loan_growth_yoy(loans, "b2", date(2020, 12, 31)) == pytest.approx(growth_rate(90.0, 100.0))   # across 2020-06: no break
    assert mx.loan_growth_yoy(loans, "b3", date(2020, 6, 30)) is None                                       # no prior year
    assert mx.loan_growth_yoy({("b1", date(2020, 6, 30)): 5.0, ("b1", date(2019, 6, 30)): 0.0}, "b1", date(2020, 6, 30)) is None


def test_quarter_end():
    assert mx.quarter_end("2015Q2") == date(2015, 6, 30) and mx.quarter_end("2025Q4") == date(2025, 12, 31)


def test_run_folder_is_written_once_and_other_protected_paths_are_refused(tmp_path):
    target = tmp_path / "run"
    assert mx.check_output_dir(target) == target.resolve()
    target.mkdir()
    with pytest.raises(mx.RunError, match="never overwritten"):
        mx.check_output_dir(target)
    for frozen in ("data/bnm/H4_run", "data/ml/T7_final/x", "data/ml/reference"):
        with pytest.raises(ProtectedPathError):
            mx.check_output_dir(ROOT / frozen)
    with pytest.raises(mx.RunError):                                      # the default run folder is refused once it exists
        existing = tmp_path / "ml_explore"
        existing.mkdir()
        mx.check_output_dir(existing)


def test_ml_explore_is_a_protected_path():
    for candidate in (ROOT / "data/bnm/ml_explore", ROOT / "data/bnm/ml_explore/scores.csv", ROOT / "data/bnm/current/../ml_explore/x"):
        assert is_protected(candidate)
        with pytest.raises(ProtectedPathError, match="frozen thesis artefact"):
            assert_writable(candidate)
    assert not is_protected(ROOT / "data/bnm/current/x")


def test_the_script_only_reads_the_database():
    text = (ROOT / "scripts/bnm/ml_explore.py").read_text(encoding="utf-8")
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|TRUNCATE|DROP|ALTER|CREATE)\b\s", re.sub(r'""".*?"""', "", text, flags=re.S).replace("# ", ""))
    assert "set_session(readonly=True)" in text and "ml_prediction" not in text.replace("ml_prediction or alert", "")


CASES = mx.load_cases()


def test_cases_have_bnm_sources_and_known_banks():
    banks = {b["id"] for b in yaml.safe_load((ROOT / "config/bnm/banks.yaml").read_text(encoding="utf-8"))["banks"]}
    assert {c["bank"] for c in CASES} <= banks
    assert all(re.match(r"https://(www\.)?bnm\.md/", c["source_url"]) for c in CASES)
    ids = {c["id"] for c in CASES}
    assert {"maib_special_supervision", "victoriabank_special_supervision", "energbank_early_intervention"} <= ids


def test_regime_membership_uses_start_and_end_dates():
    def maib(p):
        return bool(mx.under_regime(CASES, "maib", p))

    assert maib(date(2015, 6, 30)) and maib(date(2018, 12, 31)) and not maib(date(2019, 6, 30))       # lifted 2019-04-04
    def energ(p):
        return bool(mx.under_regime(CASES, "energbank", p))

    assert not energ(date(2018, 12, 31)) and energ(date(2019, 6, 30)) and energ(date(2022, 12, 31)) and not energ(date(2023, 6, 30))
    assert not mx.under_regime(CASES, "unibank", date(2015, 6, 30))                                    # regime starts 2015-10-16


def test_comparison_group_excludes_regime_banks_and_the_bank_itself():
    banks = ["maib", "victoriabank", "moldindconbank", "energbank", "otp", "eximbank", "fincombank"]
    group = mx.comparison_group(CASES, banks, date(2016, 6, 30), "energbank")
    assert group == ["otp", "eximbank", "fincombank"] and len(group) >= mx.MIN_COMPARISON
    assert mx.comparison_group(CASES, banks, date(2019, 6, 30), "otp") == ["maib", "victoriabank", "eximbank", "fincombank"]


def row(score, rank, n=11):
    return {"score": score, "rank": rank, "n_banks": n}


def test_label_rules():
    t = 0.17282
    assert mx.label_case([], t)[0] == "descriptive only"
    assert mx.label_case([row(0.9, 1)], t)[0] == "not labelled"                       # one pre-start row: never labelled
    assert mx.label_case([row(0.05, 9), row(0.2, 8)], t)[0] == "consistent"            # one row at/above the threshold
    assert mx.label_case([row(0.05, 9), row(0.06, 3)], t)[0] == "consistent"           # top 3 of its period
    assert mx.label_case([row(0.05, 9), row(0.06, 8)], t)[0] == "inconsistent"         # lower half and below threshold
    assert mx.label_case([row(0.05, 9), row(0.06, 5)], t)[0] == "inconclusive"         # upper half, not top 3, below threshold
    assert mx.TOP_N == 3 and round(3 / 11, 3) == 0.273                                 # "top 3" is the top 27% at 11 banks


def test_case_rows_descriptive_for_regimes_before_the_first_row_and_no_comparison_group_below_three():
    scored = []
    for p in (date(2015, 6, 30), date(2015, 12, 31)):
        for i, b in enumerate(["maib", "victoriabank", "moldindconbank", "otp", "eximbank"]):
            scored.append({"bank": b, "period": p, "score": 0.1 * (i + 1), "rank": 5 - i, "n_banks": 5})
    out = mx.case_rows(CASES, scored, 0.17282)
    maib = [r for r in out if r["bank"] == "maib"]
    assert {r["label"] for r in maib} == {"descriptive only"} and {r["phase"] for r in maib} == {"in_regime"}
    assert all(r["comparison_n"] == 2 and r["comparison_note"] == "no comparison group" and r["score_minus_comparison_median"] == "" for r in maib)
    # 5 banks, 3 under a regime in these periods -> 2 others only: fewer than 3, no difference is computed


def test_sensitivity_summary_counts_status_changes_and_max_change():
    primary = np.array([0.1, 0.3, 0.2, 0.05])
    variant = np.array([0.2, 0.1, 0.2, 0.05])
    s = mx.sensitivity_summary(primary, variant, 0.17282)
    assert s == {"rows_status_changed": 2, "rows_to_alert": 1, "rows_from_alert": 1, "max_abs_score_change": pytest.approx(0.2)}


def test_ranks_one_is_the_highest_score_inside_the_period():
    keys = [("a", date(2020, 6, 30)), ("b", date(2020, 6, 30)), ("a", date(2020, 12, 31)), ("b", date(2020, 12, 31))]
    assert list(mx.ranks_in_period(keys, np.array([0.1, 0.5, 0.9, 0.2]))) == [2, 1, 1, 2]

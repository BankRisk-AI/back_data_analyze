from datetime import date

import pytest
from app.core.panel import (
    _outliers,
    annualise_profit,
    crosses_series_break,
    growth_rate,
    hhi,
    is_quarter_pair,
)


def test_annualise_profit_uses_reported_quarters():
    assert annualise_profit(100, 2, 6, "2024-06-30") == (200.0, False)


def test_annualise_profit_assumes_calendar_when_metadata_missing():
    assert annualise_profit(100, None, 12, None) == (100.0, True)


def test_hhi_ignores_zero_values_and_returns_concentration():
    assert hhi([50.0, 50.0, 0.0]) == 0.5
    assert hhi([0.0, 0.0]) is None


def test_outliers_support_configurable_k_and_positive_log_transform():
    rows = [{"value": float(i), "_flags": {"value": []}} for i in range(1, 21)]
    rows[-1]["value"] = 100.0
    _outliers(rows, "value", k=3, transform="raw")
    assert "outlier" in rows[-1]["_flags"]["value"]
    rows = [{"value": float(i), "_flags": {"value": []}} for i in range(1, 21)]
    rows[-1]["value"] = 100.0
    _outliers(rows, "value", k=5, transform="log")
    assert "outlier" not in rows[-1]["_flags"]["value"]


def test_growth_does_not_treat_frequency_boundary_as_qoq():
    assert not is_quarter_pair(date(2018, 9, 30), date(2018, 6, 30), "semi_annual")
    assert is_quarter_pair(date(2018, 12, 31), date(2018, 9, 30), "quarterly")
    assert growth_rate(130, 100) == pytest.approx(0.3)
    assert growth_rate(160, 100) == pytest.approx(0.6)
    assert growth_rate(160, 100) != growth_rate(130, 100)


def test_permanent_series_break_only_nulls_cross_definition_growth():
    break_period = date(2020, 6, 30)
    periods = [date(2020, 3, 31), date(2020, 6, 30),
               date(2020, 9, 30), date(2021, 6, 30)]
    assert [crosses_series_break(periods[i], periods[i - 1], break_period)
            for i in range(1, len(periods))] == [True, False, False]


# --- AUD-4b: configurable loan series break, ROE flags ---------------------------------

from app.core.panel import (  # noqa: E402
    FactIndex,
    PanelContext,
    _flags,
    _npl_ratio,
    _quarterly_changes,
    _roe,
    _yearly_growth,
    loan_series_break,
    npl_series_break,
)


def _ctx(loan_break, npl_break=date(2020, 6, 30), periods=(date(2019, 12, 31), date(2020, 12, 31))):
    return PanelContext(version_ids=[1, 2], period={1: periods[0], 2: periods[1]},
                        year={1: periods[0].year, 2: periods[1].year}, edition={1: "x", 2: "x"}, bank_leis={},
                        loan_break=loan_break, npl_break=npl_break)


def _growth(loan_break):
    row = {"version_id": 2, "_loan": 110.0, "_flags": _flags()}
    prior = {"version_id": 1, "_loan": 100.0}
    _yearly_growth(row, prior, date(2020, 12, 31), _ctx(loan_break))
    return row


def test_loan_guard_reads_configured_break_date():
    assert _growth(date(2020, 6, 30))["loan_growth_yoy"] is None
    assert "series_break" in _growth(date(2020, 6, 30))["_flags"]["loan_growth_yoy"]
    moved = _growth(date(2021, 6, 30))   # break after both observations: no crossing
    assert moved["loan_growth_yoy"] == pytest.approx(0.1)
    moved = _growth(date(2019, 6, 30))   # break before both: no crossing
    assert moved["loan_growth_yoy"] == pytest.approx(0.1)


def test_series_breaks_are_read_from_panel_yaml_and_required(tmp_path):
    (tmp_path / "panel.yaml").write_text('loan_series_break: "2021-03-31"\nnpl_series_break: "2020-09-30"\n')
    assert loan_series_break(tmp_path) == date(2021, 3, 31)
    assert npl_series_break(tmp_path) == date(2020, 9, 30)
    (tmp_path / "panel.yaml").write_text('npl_series_break: "2020-06-30"\n')
    with pytest.raises(KeyError):
        loan_series_break(tmp_path)
    (tmp_path / "panel.yaml").write_text('loan_series_break: "2020-06-30"\n')
    with pytest.raises(KeyError):
        npl_series_break(tmp_path)


def test_breaks_not_in_ml_yaml_and_ml_uses_core_interface():
    from pathlib import Path

    import yaml
    assert "npl_series_break" not in yaml.safe_load(Path("config/ml.yaml").read_text())
    assert "loan_series_break" not in yaml.safe_load(Path("config/ml.yaml").read_text())
    cfg = yaml.safe_load(Path("config/panel.yaml").read_text())
    assert cfg["loan_series_break"] == cfg["npl_series_break"] == "2020-06-30"
    for f in ("app/modules/eba_ml/application/training/train.py", "app/modules/eba_ml/application/registry.py"):
        text = Path(f).read_text()
        assert "from app.core.panel_reader import npl_series_break" in text
        assert "panel.yaml" not in text and "npl_series_break\"" not in text


def test_ml_label_break_comes_from_core_interface(monkeypatch):
    """train() takes the NPL break from the core interface, not from ml.yaml."""
    import app.modules.eba_ml.application.training.train as train
    assert train.npl_series_break is npl_series_break


def test_moving_loan_break_moves_yearly_and_quarterly_null_window():
    quarterly = (date(2020, 3, 31), date(2020, 6, 30))
    for loan_break, expect_null in ((date(2020, 6, 30), True), (date(2020, 9, 30), False)):
        ctx = _ctx(loan_break, periods=quarterly)
        row = {"version_id": 2, "_loan": 110.0, "_flags": _flags(), "frequency": "quarterly",
               "npl_ratio": None, "cet1_ratio": None}
        _quarterly_changes(row, {"version_id": 1, "_loan": 100.0, "npl_ratio": None, "cet1_ratio": None},
                           quarterly[1], ctx)
        assert (row["loan_growth_qoq"] is None) == expect_null
        assert (_growth(loan_break)["loan_growth_yoy"] is None) == (loan_break <= date(2020, 12, 31))


def _npl_delta(npl_break, periods=(date(2020, 3, 31), date(2020, 6, 30))):
    ctx = _ctx(date(2020, 6, 30), npl_break, periods)
    row = {"version_id": 2, "_loan": 110.0, "_flags": _flags(), "frequency": "quarterly",
           "npl_ratio": 0.05, "cet1_ratio": 0.1}
    _quarterly_changes(row, {"version_id": 1, "_loan": 100.0, "npl_ratio": 0.03, "cet1_ratio": 0.1},
                       periods[1], ctx)
    return row


def test_moving_npl_break_moves_npl_delta_null_window_without_touching_loan_growth():
    crossing = _npl_delta(date(2020, 6, 30))
    assert crossing["npl_delta_qoq"] is None
    assert "series_break" in crossing["_flags"]["npl_delta_qoq"]
    moved = _npl_delta(date(2020, 9, 30))
    assert moved["npl_delta_qoq"] == pytest.approx(0.02)
    assert "series_break" not in moved["_flags"].get("npl_delta_qoq", [])
    assert crossing["loan_growth_qoq"] is None and moved["loan_growth_qoq"] is None  # loan break unchanged
    assert _npl_delta(date(2020, 6, 30))["cet1_delta_qoq"] == 0


def test_npl_flag_follows_configured_break():
    def flags(npl_break):
        row = {"_flags": _flags()}
        loans = [(0, 0, 0, 100.0, "0", "0", "0", "0", "0", "T"), (0, 0, 0, 5.0, "0", "0", "0", "0", "0", "N")]
        _npl_ratio(row, loans, date(2020, 6, 30), 2020, lambda e, s, t, exact=False: {"T"} if "No" in t else {"N"},
                   "x", npl_break)
        return row["_flags"]["npl_ratio"]
    assert "series_break" in flags(date(2020, 9, 30))
    assert "series_break" not in flags(date(2020, 6, 30))


def _roe_row(profit, cet1):
    key = (1, 1)
    facts = FactIndex(capital={}, loans={}, profit={key: [(1, 1, 1, profit, 4, "2024")]} if profit is not None else {},
                      cet1={key: [(1, 1, 1, cet1)]} if cet1 is not None else {}, leverage_tier1={},
                      leverage_exposure={}, stage={}, nace={}, sov_by_code={})
    row = {"_flags": _flags()}
    _roe(row, key, 12, facts)
    return row


def test_roe_missing_profit_flags_numerator():
    row = _roe_row(None, 1000.0)
    assert row["roe_annualised"] is None
    assert row["_flags"]["roe_annualised"] == ["numerator_missing"]


def test_roe_missing_cet1_flags_denominator():
    row = _roe_row(50.0, None)
    assert row["roe_annualised"] is None
    assert row["_flags"]["roe_annualised"] == ["denominator_missing"]


def test_roe_complete_has_no_missing_flag_and_unchanged_value():
    row = _roe_row(50.0, 1000.0)
    assert row["roe_annualised"] == pytest.approx(0.05)
    assert row["_flags"]["roe_annualised"] == []

"""AUD-3: the rules read the NPL series break from config/panel.yaml (no hardcoded date)."""
import re
from datetime import date
from pathlib import Path

import pytest

from app.core.panel_reader import npl_series_break
from app.modules.eba_rules.domain import rule_evaluation as ev


def _index(prior, current):
    rows = [{"bank_id": 1, "period": prior, "npl_ratio": 0.03, "flags": {}},
            {"bank_id": 1, "period": current, "npl_ratio": 0.05, "flags": {}}]
    return ev.PanelIndex.build(rows), rows[1]


def _trend(break_date, monkeypatch):
    monkeypatch.setattr(ev, "npl_break", lambda: break_date)
    index, row = _index(date(2019, 12, 31), date(2020, 12, 31))
    rule = {"feature": "npl_ratio", "periods": 4, "condition": "above", "threshold": 0.01}
    return ev._trend(rule, row, row["npl_ratio"], [], index)


def test_trend_not_evaluated_across_the_configured_break_and_evaluated_when_moved(monkeypatch):
    assert _trend(date(2020, 6, 30), monkeypatch).not_evaluated is True
    assert "series_break" in _trend(date(2020, 6, 30), monkeypatch).input_flags
    moved = _trend(date(2021, 6, 30), monkeypatch)             # break after both observations
    assert moved.not_evaluated is False and moved.triggered is True


def test_break_comes_from_panel_yaml_through_the_core_interface(tmp_path, monkeypatch):
    (tmp_path / "panel.yaml").write_text('npl_series_break: "2021-03-31"\nloan_series_break: "2020-06-30"\n')
    monkeypatch.setattr(ev, "npl_series_break", lambda: npl_series_break(tmp_path))
    ev.npl_break.cache_clear()
    try:
        assert ev.npl_break() == date(2021, 3, 31)
    finally:
        ev.npl_break.cache_clear()


def test_repo_panel_yaml_value_is_what_the_rules_use():
    ev.npl_break.cache_clear()
    assert ev.npl_break() == date(2020, 6, 30)


def test_no_hardcoded_break_date_in_app():
    pattern = re.compile(r"date\(\s*2020\s*,\s*0?6\s*,\s*30\s*\)|\"2020-06-30\"|'2020-06-30'|BREAK_PERIOD")
    hits = [str(p) for p in Path("app").rglob("*.py") if pattern.search(p.read_text(encoding="utf-8"))]
    assert hits == []

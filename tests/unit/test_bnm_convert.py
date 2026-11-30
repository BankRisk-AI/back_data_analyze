"""BNM conversion: zeros outside windows, percent to fraction, synthetic ids, sector excluded, ratio checks."""
import re

import pytest
import yaml

from scripts.bnm import convert_drsb1 as conv
from scripts.bnm import drsb1

INDICATORS = conv.load_yaml("indicators.yaml")
REGISTRY = conv.load_yaml("banks.yaml")
TOKENS = {"X", "**"}
PCT = {"id": "r", "unit": "%", "window": {"first": "2018Q3", "last": "2025Q4"}}
MIL = {"id": "a", "unit": "mil. lei", "window": {"first": "2018Q3", "last": "2025Q4"}}


def cell(raw, ind, period="2019Q1"):
    return conv.clean_cell(raw, ind, period, TOKENS, 5, 10)


def test_percent_becomes_fraction_and_amounts_stay():
    assert cell(23.64, PCT).value == pytest.approx(0.2364) and cell(23.64, MIL).value == 23.64


def test_zero_outside_window_is_omitted_zero_inside_is_flagged():
    outside = cell(0.0, PCT, "2018Q2")
    assert outside.value is None and outside.flag == "outside_window_zero"
    inside = cell(0.0, PCT, "2019Q1")
    assert inside.value == 0.0 and inside.flag == "zero_in_window"


def test_non_zero_outside_window_stops_the_conversion():
    with pytest.raises(conv.ConversionError):
        cell(1.5, PCT, "2018Q2")


def test_tokens_and_blanks_are_not_available():
    for raw in ("X", "**", None):
        assert cell(raw, PCT).value is None and cell(raw, PCT).flag == "not_available"
    with pytest.raises(conv.ConversionError):
        cell("abc", PCT)


def test_synthetic_ids_are_unique_twenty_alphanumerics_and_not_real_leis():
    leis = [b["lei"] for b in REGISTRY["banks"]]
    assert len(leis) == len(set(leis)) == 14
    assert all(re.fullmatch(r"[A-Za-z0-9]{20}", lei) and lei.startswith("BNMMD") for lei in leis)
    assert REGISTRY["benchmark"]["role"] == "sector_total"


def test_every_indicator_key_is_unique_and_windows_are_inside_the_data():
    keys = [(i["label"], i["threshold"]) for i in INDICATORS["panel"] + INDICATORS["descriptive"]]
    assert len(keys) == len(set(keys))
    for ind in INDICATORS["panel"] + INDICATORS["descriptive"]:
        assert "2015Q1" <= str(ind["window"]["first"]) <= str(ind["window"]["last"]) <= "2025Q4"
    assert INDICATORS["lcr_break"] == "2025Q3"


def _grid(values_by_indicator, banks, periods):
    """Tiny DRSB1 grid with the real labels: one block per period, sector column first."""
    columns = [("total pe sectorul bancar", p) for p in periods]
    for bank in banks:
        columns += [(bank, p) for p in periods]
    columns.sort(key=lambda c: (c[1], c[0] != "total pe sectorul bancar"))
    header, names = [None] * 4, [None, "Nr", None, "Unit"]
    last = None
    for bank, period in columns:
        header.append(f"Trimestrul {period[5]}, {period[:4]}" if period != last else None)
        last = period
        names.append(bank)
    grid = [[None] * len(header) for _ in range(3)] + [header, names]
    for ind in INDICATORS["panel"]:
        label = ind["label"] + (" " + ind["threshold"] if ind["threshold"] else "")
        row = [None, "x", label, ind["unit"]]
        for bank, period in columns:
            row.append(values_by_indicator(ind["id"], bank, period))
        grid.append(row)
    return grid


def test_convert_basel3_old_and_sector_excluded():
    bank = REGISTRY["banks"][0]
    sector = REGISTRY["benchmark"]["name_in_file"]

    def values(indicator, name, period):
        old = period <= "2018Q2"
        in_old = indicator.endswith("_old")
        in_new = indicator.endswith("_basel3") or indicator == "rwea_basel3"
        if (old and in_new) or (not old and in_old):
            return 0.0
        data = {"total_ratio_old": 20.0, "tier1_ratio_old": 15.0, "cnt_old": 200.0, "tier1_amount_old": 150.0, "rwa_old": 1000.0,
                "total_ratio_basel3": 18.0, "cet1_amount_basel3": 180.0, "own_funds_basel3": 180.0,
                "tier2_amount_basel3": 0.0, "rwea_basel3": 1000.0, "leverage_ratio": 0.0,
                "loans_amount": 500.0, "npl_amount": 50.0, "npl_ratio_bnm": 10.0}
        return data.get(indicator, 0.0)

    cfg = dict(INDICATORS)
    cfg["panel"] = [i for i in INDICATORS["panel"] if i["id"] != "roe_bnm"]
    registry = {"banks": [dict(bank, first_quarter="2018Q2", last_quarter="2018Q3")], "benchmark": REGISTRY["benchmark"]}
    primary = drsb1.parse_rows(_grid(values, [bank["name_in_file"]], ["2018Q2", "2018Q3"]))
    primary = primary.__class__(primary.periods, primary.banks, tuple(r for r in primary.rows if r.label != "Rentabilitatea capitalului (ROE)"))
    oth, cre, report = conv.convert(primary, cfg, registry)
    assert {row[0] for row in oth + cre} == {bank["lei"]}                      # no row for the sector total
    by = {(r[2], r[3]): float(r[9]) for r in oth}
    assert by[("201806", "2520142")] == pytest.approx(0.20) and by[("201806", "2520141")] == pytest.approx(0.15)
    assert by[("201806", "2520140")] == pytest.approx(0.15)                    # old regime: CET1 = Tier 1 proxy
    assert by[("201809", "2520142")] == pytest.approx(0.18) and by[("201809", "2520140")] == pytest.approx(0.18)
    assert ("201809", "2520905") not in by                                     # no leverage before 2025Q1: omitted, not zero
    assert {r[10] for r in cre} == {"0", "2"} and report["dropped_bank_quarters"] == []
    assert sector not in {r[0] for r in oth}


def test_ratio_check_stops_when_the_computed_ratio_differs():
    cells = {k: conv.Cell(v, None, 5, 10) for k, v in
             {"total_ratio_basel3": 0.18, "cet1_amount_basel3": 180.0, "own_funds_basel3": 150.0, "rwea_basel3": 1000.0}.items()}
    with pytest.raises(conv.ConversionError):
        conv.derive_capital(cells, "basel3", 0.005, {"max_deviation_pp": {}}, "x")


def test_profiles_and_levels_follow_the_decisions():
    from app.modules.eba_rules.domain.profile_schema import validate_profile
    old = yaml.safe_load(open("config/profiles/bnm_v1_old.yaml", encoding="utf-8"))
    new = yaml.safe_load(open("config/profiles/bnm_v1_basel3.yaml", encoding="utf-8"))
    for profile in (old, new):
        validate_profile(profile)
        assert all(r["type"] in {"level", "composite_score"} for r in profile["rules"])      # D4: no relative/trend rules
    thresholds = {r["id"]: r.get("threshold") for r in new["rules"]}
    assert thresholds["cet1_regulatory_min"] == 0.055 and thresholds["tier1_regulatory_min"] == 0.075
    assert thresholds["total_capital_regulatory_min"] == 0.10
    assert [r["threshold"] for r in old["rules"] if r["id"] == "total_capital_regulatory_min"] == [0.16]
    levels = conv.load_yaml("regulatory_levels.yaml")
    assert levels["r0_levels"]["old"]["cet1"] == 0.0 and levels["r0_levels"]["old"]["tier1"] == 0.0
    assert levels["r1"]["margin"] == 0.025


def test_descriptive_limits_equal_the_label_thresholds_and_units_are_percent():
    from scripts.bnm import checks
    for item in INDICATORS["descriptive"]:
        if item["threshold"]:
            assert checks.threshold_fraction(item["threshold"]) == item["limit"], item["id"]     # "(<= 30)" and "(<= 30%)" both 0.30
        assert item["unit"] == "%"
    assert checks.threshold_fraction("(≤30)") == checks.threshold_fraction("(≤30%)") == 0.30


def test_older_definition_is_superseded_only_in_the_overlap_quarter():
    from scripts.bnm import checks
    items = INDICATORS["descriptive"]
    assert checks.is_superseded("top_ten_old", "2019Q2", items) and not checks.is_superseded("top_ten_old", "2019Q1", items)
    assert not checks.is_superseded("top_ten_new", "2019Q2", items)
    assert not checks.is_superseded("lcr_old", "2025Q2", items)


def test_npl_sensitivity_thresholds_are_read_from_the_frozen_profile():
    from scripts.bnm import make_npl_sensitivity as npl
    frozen, _ = npl.frozen_npl_rules()
    for regime in ("old", "basel3"):
        copied = {r["id"]: r for r in npl.build(regime)["rules"] if r.get("feature") == "npl_ratio"}
        for rule in frozen:
            if rule["id"] in copied:
                assert copied[rule["id"]].get("threshold") == rule.get("threshold")
                assert copied[rule["id"]].get("bands") == rule.get("bands")
                assert "non-regulatory, EBA design thresholds" in copied[rule["id"]]["source"]
    assert "npl_yoy_rise" not in {r["id"] for r in npl.build("old")["rules"]}
    assert "npl_yoy_rise" in {r["id"] for r in npl.build("basel3")["rules"]}

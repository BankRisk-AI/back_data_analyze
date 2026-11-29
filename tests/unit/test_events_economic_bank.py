"""CW-2: E4 exits, episodes and the train/test bank overlap use the economic bank (approved group), not the bank_id."""
from datetime import date

from scripts.analyses.dataset import bank_overlap
from scripts.analyses.events import LabelSpec, episode_starts, label_rows

FIELDS = ("cet1_ratio", "tier1_ratio", "total_capital_ratio", "leverage_ratio", "npl_ratio", "stage2_share",
          "roe_annualised", "nace_hhi", "sovereign_hhi", "loan_growth_qoq", "loan_growth_yoy", "npl_delta_qoq",
          "cet1_delta_qoq", "min_headroom")
PERIODS = [date(y, m, d) for y in range(2016, 2025) for m, d in ((6, 30), (12, 31))]


def _row(bank_id, period, cet1=0.15, roe=0.05, unit=None):
    row = {"bank_id": bank_id, "period": period, **{k: None for k in FIELDS}}
    row.update(cet1_ratio=cet1, tier1_ratio=0.16, total_capital_ratio=0.2, npl_ratio=0.03, roe_annualised=roe)
    if unit is not None:
        row["unit"] = unit
    return row


def _panel(with_unit: bool):
    rows = []
    for bank in range(10, 30):                               # filler banks: the whole period, CET1 slowly moving
        rows += [_row(bank, p, cet1=0.12 + 0.002 * (i % 7) + 0.001 * bank) for i, p in enumerate(PERIODS)]
    old = [p for p in PERIODS if p <= date(2019, 12, 31)]    # bank 1 stops at 2019-12 with a loss ...
    new = [p for p in PERIODS if p >= date(2020, 6, 30)]     # ... bank 2 (same group) continues from 2020-06
    rows += [_row(1, p, roe=-0.05 if p == old[-1] else 0.05, unit="grp" if with_unit else None) for p in old]
    rows += [_row(2, p, unit="grp" if with_unit else None) for p in new]
    return rows


def _e4(rows):
    items, _ = label_rows(rows, True, LabelSpec(exits=True))
    return [i for i in items if i["e4"]], items


def test_without_the_group_the_old_lei_leaves_and_is_an_exit():
    e4, _ = _e4(_panel(False))
    assert {i["bank_id"] for i in e4} == {1} and e4


def test_with_the_group_the_bank_does_not_leave():
    e4, items = _e4(_panel(True))
    assert not e4


def test_episodes_and_overlap_count_the_group_once():
    rows = _panel(True)
    train = [r for r in rows if r["period"] <= date(2020, 12, 31)]
    test = [r for r in rows if r["period"] >= date(2022, 1, 1)]
    overlap = bank_overlap(train, test)
    assert overlap["both"] == 21 and overlap["only_train"] == 0 and overlap["only_test"] == 0    # 20 fillers + the group
    strip = lambda part: [{k: v for k, v in r.items() if k != "unit"} for r in part]               # noqa: E731
    without = bank_overlap(strip(train), strip(test))
    assert without["only_train"] == 1 and without["both"] == 21                                   # bank 1 and bank 2 apart
    items, _ = label_rows(rows, True, LabelSpec(exits=True))
    assert {unit for unit in (i["unit"] for i in episode_starts(items))} <= {"grp", *range(10, 30)}

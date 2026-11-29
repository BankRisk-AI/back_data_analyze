"""FIX-CW2: the validity printers and the other analyses take economic banks (group id or str(bank_id)) without error and
resolve bank metadata through the unit's newest member."""
import random
from datetime import date

import matplotlib

matplotlib.use("Agg")

from scripts.analyses import validity  # noqa: E402
from scripts.analyses.events import (  # noqa: E402
    RECOMMENDED,
    label_rows,
    print_events,
    unit_sort_key,
)

FIELDS = ("cet1_ratio", "tier1_ratio", "total_capital_ratio", "leverage_ratio", "npl_ratio", "stage2_share",
          "roe_annualised", "nace_hhi", "sovereign_hhi", "loan_growth_qoq", "loan_growth_yoy", "npl_delta_qoq",
          "cet1_delta_qoq", "min_headroom")
PERIODS = [date(y, m, d) for y in range(2016, 2025) for m, d in ((6, 30), (12, 31))]
GROUP = "hsh_like_group"
LEAVING = "precision_like_group"


def _row(bank_id, unit, period, rng, weak=False):
    row = {"bank_id": bank_id, "unit": unit, "period": period, "frequency": "semi_annual", "flags": {},
           "is_specialist": False, "dataset_version": 1}
    row.update({k: rng.uniform(0.01, 0.2) for k in FIELDS})
    row.update(cet1_ratio=rng.uniform(0.10, 0.18), roe_annualised=-0.05 if weak else rng.uniform(0.0, 0.1),
               npl_ratio=rng.uniform(0.01, 0.1), loan_growth_yoy=rng.uniform(-0.1, 0.1))
    return row


def _panel():
    rng = random.Random(3)
    rows = []
    for bank in range(10, 34):                                  # fillers: the whole period
        rows += [_row(bank, str(bank), p, rng) for p in PERIODS]
    old = [p for p in PERIODS if p <= date(2019, 12, 31)]
    new = [p for p in PERIODS if p >= date(2020, 6, 30)]
    rows += [_row(1, GROUP, p, rng, weak=p == old[-1]) for p in old]      # approved group: bank 1, then bank 2
    rows += [_row(2, GROUP, p, rng) for p in new]
    rows += [_row(3, "3", p, rng, weak=p == PERIODS[8]) for p in PERIODS[:9]]       # a plain bank that leaves, weak
    rows += [_row(4, "4", p, rng) for p in PERIODS[:12]]                              # a plain bank that leaves
    early = [p for p in PERIODS if p <= date(2018, 12, 31)]
    late = [p for p in PERIODS if date(2019, 6, 30) <= p <= date(2022, 12, 31)]                 # a group that leaves
    rows += [_row(5, LEAVING, p, rng) for p in early] + [_row(6, LEAVING, p, rng, weak=p == late[-1]) for p in late]
    return rows


def _info():
    info = {b: {"name": f"Bank {b}", "country": "FR", "finrep": True, "unit": str(b)} for b in list(range(3, 5)) + list(range(10, 34))}
    info[1] = {"name": "Group old LEI", "country": "DE", "finrep": True, "unit": GROUP}
    info[2] = {"name": "Group new LEI", "country": "DE", "finrep": True, "unit": GROUP}
    info[GROUP] = dict(info[2], unit=GROUP)
    info[5] = {"name": "Leaving group old", "country": "LU", "finrep": True, "unit": LEAVING}
    info[6] = {"name": "Leaving group new", "country": "IT", "finrep": True, "unit": LEAVING}
    info[LEAVING] = dict(info[6], unit=LEAVING)
    return info


def test_unit_meta_resolves_groups_plain_banks_and_bank_ids():
    info = _info()
    assert validity.unit_meta(info, GROUP)["name"] == "Group new LEI"
    assert validity.unit_meta(info, "3")["country"] == "FR" and validity.unit_meta(info, 3)["country"] == "FR"
    assert validity.unit_meta(info, "999") == {}


def test_units_sort_numbers_first_then_names():
    assert sorted(["b_group", "10", "2", "a_group", 7], key=unit_sort_key) == ["2", 7, "10", "a_group", "b_group"]


def test_every_validity_printer_takes_units_and_finds_the_countries(monkeypatch, capsys):
    rows, info = _panel(), _info()
    monkeypatch.setattr(validity, "bank_info", lambda: info)
    items, label = label_rows(rows, True, RECOMMENDED)
    print_events(items, label)
    validity.validity_analyses(rows, items, semiannual=True)
    out = capsys.readouterr().out
    assert "banks leaving the sample" in out and "summary of findings" in out
    assert "exits per country: " in out
    countries = out.split("exits per country: ")[1].splitlines()[0]
    assert "?" not in countries and "FR" in countries and "IT" in countries                       # real countries, not "?: n"
    assert "banks with most episodes" in out

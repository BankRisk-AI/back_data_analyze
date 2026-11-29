"""T-7 (revised design, post-hoc): labels equal the analysis, features are point in time, CV does not leak banks.
Synthetic panel only; no database."""
from datetime import date

import numpy as np

from scripts.analyses.events import RECOMMENDED, label_rows
from scripts.analyses.features import build_features
from scripts.ml.t7 import models as mdl
from scripts.ml.t7.dataset import FEATURES, build_data, cv_groups, key, matrix
from scripts.ml.t7.evaluate import top_share_counts

FIELDS = ("cet1_ratio", "tier1_ratio", "total_capital_ratio", "leverage_ratio", "npl_ratio", "stage2_share",
          "roe_annualised", "nace_hhi", "sovereign_hhi", "loan_growth_qoq", "loan_growth_yoy")
PERIODS = [date(y, m, d) for y in range(2014, 2025) for m, d in ((6, 30), (12, 31))]


def _panel(seed=0, banks=24):
    rng = np.random.default_rng(seed)
    rows = []
    for b in range(1, banks + 1):
        # banks 1 and 2 are one economic bank (group "g"): bank 1 up to 2018-12, bank 2 afterwards
        last = date(2018, 12, 31) if b == 1 else None
        for p in PERIODS:
            if (b == 1 and p > last) or (b == 2 and p <= date(2018, 12, 31)):
                continue
            if b == 23 and p > date(2019, 12, 31):          # an exit
                continue
            row = {k: float(rng.normal(0.1, 0.03)) for k in FIELDS}
            row.update(npl_ratio=float(abs(rng.normal(0.04, 0.02))), roe_annualised=float(rng.normal(0.03, 0.05)),
                       loan_growth_yoy=float(rng.normal(0.02, 0.05)), sovereign_hhi=float(rng.uniform(0.1, 0.6)),
                       bank_id=b, period=p, unit="g" if b in (1, 2) else str(b))
            rows.append(row)
    return rows


def test_labels_are_those_of_the_analysis():
    rows = _panel()
    data = build_data(rows)
    items, info = label_rows(rows, True, RECOMMENDED)
    assert data.items == items and data.info == info
    assert info["label"] == "weak_12m_e3weak_exits_noscope"


def test_features_at_t_do_not_use_rows_after_t():
    rows = _panel()
    full = build_data(rows).features
    for t in (date(2016, 12, 31), date(2019, 6, 30), date(2022, 12, 31)):
        cut = build_features([r for r in rows if r["period"] <= t])
        for (bank, period), values in full.items():
            if period != t:
                continue
            for name in FEATURES:
                a, b = values.get(key(name)), cut.get((bank, period), {}).get(key(name))
                assert (a is None and b is None) or a == b, (name, bank, t)


def test_cv_never_trains_on_the_economic_bank_it_validates():
    rows = _panel()
    data = build_data(rows)
    train = data.train()
    groups = cv_groups({i["unit"] for i in train}, mdl.N_GROUPS, 1)
    assert groups["g"] in range(mdl.N_GROUPS)                       # the two bank_ids of the group share one CV group
    units = np.array([str(i["unit"]) for i in train])
    design = mdl.Design(matrix(data, train), np.array([int(bool(i["event"])) for i in train]),
                        np.array([i["period"].year for i in train]), np.array([groups[i["unit"]] for i in train]))
    # make sure folds exist even with few events
    design.y[::7] = 1
    seen = 0
    for year, g, tr, va in mdl.fold_masks(design):
        seen += 1
        assert not set(units[tr]) & set(units[va])
        assert design.years[tr].max() <= year - 2 and (design.years[va] == year).all()
    assert seen > 0


def test_top_share_counts_ties_are_fractional():
    y = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0] * 2)
    scores = np.zeros(20)
    scores[0] = 1.0
    tp, alerts = top_share_counts(y, scores, 0.10)
    assert alerts == 2 and abs(tp - (1 + 1 / 19)) < 1e-12   # one clear hit + 1 slot shared by 19 tied rows
    tp, alerts = top_share_counts(y, np.zeros(20), 0.10)           # all tied: expected value
    assert abs(tp - 0.2) < 1e-9 and alerts == 2                    # 2 positives x 2 slots / 20 rows

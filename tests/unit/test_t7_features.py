"""T-7 features in the app equal the analysis code (scripts.analyses.features) on a synthetic panel."""
from datetime import date

import numpy as np
from app.modules.eba_ml.domain import t7_features as app_features
from scripts.analyses.features import build_features as analysis_features

PERIODS = [date(2018, 12, 31), date(2019, 6, 30), date(2019, 12, 31), date(2020, 6, 30), date(2020, 12, 31),
           date(2021, 6, 30), date(2021, 12, 31)]


def _rows():
    rng = np.random.default_rng(1)
    rows = []
    for bank in range(1, 9):
        for period in PERIODS:
            row = {"bank_id": bank, "period": period}
            for ind in app_features.INDICATORS:
                row[ind] = None if (bank + period.month) % 11 == 0 else float(rng.normal())
            rows.append(row)
    return rows


def test_features_equal_analysis_code():
    rows = _rows()
    mine, theirs = app_features.build_features(rows, date(2020, 6, 30)), analysis_features(rows)
    assert mine.keys() == theirs.keys()
    for key, values in mine.items():
        for name, value in values.items():
            assert abs(value - theirs[key][name]) < 1e-12, (key, name)
        assert {n for n in theirs[key] if n[1] in ("raw", "rank", "rz", "vol")} == set(values)


def test_matrix_order_and_missing():
    feats = {(1, PERIODS[0]): {("npl_ratio", "rank"): 0.5}}
    x = app_features.feature_matrix(feats, [(1, PERIODS[0]), (2, PERIODS[0])], ["npl_ratio:rank", "roe_annualised:raw"])
    assert x[0, 0] == 0.5 and np.isnan(x[0, 1]) and np.isnan(x[1]).all()

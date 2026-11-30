"""T-7 point-in-time features (revised design): rank / robust z within the period, volatility over t, t-6, t-12.

Pure functions, same arithmetic as `scripts/analyses/features.build_features` (checked cell by cell against
`data/ml/T7_final/dataset.csv` in `tests/unit/test_t7_features.py`). A feature name is `indicator:variant`.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

import numpy as np

INDICATORS = (
    "cet1_ratio", "tier1_ratio", "total_capital_ratio", "leverage_ratio",
    "npl_ratio", "stage2_share", "roe_annualised", "nace_hhi",
    "sovereign_hhi", "loan_growth_qoq", "loan_growth_yoy",
)


def month_end(period: date, months: int) -> date:
    """Month-end date `months` after (or before) `period`."""
    index = period.year * 12 + period.month - 1 + months
    year, month0 = divmod(index, 12)
    return date(year + (month0 + 1) // 12, (month0 + 1) % 12 + 1, 1) - timedelta(days=1)


def _crosses_break(indicator: str, start: date, end: date, npl_break: date) -> bool:
    """NPL definition change (config/panel.yaml): no volatility across it."""
    return indicator == "npl_ratio" and start < npl_break <= end


def build_features(rows: list[dict], npl_break: date, indicators: tuple[str, ...] = INDICATORS) -> dict:
    """{(bank_id, period): {(indicator, variant): value}} for the variants raw, rank, rz and vol."""
    from scipy.stats import rankdata
    by_period: dict[date, list[dict]] = defaultdict(list)
    for r in rows:
        by_period[r["period"]].append(r)
    features: dict = defaultdict(dict)
    for period, group in by_period.items():
        for ind in indicators:
            present = [r for r in group if r[ind] is not None]
            if len(present) < 5:
                continue
            values = np.array([r[ind] for r in present])
            ranks = rankdata(values) / len(values)
            median = np.median(values)
            iqr = np.percentile(values, 75) - np.percentile(values, 25)
            for r, value, rank in zip(present, values, ranks):
                f = features[(r["bank_id"], period)]
                f[(ind, "raw")] = float(value)
                f[(ind, "rank")] = float(rank)
                if iqr > 0:
                    f[(ind, "rz")] = float((value - median) / iqr)
    for (bank, period), current in list(features.items()):
        year_ago = features.get((bank, month_end(period, -12)))
        half_ago = features.get((bank, month_end(period, -6)))
        for ind in indicators:
            raw = (ind, "raw")
            if _crosses_break(ind, month_end(period, -12), period, npl_break):
                continue
            if raw in current and year_ago and raw in year_ago and half_ago and raw in half_ago:
                current[(ind, "vol")] = float(np.std([year_ago[raw], half_ago[raw], current[raw]], ddof=1))
    return features


def feature_matrix(features: dict, keys: list[tuple[int, date]], names: list[str]) -> np.ndarray:
    """Matrix with one row per (bank_id, period) key and one column per 'indicator:variant' name; NaN = missing."""
    out = np.full((len(keys), len(names)), np.nan)
    parsed = [tuple(n.split(":")) for n in names]
    for r, key in enumerate(keys):
        values = features.get(key, {})
        for c, k in enumerate(parsed):
            v = values.get(k)
            if v is not None:
                out[r, c] = v
    return out

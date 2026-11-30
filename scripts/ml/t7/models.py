"""T-7 model search and fitting: time-ordered, economic-bank-grouped CV on the training periods only.

Fold = test year Y in 2016..2020 (as T3: expanding window, one embargo year). Inside a fold the validation rows are
the rows of year Y of one bank group g (5 groups of economic banks); the model is trained on rows with year <= Y-2 of
the OTHER groups, so no economic bank contributes training rows to its own validation rows. Scores of the five groups
are pooled per year; the CV score of a configuration = mean over the five years of the PR-AUC of the pooled scores.
Models and search spaces are those of T3 (`app.modules.eba_ml.application.models`, space "table35").
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
from app.modules.eba_ml.application.models import _search_configs, model_factory
from joblib import Parallel, delayed
from sklearn.metrics import average_precision_score

SPACE = "table35"
CV_YEARS = (2016, 2017, 2018, 2019, 2020)
N_GROUPS = 5
ALGORITHMS = ("LR", "RF", "XGB")


def canonical_key(item) -> tuple:
    """Row order of every training matrix: (period, bank_id), the order of the panel. XGBoost row sampling (subsample < 1) depends on the
    row order, so a refit reproduces the stored model only when the rows come in this order (T7-FIX; `dataset.csv` is sorted differently)."""
    return item["period"], int(item["bank_id"])


@dataclass
class Design:
    """Training matrix of one variant: rows are the labelled training items."""
    X: np.ndarray
    y: np.ndarray
    years: np.ndarray
    groups: np.ndarray            # CV group of the economic bank of each row


def fold_masks(design: Design):
    """Yield (year, group, train mask, validation mask); no bank of the validation group is in the training mask."""
    for year in CV_YEARS:
        for g in range(N_GROUPS):
            train = (design.years <= year - 2) & (design.groups != g)
            valid = (design.years == year) & (design.groups == g)
            if valid.any() and design.y[train].sum() > 0:
                yield year, g, train, valid


def make_model(algorithm: str, params: dict, y: np.ndarray):
    """T3 model with class weights for the base rate (balanced / scale_pos_weight = negatives / positives)."""
    weight = (len(y) - y.sum()) / max(1, y.sum())
    return model_factory(algorithm, params, weight, space=SPACE)


def _fit_score(algorithm, params, X, y, train, valid) -> np.ndarray:
    model = make_model(algorithm, params, y[train])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(X[train], y[train])
        return model.predict_proba(X[valid])[:, 1]


def cv_one(design: Design, algorithm: str, params: dict) -> dict:
    """OOF scores (NaN where no fold scored the row) and per-year PR-AUC of one configuration."""
    oof = np.full(len(design.y), np.nan)
    for _, _, train, valid in fold_masks(design):
        oof[valid] = _fit_score(algorithm, params, design.X, design.y, train, valid)
    per_year = {}
    for year in CV_YEARS:
        m = (design.years == year) & np.isfinite(oof)
        if m.any() and design.y[m].any():
            per_year[year] = float(average_precision_score(design.y[m], oof[m]))
    mean = float(np.mean(list(per_year.values()))) if per_year else float("nan")
    return {"params": params, "mean_pr_auc": mean, "pr_auc_by_year": per_year, "oof": oof}


def search(design: Design, algorithm: str, n_jobs: int = 3) -> dict:
    """Best configuration of one algorithm by mean validation PR-AUC (first wins ties); OOF of that configuration."""
    configs = _search_configs(algorithm, SPACE)
    results = Parallel(n_jobs=n_jobs)(delayed(cv_one)(design, algorithm, p) for p in configs)
    best = max(range(len(results)), key=lambda k: (np.nan_to_num(results[k]["mean_pr_auc"], nan=-1), -k))
    chosen = results[best]
    return {"algorithm": algorithm, "n_configurations": len(configs), "best": {k: v for k, v in chosen.items() if k != "oof"},
            "oof": chosen["oof"], "all_mean_pr_auc": [r["mean_pr_auc"] for r in results]}


def fit_final(design: Design, algorithm: str, params: dict):
    """Refit on all training rows (<= 2020)."""
    model = make_model(algorithm, params, design.y)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(design.X, design.y)
    return model


def predict(model, X: np.ndarray) -> np.ndarray:
    return model.predict_proba(X)[:, 1]

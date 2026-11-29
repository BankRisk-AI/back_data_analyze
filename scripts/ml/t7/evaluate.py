"""T-7 evaluation: metrics, bootstrap CIs by economic bank and by country, baselines, known cases."""
from __future__ import annotations

import warnings
from collections import defaultdict

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    roc_auc_score,
)

SEED = 20261121
REPLICATES = 2000
TOP_SHARE = 0.10


def top_share_counts(y: np.ndarray, scores: np.ndarray, share: float = TOP_SHARE) -> tuple[float, float]:
    """(true positives, alerts) in the top `share` of scores; ties at the cut-off count fractionally."""
    n = len(y)
    k = max(1, int(np.ceil(share * n)))
    order = np.sort(scores)[::-1]
    cut = order[k - 1]
    above = scores > cut
    tied = scores == cut
    need = k - above.sum()
    frac = need / tied.sum() if tied.sum() else 0.0
    tp = float((y[above]).sum() + frac * y[tied].sum())
    return tp, float(k)


def metrics(y: np.ndarray, scores: np.ndarray) -> dict:
    """ROC-AUC, PR-AUC (+ base rate), Brier, recall and precision in the top 10% of scores."""
    tp, alerts = top_share_counts(y, scores)
    positives = float(y.sum())
    return {"roc_auc": float(roc_auc_score(y, scores)), "pr_auc": float(average_precision_score(y, scores)),
            "base_rate": float(y.mean()), "brier": float(brier_score_loss(y, np.clip(scores, 0, 1))),
            "recall_top10": tp / positives, "precision_top10": tp / alerts}


METRIC_NAMES = ("roc_auc", "pr_auc", "brier", "recall_top10", "precision_top10")


def cluster_bootstrap(y: np.ndarray, scores: np.ndarray, clusters: np.ndarray, seed: int = SEED,
                      replicates: int = REPLICATES) -> dict:
    """95% percentile CI of every metric, resampling whole clusters (economic banks or countries)."""
    uniq, inverse = np.unique(clusters, return_inverse=True)
    index = [np.flatnonzero(inverse == i) for i in range(len(uniq))]
    rng = np.random.default_rng(seed)
    draws = defaultdict(list)
    for _ in range(replicates):
        idx = np.concatenate([index[c] for c in rng.integers(0, len(index), len(index))])
        if y[idx].sum() == 0 or y[idx].sum() == len(idx):
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m = metrics(y[idx], scores[idx])
        for name in METRIC_NAMES:
            draws[name].append(m[name])
    return {name: [float(np.quantile(v, .025)), float(np.quantile(v, .975))] for name, v in draws.items()}


def full_report(y, scores, units, countries, seed: int = SEED, replicates: int = REPLICATES) -> dict:
    """Point metrics plus CIs by economic bank and by country."""
    out = metrics(y, scores)
    out["ci_bank"] = cluster_bootstrap(y, scores, units, seed, replicates)
    out["ci_country"] = cluster_bootstrap(y, scores, countries, seed + 1, replicates)
    out["n_rows"], out["n_events"] = int(len(y)), int(y.sum())
    out["n_banks"], out["n_countries"] = int(len(set(units))), int(len(set(countries)))
    return out


def top_decile_alerts(scores_by_period: dict, share: float = TOP_SHARE) -> set:
    """Keys (index) of the rows in the top `share` of their period (ties: all rows above the cut-off plus ties up to k)."""
    alerts = set()
    for _, members in scores_by_period.items():
        k = max(1, int(np.ceil(share * len(members))))
        ordered = sorted(members, key=lambda m: (-m[1], str(m[0])))
        alerts.update(m[0] for m in ordered[:k])
    return alerts

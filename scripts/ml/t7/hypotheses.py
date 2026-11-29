"""T-7: hypotheses H1a, H1b, H2, H3 with the criteria of the T3 pipeline, unchanged (scripts/hypotheses).

Criteria as implemented there (docs/design/hypotheses_results.md, T3_sensitivity.md):
  H1a  a challenger (RF, XGB) beats LR: dPR-AUC on pooled OOF scores, bank-cluster bootstrap 95% CI lower bound > 0
       (Holm-adjusted p and the fold-wise Wilcoxon are reported next to it)
  H1b  recall of the model minus recall of rule R1 at R1's alert volume per period, final test: CI lower bound > 0
  H2   lead time of the model alert before an R0 breach: evaluable only with >= 5 non-zero lead differences
       (Wilcoxon, one-sided); otherwise descriptive only
  H3   levels + trends vs levels only: dPR-AUC CI lower bound > 0
T-7 adaptations (the criterion is not changed, the data are): economic bank is the cluster, CV folds are the 5 years
2016-2020, "trend" features are the two volatility features (the only time-series features of the 7).
"""
from __future__ import annotations

import numpy as np
from app.modules.eba_ml.domain.operating_point import compute_f2_threshold
from app.modules.eba_rules.public import (
    choose_r1_margin,
    r0_alert,
    r1_alert,
    r1_margin_grid_pp,
    regulatory_levels,
)

from scripts.hypotheses.context import load_settings
from scripts.hypotheses.h1b import _equal_volume_selection
from scripts.hypotheses.h2 import _bank_lead_time
from scripts.hypotheses.stats import (
    bootstrap_metric_difference,
    bootstrap_recall_difference,
    holm_adjust,
    wilcoxon_one_sided,
)

TREND_SUFFIX = ":vol"


def h1a(y, oof: dict, units, per_year: dict, settings) -> dict:
    """RF and XGB against LR on the pooled OOF scores of the training periods."""
    out = {}
    mask = np.all([np.isfinite(oof[a]) for a in ("LR", "RF", "XGB")], axis=0)
    for k, name in enumerate(("RF", "XGB")):
        args = (y[mask], oof[name][mask], oof["LR"][mask], units[mask])
        out[f"{name}_vs_LR"] = {
            "dPR": bootstrap_metric_difference(*args, "pr", settings.seed, settings.replicates),
            "dROC": bootstrap_metric_difference(*args, "roc", settings.seed + 1, settings.replicates)}
    adj = holm_adjust([out[f"{n}_vs_LR"]["dPR"]["p_one_sided"] for n in ("RF", "XGB")])
    for name, p in zip(("RF", "XGB"), adj):
        out[f"{name}_vs_LR"]["dPR"]["p_holm"] = p
        diffs = [per_year[name][yr] - per_year["LR"][yr] for yr in per_year["LR"] if yr in per_year[name]]
        out[f"{name}_vs_LR"]["fold_wilcoxon"] = wilcoxon_one_sided(diffs, settings.min_wilcoxon_n)
    out["n_rows"] = int(mask.sum())
    out["supported"] = any(out[f"{n}_vs_LR"]["dPR"]["ci95"][0] > 0 for n in ("RF", "XGB"))
    return out


def h3(y, main_oof, level_oof, units, main_year, level_year, settings, level_params, level_features) -> dict:
    mask = np.isfinite(main_oof) & np.isfinite(level_oof)
    d = bootstrap_metric_difference(y[mask], main_oof[mask], level_oof[mask], units[mask], "pr",
                                    settings.seed, settings.replicates)
    diffs = [main_year[yr] - level_year[yr] for yr in level_year if yr in main_year]
    return {"dPR": d, "fold_wilcoxon": wilcoxon_one_sided(diffs, settings.min_wilcoxon_n),
            "level_params": level_params, "level_features": level_features, "n_rows": int(mask.sum()),
            "supported": d["ci95"][0] > 0}


def h1b(test_items, y_test, scores_test, panel_index, train_items, y_train, settings) -> dict:
    """ML vs rule R1 at R1's alert volume per period (final test)."""
    levels = regulatory_levels()
    train_rows = [panel_index[(i["bank_id"], i["period"])] for i in train_items]
    margin, f2 = choose_r1_margin(train_rows, y_train, levels, r1_margin_grid_pp())
    rows = [panel_index[(i["bank_id"], i["period"])] for i in test_items]
    r1 = np.array([int(r1_alert(r, levels, margin)) for r in rows])
    periods = np.array([i["period"].isoformat() for i in test_items])
    units = np.array([str(i["unit"]) for i in test_items])
    sel = _equal_volume_selection(periods, scores_test, r1)
    pos = y_test == 1
    n_pos = int(pos.sum())
    ml_recall = float((sel & pos).sum()) / n_pos
    r1_recall = float((r1.astype(bool) & pos).sum()) / n_pos
    ci = bootstrap_recall_difference(y_test, sel, r1.astype(bool), units, settings.seed, settings.replicates)
    return {"window": "final_test", "n_rows": int(len(y_test)), "n_positives": n_pos, "r1_margin": margin,
            "r1_f2_train": f2, "r1_alert_share_pct": float(100 * r1.mean()), "r1_recall": r1_recall,
            "ml_recall": ml_recall, "recall_diff": ml_recall - r1_recall, "ci95": ci, "supported": ci[0] > 0}


def h2(panel_rows, scores: dict, y_oof, oof_scores, settings) -> dict:
    """Lead time before the first R0 breach of an economic bank; scores keyed '<unit>:<period>'."""
    levels = regulatory_levels()
    threshold, f2 = compute_f2_threshold(y_oof, oof_scores)
    by_unit: dict = {}
    for r in panel_rows:
        by_unit.setdefault(str(r["unit"]), []).append(r)
    per_bank, censored = [], 0
    for unit_key, rows in by_unit.items():
        rows.sort(key=lambda r: r["period"])
        breaches = [r for r in rows if r0_alert(r, levels)]
        if not breaches:
            censored += 1
            continue
        per_bank.append(_bank_lead_time(unit_key, rows, breaches[0]["period"], scores, threshold))
    lead = [float(b["L_quarters"]) for b in per_bank if b["status"] == "evaluated"]
    wil = wilcoxon_one_sided([v for v in lead if v != 0], settings.min_wilcoxon_n)
    return {"n_breach_banks": len(per_bank), "n_right_censored": censored, "n_evaluated": len(lead),
            "median_L_quarters": float(np.median(lead)) if lead else None, "wilcoxon": wil,
            "operating_point_threshold": threshold, "operating_point_f2": f2, "per_bank": per_bank,
            "status": "descriptive only" if wil["status"] == "exploratory" else "evaluated",
            "supported": bool(wil["status"] == "exact" and wil["p"] < 0.05 and np.median(lead) > 0)}


def settings():
    return load_settings(quick=False)

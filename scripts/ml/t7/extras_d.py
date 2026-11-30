"""T-7d: H5 (SHAP), publication-aligned evaluation, implausible-value sensitivity. Revised design (post-hoc).

H5 as scripts/hypotheses/h5.py defines it: mean |SHAP| per feature family (mean over rows and over the columns of the family,
`np.mean(np.abs(block))`), TreeExplainer for trees, LinearExplainer for LR; supported if Capital and Earnings rank 1-2.
No new selected model; the model file is read, never written. The LR used as a check is refitted in memory.
"""
from __future__ import annotations

import argparse
import csv
import json
import pickle
from pathlib import Path

import joblib
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from scripts.analyses.draw_graph import _month_end
from scripts.analyses.feature_cards import CATEGORY
from scripts.analyses.validity import (
    PLAUSIBILITY,
    _months_between,
    bank_info,
    published,
    unit_meta,
)
from scripts.hypotheses.h5 import _linear_shap
from scripts.ml.t7 import models as mdl
from scripts.ml.t7.dataset import (
    FEATURES,
    build_data,
    cv_groups,
    load_panel_rows,
)
from scripts.ml.t7.evaluate import (
    SEED,
    cluster_bootstrap,
    full_report,
    metrics,
    top_share_counts,
)
from scripts.ml.t7.run import Variant

FAMILIES = ("Capital", "Asset quality", "Earnings", "Growth", "Concentration")


def family_of(feature: str) -> str:
    return CATEGORY[feature.split(":")[0]].replace("Asset quality", "Asset quality")


def family_table(shap_values: np.ndarray) -> dict:
    """Mean |SHAP| per family (T3 convention: mean over rows and family columns) and the sum of per-column means."""
    out = {}
    for fam in FAMILIES:
        idx = [j for j, f in enumerate(FEATURES) if family_of(f) == fam]
        block = np.abs(shap_values[:, idx])
        out[fam] = {"features": [FEATURES[j] for j in idx], "mean_abs_shap": float(block.mean()),
                    "sum_of_column_means": float(block.mean(axis=0).sum())}
    order = sorted(out, key=lambda k: -out[k]["mean_abs_shap"])
    for rank, fam in enumerate(order, 1):
        out[fam]["rank"] = rank
    return {"families": out, "ranking": order,
            "capital_earnings_rank_1_2": {"Capital", "Earnings"} <= set(order[:2])}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out", default="data/ml/current/T7")
    args = ap.parse_args(argv)
    from app.core.protected import assert_writable
    assert_writable(args.out)                        # data/ml/T7_final is frozen
    scratch, out = Path(args.scratch), Path(args.out)
    results = json.loads((out / "results.json").read_text())
    hy = json.loads((out / "hypotheses.json").read_text())
    selected = results["selected_model"]
    panel = load_panel_rows()
    data = build_data(panel.rows)
    info = bank_info()
    train, test = data.train(), data.test()
    groups = cv_groups({i["unit"] for i in data.labelled()}, mdl.N_GROUPS, SEED)
    prim = Variant(data, train, test, groups, FEATURES)
    model = joblib.load(out / "model.joblib")
    params = {a: pickle.loads((scratch / f"search_primary_{a}.pkl").read_bytes())["best"]["params"] for a in ("LR", selected)}

    # ---- 1. H5
    import shap
    rng = np.random.default_rng(SEED)
    bg_idx = np.sort(rng.choice(len(train), size=min(100, len(train)), replace=False))
    with (out / "shap_background.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["bank_id", "unit", "period", *FEATURES])
        for k in bg_idx:
            w.writerow([train[k]["bank_id"], train[k]["unit"], train[k]["period"],
                        *("" if np.isnan(v) else repr(float(v)) for v in prim.design.X[k])])
    values = shap.TreeExplainer(model)(prim.X_test).values
    values = np.asarray(values[:, :, 1] if values.ndim == 3 else values)
    xgb = family_table(values)
    lr = mdl.fit_final(prim.design, "LR", params["LR"])
    lr_values = _linear_shap(lr, prim.design.X[bg_idx], prim.X_test, list(FEATURES))
    lrt = family_table(lr_values)
    coef = dict(zip(FEATURES, map(float, lr.named_steps["model"].coef_[0][:len(FEATURES)])))
    h5 = {"definition": ("scripts/hypotheses/h5.py: mean |SHAP| per family (mean over rows and the family's columns); "
                         "supported if Capital and Earnings rank 1-2. T3 uses out-of-fold SHAP on validation folds and the "
                         "config/ml.yaml families; T-7d uses the final model on the 529 test rows and feature_cards.CATEGORY"),
          "deviations_from_T3_implementation": [
              "SHAP rows: test rows of the final model (T3: out-of-fold rows of the CV folds)",
              "families from feature_cards.CATEGORY (same membership as config/ml.yaml for the 7 features); no Liquidity family",
              "XGB TreeExplainer is path dependent (no background); background file used by the LR LinearExplainer only"],
          "selected_model": selected, "n_rows": int(len(prim.X_test)), "explainer": "TreeExplainer (XGB), log-odds output",
          selected: xgb, "LR_check": {**lrt, "standardised_coefficients": coef,
                                       "explainer": "LinearExplainer, background = shap_background.csv rows"},
          "supported": xgb["capital_earnings_rank_1_2"], "verdict": "supported" if xgb["capital_earnings_rank_1_2"] else "not supported"}
    hy["H5"] = h5
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    for ax, (name, tab) in zip(axes, ((f"{selected} (TreeExplainer)", xgb), ("LR check (LinearExplainer)", lrt))):
        vals = [tab["families"][f]["mean_abs_shap"] for f in FAMILIES]
        ax.barh(FAMILIES, vals, color=["tab:blue" if f in ("Capital", "Earnings") else "lightgrey" for f in FAMILIES])
        ax.set_title(name, fontsize=9)
        ax.set_xlabel("mean |SHAP| (test rows)")
        ax.invert_yaxis()
    fig.suptitle("T-7 revised design (post-hoc): H5 mean |SHAP| by family; blue = Capital, Earnings", fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "shap_families.png", dpi=130)

    # ---- 2. publication-aligned
    scores = model.predict_proba(prim.X_test)[:, 1]
    y = prim.y_test
    last = {}
    for r in panel.rows:
        last[r["unit"]] = max(r["period"], last.get(r["unit"], r["period"]))
    left = np.array([_months_between(published(i["period"]), _month_end(i["period"], 12)) for i in test])
    event_date = [(_month_end(i["period"], 12) if (i["e2"] or i["e3"]) else last[i["unit"]]) if i["event"] else None
                  for i in test]
    after = np.array([bool(i["event"]) and d > published(i["period"]) for i, d in zip(test, event_date)])
    units = np.array([str(i["unit"]) for i in test])
    keep = left >= 6
    sub = {"rows": int(keep.sum()), "events": int(y[keep].sum()), "reference_dates": sorted({str(i["period"]) for i, k in zip(test, keep) if k})[:6]}
    sub.update(metrics(y[keep], scores[keep]))
    sub["ci_bank"] = cluster_bootstrap(y[keep], scores[keep], units[keep], SEED)
    pos = int(after.sum())
    tp, k = top_share_counts(y, scores)
    thr_rank = np.argsort(-scores, kind="stable")[: int(np.ceil(0.1 * len(y)))]
    sel = np.zeros(len(y), bool)
    sel[thr_rank] = True
    rec_after = float((sel & after).sum() / pos) if pos else None
    # bootstrap by bank for recall of post-publication events
    uniq, inv = np.unique(units, return_inverse=True)
    idx = [np.flatnonzero(inv == u) for u in range(len(uniq))]
    rg = np.random.default_rng(SEED)
    draws = []
    for _ in range(2000):
        ii = np.concatenate([idx[c] for c in rg.integers(0, len(idx), len(idx))])
        if after[ii].sum():
            draws.append((sel[ii] & after[ii]).sum() / after[ii].sum())
    results["publication_aligned"] = {
        "design": "T-7 revised design (post-hoc)", "model": selected, "no_new_model": True,
        "rule": "row scored at its publication date (validity.published, approx. 1 December of the edition year); "
                "months left = months from publication to t+12; event date = t+12 for E2/E3 rows, last report for E4-only rows",
        "months_left_by_period": {str(p): int(np.median(left[[i["period"] == p for i in test]])) for p in sorted({i["period"] for i in test})},
        "subset_months_left_ge_6": sub,
        "all_test_rows": {k2: v for k2, v in results["candidates"][selected].items() if k2 in ("roc_auc", "pr_auc", "n_rows", "n_events", "base_rate")},
        "events_after_publication": {"events": int(y.sum()), "after_publication": pos,
                                     "recall_top10_pooled_test": rec_after,
                                     "ci_bank": [float(np.quantile(draws, .025)), float(np.quantile(draws, .975))]}}

    # ---- 3. implausible values
    bad = {(r["bank_id"], r["period"]) for r in panel.rows if any(rule(r) for _, rule in PLAUSIBILITY)}
    tr2 = [i for i in train if (i["bank_id"], i["period"]) not in bad]
    te2 = [i for i in test if (i["bank_id"], i["period"]) not in bad]
    v2 = Variant(data, tr2, te2, groups, FEATURES)
    m2 = mdl.fit_final(v2.design, selected, params[selected])
    s2 = mdl.predict(m2, v2.X_test)
    countries = np.array([unit_meta(info, i["unit"]).get("country") or "?" for i in te2])
    rep = full_report(v2.y_test, s2, np.array([str(i["unit"]) for i in te2]), countries)
    results["implausible_sensitivity"] = {
        "design": "T-7 revised design (post-hoc)", "model": selected, "hyperparameters": params[selected],
        "rule": "bank-periods breaking any validity.PLAUSIBILITY rule dropped from train and test rows (labels and features of "
                "the other rows unchanged); same hyperparameters, refit only",
        "bank_periods_breaking_a_rule_in_panel": len(bad), "train_rows_dropped": len(train) - len(tr2),
        "test_rows_dropped": len(test) - len(te2), "train_events_after": int(v2.design.y.sum()),
        "test_rows": len(te2), "test_events": int(v2.y_test.sum()), **rep,
        "reference_all_rows": {k2: results["candidates"][selected][k2] for k2 in ("roc_auc", "pr_auc")}}
    (out / "hypotheses.json").write_text(json.dumps(hy, indent=2, default=str))
    (out / "results.json").write_text(json.dumps(results, indent=2, default=str))
    print(json.dumps({"H5": {k2: h5[k2] for k2 in (selected, "LR_check", "verdict")},
                      "pub": results["publication_aligned"], "impl": {k2: v for k2, v in results["implausible_sensitivity"].items() if k2 not in ("ci_country",)}}, default=str, indent=1))


if __name__ == "__main__":
    main()

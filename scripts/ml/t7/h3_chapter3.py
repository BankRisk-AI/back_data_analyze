"""T-7c: H3 as chapter 3 defines it (T-7 revised design, post-hoc).

Chapter 3: trend variables = loan growth (quarterly / annual) and the change in the NPL ratio (Table 3.4: npl_ratio_delta_qoq,
loan_growth_qoq, loan_growth_yoy = "Trend"); test = same algorithm and hyperparameters on levels (A) vs levels + trend (B);
criterion = ROC-AUC increase significant at p < 0.05, Wilcoxon on the CV folds.
T-7: trend = loan_growth_yoy:raw (the only Table 3.4 trend variable among the 7 features); A = the other 6, B = all 7.
Hyperparameters are those of the primary search of each family (no re-search). Same CV and test rows as the primary run.
"""
from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from scripts.hypotheses.stats import (
    bootstrap_metric_difference,
    wilcoxon_one_sided,
)
from scripts.ml.t7 import hypotheses as hyp
from scripts.ml.t7 import models as mdl
from scripts.ml.t7.dataset import (
    FEATURES,
    build_data,
    cv_groups,
    load_panel_rows,
)
from scripts.ml.t7.evaluate import SEED
from scripts.ml.t7.run import Variant

TREND = ("loan_growth_yoy:raw",)


def roc_by_year(design: mdl.Design, oof: np.ndarray) -> dict:
    out = {}
    for year in mdl.CV_YEARS:
        m = (design.years == year) & np.isfinite(oof)
        out[year] = float(roc_auc_score(design.y[m], oof[m]))
    return out


def one_family(algorithm, params, a, b, units, y_test, test_units, st) -> dict:
    cv_a, cv_b = mdl.cv_one(a.design, algorithm, params), mdl.cv_one(b.design, algorithm, params)
    roc_a, roc_b = roc_by_year(a.design, cv_a["oof"]), roc_by_year(b.design, cv_b["oof"])
    diffs = {y: roc_b[y] - roc_a[y] for y in roc_a}
    wil = wilcoxon_one_sided(list(diffs.values()), st.min_wilcoxon_n)
    sa = mdl.predict(mdl.fit_final(a.design, algorithm, params), a.X_test)
    sb = mdl.predict(mdl.fit_final(b.design, algorithm, params), b.X_test)
    d_roc = bootstrap_metric_difference(y_test, sb, sa, test_units, "roc", st.seed, st.replicates)
    d_pr = bootstrap_metric_difference(y_test, sb, sa, test_units, "pr", st.seed + 1, st.replicates)
    return {"params": params, "per_fold_roc_auc": {"A_levels": roc_a, "B_levels_plus_trend": roc_b, "B_minus_A": diffs},
            "mean_roc_auc": {"A": float(np.mean(list(roc_a.values()))), "B": float(np.mean(list(roc_b.values())))},
            "mean_dROC_auc_cv": float(np.mean(list(diffs.values()))), "wilcoxon_one_sided": wil,
            "cv_dPR_auc_pooled_oof": float(average_precision_score(b.design.y[np.isfinite(cv_b["oof"])], cv_b["oof"][np.isfinite(cv_b["oof"])])
                                           - average_precision_score(a.design.y[np.isfinite(cv_a["oof"])], cv_a["oof"][np.isfinite(cv_a["oof"])])),
            "test_dROC_auc": d_roc, "test_dPR_auc_secondary": d_pr,
            "test_roc_auc": {"A": float(roc_auc_score(y_test, sa)), "B": float(roc_auc_score(y_test, sb))},
            "supported": bool(wil["status"] == "exact" and wil["p"] < 0.05 and np.mean(list(diffs.values())) > 0)}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out", default="data/ml/current/T7")
    args = ap.parse_args(argv)
    from app.core.protected import assert_writable
    assert_writable(args.out)                        # data/ml/T7_final is frozen
    scratch, out = Path(args.scratch), Path(args.out)
    hy = json.loads((out / "hypotheses.json").read_text())
    selected = json.loads((out / "results.json").read_text())["selected_model"]
    data = build_data(load_panel_rows().rows)
    train, test = data.train(), data.test()
    groups = cv_groups({i["unit"] for i in data.labelled()}, mdl.N_GROUPS, SEED)
    a_names = [f for f in FEATURES if f not in TREND]
    A, B = Variant(data, train, test, groups, a_names), Variant(data, train, test, groups, FEATURES)
    st = hyp.settings()
    test_units = np.array([str(i["unit"]) for i in test])
    res = {"definition": ("chapter 3: trend = quarterly/annual loan growth and change in the NPL ratio (Table 3.4); "
                          "A = levels, B = levels + trend; same algorithm and hyperparameters; criterion ROC-AUC increase, "
                          "Wilcoxon on CV folds p < 0.05"),
           "trend_features": list(TREND), "A_features": a_names, "B_features": list(FEATURES),
           "selected_model": selected, "n_cv_folds": len(mdl.CV_YEARS)}
    for algorithm in (selected, "LR") if selected != "LR" else ("LR",):
        params = pickle.loads((scratch / f"search_primary_{algorithm}.pkl").read_bytes())["best"]["params"]
        res[algorithm] = one_family(algorithm, params, A, B, None, B.y_test, test_units, st)
    res["supported"] = res[selected]["supported"]
    res["verdict"] = "supported" if res["supported"] else "not supported"
    res["verdict_basis"] = f"{selected}: Wilcoxon on 5 CV folds, p < 0.05 and mean dROC-AUC > 0"
    res["note"] = ("with n=5 folds the smallest possible one-sided exact p is 1/32 = 0.031: p < 0.05 needs all five fold "
                   "differences positive")
    hy["H3_superseded_mapping_1_vol"] = hy.pop("H3_vol_mapping_T7_first_run", hy.get("H3_superseded_mapping_1_vol"))
    hy["H3_superseded_mapping_2_literal_T3_columns"] = hy["H3"] if "H3_superseded_mapping_2_literal_T3_columns" not in hy else hy["H3_superseded_mapping_2_literal_T3_columns"]
    hy["H3"] = res
    (out / "hypotheses.json").write_text(json.dumps(hy, indent=2, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()

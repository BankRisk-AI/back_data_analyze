"""T-7e: H1a, H3 and H5 aligned with the current chapter 3 (Tables 3.2, 3.6; section 3.6). Revised design (post-hoc).

H1a  paired bank-cluster bootstrap on pooled out-of-time (CV) predictions; supported if the 95% CI of dPR-AUC > 0 and
     dROC-AUC >= 0.03 for at least one ensemble (fold-wise Wilcoxon complementary).
H3   levels vs levels + trends, same algorithm and tuning budget, paired bootstrap + fold-wise Wilcoxon; supported if the
     95% CI of dPR-AUC (pooled out-of-time CV predictions) > 0. Trend = loan_growth_yoy:raw. A = other 6 (own search with the
     same budget), B = all 7 (primary search). Test-period difference reported separately.
H5   mean |SHAP| of each variable on the test-period predictions of the winning model, averaged within each Table 3.6 family;
     supported if Capital and Earnings are the top two.
"""
from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

import joblib
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import average_precision_score, roc_auc_score

from scripts.hypotheses.h5 import _linear_shap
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
from scripts.ml.t7.run import Variant, search_cached

TREND = ("loan_growth_yoy:raw",)
# Table 3.6 families, as far as the 7 features cover them (loan growth is "Asset quality (trend)")
TABLE_36 = {"Capital": ("cet1_ratio", "tier1_ratio", "total_capital_ratio", "leverage_ratio"),
            "Asset quality": ("npl_ratio", "npl_ratio_delta_qoq", "stage2_share", "loan_growth_qoq", "loan_growth_yoy"),
            "Earnings": ("roe_annualised",), "Liquidity": ("lcr",), "Concentration": ("sovereign_hhi", "nace_hhi")}


def h5_table(values: np.ndarray) -> dict:
    out = {}
    for fam, members in TABLE_36.items():
        idx = [j for j, f in enumerate(FEATURES) if f.split(":")[0] in members]
        if not idx:
            out[fam] = {"features": [], "mean_abs_shap": None, "rank": None, "note": "no feature in the 7 (EBA data have no LCR)"}
            continue
        block = np.abs(values[:, idx])
        out[fam] = {"features": [FEATURES[j] for j in idx], "mean_abs_shap": float(block.mean()),
                    "per_variable_mean_abs_shap": {FEATURES[j]: float(np.abs(values[:, j]).mean()) for j in idx}}
    ranked = sorted((f for f in out if out[f]["mean_abs_shap"] is not None), key=lambda f: -out[f]["mean_abs_shap"])
    for r, f in enumerate(ranked, 1):
        out[f]["rank"] = r
    return {"families": out, "ranking": ranked, "top_two_capital_earnings": set(ranked[:2]) == {"Capital", "Earnings"}}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out", default="data/ml/current/T7")
    args = ap.parse_args(argv)
    from app.core.protected import assert_writable
    assert_writable(args.out)                        # data/ml/T7_final is frozen
    scratch, out = Path(args.scratch), Path(args.out)
    hy = json.loads((out / "hypotheses.json").read_text())
    results = json.loads((out / "results.json").read_text())
    selected = results["selected_model"]
    data = build_data(load_panel_rows().rows)
    train, test = data.train(), data.test()
    groups = cv_groups({i["unit"] for i in data.labelled()}, mdl.N_GROUPS, SEED)
    B = Variant(data, train, test, groups, FEATURES)
    a_names = [f for f in FEATURES if f not in TREND]
    A = Variant(data, train, test, groups, a_names)
    st = hyp.settings()
    y_tr, y_te = B.design.y, B.y_test
    units_tr = np.array([str(i["unit"]) for i in train])
    units_te = np.array([str(i["unit"]) for i in test])

    # ---- H1a: confirm basis, apply the Table 3.2 criterion
    old = hy["H1a"]
    h1a = {k: v for k, v in old.items() if k not in ("supported",)}
    h1a["basis"] = ("pooled out-of-time CV predictions (years 2016-2020, bank-group CV), paired bank-cluster bootstrap, "
                    f"{old['n_rows']} rows, {st.replicates} replicates; test rows not used")
    h1a["criterion"] = "supported if 95% CI of dPR-AUC > 0 and dROC-AUC >= 0.03 for at least one ensemble"
    checks = {}
    for n in ("RF", "XGB"):
        d = old[f"{n}_vs_LR"]
        checks[n] = {"dPR_ci_low_gt_0": d["dPR"]["ci95"][0] > 0, "dROC_estimate": d["dROC"]["estimate"],
                     "dROC_ge_0.03": d["dROC"]["estimate"] >= 0.03}
    h1a["criterion_check"] = checks
    h1a["supported"] = any(c["dPR_ci_low_gt_0"] and c["dROC_ge_0.03"] for c in checks.values())
    h1a["verdict"] = "supported" if h1a["supported"] else "not supported"
    h1a["note"] = ("the first T-7 run already used pooled out-of-time CV predictions; its verdict rule lacked the dROC-AUC >= 0.03 "
                   "condition, the verdict does not change")
    hy["H1a"] = h1a

    # ---- H3
    best = {}
    for fam in dict.fromkeys((selected, "LR")):
        fb = pickle.loads((scratch / f"search_primary_{fam}.pkl").read_bytes())
        fa = search_cached(A, fam, scratch, "h3_ch3_A", 3)
        def yr(f):
            return {int(k): v for k, v in f["best"]["pr_auc_by_year"].items()}
        m = np.isfinite(fb["oof"]) & np.isfinite(fa["oof"])
        d_pr = bootstrap_metric_difference(y_tr[m], fb["oof"][m], fa["oof"][m], units_tr[m], "pr", st.seed, st.replicates)
        d_roc = bootstrap_metric_difference(y_tr[m], fb["oof"][m], fa["oof"][m], units_tr[m], "roc", st.seed + 1, st.replicates)
        diffs = [yr(fb)[y] - yr(fa)[y] for y in yr(fa) if y in yr(fb)]
        wil = wilcoxon_one_sided(diffs, st.min_wilcoxon_n)
        mb = mdl.fit_final(B.design, fam, fb["best"]["params"])
        ma = mdl.fit_final(A.design, fam, fa["best"]["params"])
        sb, sa = mdl.predict(mb, B.X_test), mdl.predict(ma, A.X_test)
        best[fam] = {
            "params_A": fa["best"]["params"], "params_B": fb["best"]["params"],
            "cv_mean_pr_auc": {"A": fa["best"]["mean_pr_auc"], "B": fb["best"]["mean_pr_auc"]},
            "per_fold_pr_auc": {"A": yr(fa), "B": yr(fb), "B_minus_A": dict(zip(yr(fa), diffs))},
            "pooled_cv_dPR_auc": d_pr, "pooled_cv_dROC_auc": d_roc, "fold_wilcoxon_pr": wil, "n_rows": int(m.sum()),
            "test_period": {"dPR_auc": bootstrap_metric_difference(y_te, sb, sa, units_te, "pr", st.seed, st.replicates),
                            "dROC_auc": bootstrap_metric_difference(y_te, sb, sa, units_te, "roc", st.seed + 1, st.replicates),
                            "pr_auc": {"A": float(average_precision_score(y_te, sa)), "B": float(average_precision_score(y_te, sb))},
                            "roc_auc": {"A": float(roc_auc_score(y_te, sa)), "B": float(roc_auc_score(y_te, sb))}},
            "supported": d_pr["ci95"][0] > 0}
    prev = hy["H3"]
    hy["H3_superseded_mapping_3_T7c_roc_same_hyperparameters"] = prev
    hy["H3"] = {"definition": ("chapter 3 Table 3.2: levels vs levels + trends, same algorithm and tuning budget, paired bootstrap + "
                               "fold-wise Wilcoxon; supported if 95% CI of dPR-AUC > 0 (pooled out-of-time CV predictions)"),
                "trend_features": list(TREND), "A_features": a_names, "B_features": list(FEATURES), "selected_model": selected,
                "tuning_budget": "same as the primary search (LR 10, RF/XGB 60 configurations, same CV)",
                **best, "supported": best[selected]["supported"],
                "verdict": "supported" if best[selected]["supported"] else "not supported",
                "verdict_basis": f"{selected}: 95% CI of pooled out-of-time CV dPR-AUC; test-period difference reported separately"}

    # ---- H5
    import shap
    model = joblib.load(out / "model.joblib")
    vals = shap.TreeExplainer(model)(B.X_test).values
    vals = np.asarray(vals[:, :, 1] if vals.ndim == 3 else vals)
    xgb = h5_table(vals)
    bg = B.design.X[np.sort(np.random.default_rng(SEED).choice(len(train), size=100, replace=False))]
    lr = mdl.fit_final(B.design, "LR", pickle.loads((scratch / "search_primary_LR.pkl").read_bytes())["best"]["params"])
    lrt = h5_table(_linear_shap(lr, bg, B.X_test, list(FEATURES)))
    hy["H5_superseded_T7d"] = hy["H5"]
    hy["H5"] = {"definition": ("chapter 3: mean |SHAP| of each variable on the test-period predictions of the winning model, averaged "
                               "within each Table 3.6 family; supported if Capital and Earnings are the top two"),
                "families_table_3_6": {k: list(v) for k, v in TABLE_36.items()},
                "liquidity": "no feature among the 7 (no LCR in the EBA transparency data); family empty, not ranked",
                "selected_model": selected, "n_rows": int(len(B.X_test)), selected: xgb, "LR_check": lrt,
                "supported": xgb["top_two_capital_earnings"],
                "verdict": "supported" if xgb["top_two_capital_earnings"] else "not supported"}
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    fams = [f for f in TABLE_36 if f != "Liquidity"]
    for ax, (name, tab) in zip(axes, ((f"{selected} (TreeExplainer)", xgb), ("LR check (LinearExplainer)", lrt))):
        ax.barh(fams, [tab["families"][f]["mean_abs_shap"] for f in fams],
                color=["tab:blue" if f in ("Capital", "Earnings") else "lightgrey" for f in fams])
        ax.set_title(name, fontsize=9)
        ax.set_xlabel("mean |SHAP| (test rows)")
        ax.invert_yaxis()
    fig.suptitle("T-7 revised design (post-hoc): H5, Table 3.6 families (Liquidity: no feature)", fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "shap_families.png", dpi=130)
    (out / "hypotheses.json").write_text(json.dumps(hy, indent=2, default=str))
    print(json.dumps({"H1a": {k: h1a[k] for k in ("criterion_check", "verdict")},
                      "H3": {f: {k: best[f][k] for k in ("pooled_cv_dPR_auc", "pooled_cv_dROC_auc", "fold_wilcoxon_pr", "per_fold_pr_auc", "test_period", "cv_mean_pr_auc")} for f in best},
                      "H5": {selected: {f: (v["mean_abs_shap"], v["rank"]) for f, v in xgb["families"].items()}, "LR": lrt["ranking"], "verdict": hy["H5"]["verdict"]}}, default=str, indent=1))


if __name__ == "__main__":
    main()

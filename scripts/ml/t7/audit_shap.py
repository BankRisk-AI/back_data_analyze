"""AUDIT-ML: CV fold audit (purging, groups) and SHAP completion for the selected model (T-7 revised design, post-hoc).

Read-only for the model file. Writes results.json (audit_cv, shap_stability) and the SHAP figures in --out (default data/ml/current/T7; data/ml/T7_final is frozen and refused).
"""
from __future__ import annotations

import argparse
import json
import pickle
from datetime import date
from pathlib import Path

import joblib
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import shap

from scripts.analyses.draw_graph import _month_end
from scripts.ml.t7 import models as mdl
from scripts.ml.t7.chapter3 import h5_table
from scripts.ml.t7.dataset import (
    FEATURES,
    build_data,
    cv_groups,
    load_panel_rows,
)
from scripts.ml.t7.evaluate import SEED
from scripts.ml.t7.run import Variant

CASES = {"Monte dei Paschi": "monte_dei_paschi", "Veneto Banca": "veneto_banca", "HSH": "hsh", "Novo Banco": "novo_banco"}


def tree_values(model, X):
    v = shap.TreeExplainer(model)(X)
    return v.values if v.values.ndim == 2 else v.values[:, :, 1]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out", default="data/ml/current/T7")
    args = ap.parse_args(argv)
    from app.core.protected import assert_writable
    assert_writable(args.out)                        # data/ml/T7_final is frozen
    scratch, out = Path(args.scratch), Path(args.out)
    results = json.loads((out / "results.json").read_text())
    selected = results["selected_model"]
    assert selected == "XGB"
    data = build_data(load_panel_rows().rows)
    train, test = data.train(), data.test()
    groups = cv_groups({i["unit"] for i in data.labelled()}, mdl.N_GROUPS, SEED)
    B = Variant(data, train, test, groups, FEATURES)
    d = B.design
    params = pickle.loads((scratch / "search_primary_XGB.pkl").read_bytes())["best"]["params"]
    periods = [i["period"] for i in train]
    unit = np.array([str(i["unit"]) for i in train])

    # ---- audit: folds
    folds, oof_shap, oof_row = [], np.full((len(train), len(FEATURES)), np.nan), np.full(len(train), -1)
    per_year = {}
    for year, g, tr, va in mdl.fold_masks(d):
        win_end = max(_month_end(periods[k], 12) for k in np.flatnonzero(tr))
        rec = {"year": year, "group": g, "train_years": f"{int(d.years[tr].min())}-{int(d.years[tr].max())}",
               "train_rows": int(tr.sum()), "train_events": int(d.y[tr].sum()), "train_banks": len(set(unit[tr])),
               "valid_rows": int(va.sum()), "valid_events": int(d.y[va].sum()), "valid_banks": len(set(unit[va])),
               "latest_training_window_end": str(win_end), "validation_starts": str(date(year, 1, 1)),
               "training_windows_reaching_validation_year": int(sum(_month_end(periods[k], 12) >= date(year, 1, 1) for k in np.flatnonzero(tr))),
               "validation_banks_in_training": len(set(unit[tr]) & set(unit[va])),
               "rows_of_gap_year_excluded": int(((d.years == year - 1) & (d.groups != g)).sum())}
        folds.append(rec)
        model = mdl.make_model("XGB", params, d.y[tr])
        model.fit(d.X[tr], d.y[tr])
        oof_shap[va] = tree_values(model, d.X[va])
        oof_row[va] = year
        per_year.setdefault(year, []).append(rec)
    by_year = []
    for year, recs in per_year.items():
        by_year.append({"year": year, "validation_rows": sum(r["valid_rows"] for r in recs),
                        "validation_events": sum(r["valid_events"] for r in recs),
                        "validation_banks": int(len(set(unit[d.years == year]))), "train_years": recs[0]["train_years"],
                        "train_rows_range": [min(r["train_rows"] for r in recs), max(r["train_rows"] for r in recs)],
                        "train_events_range": [min(r["train_events"] for r in recs), max(r["train_events"] for r in recs)],
                        "gap_year": year - 1, "max_training_windows_reaching_validation_year": max(r["training_windows_reaching_validation_year"] for r in recs),
                        "max_validation_banks_in_training": max(r["validation_banks_in_training"] for r in recs)})
    results["audit_cv"] = {
        "design": "T-7 revised design (post-hoc)", "folds_year_x_group": folds, "folds_by_year": by_year,
        "purging": ("by construction: training rows are those with year <= validation year - 2, so the latest training window "
                    "(Dec Y-2 + 12 m = Dec Y-1) ends before the validation year starts; year Y-1 is an embargo/gap year inside CV; "
                    "no purging step was needed or added"),
        "group_handling": "validation-group banks are removed from the training rows of the same fold (groups != g)",
        "nesting": "none: hyperparameter search and model selection use the same folds and the same mean PR-AUC that is reported",
        "residual_leakage": "label tail cut-offs are global (training periods <= 2020), not refitted per fold (as T3)"}

    # ---- stability: family ranking per CV year (out-of-fold SHAP)
    stab = {}
    for year in mdl.CV_YEARS:
        m = oof_row == year
        t = h5_table(oof_shap[m])
        stab[str(year)] = {"rows": int(m.sum()), "ranking": t["ranking"],
                           "mean_abs_shap": {f: t["families"][f]["mean_abs_shap"] for f in t["ranking"]},
                           "top_two_capital_earnings": t["top_two_capital_earnings"]}
    m = oof_row > 0
    t = h5_table(oof_shap[m])
    stab["pooled_oof"] = {"rows": int(m.sum()), "ranking": t["ranking"],
                          "mean_abs_shap": {f: t["families"][f]["mean_abs_shap"] for f in t["ranking"]},
                          "top_two_capital_earnings": t["top_two_capital_earnings"]}
    results["shap_stability"] = {
        "design": "T-7 revised design (post-hoc)",
        "basis": "out-of-fold SHAP of each fold model on its own validation rows (XGB, selected hyperparameters), Table 3.6 families",
        **stab,
    }

    # ---- beeswarm on test rows (final model)
    model = joblib.load(out / "model.joblib")
    ex = shap.TreeExplainer(model)(B.X_test)
    vals = ex.values if ex.values.ndim == 2 else ex.values[:, :, 1]
    base = float(np.ravel(ex.base_values)[0])
    plt.figure()
    shap.summary_plot(vals, B.X_test, feature_names=list(FEATURES), show=False)
    plt.title("T-7 revised design (post-hoc): SHAP beeswarm, test rows (XGB)", fontsize=9)
    plt.tight_layout()
    plt.savefig(out / "shap_beeswarm.png", dpi=130)
    plt.close()

    # ---- waterfalls for known cases
    cases = {c["case"]: c for c in results["known_cases"] if c.get("unit") and c["case"] in CASES}
    figs = {}
    for name, slug in CASES.items():
        c = cases[name]
        first = date.fromisoformat(c["first_alert"])
        k = next(i for i, it in enumerate(train) if str(it["unit"]) == c["unit"] and it["period"] == first)
        year, g = first.year, groups[train[k]["unit"]]
        tr = (d.years <= year - 2) & (d.groups != g)
        fm = mdl.make_model("XGB", params, d.y[tr])
        fm.fit(d.X[tr], d.y[tr])
        e = shap.TreeExplainer(fm)(d.X[k:k + 1])
        v = e.values[0] if e.values.ndim == 2 else e.values[0, :, 1]
        b = float(np.ravel(e.base_values)[0])
        plt.figure()
        shap.plots.waterfall(shap.Explanation(values=v, base_values=b, data=d.X[k], feature_names=list(FEATURES)), show=False)
        plt.title(f"{name}: first alert {first} (out-of-fold score, fold model {year}/{g}; not a test-period row)", fontsize=8)
        plt.tight_layout()
        plt.savefig(out / f"shap_case_{slug}.png", dpi=130, bbox_inches="tight")
        plt.close()
        figs[name] = {"file": f"shap_case_{slug}.png", "first_alert": c["first_alert"], "score_source": "out-of-fold (CV): the case has no test-period score",
                      "log_odds": float(b + v.sum()), "base_value": b, "top_contributions": dict(sorted(zip(FEATURES, map(float, v)), key=lambda x: -abs(x[1]))[:3])}
    results["shap_figures"] = {"beeswarm": "shap_beeswarm.png", "base_value_test": base, "cases": figs}
    (out / "results.json").write_text(json.dumps(results, indent=2, default=str))
    print(json.dumps({"by_year": by_year, "stability": {k2: (v["ranking"], v["top_two_capital_earnings"]) for k2, v in stab.items()}, "cases": figs}, default=str, indent=1))


if __name__ == "__main__":
    main()

"""T-7b: H3 with the literal T3 definition of the trend group.

T3 (`scripts/hypotheses/h3.py`): levels-only = dataset columns without "_rank" and without "_change12m"; the trend group
is therefore the `_rank` and `_change12m` columns. In T-7 the only feature of that kind is `npl_ratio:rank`; volatility
(`:vol`), robust z (`:rz`) and `loan_growth_yoy:raw` (a base column, kept as a level in T3) are not covered.
Same criterion, CV, test rows and seeds; only the levels-only feature set changes. Updates hypotheses.json.
"""
from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

import numpy as np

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

TREND_SUFFIXES = (":rank", ":chg")           # T3: "_rank", "_change12m"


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
    primary = Variant(data, train, test, groups, FEATURES)
    main_found = pickle.loads((scratch / f"search_primary_{selected}.pkl").read_bytes())
    level_names = [f for f in FEATURES if not f.endswith(TREND_SUFFIXES)]
    lv = Variant(data, train, test, groups, level_names)
    lf = search_cached(lv, selected, scratch, "h3_literal", 3)
    def yr(f):
        return {int(k): v for k, v in f["best"]["pr_auc_by_year"].items()}
    units = np.array([str(i["unit"]) for i in train])
    st = hyp.settings()
    res = hyp.h3(primary.design.y, main_found["oof"], lf["oof"], units, yr(main_found), yr(lf), st,
                 lf["best"]["params"], level_names)
    res["trend_features"] = [f for f in FEATURES if f not in level_names]
    res["definition"] = ("literal T3 definition: trend = '_rank' and '_change12m' columns; levels-only = all other columns")
    res["main_cv_mean_pr_auc"] = main_found["best"]["mean_pr_auc"]
    res["levels_cv_mean_pr_auc"] = lf["best"]["mean_pr_auc"]
    hy["H3_vol_mapping_T7_first_run"] = hy["H3"]
    hy["H3"] = res
    (out / "hypotheses.json").write_text(json.dumps(hy, indent=2, default=str))
    print(json.dumps({k: res[k] for k in ("dPR", "fold_wilcoxon", "level_features", "trend_features", "supported")}, default=str))


if __name__ == "__main__":
    main()

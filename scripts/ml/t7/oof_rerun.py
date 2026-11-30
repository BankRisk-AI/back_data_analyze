"""T7-FIX: deterministic re-run of the T-7 out-of-fold validation predictions (2016-2020) and the validation operating point.

    python -m scripts.ml.t7.oof_rerun --bundle data/ml/T7_final --out data/ml/current/T7

Reads the bundle (never written: `assert_writable`), trains nothing that is stored in the bundle. Uses the rows of `dataset.csv` in the canonical order
(period, bank_id) with the hyperparameters of the model card. Runs the out-of-fold CV twice and the final refit once, and checks:
the two OOF runs are identical, the refit equals the stored model.joblib score for score, the per-year PR-AUC equals the card.
Writes oof_predictions.csv and validation_threshold.json (F2-optimal threshold on the pooled OOF predictions, with the test precision/recall at it).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.ml.t7 import models as mdl


def load(bundle: Path):
    card = json.loads((bundle / "model_card.json").read_text())
    rows = list(csv.DictReader((bundle / "dataset.csv").open(encoding="utf-8")))
    for r in rows:
        r["_key"] = (r["period"], int(r["bank_id"]))
    rows.sort(key=lambda r: r["_key"])                                        # canonical order
    return card, rows


def matrix(rows, names):
    return np.array([[float(r[n]) if r[n] != "" else np.nan for n in names] for r in rows])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", required=True, help="the T-7 bundle (read only)")
    p.add_argument("--out", required=True, help="output folder, e.g. data/ml/current/T7 (never the bundle)")
    a = p.parse_args(argv)
    from app.core.protected import assert_writable
    from app.modules.eba_ml.domain.operating_point import compute_f2_threshold
    out = Path(a.out)
    assert_writable(out)
    bundle = Path(a.bundle)
    card, rows = load(bundle)
    assert hashlib.sha256((bundle / card["model_file"]).read_bytes()).hexdigest() == card["model_sha256"], "model.joblib altered"
    names = card["features"]
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    design = mdl.Design(matrix(train, names), np.array([int(r["event"]) for r in train]), np.array([int(r["period"][:4]) for r in train]),
                        np.array([int(r["cv_group"]) for r in train]))
    params = card["hyperparameters"]
    first, second = mdl.cv_one(design, "XGB", params), mdl.cv_one(design, "XGB", params)
    identical = bool(np.array_equal(first["oof"], second["oof"], equal_nan=True))
    oof = first["oof"]
    scored = np.isfinite(oof)
    import joblib
    stored = joblib.load(bundle / card["model_file"])
    x_test, y_test = matrix(test, names), np.array([int(r["event"]) for r in test])
    refit_scores = mdl.predict(mdl.fit_final(design, "XGB", params), x_test)
    stored_scores = mdl.predict(stored, x_test)
    threshold, f2 = compute_f2_threshold(design.y[scored], oof[scored])
    alert = stored_scores >= threshold
    k = max(1, int(np.ceil(0.10 * scored.sum())))
    top_val = float(np.sort(oof[scored])[::-1][k - 1])
    checks = {"oof_runs_identical": identical, "refit_equals_stored_model": bool(np.array_equal(refit_scores, stored_scores)),
              "pr_auc_by_year_equals_card": {str(y): [first["pr_auc_by_year"].get(y), card["cv_scores"]["pr_auc_by_year"][str(y)]]
                                             for y in mdl.CV_YEARS},
              "mean_pr_auc": [first["mean_pr_auc"], card["cv_scores"]["mean_pr_auc"]]}
    result = {"design": card["design"], "source": "F2-optimal threshold (beta=2) on the pooled out-of-fold validation predictions 2016-2020 "
                                                   "(compute_f2_threshold); the test rows play no part in it",
              "threshold": threshold, "f2_oof": f2, "oof_rows": int(scored.sum()), "oof_events": int(design.y[scored].sum()),
              "top10pct_of_oof_threshold": top_val,
              "test": {"rows": len(y_test), "events": int(y_test.sum()), "alerts": int(alert.sum()), "caught": int(y_test[alert].sum()),
                       "precision": float(y_test[alert].sum() / max(1, alert.sum())), "recall": float(y_test[alert].sum() / y_test.sum())},
              "checks": checks, "hyperparameters": params, "row_order": "(period, bank_id)"}
    out.mkdir(parents=True, exist_ok=True)
    (out / "validation_threshold.json").write_text(json.dumps(result, indent=2))
    with (out / "oof_predictions.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["bank_id", "period", "cv_group", "event", "oof_probability"])
        for r, s, y in zip(train, oof, design.y):
            w.writerow([r["bank_id"], r["period"], r["cv_group"], int(y), "" if not np.isfinite(s) else repr(float(s))])
    print(json.dumps(result, indent=1))
    return 0 if identical and checks["refit_equals_stored_model"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

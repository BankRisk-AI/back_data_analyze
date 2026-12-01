"""T7-MODELS: refit the selected LR and RF configurations of the T-7 run and check their test metrics against results.json.

    python -m scripts.ml.t7.eval_models --bundle data/ml/T7_final --out data/ml/T7_eval

Same rows (dataset.csv, canonical (period, bank_id) order), features, labels, seeds and training period as the XGB champion;
hyperparameters = `results.json["cv"][alg]["params"]`. The bundle is never written. If a metric differs from results.json by more than
1e-9 nothing is written and the differences are printed (exit code 1).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np

from scripts.ml.t7 import models as mdl
from scripts.ml.t7.evaluate import metrics
from scripts.ml.t7.oof_rerun import load, matrix

ALGORITHMS = ("LR", "RF")
TOL = 1e-9
CHECKED = ("roc_auc", "pr_auc", "recall_top10", "precision_top10")


def refit(bundle: Path) -> tuple[dict, dict]:
    """({algorithm: {model, params, metrics, expected, differences}}, card)"""
    card, rows = load(bundle)
    results = json.loads((bundle / "results.json").read_text(encoding="utf-8"))
    names = card["features"]
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    design = mdl.Design(matrix(train, names), np.array([int(r["event"]) for r in train]), np.array([int(r["period"][:4]) for r in train]),
                        np.array([int(r["cv_group"]) for r in train]))
    x_test, y_test = matrix(test, names), np.array([int(r["event"]) for r in test])
    out = {}
    for algorithm in ALGORITHMS:
        params = results["cv"][algorithm]["params"]
        model = mdl.fit_final(design, algorithm, params)
        got = metrics(y_test, mdl.predict(model, x_test))
        want = results["candidates"][algorithm]
        out[algorithm] = {"model": model, "params": params, "metrics": got, "cv": results["cv"][algorithm],
                          "expected": {k: want[k] for k in CHECKED},
                          "differences": {k: got[k] - want[k] for k in CHECKED}}
    return out, card


def write(bundle: Path, out: Path, fits: dict, card: dict) -> dict:
    """Model files and cards in out/<algorithm>/ (never inside a protected path)."""
    if any((out / a.lower() / "model.joblib").exists() for a in fits):          # write once: T7_eval is protected afterwards
        raise SystemExit(f"{out} already holds evaluation models; they are written once and never replaced")
    results = json.loads((bundle / "results.json").read_text(encoding="utf-8"))
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    written = {}
    for algorithm, fit in fits.items():
        folder = out / algorithm.lower()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "model.joblib"
        joblib.dump(fit["model"], path)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        t = results["candidates"][algorithm]
        model_card = {
            "design": card["design"], "model": algorithm, "role": "evaluation model", "model_file": "model.joblib", "model_sha256": sha,
            "features": card["features"], "label_spec": card["label_spec"], "hyperparameters": fit["params"],
            "cv_scores": {"mean_pr_auc": fit["cv"]["mean_pr_auc"], "pr_auc_by_year": fit["cv"]["pr_auc_by_year"]},
            "test_metrics_with_ci": t, "training": card["training"], "seeds": card["seeds"], "git_head": card["git_head"],
            "config_sha256": card["config_sha256"], "panel_hash": card["panel_hash"],
            "dataset_sha256": manifest["sha256"], "source_bundle": "data/ml/T7_final",
            "note": "evaluation model of the post-hoc T-7 design (selected configuration of this algorithm); not the champion; "
                    "the pre-specified result stays T3 (thesis-T3-primary-lr)"}
        (folder / "model_card.json").write_text(json.dumps(model_card, indent=2), encoding="utf-8")
        (folder / "model.sha256").write_text(f"{sha}  model.joblib\n", encoding="utf-8")
        written[algorithm] = sha
    return written


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--check-only", action="store_true")
    a = p.parse_args(argv)
    fits, card = refit(Path(a.bundle))
    report = {alg: {"metrics": {k: f["metrics"][k] for k in CHECKED}, "expected": f["expected"], "differences": f["differences"]}
              for alg, f in fits.items()}
    print(json.dumps(report, indent=1))
    if any(abs(d) > TOL for f in fits.values() for d in f["differences"].values()):
        print("MISMATCH: nothing written")
        return 1
    if not a.check_only:
        print(json.dumps(write(Path(a.bundle), Path(a.out), fits, card)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

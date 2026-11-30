"""Helpers for the T-7 registry and scoring tests: a validation_threshold.json built from the real bundle card (the file of
`scripts.ml.t7.oof_rerun` lives in the ignored data/ml/current and is not available in CI)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

BUNDLE = Path("data/ml/T7_final")


def validation_file(tmp_path: Path, threshold_value: float = 0.2, **overrides) -> Path:
    card = json.loads((BUNDLE / "model_card.json").read_text())
    value = {"design": card["design"], "hyperparameters": card["hyperparameters"], "threshold": threshold_value, "f2_oof": 0.37, "oof_rows": 1074,
             "oof_events": 39, "source": "F2-optimal threshold on the pooled out-of-fold validation predictions 2016-2020 (test rows play no part)",
             "test": {"rows": 529, "events": 21, "alerts": 37, "caught": 4, "precision": 4 / 37, "recall": 4 / 21},
             "checks": {"oof_runs_identical": True, "refit_equals_stored_model": True}, **overrides}
    path = tmp_path / "validation_threshold.json"
    path.write_text(json.dumps(value))
    return path


def bundle_copy(tmp_path: Path) -> Path:
    """A copy of the bundle files the registry reads (the bundle itself is never written)."""
    target = tmp_path / "bundle"
    target.mkdir()
    for name in ("model_card.json", "results.json", "manifest.json", "dataset.csv", "model.joblib"):
        shutil.copy(BUNDLE / name, target / name)
    return target

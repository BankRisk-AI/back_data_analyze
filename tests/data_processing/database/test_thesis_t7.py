"""Thesis regression (read-only, deselected by default; `make thesis-check`): the T-7 headline numbers of data/ml/T7_final are reproduced
on the production panel `eba`: checkpoint counts, cut-offs, and the test metrics of the stored model on the live test rows.

Needs THESIS_T7_DATABASE_URL = the `eba` database. Nothing is trained and nothing is written (the model is only loaded after its
sha256 matches the model card; outputs, if any, stay in tmp_path)."""
import hashlib
import json
from pathlib import Path

import joblib
import pytest
from sklearn.metrics import average_precision_score, roc_auc_score

from thesis_support import select_read_only, thesis_url

pytestmark = pytest.mark.thesis
RUN = Path("data/ml/T7_final")
TOLERANCE_AUC = 1e-6          # same panel, same model, same code: the numbers are identical; a drift is a finding, not noise
COUNTS = ("labelled", "event_rows", "episodes", "banks_with_episode", "e4_rows", "test_rows", "test_events", "train_rows", "train_events",
          "scope_dropped")


def test_t7_headline_numbers_are_reproduced_on_eba(monkeypatch):
    if not RUN.is_dir():
        pytest.fail("data/ml/T7_final is absent")
    url = thesis_url("THESIS_T7_DATABASE_URL", "eba")
    select_read_only(monkeypatch, url, "eba")
    from scripts.ml.t7.dataset import (
        CHECKPOINT,
        FEATURES,
        build_data,
        checkpoint_numbers,
        load_panel_rows,
        matrix,
        target,
    )
    results = json.loads((RUN / "results.json").read_text())
    card = json.loads((RUN / "model_card.json").read_text())
    stored = results["dataset"]
    assert {k: stored[k] for k in CHECKPOINT} == CHECKPOINT                      # the stored run is itself the documented checkpoint

    panel = load_panel_rows()
    assert panel.panel_hash == results["provenance"]["panel_hash"] == card["panel_hash"], "eba no longer holds the T-7 panel (panel_hash differs)"
    data = build_data(panel.rows)
    live = checkpoint_numbers(data)
    assert {k: live[k] for k in COUNTS} == {k: stored[k] for k in COUNTS}
    assert live["label"] == stored["label"]
    for name in ("cet1_fall", "npl_rise"):
        assert live["cutoffs"][name] == pytest.approx(stored["cutoffs"][name], abs=1e-9)

    model_path = RUN / card["model_file"]
    assert hashlib.sha256(model_path.read_bytes()).hexdigest() == card["model_sha256"]      # never unpickle an altered file
    model = joblib.load(model_path)
    test = data.test()
    y = target(test)
    scores = model.predict_proba(matrix(data, test, FEATURES))[:, 1]
    expected = results["candidates"][results["selected_model"]]
    assert int(len(y)) == expected["n_rows"] == 529 and int(y.sum()) == expected["n_events"] == 21
    assert roc_auc_score(y, scores) == pytest.approx(expected["roc_auc"], abs=TOLERANCE_AUC)
    assert average_precision_score(y, scores) == pytest.approx(expected["pr_auc"], abs=TOLERANCE_AUC)
    assert round(expected["roc_auc"], 3) == 0.753 and round(expected["pr_auc"], 3) == 0.099          # the headline numbers of docs/audit/T-7_results.md

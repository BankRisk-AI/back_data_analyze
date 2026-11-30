"""T-7 registry checks that need no database: sha256 of the bundle, the validation threshold file."""
import json

import pytest
from app.modules.eba_ml.application.registry_t7 import load_validation_threshold, verify_bundle

from t7_support import BUNDLE, bundle_copy, validation_file


def test_the_real_bundle_verifies_and_dataset_line_endings_are_accepted(tmp_path):
    card, _, manifest = verify_bundle(BUNDLE)
    assert card["model_sha256"] and manifest["file_sha256"]
    copy = bundle_copy(tmp_path)
    raw = (copy / "dataset.csv").read_bytes()
    (copy / "dataset.csv").write_bytes(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))     # the manifest hash is of the CRLF form
    assert verify_bundle(copy)[2]["sha256"] == manifest["sha256"]


def test_a_changed_model_or_dataset_is_refused(tmp_path):
    copy = bundle_copy(tmp_path)
    (copy / "model.joblib").write_bytes((copy / "model.joblib").read_bytes() + b"x")
    with pytest.raises(RuntimeError, match="model_sha256"):
        verify_bundle(copy)
    (tmp_path / "second").mkdir()
    copy = bundle_copy(tmp_path / "second")
    (copy / "dataset.csv").write_bytes((copy / "dataset.csv").read_bytes() + b"1,2\n")
    with pytest.raises(RuntimeError, match="dataset.csv"):
        verify_bundle(copy)


def test_the_validation_threshold_file_must_come_from_a_reproducing_rerun(tmp_path):
    card = json.loads((BUNDLE / "model_card.json").read_text())
    ok = load_validation_threshold(validation_file(tmp_path, 0.2), card)
    assert ok["name"] == "operating_point_validation_f2" and ok["threshold"] == 0.2 and len(ok["source_sha256"]) == 64
    for bad in ({"checks": {"oof_runs_identical": False, "refit_equals_stored_model": True}},
                {"checks": {"oof_runs_identical": True, "refit_equals_stored_model": False}},
                {"design": "another design"}, {"threshold": 1.5}):
        with pytest.raises(RuntimeError):
            load_validation_threshold(validation_file(tmp_path, 0.2, **bad), card)

"""SEC-06: frozen thesis artefacts cannot be written into or deleted, also via `..` and symbolic links."""
import importlib
import re
from pathlib import Path

import pytest
from app.core import protected
from app.core.protected import ProtectedPathError, assert_deletable, assert_writable, is_protected

ROOT = protected.PROJECT_ROOT
FROZEN = ["data/ml/reference", "data/ml/T7_final", "data/ml/T7_eval", "data/bnm/H4_run", "data/bnm/ml_explore",
          "app/modules/eba_rules/config/profiles/eu_eba_v1.1.yaml", "eba_prepared", "eba_data"]


@pytest.mark.parametrize("relative", FROZEN)
def test_protected_paths_and_everything_below_are_refused(relative):
    for candidate in (ROOT / relative, ROOT / relative / "new" / "file.json"):
        assert is_protected(candidate)
        with pytest.raises(ProtectedPathError, match="frozen thesis artefact"):
            assert_writable(candidate)


def test_dot_dot_segments_cannot_reach_a_protected_path():
    for sneaky in ("data/ml/current/../reference/x.json", "data/bnm/current/../H4_run/y.csv", "data/../data/ml/T7_final"):
        with pytest.raises(ProtectedPathError):
            assert_writable(ROOT / sneaky)


def test_a_symbolic_link_cannot_reach_a_protected_path(tmp_path):
    link = tmp_path / "innocent"
    link.symlink_to(ROOT / "data/ml/reference", target_is_directory=True)
    for target in (link, link / "results.json", link / "not" / "yet" / "there.json"):      # the last one does not exist
        with pytest.raises(ProtectedPathError):
            assert_writable(target)
    file_link = tmp_path / "profile.yaml"
    file_link.symlink_to(ROOT / "app/modules/eba_rules/config/profiles/eu_eba_v1.1.yaml")
    with pytest.raises(ProtectedPathError):
        assert_writable(file_link)


def test_scratch_and_current_folders_are_allowed(tmp_path):
    for fine in (tmp_path / "x.json", ROOT / "data/ml/current/T7/results.json", ROOT / "data/bnm/current/summary.json",
                 ROOT / "data/ml/other_run/results.json", ROOT / "data/bnm/H4_run_copy/x"):
        assert not is_protected(fine)
        assert_writable(fine)


def test_a_folder_that_contains_a_protected_path_cannot_be_deleted_but_may_be_written():
    with pytest.raises(ProtectedPathError):
        assert_deletable(ROOT / "data/ml")
    with pytest.raises(ProtectedPathError):
        assert_deletable(ROOT / "data/bnm")
    assert_writable(ROOT / "data/ml/current/a.json")


SCRIPT_CALLS = [
    ("scripts.ml.train_thesis", ["--out", "data/ml/reference"]),
    ("scripts.ml.train_thesis", ["--out", "data/ml/T7_final"]),
    ("scripts.ml.sensitivity", ["--which", "E3", "--out", "data/ml/reference"]),
    ("scripts.ml.t7.run", ["--scratch", "/tmp/none", "--out", "data/ml/T7_final"]),
    ("scripts.ml.t7.chapter3", ["--scratch", "/tmp/none", "--out", "data/ml/T7_final"]),
    ("scripts.ml.t7.extras_d", ["--scratch", "/tmp/none", "--out", "data/ml/T7_final"]),
    ("scripts.ml.t7.h3_chapter3", ["--scratch", "/tmp/none", "--out", "data/ml/T7_final"]),
    ("scripts.ml.t7.h3_literal", ["--scratch", "/tmp/none", "--out", "data/ml/T7_final"]),
    ("scripts.ml.t7.audit_shap", ["--scratch", "/tmp/none", "--out", "data/ml/T7_final"]),
    ("scripts.hypotheses.main", ["--run", "data/ml/reference", "--out", "data/ml/T7_final"]),
    ("scripts.hypotheses.main", ["--run", "data/ml/reference"]),               # the default output is the run directory
    ("scripts.figures.generate", ["--target", "test", "--out", "data/bnm/H4_run/figs"]),
    ("scripts.data.export_openapi", ["--out", "data/ml/reference/openapi.yaml"]),
    ("scripts.bnm.convert_drsb1", ["--out", "data/bnm/H4_run/x"]),
]


@pytest.mark.parametrize("module, argv", SCRIPT_CALLS)
def test_every_script_with_an_output_refuses_a_protected_target_before_doing_anything(module, argv):
    main = importlib.import_module(module).main
    with pytest.raises((ProtectedPathError, SystemExit)) as raised:
        main(argv)
    assert "protected" in str(raised.value) or "frozen" in str(raised.value) or "outside the repository" in str(raised.value)


def test_no_script_defaults_to_a_protected_folder():
    pattern = re.compile(r"default\s*=\s*[\"'](data/ml/(reference|T7_final)|data/bnm/H4_run)")
    reads_only = {"scripts/ml/update_model_cards.py"}          # --result is an input (the stored reference result), nothing is written there
    offenders = [str(p.relative_to(ROOT)) for p in (ROOT / "scripts").rglob("*.py")
                 if pattern.search(p.read_text(encoding="utf-8")) and str(p.relative_to(ROOT)) not in reads_only]
    assert not offenders, offenders


def test_the_app_writers_check_the_path(tmp_path):
    from app.modules.eba_ml.application.dataset import save_dataset
    from app.modules.eba_ml.application.io import write_json
    with pytest.raises(ProtectedPathError):
        write_json(ROOT / "data/ml/reference/results.json", {})
    with pytest.raises(ProtectedPathError):
        save_dataset({"grid": "semiannual", "X": [], "panel_hash": "x", "rows": [], "columns": []}, ROOT / "data/ml/T7_final")
    write_json(tmp_path / "ok.json", {"a": 1})
    assert (tmp_path / "ok.json").exists() and isinstance(Path(tmp_path), Path)


def test_thesis_checks_are_deselected_by_default_and_have_a_make_target():
    ini = (ROOT / "pytest.ini").read_text(encoding="utf-8")
    assert 'not thesis' in ini and 'not slow' in ini
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "\nthesis-check:" in makefile and "test_thesis_t7.py" in makefile and "test_thesis_hypotheses.py" in makefile
    for needed in ("THESIS_DATABASE_URL", "THESIS_T7_DATABASE_URL", "EBA_JURISDICTION", "BNM_DATABASE_URL"):
        assert needed in (ROOT / ".env.example").read_text(encoding="utf-8")

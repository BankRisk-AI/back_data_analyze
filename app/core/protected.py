"""Paths the application and the scripts never delete or write into, whoever asks (even an admin): the reference model, the T-7
final run and its evaluation models, the frozen H4 record, the BNM-ML-1 run, the frozen v1.1 rule profile, the raw source files. Every code path that removes a file calls
`assert_deletable`, every one that writes an output to a caller-chosen path calls `assert_writable` first.

Paths are compared after resolution, so `..` segments and symbolic links (also in a parent that does not exist yet) cannot be used
to reach a protected path."""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROTECTED = (
    PROJECT_ROOT / "data" / "ml" / "reference",
    PROJECT_ROOT / "data" / "ml" / "T7_final",
    PROJECT_ROOT / "data" / "ml" / "T7_eval",
    PROJECT_ROOT / "data" / "bnm" / "H4_run",
    PROJECT_ROOT / "data" / "bnm" / "ml_explore",          # BNM-ML-1 exploratory run (written once by scripts/bnm/ml_explore.py)
    PROJECT_ROOT / "app" / "modules" / "eba_rules" / "config" / "profiles" / "eu_eba_v1.1.yaml",
    PROJECT_ROOT / "eba_data",
    PROJECT_ROOT / "eba_prepared",
)
# Where scripts write by default instead (ignored by git for data/ml/*): never a protected path.
ML_CURRENT_DIR = "data/ml/current"
BNM_CURRENT_DIR = "data/bnm/current"


class ProtectedPathError(PermissionError):
    """The path is protected or inside a protected folder."""


def _resolved(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()          # follows symlinks and `..`; the path itself need not exist


def _inside_or_equal(real: Path, protected: Path) -> bool:
    return real == protected or protected in real.parents


def is_protected(path: str | Path) -> bool:
    """True when the path is a protected path or lies below one."""
    real = _resolved(path)
    return any(_inside_or_equal(real, p.resolve()) for p in PROTECTED)


def assert_deletable(path: str | Path) -> None:
    """Refuse a protected path, and any folder that contains one (deleting `data/ml` would delete `data/ml/reference`)."""
    real = _resolved(path)
    if any(_inside_or_equal(real, p.resolve()) or real in p.resolve().parents for p in PROTECTED):
        raise ProtectedPathError(f"{path} is protected and cannot be deleted")


def assert_writable(path: str | Path) -> None:
    """Refuse to write into or below a protected path (frozen thesis artefact); name the scratch/current folders instead."""
    if is_protected(path):
        raise ProtectedPathError(
            f"{path} is a protected, frozen thesis artefact and cannot be written; write to {ML_CURRENT_DIR}/ or "
            f"{BNM_CURRENT_DIR}/ (or a scratch folder) instead")

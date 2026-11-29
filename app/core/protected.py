"""Paths the application never deletes, whoever asks (even an admin): the reference model, the T-7 final run, the frozen
v1.1 rule profile, the raw source files. Every code path that removes a file calls `assert_deletable` first."""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROTECTED = (
    PROJECT_ROOT / "data" / "ml" / "reference",
    PROJECT_ROOT / "data" / "ml" / "T7_final",
    PROJECT_ROOT / "app" / "modules" / "eba_rules" / "config" / "profiles" / "eu_eba_v1.1.yaml",
    PROJECT_ROOT / "eba_data",
    PROJECT_ROOT / "eba_prepared",
)


class ProtectedPathError(PermissionError):
    """The path is protected or inside a protected folder."""


def is_protected(path: str | Path) -> bool:
    real = Path(path).resolve()
    return any(real == p.resolve() or p.resolve() in real.parents for p in PROTECTED)


def assert_deletable(path: str | Path) -> None:
    if is_protected(path):
        raise ProtectedPathError(f"{path} is protected and cannot be deleted")

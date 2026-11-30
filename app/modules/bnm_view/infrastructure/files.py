"""Read-only access to the recorded H4 run and the BNM configuration (files only; nothing is written)."""
from __future__ import annotations

import csv
import json
import os
from functools import cached_property
from pathlib import Path

import yaml

from app.core.config.settings import PROJECT_ROOT
from app.modules.bnm_view.domain.model import PROFILES, BnmUnavailable

H4_RECORD_DIR = Path("data/bnm/H4_run")       # frozen thesis record
CURRENT_DIR = Path("data/bnm/current")        # operational runs (scripts.bnm.run_h4 --out data/bnm/current)
ENV_RUN_DIR = "BNM_RUN_DIR"
REGISTRY = Path("config/bnm/banks.yaml")
SOURCES = Path("config/bnm/sources.yaml")


class H4Files:
    """Registry, source manifest, run tables and profile files, read once and cached for the lifetime of the object."""

    def __init__(self, root: Path | None = None, run_dir: str | Path | None = None) -> None:
        self.root = Path(root) if root else PROJECT_ROOT
        chosen = run_dir or os.environ.get(ENV_RUN_DIR, "").strip() or None
        if chosen:
            self.run_dir = Path(chosen)
        else:       # default: the current run when it exists, else the H4 record
            self.run_dir = CURRENT_DIR if (self.root / CURRENT_DIR / "summary.json").exists() else H4_RECORD_DIR
        resolved = (self.root / self.run_dir).resolve()
        self.is_record = resolved == (self.root / H4_RECORD_DIR).resolve()

    def _read(self, relative: Path) -> bytes:
        try:
            return (self.root / relative).read_bytes()
        except OSError as exc:
            raise BnmUnavailable(f"cannot read {relative}: {exc.strerror}") from exc

    def _csv(self, relative: Path) -> list[dict]:
        return list(csv.DictReader(self._read(relative).decode("utf-8").splitlines()))

    @cached_property
    def registry(self) -> dict:
        return yaml.safe_load(self._read(REGISTRY))

    @cached_property
    def sources(self) -> dict:
        return yaml.safe_load(self._read(SOURCES))

    @cached_property
    def run_summary(self) -> dict:
        return json.loads(self._read(self.run_dir / "summary.json"))

    def status_rows(self, profile: str) -> list[dict]:
        return self._tables[profile]["status"]

    def detail_rows(self, profile: str) -> list[dict]:
        return self._tables[profile]["details"]

    @cached_property
    def _tables(self) -> dict:
        tables = {}
        for key, kind in PROFILES.items():
            directory = self.run_dir / kind.run_dir if kind.run_dir else self.run_dir
            tables[key] = {"status": self._csv(directory / "status_by_bank_quarter.csv"),
                           "details": self._csv(directory / "non_green_details.csv")}
        return tables

    @cached_property
    def descriptive_rows(self) -> list[dict]:
        return self._csv(self.run_dir / "descriptive_checks.csv")

    def profile_file(self, profile: str, regime: str) -> dict:
        """Parsed profile YAML of a regime (name, version, rules with their source and threshold status)."""
        suffix = PROFILES[profile].file_suffix
        return yaml.safe_load(self._read(Path("config/profiles") / f"bnm_v1_{regime}{suffix}.yaml"))

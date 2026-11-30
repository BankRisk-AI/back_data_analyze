"""Thesis regression (read-only, deselected by default; `make thesis-check`): the stored T3 reference run is reproduced.

Needs THESIS_DATABASE_URL = the database that holds the T3 panel (eba_archive_t3). The test never writes to it and never uses the
disposable test database (before FIX-A it skipped silently because eba_test does not hold the thesis panel)."""
import json
from pathlib import Path

import pytest

from thesis_support import select_read_only, thesis_url

pytestmark = pytest.mark.thesis
RUN = Path("data/ml/reference")


def test_t3_primary_hypotheses_are_reproduced(tmp_path, monkeypatch):
    if not RUN.is_dir():
        pytest.fail("data/ml/reference is absent")
    url = thesis_url("THESIS_DATABASE_URL", "eba_archive_t3")
    select_read_only(monkeypatch, url, "eba_archive_t3")
    from app.core.config import get_schema
    from app.core.database import connect
    from app.modules.eba_ml.application.dataset import build_dataset
    from scripts.hypotheses.main import run_hypotheses
    stored = json.loads((RUN / "hypotheses.json").read_text())
    artifact = json.loads(next(RUN.glob("results_*.json")).read_text())
    conn = connect(get_schema())
    try:
        live_hash = build_dataset(conn, artifact.get("grid", "semiannual"), artifact.get("robustness", True))["panel_hash"]
    finally:
        conn.rollback()
        conn.close()
    assert live_hash == artifact["panel_hash"], "the thesis database no longer holds the T3 panel (panel_hash differs)"
    run_hypotheses(RUN, tmp_path)
    new = json.loads((tmp_path / "hypotheses.json").read_text())
    stored.pop("run"), new.pop("run")
    assert new == stored

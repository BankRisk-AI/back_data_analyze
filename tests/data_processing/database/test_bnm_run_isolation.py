"""An operational BNM run leaves the frozen H4 record (data/bnm/H4_run) byte-identical.

Needs the real BNM database (BNM_DATABASE_URL, loaded panel); skipped otherwise. The run writes to a temporary
directory, never to the repository's data/bnm/current, but takes exactly the same code path as `--out data/bnm/current`.
"""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import psycopg2
import pytest
from dotenv import dotenv_values

REPO = Path(__file__).resolve().parents[3]
RECORD = REPO / "data/bnm/H4_run"


def _tree(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file()}


def _bnm_url():
    url = os.environ.get("BNM_DATABASE_URL") or dotenv_values(REPO / ".env").get("BNM_DATABASE_URL")
    if not url or not RECORD.exists():
        pytest.skip("no BNM database configured or no H4 record")
    try:
        conn = psycopg2.connect(url, connect_timeout=3)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM panel_row")
            if cur.fetchone()[0] == 0:
                pytest.skip("the BNM database has no panel")
        conn.close()
    except psycopg2.Error:
        pytest.skip("BNM database not reachable")
    return url


def _run(out: Path, storage: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-W", "ignore", "-m", "scripts.bnm.run_h4", "--storage", str(storage), "--out", str(out), *extra],
                          cwd=REPO, capture_output=True, text=True, timeout=300)


def test_a_current_run_leaves_the_h4_record_byte_identical(tmp_path):
    _bnm_url()
    before = _tree(RECORD)
    out = tmp_path / "current"
    for extra in ((), ("--variant", "_npl_eba")):
        result = _run(out, tmp_path / "storage", *extra)
        assert result.returncode == 0, result.stderr[-500:]
    assert _tree(RECORD) == before
    assert (out / "summary.json").exists() and (out / "sensitivity_npl_eba/summary.json").exists()
    import json
    record, current = (json.loads((d / "summary.json").read_text()) for d in (RECORD, out))
    assert record["status_counts"] == current["status_counts"] and "run_date" in current and "run_date" not in record


def test_a_run_aimed_at_the_record_is_refused_and_changes_nothing(tmp_path):
    before = _tree(RECORD)
    result = _run(RECORD, tmp_path / "storage")
    assert result.returncode != 0 and "frozen thesis artefact" in (result.stderr + result.stdout)
    assert _tree(RECORD) == before

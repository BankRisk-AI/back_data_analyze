"""audit_log is append-only: no application or script code updates, deletes or truncates it (reset_data excludes it)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERN = re.compile(r"(DELETE\s+FROM\s+audit_log|UPDATE\s+audit_log|TRUNCATE[^;'\"]*audit_log|DROP\s+TABLE[^;'\"]*audit_log)")


def test_no_code_path_changes_or_clears_audit_log():
    offenders = []
    for folder in ("app", "scripts"):
        for p in (ROOT / folder).rglob("*.py"):
            if PATTERN.search(p.read_text(encoding="utf-8")):
                offenders.append(str(p.relative_to(ROOT)))
    assert not offenders, offenders


def test_reset_data_keeps_audit_log_and_users():
    assert "'audit_log', 'app_user'" in (ROOT / "scripts" / "data" / "reset_data.py").read_text(encoding="utf-8")

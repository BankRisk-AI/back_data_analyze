"""AUD-5: the rebuild command refuses a database that holds data and a database named `eba` without --confirm-prod."""
import pytest
from scripts.data import rebuild_all


def test_refusal_rules():
    assert rebuild_all.refusal("eba_test", False, []) is None
    assert "--confirm-prod" in rebuild_all.refusal("eba", False, [])
    assert rebuild_all.refusal("eba", True, []) is None
    assert "not empty" in rebuild_all.refusal("eba", True, ["bank"])
    assert "not empty" in rebuild_all.refusal("eba_test", False, ["fact_oth", "bank"])


def test_a_database_with_one_row_is_refused_and_an_empty_one_accepted(db):
    db.admin.execute("TRUNCATE app_user, audit_log, decision_log, job, source_file, import_batch RESTART IDENTITY CASCADE")
    assert rebuild_all.check_target(False) == "eba_test"            # empty (the fixture's test user removed)
    db.cur.execute("INSERT INTO bank(lei) VALUES (%s)", ("A" * 20,))
    with pytest.raises(SystemExit, match="not empty"):
        rebuild_all.check_target(False)

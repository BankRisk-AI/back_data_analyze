"""The BNM scripts must refuse every database except eba_bnm."""
import pytest

from scripts.bnm import guard


@pytest.mark.parametrize("name", ["eba", "eba_archive_t3", "eba_prepared", "eba_test", "EBA", "Eba_Test", "", "other_db"])
def test_forbidden_or_unknown_databases_are_refused(name):
    with pytest.raises(guard.ForbiddenDatabase):
        guard.check_database_name(name)


def test_bnm_database_is_accepted():
    assert guard.check_database_name("eba_bnm") == "eba_bnm"


def test_database_of_other_urls_is_refused_even_if_unlisted():
    with pytest.raises(guard.ForbiddenDatabase):
        guard.check_database_name("eba_bnm", ("postgresql://u:p@h:5432/eba_bnm",))


@pytest.mark.parametrize("url", ["postgresql://u:p@localhost:5432/eba", "postgresql://u:p@localhost/eba_test",
                                 "postgresql://u:p@localhost/eba_archive_t3", "postgresql://u:p@localhost/eba_prepared"])
def test_select_refuses_a_forbidden_url(monkeypatch, url):
    monkeypatch.setenv("BNM_DATABASE_URL", url)
    with pytest.raises(guard.ForbiddenDatabase):
        guard.select_bnm_database("/tmp/x")


def test_select_sets_the_environment_for_eba_bnm(monkeypatch):
    monkeypatch.setenv("BNM_DATABASE_URL", "postgresql://u:p@localhost:5432/eba_bnm")
    for key in ("DATABASE_URL", "EBA_SCHEMA", "EBA_STORAGE"):
        monkeypatch.setenv(key, "restored-by-monkeypatch")      # the guard overwrites them; monkeypatch puts them back
    from app.core.config import get_database_url, get_storage_dir
    assert guard.select_bnm_database("/tmp/bnm") == "eba_bnm"
    assert guard.database_name(get_database_url()) == "eba_bnm" and get_storage_dir() == "/tmp/bnm"


def test_connection_check_refuses_a_server_that_reports_another_database():
    class Cursor:
        def __init__(self, name): self.name = name
        def execute(self, sql): pass
        def fetchone(self): return (self.name,)
    assert guard.verify_connection(Cursor("eba_bnm")) == "eba_bnm"
    with pytest.raises(guard.ForbiddenDatabase):
        guard.verify_connection(Cursor("eba"))

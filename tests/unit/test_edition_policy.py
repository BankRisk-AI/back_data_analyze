"""DAT-01 pure policy and the configuration it reads."""
import pytest
from app.core.config import get_jurisdiction
from app.core.config.settings import PROJECT_ROOT
from app.modules.eba_ingest.application import edition_guard
from app.modules.eba_ingest.domain import edition_policy as policy
from app.modules.eba_ingest.domain.bank_identity import EDITION_ORDER
from app.modules.eba_ingest.domain.exceptions import (
    ForeignVersionSupersede,
    JurisdictionMismatch,
    UnknownEdition,
)

ALLOW = {"eu": frozenset({"2020S", "2021"}), "bnm": frozenset({"BNM"})}


def test_known_labels_and_their_family():
    assert policy.check_known("2021", ALLOW) == "2021" and policy.family_of("BNM", ALLOW) == "bnm"
    assert policy.family_of("2099", ALLOW) is None and policy.family_of(None, ALLOW) is None
    for bad in ("", "  ", None, "2099", "bnm", "2021 ", " 2021", "../2021"):        # exact match only: blanks, case and paths are refused
        with pytest.raises(UnknownEdition):
            policy.check_known(bad, ALLOW)


def test_the_label_must_fit_the_database():
    assert policy.check_for_database("2021", ALLOW, "eu") == "2021" and policy.check_for_database("BNM", ALLOW, "bnm") == "BNM"
    with pytest.raises(JurisdictionMismatch):
        policy.check_for_database("2021", ALLOW, "bnm")
    with pytest.raises(JurisdictionMismatch):
        policy.check_for_database("BNM", ALLOW, "eu")


def test_supersede_needs_the_same_known_family():
    policy.check_supersede("2021", "2020S", ALLOW)
    for new, old in (("2021", "BNM"), ("BNM", "2021"), ("2021", None), ("2021", "weird"), (None, "2021")):
        with pytest.raises(ForeignVersionSupersede):
            policy.check_supersede(new, old, ALLOW)


def test_the_committed_allowlist_has_the_known_ebas_editions_and_bnm(monkeypatch):
    monkeypatch.setenv("EBA_EDITIONS_FILE", str(PROJECT_ROOT / "config" / "editions.yaml"))
    allow = edition_guard.allowlist()
    assert set(EDITION_ORDER) == allow["eu"] and allow["bnm"] == {"BNM"}
    from app.core.dictionary import EDITIONS
    assert set(EDITIONS) == allow["eu"]
    assert not (allow["eu"] & allow["bnm"])


def test_check_upload_allows_no_label_but_not_an_unknown_one(monkeypatch):
    monkeypatch.setenv("EBA_EDITIONS_FILE", str(PROJECT_ROOT / "config" / "editions.yaml"))
    monkeypatch.delenv("EBA_JURISDICTION", raising=False)
    edition_guard.check_upload(None)
    edition_guard.check_upload("2020S")
    with pytest.raises(UnknownEdition):
        edition_guard.check_upload("T1")
    with pytest.raises(JurisdictionMismatch):
        edition_guard.check_upload("BNM")
    with pytest.raises(UnknownEdition):
        edition_guard.check_load(None)


def test_jurisdiction_setting(monkeypatch):
    monkeypatch.delenv("EBA_JURISDICTION", raising=False)
    assert get_jurisdiction() == "eu"
    monkeypatch.setenv("EBA_JURISDICTION", " BNM ")
    assert get_jurisdiction() == "bnm"
    monkeypatch.setenv("EBA_JURISDICTION", "mars")
    with pytest.raises(RuntimeError):
        get_jurisdiction()


def test_the_bnm_scripts_select_the_bnm_jurisdiction(monkeypatch):
    from scripts.bnm import guard
    monkeypatch.setenv("BNM_DATABASE_URL", "postgresql://u:p@localhost:5432/eba_bnm")
    for key in ("DATABASE_URL", "EBA_SCHEMA", "EBA_STORAGE", "EBA_JURISDICTION"):
        monkeypatch.setenv(key, "restored-by-monkeypatch")
    guard.select_bnm_database("/tmp/x")
    assert get_jurisdiction() == "bnm"

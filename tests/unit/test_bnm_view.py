"""BNM view: service on a recorded fixture run (no database), authentication, 503, read-only guarantees."""
from pathlib import Path

import pytest
from app.core.exceptions import InvalidParameter, NotFoundError
from app.modules.bnm_view.application.service import BnmView
from app.modules.bnm_view.domain.model import BnmUnavailable
from app.modules.bnm_view.infrastructure import panel_source
from app.modules.bnm_view.infrastructure.files import H4Files
from fastapi.testclient import TestClient
from tests.bnm_fixture import FakePanel, build_run


@pytest.fixture()
def view(tmp_path):
    return BnmView(H4Files(build_run(tmp_path)), FakePanel())


def test_banks_lists_the_registry_and_the_benchmark_apart(view):
    body = view.banks()
    assert [b["id"] for b in body["banks"]] == ["bank_a", "failed", "gone"]
    assert {b["id"]: b["status"] for b in body["banks"]} == {"bank_a": "active", "failed": "failed", "gone": "no_longer_reported"}
    by = {b["id"]: b for b in body["banks"]}
    assert by["failed"]["licence_withdrawal"] == {"year": 2015, "date": "2015-10-16", "note": "licence withdrawn by the NBM Executive Board (2014 fraud)",
                                                "source_url": "https://www.bnm.md/en/print/content/withdrawal-licences-banca-de-economii-sa-bc-banca-sociala-sa-and-bc-unibank-sa-and"}
    assert by["gone"]["licence_withdrawal"] is None and by["gone"]["last_reported_quarter"] == "2016Q4"
    assert by["bank_a"]["last_reported_quarter"] is None and "ceased" not in str(body["banks"])
    assert body["benchmark"]["role"] == "sector_total" and "total pe sectorul bancar" not in [b["name"] for b in body["banks"]]
    assert body["source"]["sha256"] == "ab" * 32 and body["source"]["name"] == "BNM DRSB1"
    assert any("231/2011" in n for n in body["notes"]) and any("ROE is not available" in n for n in body["notes"])


def test_status_defaults_to_the_latest_quarter_and_labels_the_profile(view):
    body = view.status("legal", None)
    assert body["period"] == "2018Q3" and body["regime"] == "basel3"
    assert body["profile"]["label"] == "BNM regulatory" and body["profile"]["name"] == "bnm_basel3 v1"
    assert [(b["id"], b["status"]) for b in body["banks"]] == [("bank_a", "amber")] and body["counts"] == {"amber": 1}
    old = view.status("npl_eba", "2018Q2")
    assert old["profile"]["label"] == "sensitivity: EBA NPL thresholds, non-regulatory" and old["profile"]["regulatory"] is False
    assert old["banks"][0]["status"] == "amber"                               # the sensitivity run differs from the H4 run


def test_status_rejects_unknown_profile_period_and_missing_quarter(view):
    with pytest.raises(InvalidParameter):
        view.status("other", None)
    with pytest.raises(InvalidParameter):
        view.status("legal", "2018-Q3")
    with pytest.raises(NotFoundError):
        view.status("legal", "2020Q1")


def test_series_has_indicators_and_both_statuses(view):
    body = view.series("bank_a")
    assert [p["period"] for p in body["series"]] == ["2018Q2", "2018Q3"]
    point = body["series"][1]
    assert point["indicators"]["total_capital_ratio"] == 0.12 and point["indicators"]["npl_ratio"] == 0.09
    assert point["indicators"]["lcr"] == 2.5 and body["series"][0]["indicators"]["lcr"] is None
    assert point["status"]["legal"]["status"] == "amber" and body["series"][0]["status"]["npl_eba"]["status"] == "amber"
    assert body["series"][0]["status"]["legal"]["status"] == "green"
    with pytest.raises(NotFoundError):
        view.series("nobody")


def test_quarter_gives_rules_with_threshold_source_and_descriptive_checks(view):
    body = view.quarter("bank_a", "2018Q3")
    rule = body["profiles"]["legal"]["rules"][0]
    assert rule["rule_id"] == "cet1_conservation_buffer_band" and rule["value"] == 0.07
    assert rule["threshold"] == {"green": {"above": 0.08}, "red": {"below": 0.08}} and "Reg. 110/2018 par. 9" in rule["threshold_source"]
    assert body["profiles"]["legal"]["status"] == "amber" and body["profiles"]["npl_eba"]["rules"] == []
    checks = {c["indicator"]: c for c in body["descriptive_checks"]}
    assert checks["top_ten_old"]["breach"] is True and checks["top_ten_old"]["limit"] == 0.3 and checks["top_ten_old"]["source_row"] == 56
    assert checks["large_exposure_own_funds"]["breach"] is False and checks["lcr_old"]["limit"] is None
    failed = view.quarter("failed", "2015Q1")["profiles"]["legal"]
    assert failed["status"] == "red" and failed["rules"][0]["threshold"] == 0.16
    assert "verified" == failed["rules"][0]["threshold_status"]
    with pytest.raises(NotFoundError):
        view.quarter("bank_a", "2019Q1")


def test_missing_run_files_are_unavailable_not_500(tmp_path):
    with pytest.raises(BnmUnavailable):
        BnmView(H4Files(tmp_path), FakePanel()).banks()


def test_database_url_unset_or_pointing_at_an_eba_database_is_unavailable(monkeypatch):
    monkeypatch.delenv("BNM_DATABASE_URL", raising=False)
    with pytest.raises(BnmUnavailable):
        panel_source.bnm_database_url()
    for name in ("eba", "eba_archive_t3", "eba_prepared"):
        monkeypatch.setenv("BNM_DATABASE_URL", f"postgresql://u:p@localhost:5432/{name}")
        with pytest.raises(BnmUnavailable):
            panel_source.bnm_database_url()
    monkeypatch.setenv("BNM_DATABASE_URL", "postgresql://u:p@localhost:5432/eba_bnm")
    assert panel_source.bnm_database_url().endswith("/eba_bnm")


def test_the_panel_connection_is_read_only(monkeypatch):
    seen = {}

    class Cursor:
        description = None
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql, *a): seen.setdefault("sql", []).append(sql)
        def fetchall(self): return []

    class Conn:
        def set_session(self, **kw): seen["session"] = kw
        def cursor(self): return Cursor()
        def close(self): seen["closed"] = True

    def connect(url, **kw):
        seen["connect"] = kw
        return Conn()

    monkeypatch.setattr(panel_source.psycopg2, "connect", connect)
    monkeypatch.setattr(panel_source, "load_panel", lambda cur: type("P", (), {"rows": []})())
    assert panel_source.PanelSource("postgresql://x/eba_bnm").rows_by_lei() == {}
    assert "default_transaction_read_only=on" in seen["connect"]["options"]
    assert seen["session"]["readonly"] is True and seen["closed"]


def test_the_module_contains_no_write_statement():
    import re
    root = Path(__file__).resolve().parents[2] / "app/modules/bnm_view"
    pattern = re.compile(r"\b(INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|DROP\s+|ALTER\s+TABLE|CREATE\s+TABLE|TRUNCATE)\b", re.I)
    for path in root.rglob("*.py"):
        assert not pattern.search(path.read_text(encoding="utf-8")), path


@pytest.mark.parametrize("path", ["/api/bnm/banks", "/api/bnm/periods", "/api/bnm/status", "/api/bnm/banks/maib/series", "/api/bnm/banks/maib/quarters/2015Q1"])
def test_every_bnm_route_requires_login(path):
    from app.main import create_app
    response = TestClient(create_app(schema="public"), raise_server_exceptions=False).get(path)
    assert response.status_code == 401


def test_failed_needs_a_recorded_withdrawal_with_a_source():
    from app.modules.bnm_view.domain.model import bank_status
    ended = {"last_quarter": "2015Q3"}
    assert bank_status(ended, "2025Q4") == "no_longer_reported"
    assert bank_status({**ended, "licence_withdrawal": {"year": 2015, "note": "x"}}, "2025Q4") == "no_longer_reported"      # no source
    assert bank_status({**ended, "licence_withdrawal": {"year": 2015, "note": "x", "source_url": "https://example.test/notice"}}, "2025Q4") == "failed"
    assert bank_status({"last_quarter": "2025Q4"}, "2025Q4") == "active"


def test_the_real_registry_marks_exactly_the_three_failed_banks_and_bcr_no_longer_reported():
    from app.modules.bnm_view.application.service import BnmView
    body = BnmView(H4Files(), FakePanel()).banks()
    status = {b["id"]: b["status"] for b in body["banks"]}
    assert {k for k, v in status.items() if v == "failed"} == {"banca_economii", "banca_sociala", "unibank"}
    assert status["bcr"] == "no_longer_reported" and sum(v == "active" for v in status.values()) == 10


def test_responses_state_the_run_h4_record_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("BNM_RUN_DIR", raising=False)
    run = BnmView(H4Files(build_run(tmp_path)), FakePanel()).banks()["run"]
    assert run["kind"] == "h4_record" and run["directory"] == "data/bnm/H4_run" and run["run_date"] == "2026-11-30"
    assert run["source_sha256"] == "cd" * 32 and "thesis" in run["label"]


def test_current_run_is_used_when_it_exists_and_says_so(tmp_path, monkeypatch):
    monkeypatch.delenv("BNM_RUN_DIR", raising=False)
    build_run(tmp_path)
    (tmp_path / "data/bnm/H4_run").rename(tmp_path / "keep")
    build_run_dir = tmp_path / "data/bnm/current"
    import json
    import shutil
    shutil.copytree(tmp_path / "keep", build_run_dir)
    (build_run_dir / "summary.json").write_text(json.dumps({"run_date": "2027-01-05T10:00:00+00:00", "sha256": {"sources": {"bnm_data/drsb1.xlsx": "ef" * 32}}}))
    view = BnmView(H4Files(tmp_path), FakePanel())
    run = view.status("legal", None)["run"]
    assert run["kind"] == "current" and run["directory"] == "data/bnm/current" and run["run_date"].startswith("2027-01-05")
    assert run["source_sha256"] == "ef" * 32 and "not the thesis record" in run["label"]


def test_bnm_run_dir_selects_the_run(tmp_path, monkeypatch):
    build_run(tmp_path, run_dir="data/bnm/H4_run")
    build_run_dir = tmp_path / "elsewhere"
    import shutil
    shutil.copytree(tmp_path / "data/bnm/H4_run", build_run_dir)
    monkeypatch.setenv("BNM_RUN_DIR", "elsewhere")
    assert H4Files(tmp_path).run_dir == Path("elsewhere") and not H4Files(tmp_path).is_record
    monkeypatch.setenv("BNM_RUN_DIR", "data/bnm/H4_run")
    assert H4Files(tmp_path).is_record


def test_operational_runs_cannot_write_into_the_frozen_record():
    import pytest as _pytest
    from scripts.bnm import run_h4
    for target in ("data/bnm/H4_run", "data/bnm/H4_run/sensitivity_npl_eba", "data/bnm/../bnm/H4_run"):
        with _pytest.raises(SystemExit, match="frozen thesis artefact"):
            run_h4.main(["--storage", "/tmp/none", "--out", target])
    assert run_h4.DEFAULT_OUT == "data/bnm/current"


def test_series_carries_the_minima_of_each_quarters_profile_with_their_source(view):
    old, new = view.series("bank_a")["series"]
    assert (old["period"], old["minima_profile"]) == ("2018Q2", "bnm_old v1") and (new["period"], new["minima_profile"]) == ("2018Q3", "bnm_basel3 v1")
    assert [(m["indicator"], m["kind"], m["level"]) for m in old["minima"]] == [("total_capital_ratio", "minimum", 0.16)]
    assert "(>= 16%)" in old["minima"][0]["source"] and old["minima"][0]["status"] == "verified"
    got = {m["rule_id"]: m for m in new["minima"]}
    assert {k: (m["indicator"], m["level"]) for k, m in got.items()} == {
        "cet1_regulatory_min": ("cet1_ratio", 0.055), "tier1_regulatory_min": ("tier1_ratio", 0.075),
        "total_capital_regulatory_min": ("total_capital_ratio", 0.10), "cet1_conservation_buffer_band": ("cet1_ratio", 0.08)}
    band = got["cet1_conservation_buffer_band"]
    assert band["kind"] == "buffer_band" and band["band_from"] == 0.055 and "Reg. 110/2018 par. 9" in band["source"]
    assert "Reg. 109/2018 par. 130 item 3)" in got["total_capital_regulatory_min"]["source"] and all(m["band_from"] is None for m in old["minima"])
    assert "composite_alert" not in got and view.series("failed")["series"][0]["minima"][0]["level"] == 0.16


def test_minima_are_read_from_the_profile_files_not_hard_coded(tmp_path):
    root = build_run(tmp_path)
    profile = root / "config/profiles/bnm_v1_old.yaml"
    profile.write_text(profile.read_text(encoding="utf-8").replace("threshold: 0.16", "threshold: 0.123"), encoding="utf-8")
    assert BnmView(H4Files(root), FakePanel()).series("bank_a")["series"][0]["minima"][0]["level"] == 0.123


def test_licence_withdrawal_date_is_the_config_date_or_null_and_must_match_the_year(tmp_path):
    import yaml
    root = build_run(tmp_path)
    registry = root / "config/bnm/banks.yaml"
    data = yaml.safe_load(registry.read_text(encoding="utf-8"))
    withdrawal = data["banks"][1]["licence_withdrawal"]

    def failed(view_root):
        return next(b for b in BnmView(H4Files(view_root), FakePanel()).banks()["banks"] if b["id"] == "failed")["licence_withdrawal"]
    assert failed(root)["date"] == "2015-10-16" and failed(root)["year"] == 2015            # yaml parses the date; the API says it in full ISO
    del withdrawal["date"]
    registry.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    assert failed(root)["date"] is None and failed(root)["year"] == 2015                      # year only: no date is invented
    withdrawal["date"] = "2014-10-16"
    registry.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with pytest.raises(BnmUnavailable):
        failed(root)
    withdrawal["date"] = "16/10/2015"
    registry.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with pytest.raises(BnmUnavailable):
        failed(root)


def test_periods_lists_the_quarters_of_the_run_newest_first(view):
    body = view.periods()
    assert body["periods"] == [{"period": "2018Q3", "regime": "basel3"}, {"period": "2018Q2", "regime": "old"}, {"period": "2015Q1", "regime": "old"}]
    assert body["run"]["kind"] == "h4_record" and body["notes"]


def test_the_real_run_lists_every_quarter_and_the_real_registry_dates_are_iso_or_null():
    view = BnmView(H4Files(), FakePanel())
    periods = [p["period"] for p in view.periods()["periods"]]
    assert periods == sorted(periods, reverse=True) and len(set(periods)) == len(periods) and periods[0] >= "2025Q1"
    withdrawn = {b["id"]: b["licence_withdrawal"] for b in view.banks()["banks"] if b["licence_withdrawal"]}
    assert set(withdrawn) == {"banca_economii", "banca_sociala", "unibank"}
    for w in withdrawn.values():                                                                # config/bnm/banks.yaml: full date, text note, URL
        assert w["date"] == "2015-10-16" and w["year"] == 2015 and w["note"] == "licence withdrawn by the NBM Executive Board (2014 fraud)"
        assert w["source_url"].startswith("https://www.bnm.md/en/print/content/withdrawal-licences-banca-de-economii-sa-bc-banca-sociala-sa-and-bc-unibank-sa-and")
        assert "source" not in w


def test_no_data_quarters_raise_the_documented_problem_code(view):
    from app.modules.bnm_view.domain.model import BnmNoData
    assert BnmNoData.kind == "bnm-no-data" and BnmNoData.status == 404
    with pytest.raises(BnmNoData):
        view.status("legal", "2020Q1")
    with pytest.raises(BnmNoData):
        view.quarter("bank_a", "2019Q1")
    with pytest.raises(NotFoundError) as unknown:
        view.quarter("nobody", "2018Q3")
    assert not isinstance(unknown.value, BnmNoData)                                            # unknown bank stays not-found

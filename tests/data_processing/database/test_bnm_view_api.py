"""BNM view routes on a fixture database (eba_test stands in for eba_bnm) with a logged-in user."""
import pytest
from app.main import create_app
from app.modules.bnm_view.application.service import BnmView
from app.modules.bnm_view.infrastructure.files import H4Files
from app.modules.bnm_view.infrastructure.panel_source import PanelSource
from app.modules.bnm_view.presentation.router import get_view
from fastapi.testclient import TestClient
from tests.bnm_fixture import LEI_A, LEI_F, build_run

ROWS = [(LEI_A, "Bank A S.A.", 2018, 2, "2018-06-30", 0.2, 0.2, 0.25, 0.05),
        (LEI_A, "Bank A S.A.", 2018, 3, "2018-09-30", 0.07, 0.07, 0.12, 0.09),
        (LEI_F, "Failed Bank S.A.", 2015, 1, "2015-03-31", 0.0177, 0.0177, 0.0266, 0.77)]


@pytest.fixture()
def bnm_db(db):
    cur = db.cur
    cur.execute("INSERT INTO import_batch(status, edition_label) VALUES ('loaded', 'BNM') RETURNING import_id")
    import_id = cur.fetchone()[0]
    banks = {}
    for lei, name, year, quarter, end, cet1, tier1, total, npl in ROWS:
        if lei not in banks:
            cur.execute("INSERT INTO bank(lei, name, country_code) VALUES (%s, %s, 'MD') RETURNING bank_id", (lei, name))
            banks[lei] = cur.fetchone()[0]
        cur.execute("""INSERT INTO dataset_version(year, quarter, period_end, import_id, version_no, is_active)
                       VALUES (%s, %s, %s, %s, 1, true) ON CONFLICT DO NOTHING RETURNING version_id""", (year, quarter, end, import_id))
        cur.execute("SELECT version_id FROM dataset_version WHERE year=%s AND quarter=%s AND is_active", (year, quarter))
        version = cur.fetchone()[0]
        cur.execute("""INSERT INTO panel_row(version_id, bank_id, cet1_ratio, tier1_ratio, total_capital_ratio, npl_ratio, flags)
                       VALUES (%s, %s, %s, %s, %s, %s, '{}')""", (version, banks[lei], cet1, tier1, total, npl))
    return db


def client(db, tmp_path, monkeypatch, files=True):
    app = create_app(schema=db.schema)
    if files:
        root = build_run(tmp_path / "run")
        app.dependency_overrides[get_view] = lambda: BnmView(H4Files(root), PanelSource(db.database_url))
    return TestClient(app, raise_server_exceptions=False, headers=db.bearer("user", "analyst"))


def test_a_plain_user_reads_every_route(bnm_db, tmp_path, monkeypatch):
    http = client(bnm_db, tmp_path, monkeypatch)
    banks = http.get("/api/bnm/banks").json()
    assert [(b["id"], b["status"]) for b in banks["banks"]] == [("bank_a", "active"), ("failed", "failed"), ("gone", "no_longer_reported")]
    assert banks["run"]["kind"] == "h4_record" and banks["run"]["source_sha256"] == "cd" * 32
    status = http.get("/api/bnm/status").json()
    assert status["period"] == "2018Q3" and status["banks"][0]["status"] == "amber"
    assert http.get("/api/bnm/status", params={"profile": "npl_eba", "period": "2018Q2"}).json()["profile"]["regulatory"] is False
    assert [b["licence_withdrawal"]["date"] for b in banks["banks"] if b["licence_withdrawal"]] == ["2015-10-16"]
    periods = http.get("/api/bnm/periods").json()
    assert [p["period"] for p in periods["periods"]] == ["2018Q3", "2018Q2", "2015Q1"] and periods["run"]["kind"] == "h4_record"
    series = http.get("/api/bnm/banks/bank_a/series").json()
    assert [(p["period"], p["minima_profile"], [m["level"] for m in p["minima"] if m["kind"] == "minimum"]) for p in series["series"]] == [
        ("2018Q2", "bnm_old v1", [0.16]), ("2018Q3", "bnm_basel3 v1", [0.055, 0.075, 0.10])]
    assert [p["indicators"]["npl_ratio"] for p in series["series"]] == [0.05, 0.09]
    quarter = http.get("/api/bnm/banks/failed/quarters/2015Q1").json()
    assert quarter["profiles"]["legal"]["status"] == "red" and quarter["indicators"]["total_capital_ratio"] == 0.0266
    assert quarter["source"]["name"] == "BNM DRSB1" and quarter["notes"]


def test_a_quarter_without_data_is_404_bnm_no_data(bnm_db, tmp_path, monkeypatch):
    http = client(bnm_db, tmp_path, monkeypatch)
    for url in ("/api/bnm/status?period=2020Q1", "/api/bnm/banks/bank_a/quarters/2019Q1"):
        response = http.get(url)
        assert response.status_code == 404 and response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["type"] == "bnm-no-data" and response.json()["detail"]
    assert http.get("/api/bnm/banks/nobody/series").json()["type"] == "not-found"


def test_unknown_bank_period_and_profile_are_problem_json(bnm_db, tmp_path, monkeypatch):
    http = client(bnm_db, tmp_path, monkeypatch)
    for url, code, kind in (("/api/bnm/banks/nobody/series", 404, "not-found"), ("/api/bnm/status?profile=x", 422, "invalid-parameter"),
                            ("/api/bnm/banks/bank_a/quarters/2018-Q3", 422, None), ("/api/bnm/status?period=2020Q1", 404, "bnm-no-data")):
        response = http.get(url)
        assert response.status_code == code and response.headers["content-type"].startswith("application/problem+json")
        if kind:
            assert response.json()["type"] == kind


def test_503_with_the_bnm_unavailable_problem_when_the_database_is_not_configured(bnm_db, tmp_path, monkeypatch):
    monkeypatch.delenv("BNM_DATABASE_URL", raising=False)
    http = client(bnm_db, tmp_path, monkeypatch, files=False)
    for path in ("/api/bnm/banks", "/api/bnm/status", "/api/bnm/banks/maib/series", "/api/bnm/banks/maib/quarters/2015Q1"):
        response = http.get(path)
        assert response.status_code == 503 and response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["type"] == "bnm-unavailable"
    assert http.get("/api/health").status_code == 200            # the rest of the application works as before


def test_the_view_never_writes_to_the_database(bnm_db, tmp_path, monkeypatch):
    bnm_db.cur.execute("SELECT count(*) FROM panel_row")
    before = bnm_db.cur.fetchone()[0]
    client(bnm_db, tmp_path, monkeypatch).get("/api/bnm/banks/bank_a/series")
    bnm_db.cur.execute("SELECT count(*) FROM panel_row")
    assert bnm_db.cur.fetchone()[0] == before == 3
    with pytest.raises(Exception, match="read-only"):
        import psycopg2
        conn = psycopg2.connect(bnm_db.database_url, options="-c default_transaction_read_only=on")
        try:
            conn.cursor().execute("DELETE FROM panel_row")
        finally:
            conn.close()

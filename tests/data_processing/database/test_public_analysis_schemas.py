"""BE-PUBLIC-SCHEMAS: real responses of profile, histogram and scatter validate against the strict models (test database)."""
import pytest
from app.main import create_app
from app.modules.eba_ingest import ingest
from app.modules.eba_ingest.application.load_service import run_load
from app.modules.eba_public_analysis.application import datasets as svc
from app.modules.eba_public_analysis.presentation.schemas import Histogram, Profile, Scatter
from fastapi.testclient import TestClient
from openpyxl import Workbook
from pydantic import ValidationError

LEIS = ["LEI00000000000000001", "LEI00000000000000002", "LEI00000000000000003"]


def _book(path, rows, sheet="Sheet"):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    for row in rows:
        ws.append(row)
    wb.save(path)


@pytest.fixture()
def loaded(db):
    """Three banks with items I1 and I2 (different amounts) and an I3 with an empty amount, promoted to the public view tr_cre."""
    rows = [f"{lei},DE,202003,{item},Item,0,{amount}," for lei, (a1, a2) in zip(LEIS, [(12.5, 1.0), (20.0, 2.0), (31.5, 4.0)])
            for item, amount in (("I1", a1), ("I2", a2))]
    rows.append(f"{LEIS[0]},DE,202003,I3,Item,0,,")
    data = db.dir / "tr_cre_schema.csv"
    data.write_text("LEI_Code,NSA,Period,Item,Label,Portfolio,Amount,footnote\n" + "\n".join(rows) + "\n", encoding="cp1252")
    sdd = db.dir / "SDD_schema.xlsx"
    _book(sdd, [["Item", "Label", "Category", "Dataset", "Item_TR_2020"], ["STD1", "One", "CAPITAL", "tr_cre", "I1"],
                ["STD2", "Two", "CAPITAL", "tr_cre", "I2"], ["STD3", "Three", "CAPITAL", "tr_cre", "I3"]])
    metadata = db.dir / "TR_Metadata_schema.xlsx"
    _book(metadata, [["title"], ["LEI_Code", "Name", "Country", "Finrep", "LEI_Code_2019"]] + [[lei, f"Bank {i}", "DE", "Yes", ""] for i, lei in enumerate(LEIS)],
          "Bank list")
    report = ingest([str(data), str(sdd), str(metadata)], db.storage, user_id=1, edition_label="2020", schema=db.schema)
    db.cur.execute("UPDATE import_batch SET status='validated' WHERE import_id=%s", (report.import_id,))
    run_load(report.import_id, db.schema)
    db.cur.execute("SELECT version_id FROM dataset_version WHERE import_id=%s", (report.import_id,))
    return db, db.cur.fetchone()[0]


def get(loaded, path, **params):
    db, version = loaded
    http = TestClient(create_app(schema=db.schema), raise_server_exceptions=False, headers=db.bearer("user", "analyst"))
    response = http.get(f"/api/public/versions/{version}/datasets/tr_cre/{path}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_profile_response_validates_against_the_strict_model(loaded):
    body = get(loaded, "profile")
    model = Profile.model_validate(body)
    assert set(body) == {"version_id", "dataset", "rows", "columns", "amount"} and body["dataset"] == "cre"
    assert model.rows == 7 and set(body["amount"]) == {"min", "max", "mean"}
    assert (model.amount.min, model.amount.max) == (1.0, 31.5)
    assert model.columns and all(set(c) == {"name", "nulls", "distinct"} for c in body["columns"])
    amount = next(c for c in model.columns if c.name == "amount")
    assert amount.nulls == 1 and amount.distinct == 6
    with pytest.raises(ValidationError):
        Profile.model_validate({**body, "extra": 1})
    with pytest.raises(ValidationError):
        Profile.model_validate({**body, "amount": {**body["amount"], "median": 1.0}})
    with pytest.raises(ValidationError):
        Profile.model_validate({**body, "columns": [{**body["columns"][0], "type": "text"}]})


def test_histogram_response_validates_against_the_strict_model(loaded):
    body = get(loaded, "histogram", item="I1", period="202003", bins=4)
    model = Histogram.model_validate(body)
    assert set(body) == {"version_id", "dataset", "item", "period", "rows", "bins", "stats"}
    assert model.rows == 3 and len(model.bins) == 4 and sum(b.count for b in model.bins) == 3
    assert all(set(b) == {"x0", "x1", "count"} for b in body["bins"])
    assert (model.stats.min, model.stats.max) == (12.5, 31.5) and model.bins[0].x0 == 12.5 and model.bins[-1].x1 == pytest.approx(31.5)
    with pytest.raises(ValidationError):
        Histogram.model_validate({**body, "bins": [{**body["bins"][0], "share": 0.5}]})
    with pytest.raises(ValidationError):
        Histogram.model_validate({**body, "stats": {**body["stats"], "std": 1.0}})
    empty = get(loaded, "histogram", item="NOPE", period="202003")                      # no rows: no bins, null statistics
    assert Histogram.model_validate(empty).bins == [] and empty["stats"] == {"min": None, "max": None, "mean": None} and empty["rows"] == 0


def test_scatter_response_validates_against_the_strict_model(loaded):
    body = get(loaded, "scatter", item_x="I1", item_y="I2", period="202003")
    model = Scatter.model_validate(body)
    assert set(body) == {"version_id", "dataset", "item_x", "item_y", "period", "points"}
    assert [(p.lei_code, p.x, p.y) for p in model.points] == [(LEIS[0], 12.5, 1.0), (LEIS[1], 20.0, 2.0), (LEIS[2], 31.5, 4.0)]
    assert all(set(p) == {"lei_code", "x", "y"} for p in body["points"])
    with pytest.raises(ValidationError):
        Scatter.model_validate({**body, "points": [{**body["points"][0], "country": "DE"}]})
    with_null = get(loaded, "scatter", item_x="I3", item_y="I1", period="202003")        # an empty source amount is a null coordinate
    assert Scatter.model_validate(with_null).points[0].x is None


def test_the_typed_responses_equal_what_the_service_returns_today(loaded):
    """No behaviour change: the models only describe the dictionaries the service already builds (same keys, same values)."""
    db, version = loaded
    assert get(loaded, "profile") == svc.profile(version, "tr_cre", db.schema)
    assert get(loaded, "histogram", item="I1", period="202003", bins=4) == svc.histogram(version, "tr_cre", "I1", "202003", db.schema, 4)
    assert get(loaded, "scatter", item_x="I1", item_y="I2", period="202003") == svc.scatter(version, "tr_cre", "I1", "I2", "202003", db.schema)

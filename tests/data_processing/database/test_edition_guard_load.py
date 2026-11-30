"""DAT-01: the importer refuses foreign data before any write (real allowlist config/editions.yaml)."""
from pathlib import Path

import pytest
from app.modules.eba_ingest import ingest
from app.modules.eba_ingest.application.load_service import enqueue_load, run_load
from app.modules.eba_ingest.application.upload_service import Reload, enqueue_import
from app.modules.eba_ingest.domain import (
    ForeignVersionSupersede,
    JurisdictionMismatch,
    UnknownEdition,
)
from openpyxl import Workbook

OTH = "LEI_Code,NSA,Period,Item,Label,Assets_FV,Amount,Fin_end_year,N_quarters,Footnote\n"
LEI = "AAAAAAAAAAAAAAAAAAAA"
REAL_ALLOWLIST = Path(__file__).resolve().parents[3] / "config" / "editions.yaml"


@pytest.fixture(autouse=True)
def real_allowlist(monkeypatch):
    monkeypatch.setenv("EBA_EDITIONS_FILE", str(REAL_ALLOWLIST))
    monkeypatch.delenv("EBA_JURISDICTION", raising=False)


def _files(db, tag="a", amount=10):
    oth = db.dir / f"tr_oth_{tag}.csv"
    oth.write_text(OTH + f"{LEI},DE,202003,O1,Oth item,0,{amount},2020,4,\n", encoding="utf-8")
    sdd = db.dir / f"SDD_{tag}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["Item", "Label", "Category", "Dataset"])
    ws.append(["O1", "Oth item", "CAPITAL", "tr_oth"])
    ws.append([f"Z{tag}", f"unused {tag}", "CAPITAL", "tr_oth"])          # a distinct file per tag (same sha256 = duplicate)
    wb.save(sdd)
    return [str(oth), str(sdd)]


def _count(db, table):
    db.cur.execute(f"SELECT count(*) FROM {table}")
    return db.cur.fetchone()[0]


def _stage(db, paths, edition):
    report = ingest(paths, db.storage, user_id=1, edition_label=edition, schema=db.schema)
    db.cur.execute("UPDATE import_batch SET status='validated' WHERE import_id=%s", (report.import_id,))
    return report.import_id


def _nothing_was_written(db):
    return _count(db, "import_batch") == 0 and _count(db, "source_file") == 0 and not any(Path(db.storage).rglob("*.csv"))


@pytest.mark.parametrize("label", ["2099", "BNM2", "../../config/auth", "eu", "2020 "])
def test_an_unknown_edition_label_is_refused_before_a_file_is_stored(db, label):
    for call in (lambda: enqueue_import(_files(db), db.storage, user_id=1, edition_label=label, schema=db.schema),
                 lambda: ingest(_files(db, "b"), db.storage, user_id=1, edition_label=label, schema=db.schema)):
        with pytest.raises(UnknownEdition) as raised:
            call()
        assert raised.value.kind == "unknown-edition" and raised.value.status == 422
    assert _nothing_was_written(db)


def test_an_eba_edition_is_refused_in_a_bnm_database_and_the_reverse(db, monkeypatch):
    monkeypatch.setenv("EBA_JURISDICTION", "bnm")
    with pytest.raises(JurisdictionMismatch) as raised:
        enqueue_import(_files(db), db.storage, user_id=1, edition_label="2021", schema=db.schema)
    assert raised.value.kind == "jurisdiction-mismatch" and raised.value.status == 409 and "EBA_JURISDICTION=bnm" in str(raised.value)
    assert _nothing_was_written(db)
    monkeypatch.setenv("EBA_JURISDICTION", "eu")                       # the default
    with pytest.raises(JurisdictionMismatch):
        ingest(_files(db, "c"), db.storage, user_id=1, edition_label="BNM", schema=db.schema)
    assert _nothing_was_written(db)


def test_a_bnm_edition_is_accepted_in_a_bnm_database(db, monkeypatch):
    monkeypatch.setenv("EBA_JURISDICTION", "bnm")
    import_id = _stage(db, _files(db), "BNM")
    run_load(import_id, db.schema)
    assert _count(db, "dataset_version") == 1


def test_a_load_without_edition_or_with_a_foreign_one_writes_nothing(db, monkeypatch):
    no_label = _stage(db, _files(db, "d"), None)                            # staging without a label is allowed
    with pytest.raises(UnknownEdition):
        enqueue_load(no_label, db.schema)
    with pytest.raises(UnknownEdition):
        run_load(no_label, db.schema)
    foreign = _stage(db, _files(db, "e", 11), "2020S")
    db.cur.execute("UPDATE import_batch SET edition_label='BNM' WHERE import_id=%s", (foreign,))          # a label of the other jurisdiction
    for call in (lambda: enqueue_load(foreign, db.schema), lambda: run_load(foreign, db.schema)):
        with pytest.raises(JurisdictionMismatch):
            call()
    for table in ("dataset_version", "fact_oth", "decision_log"):
        assert _count(db, table) == 0 or table == "decision_log"
    db.cur.execute("SELECT status FROM import_batch WHERE import_id=%s", (foreign,))
    assert db.cur.fetchone()[0] == "failed"                                 # the importer's usual mark for a refused load (retryable); never 'loading'/'loaded'
    db.cur.execute("SELECT count(*) FROM decision_log WHERE step='load_request'")
    assert db.cur.fetchone()[0] == 0


def test_a_load_never_deactivates_a_version_of_another_jurisdiction(db, monkeypatch):
    first = _stage(db, _files(db, "f", 10), "2020S")
    run_load(first, db.schema)
    db.cur.execute("UPDATE import_batch SET edition_label='BNM' WHERE import_id=%s", (first,))          # legacy/foreign data in the same quarter
    second = _stage(db, _files(db, "g", 12), "2020A")
    with pytest.raises(ForeignVersionSupersede) as raised:
        run_load(second, db.schema)
    assert raised.value.kind == "foreign-version-supersede" and raised.value.status == 409
    db.cur.execute("SELECT import_id, is_active FROM dataset_version")
    assert db.cur.fetchall() == [(first, True)]                              # the existing version is still the active one


def test_a_new_edition_of_the_same_jurisdiction_still_supersedes_and_a_reload_keeps_working(db):
    first = _stage(db, _files(db, "h", 10), "2020S")
    run_load(first, db.schema)
    paths = _files(db, "i", 12)
    second = _stage(db, paths, "2020A")
    run_load(second, db.schema)                                             # same family: the newer edition replaces the quarter (as before)
    db.cur.execute("SELECT import_id FROM dataset_version WHERE is_active")
    assert [r[0] for r in db.cur.fetchall()] == [second]
    again = ingest(paths, db.storage, user_id=1, edition_label="2020A", schema=db.schema, reload=Reload("2020A", "importer fix"))
    db.cur.execute("UPDATE import_batch SET status='validated' WHERE import_id=%s", (again.import_id,))
    run_load(again.import_id, db.schema)                                    # the scoped reload (the only way to replace the same edition) works
    db.cur.execute("SELECT import_id FROM dataset_version WHERE is_active")
    assert [r[0] for r in db.cur.fetchall()] == [again.import_id]

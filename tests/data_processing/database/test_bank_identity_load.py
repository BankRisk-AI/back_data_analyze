"""AUD-5: bank identity and metadata rules in the load, independent of the import order."""
import itertools

import pytest
from app.modules.eba_ingest import ingest
from app.modules.eba_ingest.application.load_service import LoadError, run_load
from app.modules.eba_ingest.application.upload_service import Reload
from openpyxl import Workbook

OTH = "LEI_Code,NSA,Period,Item,Label,Assets_FV,Amount,Fin_end_year,N_quarters,Footnote\n"
X, Y, Z, W = ("A" * 20, "B" * 20, "C" * 20, "D" * 20)   # not X...X: that is the aggregate bucket


def _book(path, rows, sheet=None):
    wb = Workbook()
    ws = wb.active
    if sheet:
        ws.title = sheet
    for row in rows:
        ws.append(row)
    wb.save(path)


def _edition(db, tag, facts, metadata=None):
    """Files of one edition: facts = [(lei, period, amount)], metadata = [(lei, name, country, finrep, previous)]."""
    folder = db.dir / tag
    folder.mkdir(exist_ok=True)
    oth = folder / "tr_oth.csv"
    oth.write_text(OTH + "".join(f"{lei},DE,{period},O1,Oth item,0,{amount},2020,4,\n" for lei, period, amount in facts),
                   encoding="utf-8")
    sdd = folder / "SDD.xlsx"
    _book(sdd, [["Item", "Label", "Category", "Dataset"], ["O1", "Oth item", "CAPITAL", "tr_oth"],
               [f"U{tag}", f"unused {tag}", "CAPITAL", "tr_oth"]])
    paths = [str(oth), str(sdd)]
    if metadata:
        meta = folder / "TR_Metadata.xlsx"
        _book(meta, [["title"], ["LEI_Code", "Name", "Country", "Finrep", "LEI_Code_2019"],
                     *[[lei, name, country, finrep, previous] for lei, name, country, finrep, previous in metadata]],
              "Bank list")
        paths.append(str(meta))
    return tag, paths


def _load(db, edition, reload=False):
    tag, paths = edition
    report = ingest(paths, db.storage, user_id=1, edition_label=tag, schema=db.schema,
                    reload=Reload(tag, "test") if reload else None)
    db.cur.execute("UPDATE import_batch SET status='validated' WHERE import_id=%s", (report.import_id,))
    run_load(report.import_id, db.schema)
    return report.import_id


def _banks(db):
    db.cur.execute("""SELECT btrim(lei), name, country_code, finrep_reported,
                             ARRAY(SELECT btrim(p) FROM unnest(previous_leis) p ORDER BY 1), metadata_edition
                      FROM bank ORDER BY btrim(lei)""")
    return db.cur.fetchall()


def _facts(db):
    db.cur.execute("""SELECT btrim(b.lei), to_char(v.period_end,'YYYYMM'), f.amount FROM fact_oth f
                      JOIN bank b USING (bank_id) JOIN dataset_version v USING (version_id) WHERE v.is_active ORDER BY 1,2,3""")
    return db.cur.fetchall()


def _reset(db):
    db.admin.execute("TRUNCATE fact_oth, dataset_version, import_batch, source_file, decision_log, job, bank, "
                   "indicator_code_map, indicator RESTART IDENTITY CASCADE")


def _editions(db):
    """Three editions with disjoint periods. X is replaced by Y (history); Z only appears in the oldest facts."""
    return {
        "2015": _edition(db, "2015", [(X, "201512", 1), (Z, "201512", 5)],
                         [(X, "Bank X 2015", "DE", "Yes", ""), (Z, "Bank Z", "DE", "No", "")]),
        "2020S": _edition(db, "2020S", [(X, "202003", 2), (Y, "202003", 3)],
                          [(X, "Bank X 2020", "DE", "Yes", ""), (Y, "Bank Y 2020", "AT", "Yes", X)]),
        "2025": _edition(db, "2025", [(Y, "202503", 4)], [(Y, "Bank Y 2025", "FR", "No", X)]),
    }


def test_any_import_order_gives_identical_banks_and_facts(db):
    editions = _editions(db)
    results = []
    for order in itertools.permutations(editions):
        _reset(db)
        for tag in order:
            _load(db, editions[tag])
        results.append((_banks(db), _facts(db)))
    assert all(result == results[0] for result in results)
    banks, facts = results[0]
    assert [b[0] for b in banks] == [X, Y, Z]
    assert dict((b[0], b[1]) for b in banks)[Y] == "Bank Y 2025"            # newest edition decides
    assert dict((b[0], b[2]) for b in banks)[Y] == "FR"
    assert (X, "202003", 2.0) in facts and (Y, "202003", 3.0) in facts      # exact LEI wins over the history of Y


def test_an_older_edition_loaded_after_a_newer_one_rewrites_no_bank(db):
    """The PROD-1 failure: a stale bank table plus the metadata of an older edition."""
    editions = _editions(db)
    _load(db, editions["2025"])
    _load(db, editions["2020S"])
    banks = {b[0]: b for b in _banks(db)}
    assert banks[Y][1:4] == ("Bank Y 2025", "FR", False) and banks[Y][5] == "2025"
    assert banks[X][1] == "Bank X 2020"           # X only had the older edition: filled, not rewritten
    assert (X, "202003", 2.0) in _facts(db)       # not reassigned to Y through the history


def test_a_reload_leaves_every_other_bank_version_and_fact_untouched(db):
    editions = _editions(db)
    for tag in ("2015", "2020S", "2025"):
        _load(db, editions[tag])
    db.cur.execute("SELECT version_id, year, quarter, import_id, is_active FROM dataset_version ORDER BY 1")
    versions = db.cur.fetchall()
    banks, facts = _banks(db), _facts(db)
    _load(db, editions["2020S"], reload=True)
    assert _banks(db) == banks and _facts(db) == facts
    db.cur.execute("SELECT version_id, year, quarter, import_id, is_active FROM dataset_version "
                   "WHERE import_id NOT IN (SELECT import_id FROM import_batch WHERE edition_label='2020S') ORDER BY 1")
    assert db.cur.fetchall() == [v for v in versions if v[3] != versions[1][3]]


def test_a_lei_in_the_history_of_one_bank_of_the_same_edition_belongs_to_that_bank(db):
    _load(db, _edition(db, "2020S", [(W, "202003", 7)], [(Y, "Bank Y", "AT", "Yes", W)]))
    assert _facts(db) == [(Y, "202003", 7.0)]
    assert [b[0] for b in _banks(db)] == [Y]


def test_history_declared_in_another_edition_does_not_move_facts_in_any_order(db):
    """The edition of the facts does not mention W: W is its own bank, whichever edition was loaded first."""
    old = _edition(db, "2015", [(W, "201512", 7)], None)
    new = _edition(db, "2025", [(Y, "202503", 8)], [(Y, "Bank Y", "AT", "Yes", W)])
    results = []
    for order in ((old, new), (new, old)):
        _reset(db)
        for edition in order:
            _load(db, edition)
        results.append((_banks(db), _facts(db)))
    assert results[0] == results[1]
    assert (W, "201512", 7.0) in results[0][1]


def test_a_lei_in_the_history_of_two_banks_of_the_edition_refuses_the_load_and_logs_it(db):
    edition = _edition(db, "2020S", [(W, "202003", 7)], [(Y, "Bank Y", "AT", "Yes", W), (Z, "Bank Z", "AT", "Yes", W)])
    with pytest.raises(LoadError, match="ambiguous-bank-identity"):
        _load(db, edition)
    assert _facts(db) == []
    db.cur.execute("SELECT detail FROM decision_log WHERE step='bank_identity_refused'")
    assert db.cur.fetchone()[0]["ambiguous"] == {W: sorted([Y, Z])}

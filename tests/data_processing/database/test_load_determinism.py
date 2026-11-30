"""AUD-3: deterministic duplicates, per-file owner exclusions."""
import random

import pytest
from app.core.data_decisions import DataDecision
from app.modules.eba_ingest import ingest
from app.modules.eba_ingest.application.load_service import LoadError, run_load
from openpyxl import Workbook

LEI = "AAAAAAAAAAAAAAAAAAAA"
CRE_HEADER = "LEI_Code,NSA,Period,Item,Label,Portfolio,Country,Country_rank,Exposure,Status,Perf_Status,NACE_codes,Amount,Footnote\n"
OTH_HEADER = "LEI_Code,NSA,Period,Item,Label,Assets_FV,Amount,Fin_end_year,N_quarters,Footnote\n"
DIMS = {"portfolio": "1", "country": "0", "country_rank": "0", "exposure": "0", "status": "0",
        "perf_status": "0", "nace_codes": "0"}


def _sdd(path):
    wb = Workbook()
    ws = wb.active
    ws.append(["Item", "Label", "Category", "Dataset"])
    ws.append(["C1", "Cre item", "CAPITAL", "tr_cre"])
    ws.append(["O1", "Oth item", "CAPITAL", "tr_oth"])
    wb.save(path)


def _cre_row(amount, footnote="", item="C1"):
    return f"{LEI},DE,201912,{item},Cre item,1,0,0,0,0,0,0,{amount},{footnote}"


def _import(db, files: dict[str, str], edition="2020S"):
    paths = []
    for name, text in files.items():
        path = db.dir / name
        path.write_text(text, encoding="utf-8")
        paths.append(str(path))
    sdd = db.dir / "SDD.xlsx"
    _sdd(sdd)
    report = ingest([*paths, str(sdd)], db.storage, user_id=1, edition_label=edition, schema=db.schema)
    db.cur.execute("UPDATE import_batch SET status='validated' WHERE import_id=%s", (report.import_id,))
    return report


def _facts(db, table):
    db.cur.execute(f"SELECT to_jsonb(f) - 'version_id' - 'fact_id' FROM {table} f ORDER BY 1::text")
    return [row[0] for row in db.cur.fetchall()]


def _decision(item="C1", **dims):
    return DataDecision(id="t-excl", edition="2020S", file_type="tr_cre", lei=LEI, period="201912", item=item,
                        dimensions={**DIMS, **dims}, action="exclude", amount=None, reason="t", source="t",
                        decided_by="t", decided_on="2026-01-01")


def _patch_decisions(monkeypatch, decisions):
    for target in ("app.modules.eba_ingest.application.load_executor.load_data_decisions",
                   "app.core.preflight.load_data_decisions"):
        monkeypatch.setattr(target, lambda: decisions)


def test_same_input_in_any_row_order_gives_identical_facts(db):
    rows = [_cre_row(10, "a", "C1"), _cre_row(10, "b", "C1"), _cre_row(10, "", "C1"), _cre_row(5, "x", "C1").replace("C1", "C2")]
    runs = []
    for seed in (1, 2, 3):
        shuffled = rows[:]
        random.Random(seed).shuffle(shuffled)
        report = _import(db, {"tr_cre.csv": CRE_HEADER + "\n".join(shuffled) + "\n"})
        run_load(report.import_id, db.schema)
        runs.append(_facts(db, "fact_cre"))
        db.admin.execute("TRUNCATE fact_cre, dataset_version, import_batch, source_file, decision_log, job CASCADE")
    assert runs[0] == runs[1] == runs[2] and len(runs[0]) == 2          # equal-amount copies collapse to one


def test_conflicting_cre_amounts_are_refused_not_picked(db):
    report = _import(db, {"tr_cre.csv": CRE_HEADER + _cre_row(10) + "\n" + _cre_row(11) + "\n"})
    with pytest.raises(LoadError, match="duplicate-facts: fact_cre"):
        run_load(report.import_id, db.schema)
    assert _facts(db, "fact_cre") == []


def test_owner_exclusion_applies_to_its_own_file_even_if_it_is_not_the_last(db, monkeypatch):
    _patch_decisions(monkeypatch, [_decision()])
    oth = OTH_HEADER + f"{LEI},DE,201912,O1,Oth item,0,7,2019,4,\n"
    cre = CRE_HEADER + _cre_row(10) + "\n" + _cre_row(11) + "\n" + _cre_row(3, item="C2") + "\n"
    # tr_cre first, tr_oth (no exclusions of its own) last: the old loop applied the last file's exclusions to both
    report = _import(db, {"tr_cre_2020.csv": cre, "tr_oth_2020.csv": oth})
    run_load(report.import_id, db.schema)
    db.cur.execute("SELECT i.std_code, f.amount FROM fact_cre f JOIN indicator i USING (indicator_id) ORDER BY 1")
    assert db.cur.fetchall() == [("C2", 3.0)]                           # both conflicting copies of C1 excluded
    assert len(_facts(db, "fact_oth")) == 1                              # the other file is untouched


def test_exclusion_of_one_file_does_not_remove_rows_of_another_file(db, monkeypatch):
    _patch_decisions(monkeypatch, [_decision()])
    cre_a = CRE_HEADER + _cre_row(10) + "\n" + _cre_row(11) + "\n"
    cre_b = CRE_HEADER + _cre_row(20, item="C2") + "\n"
    report = _import(db, {"tr_cre_2020_a.csv": cre_a, "tr_cre_2020_b.csv": cre_b})
    run_load(report.import_id, db.schema)
    db.cur.execute("SELECT i.std_code, f.amount FROM fact_cre f JOIN indicator i USING (indicator_id) ORDER BY 1")
    assert db.cur.fetchall() == [("C2", 20.0)]


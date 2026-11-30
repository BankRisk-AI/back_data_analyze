"""Reload of an edition (`--replace-loaded`): scoped, audited, one active version per period, same banks and facts."""
import pytest
import yaml
from app.core.panel import compute_panel
from app.modules.eba_ingest import ingest
from app.modules.eba_ingest.application.load_service import LoadError, run_load
from app.modules.eba_ingest.application.upload_service import Reload
from app.modules.eba_ingest.domain import DuplicateFile, IngestError
from openpyxl import Workbook
from scripts.data import import_data

OTH = "LEI_Code,NSA,Period,Item,Label,Assets_FV,Amount,Fin_end_year,N_quarters,Footnote\n"
CRE = "LEI_Code,NSA,Period,Item,Label,Portfolio,Country,Country_rank,Exposure,Status,Perf_Status,NACE_codes,Amount,Footnote\n"
LEI_A, LEI_B = "AAAAAAAAAAAAAAAAAAAA", "BBBBBBBBBBBBBBBBBBBB"


def _files(db, tag="a", oth_amount=10):
    """The files of one edition (an SDD, one tr_oth and one tr_cre) written once and reused."""
    oth = db.dir / f"tr_oth_{tag}.csv"
    oth.write_text(OTH + "".join(f"{lei},DE,{p},O1,Oth item,0,{oth_amount + i},2020,4,\n"
                                 for i, (lei, p) in enumerate([(LEI_A, "201912"), (LEI_B, "201912"), (LEI_A, "202003")])),
                   encoding="utf-8")
    cre = db.dir / f"tr_cre_{tag}.csv"
    cre.write_text(CRE + f"{LEI_A},DE,201912,C1,Cre item,1,0,0,0,0,0,0,{oth_amount - 5},\n"
                   f"{LEI_B},DE,202003,C1,Cre item,1,0,0,0,0,0,0,{oth_amount - 4},\n", encoding="utf-8")
    sdd = db.dir / f"SDD_{tag}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["Item", "Label", "Category", "Dataset"])
    ws.append(["O1", "Oth item", "CAPITAL", "tr_oth"])
    ws.append(["C1", "Cre item", "CAPITAL", "tr_cre"])
    ws.append([f"Z{tag}", f"unused {tag}", "CAPITAL", "tr_oth"])
    wb.save(sdd)
    return [str(oth), str(cre), str(sdd)]


def _load(db, paths, edition="T1", reload=None):
    report = ingest(paths, db.storage, user_id=1, edition_label=edition, schema=db.schema, reload=reload)
    db.cur.execute("UPDATE import_batch SET status='validated' WHERE import_id=%s", (report.import_id,))
    run_load(report.import_id, db.schema)
    return report.import_id


def _one(db, sql, params=()):
    db.cur.execute(sql, params)
    return db.cur.fetchall()


def _active_facts(db):
    out = {}
    for table in ("fact_oth", "fact_cre", "fact_mrk", "fact_sov"):
        out[table] = sorted(r[0] for r in _one(db, f"""SELECT (to_jsonb(f) - 'version_id' - 'bank_id' - 'indicator_id' ||
            jsonb_build_object('lei', b.lei, 'item', i.std_code, 'period', to_char(v.period_end,'YYYYMM')))::text
            FROM {table} f JOIN bank b USING (bank_id) JOIN indicator i USING (indicator_id)
            JOIN dataset_version v USING (version_id) WHERE v.is_active"""))
    return out


def _reload(db, paths, reason="importer fix"):
    return _load(db, paths, "T1", Reload("T1", reason))


def test_reload_leaves_exactly_one_active_version_per_period_and_a_panel_without_duplicates(db, tmp_path):
    paths = _files(db)
    first = _load(db, paths)
    old = [r[0] for r in _one(db, "SELECT version_id FROM dataset_version WHERE is_active ORDER BY period_end")]
    second = _reload(db, paths)
    active = _one(db, "SELECT period_end, import_id FROM dataset_version WHERE is_active ORDER BY period_end")
    assert len(active) == 2 and [a[1] for a in active] == [second, second]                  # one per period, all new
    assert _one(db, "SELECT count(*) FROM (SELECT period_end FROM dataset_version WHERE is_active GROUP BY 1 HAVING count(*)>1) d") == [(0,)]
    assert _one(db, "SELECT count(*) FROM dataset_version WHERE import_id=%s AND is_active", (first,)) == [(0,)]
    assert _one(db, "SELECT count(*) FROM dataset_version WHERE version_id = ANY(%s) AND is_active", (old,)) == [(0,)]
    dims, cfg = tmp_path / "dimensions", tmp_path / "config"
    dims.mkdir()
    cfg.mkdir()
    (cfg / "panel.yaml").write_text('loan_series_break: "2020-06-30"\nnpl_series_break: "2020-06-30"\n')
    (dims / "T1.yaml").write_text(yaml.safe_dump({"status": "decoded", "dimensions": {"Perf_status": {
        "0": {"label": "No breakdown by Perf_status"}, "2": {"label": "Non Performing"}}}}))
    build = compute_panel(db.cur, dims, cfg)
    keys = [(r["bank_id"], r["version_id"]) for r in build.rows]
    assert len(keys) == len(set(keys)) and len(keys) == 4                                    # 2 banks x 2 periods, no duplicates
    assert set(build.provenance["active_version_ids"]) == {v for v, in _one(db, "SELECT version_id FROM dataset_version WHERE is_active")}


def test_reload_creates_no_bank_and_keeps_every_bank_id(db):
    paths = _files(db)
    _load(db, paths)
    before = _one(db, "SELECT lei, bank_id FROM bank ORDER BY lei")
    _reload(db, paths)
    assert _one(db, "SELECT lei, bank_id FROM bank ORDER BY lei") == before and len(before) == 2


def test_facts_after_a_reload_equal_a_fresh_import_of_the_same_files(db):
    paths = _files(db)
    _load(db, paths)
    _reload(db, paths)
    reloaded = _active_facts(db)
    db.admin.execute("TRUNCATE fact_oth, fact_cre, fact_mrk, fact_sov, dataset_version, import_batch, source_file, "
                   "decision_log, job, bank, indicator, indicator_code_map CASCADE")
    _load(db, paths)
    assert _active_facts(db) == reloaded and len(reloaded["fact_oth"]) == 3 and len(reloaded["fact_cre"]) == 2


def test_one_audit_entry_per_reload_with_edition_user_reason_hashes_and_version_ids(db):
    paths = _files(db)
    first = _load(db, paths)
    old = sorted(v for v, in _one(db, "SELECT version_id FROM dataset_version WHERE import_id=%s", (first,)))
    assert _one(db, "SELECT count(*) FROM audit_log WHERE action='reload_edition'") == [(0,)]   # a plain load writes none
    second = _reload(db, paths, "  BNG duplicate fix  ")
    rows = _one(db, "SELECT user_id, entity, entity_id, detail FROM audit_log WHERE action='reload_edition'")
    assert len(rows) == 1
    user_id, entity, entity_id, detail = rows[0]
    new = sorted(v for v, in _one(db, "SELECT version_id FROM dataset_version WHERE import_id=%s", (second,)))
    assert (user_id, entity, entity_id) == (1, "import_batch", str(second))
    assert detail["edition"] == "T1" and detail["user_id"] == 1 and detail["reason"] == "BNG duplicate fix"
    assert detail["replaces_import"] == first and detail["old_version_ids"] == old and detail["new_version_ids"] == new
    assert set(detail["file_sha256"]) == {"tr_oth_a.csv", "tr_cre_a.csv", "SDD_a.xlsx"}
    assert all(len(h) == 64 for h in detail["file_sha256"].values())


def test_a_loaded_file_is_refused_by_default_and_a_reload_needs_reason_edition_and_the_same_files(db):
    paths = _files(db)
    _load(db, paths)
    with pytest.raises(DuplicateFile, match="already loaded"):                              # default stays strict
        ingest(paths, db.storage, user_id=1, edition_label="T1", schema=db.schema)
    with pytest.raises(IngestError, match="reason"):
        ingest(paths, db.storage, user_id=1, edition_label="T1", schema=db.schema, reload=Reload("T1", "  "))
    with pytest.raises(IngestError, match="names its edition"):                             # label must match
        ingest(paths, db.storage, user_id=1, edition_label="T2", schema=db.schema, reload=Reload("T1", "x"))
    with pytest.raises(IngestError, match="names its edition"):
        ingest(paths, db.storage, user_id=1, schema=db.schema, reload=Reload("T1", "x"))
    changed = _files(db, "b", oth_amount=99)                                                # other files: not a reload
    with pytest.raises(DuplicateFile, match="files differ"):
        ingest(changed, db.storage, user_id=1, edition_label="T1", schema=db.schema, reload=Reload("T1", "x"))
    with pytest.raises(DuplicateFile, match="files differ"):                                 # a subset of the files
        ingest(paths[:2], db.storage, user_id=1, edition_label="T1", schema=db.schema, reload=Reload("T1", "x"))
    with pytest.raises(IngestError, match="no loaded import"):
        ingest(paths, db.storage, user_id=1, edition_label="T9", schema=db.schema, reload=Reload("T9", "x"))
    assert _one(db, "SELECT count(*) FROM import_batch") == [(1,)]                           # nothing was registered


def test_reload_of_a_file_loaded_in_another_edition_is_refused(db):
    a = _files(db, "a")
    _load(db, a)
    other = _files(db, "c", oth_amount=50)
    _load(db, other, "T2")                                                                   # another edition, own files
    mixed = [other[0], other[1], a[2]]                                                       # edition T1 never had these
    with pytest.raises(DuplicateFile):
        ingest(mixed, db.storage, user_id=1, edition_label="T1", schema=db.schema, reload=Reload("T1", "x"))


def test_reload_never_supersedes_a_version_of_another_import(db):
    a = _files(db, "a")
    _load(db, a)
    b = _files(db, "d", oth_amount=70)
    _load(db, b, "T2")                                                                       # T2 now owns the same periods
    with pytest.raises(LoadError, match="would supersede"):
        _reload(db, a)
    assert _one(db, "SELECT count(*) FROM dataset_version WHERE is_active") == [(2,)]
    assert _one(db, "SELECT count(*) FROM audit_log WHERE action='reload_edition'") == [(0,)]


def test_cli_refuses_replace_loaded_without_reason_and_a_reason_without_replace_loaded(capsys):
    for argv in (["edition", "x", "--edition", "T1", "--replace-loaded", "--target", "test"],
                 ["edition", "x", "--edition", "T1", "--replace-loaded", "--reason", "  ", "--target", "test"],
                 ["edition", "x", "--edition", "T1", "--reason", "why", "--target", "test"]):
        with pytest.raises(SystemExit) as exit_info:
            import_data.main(argv)
        assert exit_info.value.code == 2
    assert "--reason" in capsys.readouterr().err

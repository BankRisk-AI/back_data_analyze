"""AUD-5: bank identity on real files, reduced. Three editions of the prepared EBA files (2016 without metadata, 2020S,
2025), only the banks with an LEI change (every LEI that is, or is the history of, a metadata row with a history) plus a
fixed random sample, a bounded number of rows per bank and file. Chronological, reversed and shuffled import give the
same bank table and the same facts (compared by LEI)."""
import csv
import os
import random
from pathlib import Path

import pytest
from app.modules.eba_ingest import ingest
from app.modules.eba_ingest.application.load_service import _metadata, run_load

ROOT = Path(__file__).resolve().parents[3]
RAW = Path(os.getenv("EBA_REAL_DIR") or str(ROOT / "eba_prepared"))
EDITIONS = ("2016", "2020S", "2025")
ROWS_PER_BANK_AND_FILE = 150
pytestmark = [pytest.mark.slow, pytest.mark.data_processing,
              pytest.mark.skipif(not all((RAW / e).is_dir() for e in EDITIONS), reason="prepared EBA editions not found")]


def _subset_leis() -> set[str]:
    """Every LEI involved in an LEI change in the metadata of any edition, plus a fixed sample of the others."""
    changed, others = set(), set()
    for directory in sorted(RAW.iterdir()):
        metadata = directory / "TR_Metadata.xlsx"
        if not metadata.exists():
            continue
        for lei, _name, _country, _finrep, previous in _metadata(str(metadata)):
            (changed.update([lei, *previous]) if previous else others.add(lei))
    return changed | set(random.Random(7).sample(sorted(others - changed), 15))


def _cut(source: Path, target: Path, leis: set[str]) -> None:
    """The rows of the subset banks, at most ROWS_PER_BANK_AND_FILE per bank, header and encoding kept."""
    kept: dict[str, int] = {}
    with open(source, newline="", encoding="cp1252", errors="replace") as src, \
            open(target, "w", newline="", encoding="cp1252", errors="replace") as out:
        reader, writer = csv.reader(src), csv.writer(out)
        header = next(reader)
        writer.writerow(header)
        column = next(i for i, h in enumerate(header) if h.strip().lower() == "lei_code")
        for row in reader:
            lei = row[column].strip() if column < len(row) else ""
            if lei in leis and kept.get(lei, 0) < ROWS_PER_BANK_AND_FILE:
                kept[lei] = kept.get(lei, 0) + 1
                writer.writerow(row)


@pytest.fixture(scope="module")
def reduced(tmp_path_factory):
    leis = _subset_leis()
    base = tmp_path_factory.mktemp("reduced")
    out = {}
    for edition in EDITIONS:
        folder = base / edition
        folder.mkdir()
        paths = []
        for source in sorted((RAW / edition).iterdir()):
            if source.suffix.lower() == ".csv":
                _cut(source, folder / source.name, leis)
                paths.append(str(folder / source.name))
            else:
                (folder / source.name).write_bytes(source.read_bytes())
                paths.append(str(folder / source.name))
        out[edition] = paths
    return out


def _load_all(db, reduced, order):
    for edition in order:
        report = ingest(reduced[edition], db.storage, user_id=1, edition_label=edition, schema=db.schema)
        db.cur.execute("UPDATE import_batch SET status='validated' WHERE import_id=%s", (report.import_id,))
        run_load(report.import_id, db.schema)


def _state(db):
    db.cur.execute("""SELECT btrim(lei), name, country_code, finrep_reported,
                             ARRAY(SELECT btrim(p) FROM unnest(previous_leis) p ORDER BY 1), metadata_edition
                      FROM bank ORDER BY btrim(lei)""")
    banks = db.cur.fetchall()
    facts = {}
    for table in ("oth", "cre", "mrk", "sov"):
        db.cur.execute(f"""SELECT btrim(b.lei), to_char(v.period_end,'YYYYMM'), count(*), round(sum(f.amount::numeric), 4)
                           FROM fact_{table} f JOIN bank b USING (bank_id) JOIN dataset_version v USING (version_id)
                           WHERE v.is_active GROUP BY 1,2 ORDER BY 1,2""")
        facts[table] = db.cur.fetchall()
    return banks, facts


def _reset(db):
    db.admin.execute("TRUNCATE fact_oth, fact_cre, fact_mrk, fact_sov, dataset_version, import_batch, source_file, "
                   "decision_log, job, bank, indicator_code_map, indicator RESTART IDENTITY CASCADE")


def test_chronological_reversed_and_shuffled_import_give_the_same_banks_and_facts(db, reduced, monkeypatch):
    for target in ("app.modules.eba_ingest.application.load_executor.load_data_decisions", "app.core.preflight.load_data_decisions"):
        monkeypatch.setattr(target, lambda: [])       # the BNG owner exclusion needs rows the reduced files do not keep
    orders = [EDITIONS, tuple(reversed(EDITIONS)), ("2020S", "2025", "2016")]
    states = []
    for order in orders:
        _reset(db)
        _load_all(db, reduced, order)
        states.append(_state(db))
    assert states[0][0] and any(states[0][1].values())
    assert states[1] == states[0] and states[2] == states[0]

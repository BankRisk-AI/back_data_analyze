# AUD-5: bank identity, importer fix, rebuild from raw

Date: 2026-11-28. `eba` (the restored, verified PROD-1 state) was only read (read-only sessions); `eba_failed_reload_20261128`
only read; all writes and tests on `eba_test`; `eba_prepared` read-only. Scratch scripts outside the repository.

## 1. Identity audit on `eba`

Method: every non-aggregate row of the 12 raw editions (12,622,168 rows; the Excel-mangled LEI `9.598E+19` repaired as
the reader does) was matched to its fact in `eba` by edition, quarter, item (through `indicator_code_map`), all dimensions
and amount; the LEI of the source row was compared with `bank.lei` (exact) and `bank.previous_leis` of the assigned bank.

| Edition | rows | exact LEI | assigned to the bank of another LEI (history) | any other mismatch | not loaded |
|---|---:|---:|---:|---:|---:|
| 2015 | 1,314,476 | 1,314,476 | 0 | 0 | 0 |
| 2016 | 377,434 | 377,434 | 0 | 0 | 0 |
| 2017 | 378,632 | 377,674 | 958 | 0 | 0 |
| 2018 | 867,394 | 862,181 | 5,213 | 0 | 0 |
| 2019 | 1,739,326 | 1,718,124 | 21,202 | 0 | 0 |
| 2020A | 1,035,128 | 1,015,580 | 19,548 | 0 | 0 |
| 2020S | 944,207 | 932,027 | 12,178 | 0 | 2 |
| 2021 | 1,288,265 | 1,280,566 | 7,699 | 0 | 0 |
| 2022 | 1,190,033 | 1,175,679 | 14,354 | 0 | 0 |
| 2023 | 1,140,062 | 1,134,100 | 5,962 | 0 | 0 |
| 2024 | 1,153,072 | 1,140,460 | 12,612 | 0 | 0 |
| 2025 | 1,194,139 | 1,187,669 | 6,470 | 0 | 0 |
| **all** | 12,622,168 | 12,515,970 (99.16 %) | **106,196 (0.84 %)** | 0 | 2 |

By table (rows / exact / history / not loaded): `fact_oth` 748,029 / 741,206 / 6,823 / 0; `fact_cre` 5,709,482 /
5,672,331 / 37,149 / 2; `fact_mrk` 222,258 / 220,422 / 1,836 / 0; `fact_sov` 5,942,399 / 5,882,011 / 60,388 / 0.
The 2 rows not loaded are the BNG owner exclusions of 2020S (AUD-3). Equal-amount duplicates collapse onto their kept copy
and count as matched. The signature match can hide a mismatch only when two banks have identical rows; the history
count is therefore a lower bound (no such case was found by the totals of the three LEIs below).

All 106,196 history rows belong to three source LEIs. Each of them **has a bank of its own in `eba`**, but part or all of
its facts sit in the bank of an older LEI whose `previous_leis` list it:

| Source LEI (bank_id, name) | Facts sit in (bank_id) | Rows | Editions |
|---|---|---:|---|
| `724500A1FNICHSDF2I11` (492, de Volksbank) | `72450032NPOX5UJQTI97` (87, SNS REAAL) | 57,413 | 2019 - 2025, all 14 quarters |
| `549300GT0XFTFHGOIS94` (251, BFA Tenedora de Acciones) | `549300TJUHHEE8YXKI59` (42, BFA Tenedora) | 28,391 | 2017 - 2020A, all 12 quarters |
| `54930056IRBXK0Q1FP96` (581, Abanca Corporacion) | `95980020140005986047` (50, Abanca Holding Hispania) | 20,392 | 2020A, 2022, 2024 (not 2020S, 2021, 2023, 2025) |

The Abanca row shows the mechanism: the same LEI goes to bank 50 in some editions and to its own bank 581 in others,
edition by edition. In none of the three pairs do both LEIs report in the same quarter: the old LEI stops, the new one
starts (the data of the three LEIs by quarter are in the scratch output of the audit).

### Banks reassigned by the failed reload
Comparing `eba` with `eba_failed_reload_20261128` (2020S facts per bank, quarter, table; identical counts and sums
matched across banks) gives 8 reassigned source LEIs, all of them with the **same raw rows** (6,814 / 8,524 / 5,208 rows
in the 2020S files):

| Raw 2020S LEI = `eba` bank | Failed reload attached the facts to |
|---|---|
| `5299009N55YRQC69CN08` Alpha Services and Holdings | `213800DBQIB6VBNU5C64` Alpha Bank S.A. |
| `529900GJD3OQLRZCKW37` Volkswagen Financial Services | `529900SSGT49ZZSWYE62` (its 2025 successor LEI) |
| `549300K7L8YW8M215U46` Citibank Europe (old) | `N1FBEDJ5J41VKZLO2475` Citibank Europe plc |
| `635400L14KNHZXPUZM19` Bank of Cyprus Holdings | `PQ0RAP85KK9Z75ONZW93` Bank of Cyprus Public Co. |
| `DZZ47B9A52ZJ6LT6VV95` Deutsche Pfandbriefbank | `52990082YOVOZIC8QX60` Hypo Real Estate Holding |
| `TUKDD90GPC79G1KOE162` Hamburg Commercial Bank | `529900OQ416JMY9LQO42` HSH Beteiligungs Management |
| `EV2XZWMLLXF2QRX0CD47` Kommuninvest | `PQ0RAP85KK9Z75ONZW93` (1 group of identical amounts) |
| `JLP5FSPH9WPSHY3NIM24` Nederlandse Waterschapsbank | `PQ0RAP85KK9Z75ONZW93` (1 group of identical amounts) |

**Verdict: the `eba` mapping is correct, the failed reload is wrong.** Evidence: (1) the LEI in the 2020S source rows is
exactly the `eba` bank's LEI in every case; (2) the metadata of the editions: the "other" LEI is a *different* LEI with a
different name and a different reporting period (e.g. Alpha Services and Holdings reports 2016 - 2024, Alpha Bank S.A. only
from 2025); (3) in no quarter do both LEIs report; (4) the facts of the reload moved to a bank that the source row does not
name. The failed copy also lost the 2 BNG rows to the AUD-3 exclusion (expected) and its metadata changes are listed in
PROD-1.

The same exact-LEI rule corrects the three `eba` cases above: the source row names the bank with its own LEI, so those
facts belong to 492, 251 and 581. Whether two LEIs are one entity is the owner's crosswalk (`config/bank_crosswalk.yaml`:
Abanca is *approved*, de Volksbank/SNS is *proposed*, BFA is not listed), not an ingest decision.

## 2. Root cause (`app/modules/eba_ingest/application/load_executor.py`, before AUD-5)
- `_merge_metadata_banks`: for each metadata row, looked for an existing bank whose LEI is in the row's history
  (`ORDER BY bank_id LIMIT 1`). If found, it *folded* the row into that predecessor (appended history and the new LEI to
  its `previous_leis`, never inserted or updated the new LEI's bank). Otherwise `INSERT ... ON CONFLICT (lei) DO UPDATE`
  replaced name, country, finrep **and `previous_leis`** by the values of whatever edition was being loaded. So the last
  loaded edition won (an older edition overwrote a newer one: the PROD-1 failure), history was replaced instead of
  grown, and whether a row was folded depended on which banks existed at that moment.
- `_register_banks`: mapped each staged LEI with `JOIN bank b ON b.lei = l.lei OR l IN b.previous_leis ... ON CONFLICT
  DO NOTHING`. A LEI with a bank of its own *and* in the history of another bank matched both; the first row of a hash
  join won (the load runs with `enable_nestloop = off`), so the result differed per edition (Abanca above) and after the
  reload changed `previous_leis` it differed again (the 8 LEIs).
- Order dependence: the banks and histories known at the time of a load are the ones of the editions loaded before.
  Edition 2016 has no `TR_Metadata`. On the real files 15 source LEIs of 2016 are the history of a bank in other editions
  (and one of them, `529900D4CD6DIB3CI904`, is a current LEI nowhere): a history lookup attaches them to the successor
  when the successor's metadata was loaded first and gives them a bank of their own otherwise. The two orders give
  different banks and facts.

## 3. Fix and rule
Code: `app/modules/eba_ingest/domain/bank_identity.py` (pure rules), `load_executor.py` (`_merge_metadata_banks`,
`_register_banks`), migration `core/015_bank_metadata_edition.sql` (`bank.metadata_edition`).

1. **Which bank a source LEI belongs to is decided from the files of the edition being loaded, never from what other
   editions left in the database.** A LEI that is a current LEI in the edition's own `TR_Metadata`, or that the edition
   does not mention, is the bank with that LEI (unknown LEI = new bank). A LEI that is not current there and is listed in
   the history of exactly one bank of the same metadata belongs to that bank. Listed in the history of several banks of the
   same metadata: the load is refused, `bank_identity_refused` is logged in `decision_log`, nothing is guessed.
2. **Bank metadata (name, country, finrep) come from the newest edition that has the bank** (`EDITION_ORDER`: 2015, 2016,
   2017, 2018, 2019, 2020S, 2020A, 2021 ... 2025). An older edition never overwrites them; the same edition again
   rewrites the same values; a value missing in the incoming row never erases a known one; rows that already have a name
   but no recorded edition (legacy) are never rewritten (the migration gives existing rows the newest loaded edition).
3. **`previous_leis` only grow** (sorted union of everything declared, own LEI removed). No bank is ever merged into
   another at ingest.
4. A bank row is written only when a value changes, so a reload leaves unchanged banks untouched. The load logs
   `bank_resolution` in `decision_log` (counts, history matches, and the LEIs that have a bank of their own and also appear
   in another bank's history).

**Deviation from the task text, and why.** "previous_leis only if there is no exact match and exactly one candidate" read
as a lookup in the banks already in the database cannot be order independent: whether a LEI has "no exact match" depends on
which editions were loaded before (section 2: edition 2016 has no metadata, 15 LEIs of it are history LEIs in other
editions). The rule above keeps the same logic (exact first, one candidate, ambiguity refused) but takes both the exact
and the candidate side from the same edition's metadata, so it is a function of that edition's files alone. On the real
files it never fires (0 source LEIs are a history-only LEI of their own edition), so the 15 cross-edition LEIs get banks of
their own in every order; joining them to a successor is the owner's crosswalk.

## 4. Tests
| Test | Where | Result |
|---|---|---|
| Rules (exact/edition-local history, ambiguity, metadata newest-wins in every order, legacy rows) | `tests/unit/test_bank_identity_rules.py` | 11 pass |
| 3 synthetic editions in all 6 orders: identical banks and facts (by LEI); stale bank table + older metadata: no rewrite (PROD-1); reload leaves other banks, versions, facts untouched; history of another edition moves no facts in either order; ambiguity refused and logged | `tests/data_processing/database/test_bank_identity_load.py` | 6 pass |
| Guards of `rebuild_all` | `tests/data_processing/database/test_rebuild_guards.py` | 2 pass |
| Real files, reduced: editions 2016 (no metadata), 2020S, 2025; every bank involved in an LEI change plus 15 sampled banks, at most 150 rows per bank and file; chronological, reversed, shuffled give identical bank table and facts | `tests/data_processing/real_files/test_bank_identity_orders.py` (`slow`) | pass, 66 s |
| Full suite `.venv/bin/python -m pytest` | | 301 passed, 7 deselected (slow), 83 s (before the 3 test files and the change: not measured; the 3 failures of the first run were the migration list and a panel-reader architecture test, fixed) |

The earlier plan of a 3 x 12-edition import test (2.5 h) was dropped: the full-data behaviour is covered by the reduced real
files test plus the rebuild comparison below.

## 5. Performance (measured on edition 2023, 1.14 M rows, empty `eba_test`)
| Phase | before | after |
|---|---:|---:|
| whole edition (stage + validate + load) | 189 s | 175 s |
| validation | 42 s | 38 s (about 25 full scans of the staging tables, 1-6 s each; no single hot spot) |
| load: reference files + decisions + preflight | 11 s | 8-10 s |
| load: fact inserts (4 files) | 108 s | 87-95 s |
| item dictionary of all 12 editions (3 Python passes over 38 M csv rows) | 330 s | 48 s (one parallel pass; same `indicator_code_map` md5 and same report as `eba`) |

Fact insert, what was found: the old statement trimmed every column of every staged row several times and sorted the wide
rows for the duplicate rule; now the staged rows are trimmed once into a narrow temporary table (3 s), the conflict check
and the one-copy-per-identity rule run on it (5 + 6 s for 600 k rows) and the insert joins small analysed tables. The rest of
the insert (28 s for 600 k `fact_cre` rows) is, by EXPLAIN ANALYZE, 16 s of foreign-key triggers (bank, indicator, version:
5 s each) and about 8 s of unique/secondary index maintenance; the join itself is 3.6 s. Options, not applied (they change
integrity checks): drop and re-add the two non-cascading foreign keys as `NOT VALID` around the insert and validate once
at the end (about 5 min of the rebuild), or sort the insert by the unique key. Whole rebuild: 35.5 min against about 47 min
projected with the old code (330 s dictionary plus the per-edition times of the interrupted run).

## 6. State inventory, rebuild
`docs/design/rebuild_from_raw.md` (inventory of state not derived from the raw files, what is lost and must be exported,
the command, guards, steps).

## 7. Rebuild on `eba_test`
One run of `python -m scripts.data.rebuild_all --target test` on an empty `eba_test` (progress log with timestamps and
rows per step): **35.5 min (2,127 s)**, panel 4,367 rows, alerts 4,367, 0 errors.

| Step | seconds | rows |
|---|---:|---:|
| reference data (dictionary 48 s, dimension check, scratch) | 130 | 17,207 |
| edition 2015 / 2016 / 2017 / 2018 | 152 / 56 / 64 / 129 | 1,314,476 / 377,434 / 378,632 / 867,394 |
| edition 2019 / 2020S / 2020A / 2021 | 262 / 143 / 164 / 228 | 1,739,326 / 943,787 / 1,035,128 / 1,288,265 |
| edition 2022 / 2023 / 2024 / 2025 | 225 / 175 / 180 / 180 | 1,190,033 / 1,140,062 / 1,153,072 / 1,194,139 |
| seeds, panel (with hooks), rules | 0.1, 36, 0.1 | 0, 4,367, 4,367 |

Edition rows equal the raw row counts except 2020S (-420: 418 equal-amount copies collapsed, 2 BNG exclusions). Comparison with `eba` (read-only), by LEI and period:

| | `eba` | rebuilt | difference |
|---|---:|---:|---|
| banks | 206 | 206 | same LEIs; names, finrep identical; 13 country codes and 16 histories differ (see below) |
| fact_oth / mrk / sov rows | 748,029 / 222,258 / 5,942,399 | same | 0 |
| fact_cre rows | 5,709,064 | 5,709,062 | -2: BNG owner exclusion (AUD-3) |
| facts per bank, period, table | 15,758 groups | 15,758 | 272 differ: 270 are the 3 mis-attached LEI pairs (rows move between the two banks, none lost), 1 is BNG, 1 (`815600AD...`) is a double-sum rounding at the 4th decimal (exact numeric sums are equal) |
| dataset_version | 36 | 36 | 0 |
| panel_row | 4,367 | 4,367 | 36 rows move with the three LEI pairs; AUD-4c: `flags` 481 cells (139 banks), `npl_delta_qoq` 120 cells (NULL across the NPL break), 9 `loan_growth_yoy`, 3 `loan_growth_qoq`, 3 `cet1_delta_qoq` (loan series break) - production panel was never rebuilt after AUD-4c |
| alerts, active profile `eu_eba` v1.1 (sha 28a28fa0) | amber 2,370 / green 1,130 / not_evaluated 290 / red 577 | same | 0 rows differ in level or score (36 move with the LEI pairs) |
| alerts of 3 historical profiles | 13,101 | 0 | not regenerable (files gone): export first |
| import_batch / job / audit_log / decision_log | 13 / 37 / 79 / 74 | 12 / 36 / 13 / 86 | fresh by design (job 37 and the 13th import batch are the stale score job); decision_log has the new `bank_resolution` entries |
| ML registry | 6 models, 5,018 predictions | empty | by design |

**Bank metadata after the run, honest note.** The run used the metadata code before two clean-ups found in the comparison:
a country given as a name ("Germany") was cut to "Ge" and a history cell "0" was kept as a LEI. Both were fixed in `_metadata`
(a country must be two letters, a history entry must look like a LEI) after the run. The bank table of the fixed code was
checked by replaying the metadata merge of the 12 editions over the real files: names, country codes and finrep equal `eba`
for every bank (0 differences); the history of 15 banks is larger than in `eba` (a superset: the old code replaced it, the
new one grows it); 4 banks have no metadata in any edition. The full rebuild was not repeated for this (35 min); `eba_test`
was emptied by the test suite afterwards.

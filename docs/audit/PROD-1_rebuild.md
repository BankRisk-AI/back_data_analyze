# PROD-1: failed 2020S reload on prod, full restore from backup

Date: 2026-11-28. Status: prod restored to the pre-reload state (verified exact). Importer fix NOT drafted; panel NOT rebuilt; nothing imported.

## What was run
- 11:51 EET: `pg_dump -Fc` of `eba` -> `/home/enigma/backups/eba_prod_20261128_115140.dump` (74 MB). Baseline snapshot `before.json` (counts, bank md5, active versions, panel hash/provenance, full alert rows, decision_log, job 37, protected artefact file hashes).
- 12:09 EET: AUD-3 follow-up reload of edition `2020S` into prod (`reload_request` decision, import_batch 14).
- Restore (this session): no other session/worker on `eba`; `createdb eba_restore`; `pg_restore` of the dump (no errors); verified; `ALTER DATABASE eba RENAME TO eba_failed_reload_20261128`; `ALTER DATABASE eba_restore RENAME TO eba`; re-verified through `DATABASE_URL`.

## What the reload changed (failed copy vs. baseline)
| Item | Baseline | After reload |
|---|---|---|
| bank rows | 206 | 206, but **53 rows changed** (name 38, previous_leis 14, finrep_reported 2); bank md5 bdc749... -> c59b7c... |
| indicator_code_map | 3126 rows | 3126, md5 identical (mappings unchanged) |
| fact_oth / fact_cre / fact_mrk / fact_sov | 748029 / 5709064 / 222258 / 5942399 | 798259 / 6047835 / 235008 / 6484435 (+50230 / +338771 / +12750 / +542036 = 2020S re-inserted as new versions) |
| dataset_version | 36 (13, 14 active) | 38; **37, 38 active, 13, 14 deactivated** |
| import_batch / source_file / decision_log / audit_log / job | 13 / 71 / 74 / 79 / 37 | 14 / 77 / 83 / 81 / 40 |
| panel_row, alert, ml_* | 4367 / 17468 | counts and panel hash unchanged, but the panel/alerts still pointed at the old versions (provenance listed 13, 14) while 37/38 were the active ones: inconsistent |

## Root cause
(Stated from the incident analysis; the importer code was not changed or re-audited in this task.)
- Reload merges bank metadata: `app/modules/eba_ingest/application/load_executor.py` (~l.217-225) updates `previous_leis` and does `INSERT ... ON CONFLICT DO UPDATE` of name / country / finrep_reported / previous_leis from the edition's metadata. A re-load of a single historical edition therefore overwrote curated `bank` rows with that edition's values and appended LEI history.
- Facts are matched to banks also through `previous_leis` (l.261, 271). Once `previous_leis` changed, the bank matching of the reloaded facts was no longer the one used by the original loads.
- A reload creates new versions and flips activity (37, 38 active; 13, 14 off) without the dependent panel/alerts/scoring following.

## Why the tests missed it
- Tests load each edition into an empty `eba_test` (`db` fixture empties it after each test) so they never exercise a reload onto an already populated `bank` with prior metadata. The only `previous_leis` reference is `tests/integration/test_ingest_readers.py` (reader level).
- No test compared prod-like `bank` / version activity before and after a reload; AUD-3 checked facts of the re-run against prod, not bank rows or active versions.
- (Assumption, not separately verified: no test asserts that a reload leaves non-reloaded edition data and bank rows untouched.)

## Restore and verification
Baseline `before.json` vs `eba_restore` (step 2) and vs `eba` through the normal `DATABASE_URL` after the rename (step 4): all 31 fields equal (0 mismatches), the two post-restore snapshots byte-identical. Compared: all table counts, bank max id and md5, active versions (13 and 14 active; 37 and 38 not present), alerts by profile/level and all 17468 alert rows, decision_log by step, ml_* hashes, job 37 (`score_panel`, `processing`, attempts 0), panel provenance and panel hash, SHA-256 of protected model artefact files (files, not DB; unchanged).

## Where the failed copy is
Database `eba_failed_reload_20261128` on the same server (kept, not dropped). Snapshots: scratchpad `failed.json`, `restore.json`, `final.json` (session scratch, not in the repo).

## Open
- Importer must not merge bank metadata or flip active versions on reload (fix not drafted, by instruction).
- Prod still has the pre-AUD-3 2020S facts (2 extra BNG `fact_cre` rows); the optional re-import is on hold until the fix.
- Background workers: Postgres warned after RENAME that background workers (TimescaleDB scheduler) may need a restart.

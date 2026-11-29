# REBUILD-1: production database `eba` rebuilt from the raw files

Date: 2026-11-29. Followed `docs/design/rebuild_from_raw.md`. The old production database is kept, read-only, as
`eba_archive_t3`. Nothing else was touched: `eba_failed_reload_20261128`, `eba_test`, `eba_prepared`, `data/ml/T3_*`,
the protected models and the frozen v1.1 profile are as before (hashes below); no model was registered; PostgreSQL was not restarted.

## What was done
| Step | Result |
|---|---|
| Preconditions | tracked tree clean; 16 GB free; `eba` equal to the PROD-1 snapshot (0 mismatches). The app server and the job worker were running (started 12:48) and were stopped by the owner before the rename; 0 sessions on `eba` right before the rename |
| Backup 1 | `/home/enigma/backups/eba_prod_20261129_130336.dump`, 74,985,004 bytes, 179 objects (`pg_restore --list`) |
| Backup 2 (after the workers were stopped) | `/home/enigma/backups/eba_prod_20261129_130833.dump`, 74,985,004 bytes, 179 objects; `eba` unchanged between the two (snapshot 0 mismatches). Earlier dump of PROD-1 kept: `eba_prod_20261128_115140.dump` |
| Rename | `ALTER DATABASE eba RENAME TO eba_archive_t3`; `ALTER DATABASE eba_archive_t3 SET default_transaction_read_only = on` (checked: `on`, archive snapshot still 0 mismatches after the rebuild) |
| New `eba` | owner `postgres`, UTF8, `en_US.UTF-8` / `en_US.UTF-8`, template0; extensions: `plpgsql` only, the same as the archive |
| Rebuild | `python -m scripts.data.rebuild_all --target prod --confirm-prod`, 13:09:22 - 13:42:26, **1,985.7 s = 33.1 min** (eba_test: 2,127 s). No phase above 1.1x its eba_test time |

Timings (seconds; eba_test in brackets): migrations 0.1; reference data 132.6 (130); editions 2015 150.3 (152), 2016 51.4 (56),
2017 63.4 (64), 2018 134.0 (129), 2019 253.4 (262), 2020S 143.8 (143), 2020A 154.3 (164), 2021 182.7 (228), 2022 170.3 (225),
2023 168.5 (175), 2024 173.3 (180), 2025 174.1 (180); seeds 0.1; panel 32.0 (36); rules 0.1. Edition rows equal the raw row counts
(2020S: -420 = 418 collapsed equal-amount copies + 2 BNG exclusions). 17 steps in `rebuild_state`, all finished.

## Checks against `eba_archive_t3`
| Check | Result |
|---|---|
| Table counts | banks 206 / 206, indicators 366, `indicator_code_map` 3,126, dataset versions 36 (all active), source files 71, panel 4,367 rows, 36 periods |
| Facts | fact_oth 748,029 and fact_mrk 222,258 and fact_sov 5,942,399 equal; fact_cre 5,709,064 -> 5,709,062 (the 2 BNG 2020S rows). Of 15,758 (table, LEI, period) groups 271 differ: the 6 LEIs of the three AUD-5 pairs and the BNG LEI, nothing else |
| AUD-5 pair 1, de Volksbank `724500A1…` | facts of its own: 0 -> **57,266**; SNS REAAL `72450032…` 70,936 -> 13,670 (-57,266). The audit counted 57,413 raw rows: 147 equal-amount copies collapse (checked in the raw files: 57,413 rows, 57,266 distinct identities) |
| AUD-5 pair 2, BFA Tenedora `549300GT…` | 0 -> **28,391**; `549300TJ…` 40,089 -> 11,698 |
| AUD-5 pair 3, Abanca Corporacion `54930056…` | 28,457 -> 48,849 (+**20,392**); Holding Hispania `95980020…` 31,144 -> 10,752 |
| Panel keys | 36 periods, 0 duplicate (bank, period); 4,367 rows in both; banks with panel rows 203 -> 205 (de Volksbank and BFA `549300GT…` now have rows of their own; 36 (LEI, period) keys move between the three pairs) |
| Panel values | no difference in any ratio. `npl_delta_qoq`: 118 banks, 97 outside the crosswalk are NULL at 2020-06 (series break, AUD-4c); `loan_growth_yoy` 11 banks, `loan_growth_qoq` 1, `cet1_delta_qoq` 1: all are crosswalk members (the new groups bridge the switch). Flags: 151 banks - AUD-4c flag names (`numerator_missing`/`denominator_missing` of ROE 345 cells, `series_break` of `npl_delta_qoq` 109 cells), 11 loan-growth `outlier` flags that moved with the changed distribution, and the new `group_crosswalk` flags. The production panel had not been rebuilt since AUD-4c |
| Crosswalk | not stored in the database (config only, as the design says). In the new panel: 50 banks carry `group_crosswalk` = exactly the 50 member LEIs of the 24 approved groups in `config/bank_crosswalk.yaml` (0 proposed); the archive flagged 30 |
| Config-driven state | owner decisions: the 2 BNG `data_decision` rows equal `config/data_decisions.yaml`; specialists: 13 flagged = 13 in `config/specialist_institutions.yaml` = the archive's 13; rule profile `eu_eba` 1.1: sha `28a28fa0f89d` in `module.yaml`, in the file and in all 4,367 alerts |
| v1.1 alerts | amber 2,370 / green 1,130 / not_evaluated 290 / red 577, equal to the archive; 0 alerts differ in level or score for a (LEI, period) present in both. Per-bank counts differ for 6 banks, all members of the three AUD-5 pairs (and of approved groups): Abanca Corporacion 14 -> 24, Holding Hispania 12 -> 2, BFA GT0X 0 -> 12, BFA TJUH 16 -> 4, de Volksbank 0 -> 14, SNS REAAL 16 -> 2. The rows moved with the facts; **no unexplained difference** |
| Historical alerts | 13,101 alerts of 3 old profile shas exist only in the archive (as the design says) |
| TimescaleDB | not applicable: `eba` has only `plpgsql` (before and after); the Timescale launcher and schedulers run for `postgres` and `energy_prediction_data_serv_data` and none exists for `eba`; no extension was installed, nothing restarted |
| Protected artefacts | sha256 of the 12 files of the 6 protected models (`prod/eba_storage/models`) unchanged; the 20 files of `data/ml/T3_*` identical (sha256 list); v1.1 profile file `28a28fa0f89d`. The new registry is empty (0 models, 0 predictions) by design; the archive registry still has its 6 rows (champion `thesis-T3-primary-lr`) |
| The app connects | read-only query through `app.core.database` and `load_panel` on the new `eba`: 206 banks, 36 active versions, 4,367 panel rows, 17 finished steps. No health or smoke command exists for a live database (`scripts/data/smoke.py` wipes the test database), so none was run |
| Archive | still `default_transaction_read_only = on`; snapshot equal to the PROD-1 snapshot after the rebuild |

## Final numbers (CW-2 step 3 on the new `eba`, read-only, no AUC)
Recommended label (weak, E3 weak, exits, no scope), semiannual, 12 m. Economic bank = approved crosswalk group, else the bank.

| | bank_id (before) | economic bank (after) | CW-2 provisional (after) |
|---|---:|---:|---:|
| banks in the panel | 205 | 179 | 179 |
| labelled rows | 2,222 | 2,259 | 2,259 |
| event rows | 106 | 92 | 92 |
| E4 rows | 41 | 26 | 26 |
| episodes | 55 | 49 | 49 |
| banks with an episode | 44 | 38 | 38 |

The episodes by economic bank are **identical** to the CW-2 provisional run (same 49 starts, same 26 E4 rows). The only difference
is in the "before" (bank_id) column: SNS REAAL `72450032…` is now a separate bank that really leaves in 2015-06, so it has an E4
exit at 2014-12 and 2015-06 and an episode start at 2014-12 (41 vs 39 E4 rows, 55 vs 54 episodes); the SNS group removes it.
The archive reproduces the CW-2 numbers exactly (203 / 2,213 / 104 / 39 / 54 / 43 and 179 / 2,259 / 92 / 26 / 49 / 38).

## Left to do
- Re-register the ML models in the new `eba` if wanted (artefact files untouched; not done here).
- Export from `eba_archive_t3` what the design flags if it is needed: the 13,101 historical alerts and the old audit trail (79 rows).
- Restart the app server and worker (stopped for this run); they will use the new `eba`.

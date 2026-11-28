# 2026-11-28 PROD-1 restore

## Goal
Undo the failed 2020S reload on prod by restoring the pre-reload dump safely.

## Changes
- Restored `/home/enigma/backups/eba_prod_20261128_115140.dump` into `eba_restore`, renamed: `eba` = restored, `eba_failed_reload_20261128` = failed copy (kept).
- Added `docs/audit/PROD-1_rebuild.md`. No code changes, no panel rebuild, no import.

## Verification
Restored DB vs `before.json`: 0 mismatches (counts, bank hash, versions 13/14 active, panel, alerts, decision_log, job 37); repeated via DATABASE_URL after rename; protected model artefact hashes unchanged.

## Remaining work
Fix importer (no bank-metadata merge, no active-version flip on reload) before any 2020S re-import.

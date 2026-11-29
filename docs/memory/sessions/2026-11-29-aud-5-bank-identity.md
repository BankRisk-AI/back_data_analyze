# 2026-11-29 AUD-5 bank identity, importer fix, rebuild script

## Goal
Audit bank identity on `eba`, fix the importer (order independent), one documented rebuild command, measured and bounded.

## Changes
- Importer: `domain/bank_identity.py`, exact LEI / edition-local history / ambiguity refused, metadata newest edition wins (`bank.metadata_edition`, migration 015), history only grows; country must be 2 letters, history cells must look like LEIs.
- Speed: fact insert via trimmed narrow temp table; dictionary one parallel pass (330 s -> 48 s).
- `scripts/data/rebuild_all.py` (resumable, `rebuild_state`, guards); docs `docs/audit/AUD-5_bank_identity.md`, `docs/design/rebuild_from_raw.md`.
- Audit result: 106,196 of 12,622,168 fact rows in `eba` sit in the bank of another LEI (3 LEIs); failed-reload mapping wrong, `eba` right.

## Verification
Full rebuild on eba_test 35.5 min, comparison with `eba` explained in the audit doc; full suite 301 passed in 83 s; reduced real-file order test (slow) passes. `eba` unchanged (snapshot 0 mismatches).

## Remaining work
REBUILD-1 (new database, swap); export historical alerts (3 old profile shas) and audit trail first if needed; full rebuild was not repeated after the country/history clean-up (replay check only).

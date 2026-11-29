# 2026-11-29 CW-2 crosswalk decisions, economic bank in the analyses

## Goal
Apply the CW-1 decisions to `config/bank_crosswalk.yaml` and make `scripts/analyses` use the approved-group continuity key as "the same bank".

## Changes
- `config/bank_crosswalk.yaml`: 24 approved groups (9 added or approved, Abanca gets Holding Hispania as first member); Raiffeisen, Volkswagen groups removed (no rejected status); decisions D010/D011 in `DECISIONS.md`.
- `app/core/panel_reader.py`: `approved_crosswalks`, `continuity_keys` (panel semantics unchanged; `panel.py` delegates).
- `scripts/analyses`: `unit` per row (panel_data); events (E4 exit, episodes, event profiles), dataset bank overlap, validity (censoring, episodes per bank, bootstrap, label variants, known cases, `bank_info` with group entries), main summary use it.
- Tests: `test_bank_crosswalk_config.py`, `test_events_economic_bank.py`, panel_data stub.
- Docs: Decisions section in `docs/audit/CW-1_crosswalk_evidence.md`.

## Verification
RECOMMENDED label, semiannual, 12 m, on `eba` (read-only, provisional): E4 rows 39 -> 26, episodes 54 -> 49, banks 203 -> 179, banks with an episode 43 -> 38. No AUC computed. Unit/integration and full suite results in the final report.

## Remaining work
Production rebuild (REBUILD-1) with the new crosswalk; re-measure after the AUD-5 pairs are separated; ML `eba_ml` still groups by bank_id (not part of CW-2).

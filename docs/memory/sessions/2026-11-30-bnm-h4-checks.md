# 2026-11-30 BNM-1c checks on the H4 run

## Goal
Check descriptive breaches and units, add an NPL sensitivity, document the buffer band and the reading of the result.

## Changes
`scripts/bnm/checks.py`, `make_npl_sensitivity.py`, `run_h4.py` (overlap resolution, unit check, `--variant`); `config/profiles/bnm_v1_*_npl_eba.yaml`; `concept` in `config/bnm/indicators.yaml`; tests; `docs/audit/H4_results.md` sections 5, 8-10. Nothing under `app/`; H4 verdict unchanged.

## Verification
Breaches 118 -> 108 (same-bank-quarter double count in 2019Q2); units are percent for every row. app/ diffs empty. Full suite result in the final report.

## Remaining work
Owner review; confirm Reg. 109/2018 par. 130 original text.

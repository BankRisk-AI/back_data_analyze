# 2026-11-30 BNM-UI-1 read-only BNM API

## Goal
Expose the recorded H4 run and the eba_bnm panel to the UI, read-only.

## Changes
New module `app/modules/bnm_view/`; one-word edit in `app/core/api/schemas.py` (503 description); registry entry; tests; `docs/openapi.yaml` (additions only); `docs/design/ui_auth_contract.md`. H4 result files, BNM profiles, eba data and models untouched.

## Verification
Unit and database tests pass; see the final report for the full-suite result.

## Remaining work
UI screens in the React repository.

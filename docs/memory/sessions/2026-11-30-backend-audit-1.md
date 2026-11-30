# 2026-11-30 BACKEND-AUDIT-1

## Goal
Read-only audit of the backend: find, prove and rank problems; fix nothing.

## Changes
Only `docs/audit/BACKEND-AUDIT-1.md` and this note. No code, config, migration, data or database change (SELECT/EXPLAIN only; tests ran on eba_test).

## Verification
Full suite 500 passed / 7 deselected (150 s). 42 findings: 0 critical, 3 high (app runs as DB superuser; audit_log TRUNCATE not blocked; no foreign-data guard in the importer), 15 medium, 23 low, 1 info. Evidence in the report; scratch scripts and outputs outside the repo.

## Remaining work
Owner decides which findings to fix; top 10 listed in the report. Notable: the tag `h4-result` does not exist; the thesis regression test is skipped; CI lint fails on the current tree and CI has no Postgres.

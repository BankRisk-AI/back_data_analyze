# 2026-12-02 CH6-RULES-CHECK thesis 6.2 claims

## Goal
Reproduce thesis 6.2 (rules vs XGB on the 529 T-7 test rows) and the v1.1 variant without dashboard band rules.

## Changes
Only `docs/thesis/ch6_files/` (md + events csv). Script and scratch profile live outside the repo.

## Verification
All five claimed counts match; in-memory v1.1 levels equal stored alerts (0 mismatches); app scores equal model.joblib (diff 0.0); profile sha256 28a28fa0... before and after.

## Remaining work
Owner decides whether `high_npl_persistence` (5% NPL, source guideline) also counts as a band rule (sensitivity in the md: amber+red 50/9).

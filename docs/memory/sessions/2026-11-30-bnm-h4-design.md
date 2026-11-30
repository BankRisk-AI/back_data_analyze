# 2026-11-30 BNM-1 Phase A (H4 design)

## Goal
Design H4 (rule benchmark on Moldovan banks, BNM DRSB1) before any run.

## Changes
`docs/design/bnm_h4.md` written. No code, config, data or database touched.

## Verification
Primary XLSX read (44 quarters, 15 columns groups, layout confirmed with differences listed); 14 per-bank files compared: 64,048 values, 0 differences. Capital identities checked on the data. Rule engine, importer and panel builder read with file:line. Reg. 109/2018 par. 130 read from the BNM PDF.

## Remaining work
Owner decisions D1-D7 (doc section 7); then Phase B: dry run on a scratch DB, converter, profiles, run, diffs.

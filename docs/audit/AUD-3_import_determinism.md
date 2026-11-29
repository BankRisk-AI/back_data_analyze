# AUD-3: deterministic import, per-file owner exclusions, rules break from the panel config

Date: 2026-11-28. Method: raw files in `eba_prepared` (read-only) scanned per edition/file; fixed importer re-run on
`2020S` in `eba_test` (with prod `bank`, `indicator`, `indicator_code_map` copied in) and compared with prod facts
(prod read-only); `compute_panel` old vs new on a copy of prod in `eba_test`, rolled back. Scratch scripts outside the repo.

## 1. Duplicate classes (all 47 data files of the 12 editions; 2019 has no `tr_sov`)

Identity = bank, period, item and the dimension columns of the fact unique index. Aggregate rows (`X…`, `OT`) excluded.

| Class | Where | Groups / rows | Difference | Effect before |
|---|---|---|---|---|
| A. Same identity, same amount (other columns, e.g. footnote, may differ) | 2020S `tr_cre` only | 416 groups, 832 rows (banks that publish only annual/semi-annual figures: the bank block is in the file twice) | none (amount identical) | one copy kept; which copy (footnote) not defined |
| B. Same identity, different amounts | 2020S `tr_cre` only: bank 529900GGYMNGRQTDOO93 (BNG), 201912, items 2020501 and 2020502 (exposure 303) | 2 groups, 4 rows, 2 copies each | identical difference 1553.15 (2.4 %) in both | both copies reached the insert; the stored value was whichever the join returned (prod holds 137689.43 / 64358.93, the lower block) |
| C. Any duplicate in `tr_oth`, `tr_mrk`, `tr_sov`, or in the 11 other editions | none | 0 | | |

Class B cannot be settled by the template total: in each copy the exposure classes (incl. the status-2 row 321.47) add up
exactly to that copy's total (139242.58 = 138921.11 + 321.47 and 137689.43 = 137367.96 + 321.47). Both copies are internally consistent;
the owner decisions `2020s-2020501-bng-exclude` / `2020s-2020502-bng-exclude` (both copies excluded) stand.

## 2. Defects found in `load_executor._load` (all fixed)

1. The SQL of the fact insert had one `{}` for two arguments, so **the owner exclusions were never applied to the insert** (not only "the last file's"). The exclusion SQL was built but dropped. Prod therefore holds one copy of each BNG identity.
2. Even if they had been applied, the exclusion condition used unqualified columns (`item`, ...) that are ambiguous in the insert join (`tmp_load_items.item`). Conditions now use the alias `s`.
3. Exclusions were computed in the bank-registration loop and reused by the insert loop (last file's value). Now computed per file, from that file's own owner entries, at the insert.
4. `tr_cre` was exempt from the conflicting-amount refusal (preflight is the only gate), so a conflict that slipped through was resolved arbitrarily by `ON CONFLICT DO NOTHING`.

## 3. Chosen rule

1. Conflicting amounts (same identity, different amount) never pick a value: an owner exclusion of **that file** removes all copies (logged `data_decision` with the row count); otherwise the load is refused (`duplicate-facts: <table>`), for all four file types.
2. Same-amount copies collapse to one; the kept copy is the first by (footnote, source row, source column, source sheet, then file order). The amount is identical, so values never depend on the run; the footnote/source location of the kept row is now defined.
3. Why not "closest to the template total": evidence above (both copies consistent). Why not "owner file": only one file per edition and table. Unsettled conflicts therefore stay out of the data, exactly as the owner decided for BNG.

Same input gives identical facts: tested with shuffled row order (3 orders) and by importing 2020S twice in `eba_test` (identical rows in all four fact tables).

## 4. Impact (2020S re-import with the fixed importer vs prod)

| Table | rows prod | rows new | changed rows | items |
|---|---|---|---|---|
| fact_oth | 50230 | 50230 | 0 | |
| fact_cre | 338773 | 338771 | 2 removed | 2520501 and 2520502 (exposure 303), BNG, 2019-12 (amounts 137689.43 and 64358.93) |
| fact_mrk | 12750 | 12750 | 0 | |
| fact_sov | 542036 | 542036 | 0 | |

Compared as multisets of (indicator, period, dimensions, amount, footnote, source location); bank ids excluded because a fresh load numbers banks differently. The class A copies are identical in content to prod. Other editions: no duplicates and no owner decision matches, so the importer output is unchanged by construction.

Panel (prod copy in `eba_test`, the two rows deleted, `compute_panel` before vs after): 4367 rows, same keys, values and flags
identical in every column (0 differing rows, 0 banks, 0 periods). The two items (original exposure 2520501/2520502) feed no panel feature.
Consequences: **no rule alert changes** (rules read panel rows only; dry run old vs new break also identical) and **no T3 dataset row changes**
(the dataset is built from the same panel rows, so the panel hash is unchanged).

## 5. Recommendation for prod (before PROD-1)

- Only edition **2020S** needs a prod re-import (2 `fact_cre` rows). It is optional for values: no panel value, rule alert or T3 row changes (see above). It is recommended for hygiene so that prod equals what the importer now produces and `decision_log` shows the applied decisions.
- All other editions: no re-import needed (no duplicates, no exclusions).
- A re-import of 2020S creates a new active version for 2019Q4 and 2020Q1/Q2: rebuild the panel afterwards (the hooks then re-evaluate rules and queue scoring). Do not do this while protected models/`data/ml/*` are in use for comparison unless the panel hash is expected to be unchanged (it is, per the panel check).

## 6. Other changes

- Rules: `BREAK_PERIOD` removed; `rule_evaluation.npl_break()` reads `app.core.panel_reader.npl_series_break()` (config/panel.yaml). No hardcoded break date remains in `app/` (grep: no hit for `2020-06-30`, `date(2020, 6, 30)`, `BREAK_PERIOD`). Dry run on the prod panel (read-only): 4367 alert rows, byte-identical old vs new.
- `eba_test` hygiene: `tests/data_processing/conftest.py` `db` fixture now empties every table (except `schema_migrations`) and the staging schema after each test; before, `bank`, `indicator`, `import_batch` (and others) kept the rows of the last tests.
- `docs/design/panel_design.md`: feature flag list completed from `FLAG_NAMES`.
- Tests: `tests/data_processing/database/test_load_determinism.py`, `tests/unit/test_rules_break_source.py`.

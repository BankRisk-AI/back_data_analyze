# Progress

> ML-CLEAN (2026-11-29): the `data/ml/<run>` folders named in this log (5bR, 5bR_t35, T2_*, T3_E3, T3_q975,
> T3_primary_check, R1_golden, results_T5_*) are in the ML archive `/home/enigma/backups/ml_archive_20261129_143841.tar.gz`
> (`data_ml/...`, hashes in `MANIFEST.sha256`); the T3 primary run is `data/ml/reference/`. See `docs/ml/MODEL_INVENTORY.md`.

## Done

- Stage 4e (2026-11-21): approved three continuity crosswalk groups
  (Bank of Cyprus, Bpifrance, and Magyar Bankholding), added predecessor-LEI
  continuity handling to loads, froze EU/EBA profile v1.1
  (`28a28fa0...e0089f7e40`) with calendar persistence, rebuilt production
  panel rows, evaluated v1.1, regenerated F1-F6 deterministically, and
  exported `data/banks.csv`.
- Stage 4e-data (2026-11-21): approved the remaining owner-directed
  crosswalks, linked two prefix-shifted provisional identifiers, normalized
  country codes, added wind-down specialists, and rebuilt production outputs.
- Stage 4d (2026-11-21): evaluated the nine-event primary set and eleven-event
  sensitivity set against frozen v1.1; primary red hit rate was 100.0%
  (Wilson 95% CI 70.1--100.0%) and amber-or-red hit rate was 100.0%
  (CI 70.1--100.0%), with 12-month median lead time. See
  [rule evaluation](design/rule_evaluation.md).
- Stage 4d-baseline (2026-11-21): added fixed dashboard/random baselines,
  relative usefulness, uncensored lead times, excluded-bank sensitivity,
  NordLB diagnostics, and deterministic F7 hit-rate/false-alarm figure.
- Stage 4d-fix (2026-11-21): corrected Sarlin relative usefulness, event-window
  prevalence, noise-to-signal ratios, and profile-version-specific denominators.
  Stage 4 is closed.
- Stage 5a (2026-11-21): completed the ML design-only specification, measured
  T1--T5 candidate targets on the semi-annual panel, defined temporal folds,
  leakage controls, model comparison, and six owner decisions. Next = owner
  decisions on `ml_design.md`, then Stage 5b.
- Stage 5b (2026-11-21): implemented deterministic panel dataset manifests,
  T5/T5_noT1 semi-annual and quarterly training artefacts, LR/RF/XGBoost and
  SMOTE comparisons, pooled/final metrics, bootstrap comparisons, SHAP output,
  robustness diagnostics, thresholded out-of-time event reporting, and
  deterministic F8--F10. Stage 5b is complete; next is Stage 5c ML endpoints
  and React views.
- Stage 5c (2026-11-21): corrected final-test label alignment (17 T5
  positives), continuous v1.1 comparator ROC-AUC, robustness SHAP ranking,
  equal-volume recall/Holm/lead-time helpers, and deterministic F11--F12.
  Hypothesis verdicts are recorded in
  [hypotheses results](design/hypotheses_results.md).
- Stage 5e-1 (2026-11-21): moved the ML pipeline into the registered `eba_ml`
  module, added idempotent migration 012 with four ML registry tables,
  content-addressed artifact verification, protected Stage 5c experiment/model
  import, lifecycle protection rules, and regression coverage. Schema is now
  20 logical tables. Next = Stage 5e-2 (worker handlers and `/api/ml` routes).
- Stage 5e-2 (2026-11-21): added ML worker handlers, advisory-lock/cancellation
  boundaries, `/api/ml` dataset/experiment/model/prediction/options routes,
  protected champion promotion, panel scoring, and OpenAPI regeneration.
  Initial protected robustness XGBoost is champion and has been scored.
  Next = Stage 5e-3 (limits, restart handling, production smoke tests).
- Stage 5d (2026-11-21): completed the design-only `eba_ml` module proposal,
  including persistence, worker jobs, API, React screens, protection rules,
  reproducibility tests, and the 5e/5f implementation plan. Next = owner
  decisions, then 5e backend.
- Stage 5b-R (2026-11-21): re-ran the full ML training pipeline with the
  production-frozen dataset (semiannual, T5, robust) under two search spaces:
  `table35` (XGB selected) in `data/ml/5bR_t35/` and `extended` (RF selected)
  in `data/ml/5bR/`. Results are content-addressed and must not be modified.
- Stage 5b-R1 (2026-11-21): ran the initial `hypotheses` command on both runs;
  all five pre-2017 primary events were reported as censored (no out-of-fold
  predictions), and H3 reused the selected model's hyperparameters.
- Stage 5b-R1b (2026-11-21): identified two design gaps — LOEO retraining
  needed for five pre-2017 events, and H3 must run its own hyperparameter
  search rather than inherit from the selected model.
- Stage 5b-R2 (2026-11-21): updated `hypotheses()` with global thresholds and
  per-event structure; both full runs completed with valid `hypotheses.json`
  files in `data/ml/5bR_t35/` and `data/ml/5bR/`.
- Stage 5b-R2b (2026-11-23): implemented LOEO (leave-one-event-out) retraining
  for the five pre-2017 primary events (HSH, Popular, MPS, Vicenza, Veneto),
  per-event H2 status classification (evaluated / no_ml_prediction /
  ml_no_alert / rule_no_alert / censored), H3 own hyperparameter search (60
  configs, same space/seed/folds as selected), and `--quick` limits (H3
  budget=2, LOEO=1). Re-ran both full hypotheses. Next = Stage 5b-R3
  (sensitivities: original run, T5_noT1, quarterly; OOB curve with
  Brier/log-loss).
- Stage AUD-2 (2026-11-25): after-panel-rebuild hooks (`core/hooks.py`, `ModuleSpec.after_panel_rebuild`; rules
  re-evaluate, ML queues score jobs; `core/panel.py` free of module code); one panel reader `core/panel_reader.py:load_panel`
  for ML, rules and public analysis (+ single `panel_hash`); alert upsert keeps alert_ids; `ProfileIntegrityError` is a
  409 problem+json; long functions split (`_load`, `build_panel`, `build_dictionary`, `_score`, `collision_check`, `v02`).
  Docs: `docs/audit/data_flow.md`, `AUD-1b_call_flow.md`. Finding kept: owner exclusions of earlier files are not applied at load.
- Stage AUD-1-fix/AUD-1b (2026-11-25): `build_panel` shadowing fixed (+ e2e test); API/UI default = active
  profile, labels per sha (`historical_profiles` in eba_rules module.yaml); required-input-missing rows are
  `not_evaluated`, trend rules store the tested change; v1.1 alerts rewritten in prod (audit_log 79, 5 rows
  green -> not_evaluated, alert_ids renumbered). Audits: `docs/audit/AUD-1*.md`.
- Stage R-3 (2026-11-25): rule engine is the independent module `app/modules/eba_rules` (domain ->
  application -> infrastructure -> presentation, `public.py` as the only interface, all config in
  `config/`: module.yaml, profiles/eu_eba_v1.1.yaml (sha 28a28fa0... unchanged), bnm.yaml,
  regulatory_levels.yaml). `app/core/rules.py`, `eba_ml/domain/rules.py`, `config/rules/` and
  `r0_levels`/`r1_margin_grid_pp` of `config/ml.yaml` removed; alert routes moved out of
  `eba_public_analysis` with unchanged paths/responses. Golden: 4367 prod alerts recomputed identical,
  hypotheses identical, openapi unchanged.
- Stage R-1 (2026-11-25): structural refactor, behaviour unchanged. Application code stays in
  `app/`; every terminal command moved to `scripts/` (`data/`, `ml/`, `figures/`, `hypotheses/`,
  see `scripts/README.md`). `python -m app` now only has `serve` and `worker`. Hypotheses H1a-H5,
  statistics, SMOTE comparison and the R1 margin grid moved out of `app/`; hypotheses settings in
  `config/ml.yaml: hypotheses`. Test enforces app never imports scripts. Golden check (a)
  hypotheses on T3_primary identical; (b) retrain into `data/ml/R1_golden` compared with
  `scripts.ml.compare_runs`. openapi.yaml unchanged.
- Stage ML-R-A (2026-11-24): pure structural refactor of `pipeline.py` —
  bit-identical outputs guaranteed. Created `config/ml.yaml` (111 L),
  domain files `thresholds.py`/`lead_time.py`/`families.py`, `application/io.py`,
  `application/training/` (10 files), `application/evaluation/` (9 files),
  deprecated `pipeline.py` shim, CLI `__main__.py`, 23 unit tests in
  `tests/unit/test_ml_domain.py`, and `tests/golden_compare.py`. All new files
  ≤200 L, all new functions ≤50 L. 111 unit tests pass. Next = ML-R-B (bug fixes).
- Stage T-0 (2026-11-24): counted instability events under thesis §3 definitions
  (read-only, `scripts/count_events.py`). E1 (12-month breach of CET1<7%,
  Tier1<8.5%, Total<10.5%) yielded too few qualifying events for ML use; E2
  (4q CET1 decline, threshold TBD) and E3 (4q NPL increase, threshold TBD)
  provide sufficient event counts. Decision: use E2/E3 as primary targets in T-2.
- Stage T-1 (2026-11-24): removed all ML code made obsolete by thesis §3
  alignment. Deleted: T1--T5 target construction, LOEO, Sarlin-based thresholds
  in evaluation, v1.1/B4/B2 comparators, event table and event metrics in training,
  SHAP inside training, `fit_final_model`, deprecated `pipeline.py` re-export,
  `h1b.py`, `h2.py`. Stubbed: `backfill_protected_models`, `cmd_train`, `_train`
  worker handler (all raise `NotImplementedError("T-2: ...")`). `score_panel`
  job and all API routes still work. 83 unit tests pass (down from 111; 28
  thresholds/lead-time tests removed). HSH confirmed: bank_id 24
  (Hamburg Commercial Bank AG) = bank_id 185 (HSH Beteiligungs Management GmbH)
  via previous_leis crosswalk. Next = T-2 (E2/E3 label functions, R0/R1
  benchmarks, F2 operating point, H1b/H2 rewrites).
- Stage T-2 (2026-11-24): implemented thesis §3 target labels, benchmarks,
  operating point and hypotheses on top of T-1 code. New modules:
  `domain/labels.py` (E1/E2/E3/E2_or_E3, NPL-break exclusion, tail thresholds),
  `domain/rules.py` (R0/R1 alert, choose_r1_margin), `domain/operating_point.py`
  (F2-maximising frozen threshold). Updated: `training/train.py` (uses
  `build_labels`, saves `r1_margin`/`operating_point_threshold`),
  `training/assembly.py` (new fields), `training/final_test.py` (returns
  `test_predictions`), `evaluation/context.py` (panel_hash verify, conn field),
  `evaluation/h1b.py` (equal-volume recall, cluster bootstrap, v1.1 descriptive),
  `evaluation/h2.py` (lead-time, Wilcoxon), `evaluation/h5.py` (OOF SHAP per
  fold, LinearExplainer for LR), `evaluation/hypotheses.py` (H1b/H2 restored),
  `__main__.py` (--label flag), `worker_handlers.py` (_train re-enabled).
  `config/ml.yaml` updated with r0_levels, label, tail_quantile, margins grid.
  `docs/design/thesis_alignment.md` written. 95 unit tests pass (12 new label
  tests including T-0 reproduction). Integration test skips when eba_test is
  empty. Background train launched into `data/ml/T2_primary/`. Next = T-3.

- Stage T-3 (2026-11-25): reproducible primary ML run (T3_primary) + sensitivity
  analyses. T3_primary: E2_or_E3, q=0.95, table35, robustness → LR selected
  (OOF PR=0.220, test PR=0.206). T3_E3: E3-only → XGB (required empty-fold dtype
  fix). T3_q975: q=0.975 → LR. T3_E2low skipped (6 banks < threshold). SMOTE
  embedded. Reproducibility verified byte-identical. docs/design/T3_sensitivity.md
  written from JSON.

- Stage T-4 (2026-11-25): thesis-T3-primary models in registry and app. LR
  champion for (E2_or_E3, semiannual); RF + XGB validated+protected. Old stage5c
  T5 models superseded (note in model_card). Operating_point_f2 threshold replaces
  matched_far/max_ur_0_9. score_panel: 2502 R0-compliant rows scored (1074 alerts),
  14 R0-breach rows flagged. API: label (E1/E2/E3/E2_or_E3) + tail_quantile
  validated; unknown → 422. 111 unit tests pass. openapi.yaml regenerated.

- Stage 0: make the project installable and testable (2026-11-12)
- Stage 1a: set-based staging-to-fact promotion (2026-11-12); measured
  benchmark improved from about 34.1s to about 4.8s for 100,000 rows on the local
  PostgreSQL setup (promotion-only measurement)
- Stage 1b: fact uniqueness and data-safety guards (2026-11-12)
- Stage 1c: bounded worker retries, give-up handling, job-kind migration, and
  removal of duplicate processing public endpoints (2026-11-12)
- Stage 1d: real-file pipeline performance limits (2026-11-12); stage 9.24s,
  validation 13.10s, load 26.48s

## Stage 2a

- Done (2026-11-14): real-file design analysis for item mappings, column drift,
  bank metadata, and `fact_sov`; see
  [data inventory](design/data_inventory.md),
  [item dictionary](design/item_dictionary.md),
  [column drift](design/column_drift.md),
  [bank metadata](design/bank_metadata.md), and
  [fact_sov](design/fact_sov.md).

## Stage 2b

- Done (2026-11-14): optional-column ingestion, source spreadsheet locations,
  generic bank-list discovery, and real-edition staging/validation; see
  [results](design/stage2b_results.md).

## Stage 2b-fix

- Done (2026-11-14): 2018/2019 grouped-thousands amounts are normalised during
  staging; exact duplicates are informational and deduplicated at load time;
  see [results](design/stage2b_results.md).

## Stage 2b-decision

- Done (2026-11-14): applied the two final 2020S owner exclusions, validated
  with zero errors, and loaded the edition successfully. Four conflicting rows
  were excluded and 127 distinct fact banks were loaded; see
  [results](design/stage2b_results.md).

### Data decisions

- `2020s-2020501-bng-exclude`: exclude both conflicting 2020501 values for
  BNG Bank N.V.
- `2020s-2020502-bng-exclude`: exclude both conflicting 2020502 values for
  BNG Bank N.V.
- Source of truth: [config/data_decisions.yaml](../config/data_decisions.yaml).

## Stage 2c

- Done (2026-11-14): promoted `tr_sov` into `fact_sov` with aggregate exclusion,
  source locations, nullable identity `country + accounting_portfolio +
  maturity`, and a `NULLS NOT DISTINCT` unique index. Public analysis now
  supports `sov`; see [results](design/stage2c_results.md).

## Stage 2d

- Done (2026-11-14): built the cross-edition SDD chain in the existing
  `indicator` dictionary, added `indicator_code_map`, and documented coverage,
  Table 3.4 chains, and unresolved gap candidates in
  [the report](design/item_dictionary_report.md). Existing facts were not
  migrated; every edition must be reloaded in Stage 2e.

## Stage 2d-verify

- Done (2026-11-14): fixed dataset derivation for historical SDD rows, reduced
  master indicators from 1,121 to 390, retained 3,126 mappings, isolated
  sovereign template changes, and completed the required TEST reload proof for
  2015, 2016, 2019, and 2025.

## Changes for the React UI

- The ingest worker job kind is now `stage` instead of `validate`; clients
  should read job kinds from `/api/meta`.
- Job responses now include `attempts`.
- The processing-module `/api/periods` and
  `/api/versions/{version_id}/datasets/{dataset}/preview` routes were removed;
  use `/api/public/periods` and `/api/public/versions/{version_id}/datasets/{dataset}/preview`.
- Public analysis now also exposes the additive `sov` and `tr_sov` datasets.
- ML screens should use `/api/ml` for datasets, experiments, model registry,
  champion predictions, comparison, and options-driven controls.
- Alert screens should use the read-only `/api/public/alerts/*` and
  `/api/public/banks/{bank_id}/alerts` endpoints.
- Stage 3d adds `/api/public/report-types`, cascading years and quarters,
  `/api/public/banks` and bank panels, panel cross-sections and feature
  definitions, plus raw `/api/public/indicators/{indicator_id}/series`.

## Next step

- Stage 2 closed (2026-11-15): corrected the 2015 capital-ratio dictionary
  chain, completed the TEST/DEV rehearsal, backed up and reloaded production
  through all 12 editions, and passed checks a–g. See
  [the final report](design/stage2_final_report.md).
- Stage 2e rehearsal (2026-11-15): completed the full twelve-edition rehearsal.
- Stage 2e 2-smoke (2026-11-15): production smoke checks passed.
- Stage 2e 2-preflight (2026-11-15): production preflight checks passed.
- Stage 2e-dev (2026-11-15): DEV full reload completed.
- Stage 2e-prod (2026-11-15): production full reload completed.
- Stage 2e-cleanup (2026-11-15): storage and temporary data cleanup completed.
- Stage 3b (2026-11-15): dimension decoding configurations generated,
  verification checks A--C passed, and the final panel design recorded.
- Stage 3c (2026-11-15): panel builder implemented and production panel
  rebuilt; see [panel statistics](design/panel_stats.md).
- Stage 3c-fix (2026-11-15): calendar-aligned QoQ/YoY growth, configurable
  MAD outlier detection, 2016 NPL continuity proof, extreme-value review, and
  production rebuild completed; see [panel statistics](design/panel_stats.md).
- Stage 3c-fix-2 (2026-11-15): independent calendar-join verification returned
  zero YoY and QoQ mismatches, per-period outliers were restored, leverage
  reporting errors were nulled, and production was rebuilt; see
  [panel statistics](design/panel_stats.md).
- Stage 3d (2026-11-15): completed the loan-definition and specialist checks,
  specialist configuration, and additive public report, bank, panel,
  cross-section, feature, and raw-indicator endpoints.
- Stage 3d-fix (2026-11-15): corrected the 202006 finding to a permanent
  `tr_cre` definition change, found no separate Exposure row to subtract,
  applied `series_break` handling, rebuilt production, and documented the
  evidence in [panel statistics](design/panel_stats.md).
- Stage 3 closed (2026-11-15): panel checks and public analysis contract are
  complete.
- Stage 4a (2026-11-16): rule-engine design drafted in
  [rule_engine.md](design/rule_engine.md), with EU/EBA and BNM profiles and an
  empty event-catalogue format.
- Stage 4b (2026-11-16): migration 011 added the atomic `alert` table,
  profile evaluator and `evaluate_rules` worker kind; EU/EBA alerts were
  evaluated on production. The schema now has 16 logical tables; see
  [rule results](design/rule_results.md).
- Stage 4b-calibrate (2026-11-16): replaced correlated-rule summation with
  fixed family-maximum scoring, preserved the historical 4b profile SHA,
  evaluated the calibrated EU/EBA profile on production, and documented the
  before/after results in [rule results](design/rule_results.md).
- Stage 4b-final (2026-11-16): froze EU/EBA profile v1.0, moved persistence
  into feature families, reduced relative severity, added public-funding
  specialists, rebuilt panel flags, and reevaluated production.
- Stage 4c done (2026-11-16): added read-only public alert profile, summary,
  period, bank timeline, and detail endpoints with old-format compatibility.
- Stage 4c-fix (2026-11-16): fixed profile resolution to use the latest
  evaluated alert SHA from the database, with name/full-SHA/prefix support;
  the previous YAML/path resolution caused production bank timelines to 404.
- Next = Stage 4c-ui (React alert screens), then Stage 4d evaluation once
  `config/events.yaml` is curated.
- Environments: `eba` is production via `DATABASE_URL`, `eba_test` is test via
  `TEST_DATABASE_URL`, and production storage is
  `/var/projects/python/eba_analyst/prod/eba_storage`.

## Backlog

- Stage 3: panel_row (Table 3.4 indicators) + time-series and report->year->quarter endpoints
- Stage 4: configurable rule engine (EU/EBA, BNM) + alert table
- Stage 5: ML + temporal CV + SHAP
- Stage 6: auth, safe public scatter, approve/cancel import, Docker
- Stage 7: BNM pilot

## Decisions

- Local only
- A new import for a quarter deactivates the previous version
- The schema now has 15 tables
- The UI is a separate React repository

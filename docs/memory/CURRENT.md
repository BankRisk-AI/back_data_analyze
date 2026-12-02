# Current Project State

## Status
Stage R-1 complete (2026-11-25): structural refactor. `app/` = API, worker, services, domain; all terminal commands in `scripts/` (see `scripts/README.md`); thesis hypotheses in `scripts/hypotheses/` (`python -m scripts.hypotheses.main --run <dir> [--quick]`). `python -m app` only has `serve` and `worker`. Behaviour unchanged: golden (a) hypotheses on T3_primary identical; golden (b) retrain in `data/ml/R1_golden` is verified with `python -m scripts.ml.compare_runs data/ml/T3_primary data/ml/R1_golden` (log: R1 background run).
Previous: T-4c (test suite cannot touch prod; DATABASE_URL locked to eba_test). 110 unit tests pass.

## CH6-RULES-CHECK (2026-12-02)
Read-only check of thesis 6.2 on the 529 T-7 test rows: red 22/6, amber+red 307/19, XGB pooled top22 2, per-period-22 3, per-period 10% 57/6 all reproduce; unions red+pp22 36/7, red+top22 38/6, red+pp10% 68/7. v1.1 without the 6 dashboard-source rules (scratch copy outside the repo): red 0/0, amber+red 70/12. Evidence `docs/thesis/ch6_files/ch6_rules_check.md` + `_events.csv`; profile sha unchanged (28a28fa0...).

## BNM-ML-2a (2026-12-02)
Read-only `GET /api/bnm/banks/{id}/ml-explore` in `app/modules/bnm_view` (login required): rows with score, rank, band_min/band_max over primary + 6 sensitivity variants, features_present, regime; cases of the bank (with BNM source_url from `config/bnm/ml_cases.yaml`); run {model_sha256, git_head} (no `created`: mtime is not provenance). Files `infrastructure/ml_explore_files.py` (read once, cached; verifies sha256 of model.joblib, DRSB1 export, ml_cases.yaml and the row count against run.json: mismatch 409 `bnm-ml-integrity`, missing files 503 `bnm-unavailable`), `application/ml_explore.py`, `presentation/ml_schemas.py` (strict, label constant). 404 `not-found` unknown bank / `bnm-no-data` no rows. Contract in `docs/design/ui_auth_contract.md`, `docs/openapi.yaml` regenerated. Tests `tests/unit/test_bnm_ml_explore_view.py`, `tests/data_processing/database/test_bnm_ml_explore_api.py`, fixture `tests/bnm_ml_fixture.py`. Next: BNM-ML-2b (UI panel, label "experimental, EU model, not validated on Moldova").

## BNM-ML-1 (2026-12-02)
Exploratory scoring of the 14 BNM banks with the frozen T-7 XGB: `scripts/bnm/ml_explore.py` (adapter, unchanged `t7_features`, primary + S1 x4 + S2 + S3), run written once to `data/bnm/ml_explore/` (protected in `app/core/protected.py`; scores, sensitivity, cases, run.json), report `scripts/bnm/ml_explore_report.py` -> `docs/audit/BNM_ML_results.md` + figure. Cases `config/bnm/ml_cases.yaml` (maib, Victoriabank, Moldindconbank special supervision from 2015-06-11, Energbank EI 2019-01-11; dates from verbatim BNM text); amendments A1-A5 are in `docs/design/bnm_ml.md` 4a/5a, written before scoring. Result: 36 of 243 rows at/above 0.172820; Energbank inconclusive (only labelled case); maib/Victoriabank/Moldindconbank descriptive only; failed banks not labelled; S3 (no ROE) changes 31 rows, S1 up to 0.58 score. No performance claim. Tests `tests/unit/test_bnm_ml_explore.py`; `make thesis-check` 2 passed. Next: BNM-ML-2 (API + UI panel labelled experimental).

## BNM-ML-0 (2026-12-02)
Design only, nothing scored: `docs/design/bnm_ml.md` (+ `bnm_ml_files/`). Feature mapping, rules, shift table, 5 candidate reference cases with BNM sources (3 withdrawals 2015, Moldindconbank EI 2016-10-20, Energbank EI 2019-01-11), pre-specified reading, 6 open questions for the owner. Findings: sovereign_hhi missing for every BNM row (XGB default branch = high side in 82% of its splits); ROE only a proxy (average equity vs RoCET1); 10-14 banks per period (14 only in 2015-06); loan growth/NPL vol shifted up vs EU training, none mostly outside range. Next: owner answers, then BNM-ML-1 (adapter + scoring into data/bnm/ml_explore/).

## BE-DOCKER-COMPOSE (2026-12-01)
`deploy/docker-compose.yml` (project `eba`; thesis Fig. 4.3): postgres:16.16 (127.0.0.1:5433), migrate (one-shot, `scripts/docker/migrate.sh` + `scripts/db/apply_grants.py`), api (no public port, healthy), worker, frontend (built from `FRONTEND_DIR`, 127.0.0.1:8080), files (profile `tools`, filebrowser v2.32.0, read-only, 127.0.0.1:8081). Secrets only in `.env.docker` (gitignored; `scripts/docker/make_env.sh`, names in `.env.docker.example`). data/ml, data/bnm, bnm_data mounted read-only. Host PostgreSQL is 18, container 16: `scripts/docker/migrate_data.sh` reads host dumps with the host pg_restore (`--no-owner --no-acl -f -`), drops `SET transaction_timeout`, loads with psql as eba_owner; refuses a non-empty container DB without `--replace`; `--verify-only`. Run 2026-12-01: eba 23 tables / 12,644,551 rows, eba_bnm 22 / 3,059, eba_archive_t3 21 / 12,652,621 (read-only), all equal; registry 3 models, T-7 champion; 83 storage files; `make thesis-check` 2 passed on the container DBs. Container eba_bnm is ahead of the host copy (migrations 017-018 applied by migrate). CI: `.github/workflows/docker.yaml` -> `scripts/ci/docker_smoke.sh` (own project `ebaci`, so `down -v` cannot touch the real volumes). Docs `deploy/README.md`. Test `tests/unit/test_compose_stack_files.py`.

## BE-API-2 (2026-12-01)
ML rows typed (`eba_ml/presentation/ml_schemas.py`: ModelRow, ModelCard, ExperimentRow, units in field descriptions). T-7 cards now carry `training {rows, events, start, end}` (2014-12-31..2020-12-31, from dataset.csv train rows in `registry_t7.training_period`); registered cards of models 1-3 refreshed via `register_t7 --refresh-card` and `register_t7_eval --refresh-card` (hashes, predictions unchanged). `config/bnm/banks.yaml`: the 3 failed banks have `date: 2015-10-16`, text `note`, `source_url` (the NBM notice); API `licence_withdrawal {year, date, note, source_url}`; failed = a `source_url` is recorded. `/api/bnm/status` and `/quarters` without data: 404 `bnm-no-data` (`BnmNoData`). Units section in `ui_auth_contract.md`. Tests `tests/unit/test_api_contract_schemas.py`.

## BE-BNM-2 (2026-12-01)
`/api/bnm/banks/{id}/series` points carry `minima_profile` + `minima` (levels read from `config/profiles/bnm_v1_*` via `regulatory_levels()`, never hard-coded); `/api/bnm/banks` `licence_withdrawal.date` (ISO) read from an optional `date` in `config/bnm/banks.yaml` (**the file has only `year` today: date is null until the owner adds a sourced date**); `GET /api/bnm/periods`. Tests in `tests/unit/test_bnm_view.py`, `tests/data_processing/database/test_bnm_view_api.py`.

## BE-ML-BANK (2026-12-01)
Read-only `GET /api/ml/banks/{bank_id}/scores?period=YYYY-MM` and `/history?model_id=` (code `eba_ml/application/bank_scores.py`, schemas `presentation/bank_schemas.py`, contract in `docs/design/ui_auth_contract.md`, OpenAPI regenerated). Models = champion + evaluation models; rank by `rank()` over the default mode's probability per period; `no_score_reason` codes specialist_institution / not_a_scoring_period / missing_features / no_panel_row. Period matched by calendar month (stored period_end may not be month-end in synthetic data). Tests `tests/data_processing/database/test_ml_bank_scores.py`.

## T7-MODELS (2026-12-01)
T-7 LR and RF registered as evaluation models (ids 2, 3 in `eba`: `thesis-T7-eval-lr`, `thesis-T7-eval-rf`; protected, status validated, never champion; card `role` "evaluation model", `operating_point*` null). Refit (`python -m scripts.ml.t7.eval_models --bundle data/ml/T7_final --out data/ml/T7_eval`, canonical row order) equals results.json exactly (diff 0.0 for ROC-AUC, PR-AUC, recall/precision top 10%). Files `data/ml/T7_eval/{lr,rf}/` (model.joblib, model_card.json, model.sha256), protected path, write once. Register + score: `python -m scripts.ml.register_t7_eval --dir data/ml/T7_eval` (`registry_t7_eval.py`). Scored in `top_10pct_per_period` only (2513 rows, 259 alerts each; LR SHAP = coef x standardised value, indicator columns `<f>:missing`). Job change: the claim overwrites `job.message`, so `model=<id>` was never read; `score_panel` is now one job that rescores every champion + evaluation model (`_scorable_models`; hook queues one job). Tests `tests/data_processing/database/test_t7_eval_models.py`.

## T7-FIX (2026-11-30)
T-7 alert modes, reproducibility, tests. Default mode `top_10pct_per_period` (card `default_alert_mode`; `list_predictions` shows only it unless a setting is asked). Fixed-threshold mode `operating_point_validation_f2` = F2-optimal threshold on the out-of-fold validation predictions 2016-2020 = 0.172820 (test: 37 alerts, 4 caught, precision 0.108, recall 0.190); the test-derived 0.117752 and the name `operating_point_f2` are gone for T-7 (migration 018 widens the check; T3 keeps its name). Both modes store SHAP top 5. Cause of the refit mismatch: XGBoost `subsample=0.9` depends on training-row order; the stored model was trained in (period, bank_id) order, `dataset.csv` is sorted (period, unit, bank_id). `scripts/ml/t7/models.canonical_key` now fixes the order (numbers unchanged); `python -m scripts.ml.t7.oof_rerun --bundle data/ml/T7_final --out data/ml/current/T7` reproduces the stored model score for score and the CV PR-AUC of the card, writes `oof_predictions.csv` and `validation_threshold.json`. Register/refresh: `scripts/ml/register_t7.py --dir ... --validation ... [--refresh-card]`. Tests: `tests/unit/test_t7_registry_checks.py`, `tests/data_processing/database/test_t7_registry_scoring.py` (incl. byte-identical reruns). `.gitattributes`: `data/ml/** -text`, `bnm_data/** -text`.

## T7-REG (2026-11-30)
T-7 final model registered in `eba` (model_id 1, `thesis-T7-final-xgb`, protected, champion via `service.promote_model`; audit rows create/promote/score_panel). App code: `eba_ml/application/registry_t7.py` (verifies sha256, threshold superseded by T7-FIX (was a test-derived 0.117752)), `score_t7.py` (score_panel branch when card `feature_set=t7_final`; no R0 branch), `domain/t7_features.py` (port of analysis features, test vs scripts). Run: `python -m scripts.ml.register_t7 --dir data/ml/T7_final`. Panel scored: 2513 rows, 527 alerts at the threshold (+259 top_10pct_per_period). Note: dataset.csv in T7_final has LF endings, manifest sha256 is of the CRLF original (accepted by the verifier). `make thesis-check` needs THESIS_DATABASE_URL / THESIS_T7_DATABASE_URL in the environment (else skipped); both pass. T3 stays the pre-specified result.

## BNM-1 phase B (2026-11-30): H4 supported (strict)
Path (a) run on DB `eba_bnm` (`BNM_DATABASE_URL`; guard `scripts/bnm/guard.py` refuses eba, eba_archive_t3, eba_prepared, eba_test). `git diff fd840f2 -- app/` and the rule-engine diff are empty. Config `config/bnm/*`, `config/dimensions/BNM.yaml`, `config/profiles/bnm_v1_{old,basel3}.yaml`; scripts `scripts/bnm/` (convert_drsb1 -> load_bnm -> run_h4, run from the repo root with scratch dirs); run files `data/bnm/H4_run/`; results `docs/audit/H4_results.md`; design `docs/design/bnm_h4.md`. Result: old 163 rows 155 green / 8 red (the 3 failed banks), Basel III 326 green; R0 = engine red on every row. LCR/concentration only descriptive (closed feature set). Thresholds: Reg. 109/2018 par. 130 (5.5/7.5/10%), Reg. 110/2018 par. 9 (2.5% buffer band); original 2018 text of 109 still to confirm. R1 margin 0.025 (T7_final), 0.20 sensitivity. BNM-1c: descriptive breaches 118 -> 108 (2019Q2 overlap double count fixed; units confirmed percent); NPL sensitivity (`bnm_v1_*_npl_eba.yaml`, `--variant _npl_eba`, output `data/bnm/H4_run/sensitivity_npl_eba/`) is not the H4 result; sections 8-10 of H4_results.md. Next: owner review; confirm Reg. 109 original wording.

## BNM-UI-1 (2026-11-30)
Read-only API `GET /api/bnm/{banks,status,banks/{id}/series,banks/{id}/quarters/{period}}` in `app/modules/bnm_view/` (layers domain/application/infrastructure/presentation; registered in `app/modules/__init__.py`). Needs login (any user); 503 `bnm-unavailable` when `BNM_DATABASE_URL` is unset, names eba/eba_archive_t3/eba_prepared, or the H4 run files are missing. Panel values from eba_bnm via `load_panel` on a read-only session; statuses/rules/descriptive checks from `data/bnm/H4_run/` (+ sensitivity_npl_eba) and `config/profiles/bnm_*` (read only, never modified). Tests: `tests/unit/test_bnm_view.py`, `tests/data_processing/database/test_bnm_view_api.py` (eba_test as stand-in). OpenAPI regenerated, contract in `docs/design/ui_auth_contract.md`.
BNM-UI-1b: bank status `active|failed|no_longer_reported` (failed only with a recorded `licence_withdrawal` source in `config/bnm/banks.yaml`); `data/bnm/H4_run/` frozen (run_h4 refuses it), operational runs in `data/bnm/current/` (`run_h4 --out`, default), API reads `BNM_RUN_DIR` (default current, else H4_run) and every response has `run` (h4_record|current, date, source sha256).

## FIX-C (2026-11-30): CI with PostgreSQL and a working container (TST-01, ARC-04)
CI (`.github/workflows/test.yaml`): `postgres:16` service, `scripts/ci/setup_test_db.sh` (database `eba_test`, the three roles via `scripts/db/roles.sql`, generated passwords kept in the job only), `init_db --target test` as owner, then `pytest tests --ignore=tests/data_processing/real_files` as the application role (real-file and thesis tests stay out). Not yet run on GitHub; rehearsed in a clean copy against postgres:16: 590 passed, 1 skipped. Container: Dockerfile copies `app/`, `config/` and the operator scripts, runtime requirements only (`requirements-dev.txt` now holds pytest, httpx, ruff), 0.0.0.0, HEALTHCHECK, `.dockerignore`; UI via `/app/ui` (EBA_UI_DIR), BNM run folder via `/app/data/bnm`, ML via `/app/data/ml`, uploads `/data/storage`; `docs/ops/docker.md`. Smoke-checked in containers (health, login, BNM view, worker, refusal as owner).

## FIX-B (2026-11-30): least-privilege database roles (SEC-01, SEC-02)
Repository + eba_test done, **production not yet applied** (owner runs `docs/ops/db_roles.md`: pg_dump, `scripts/db/roles.sql`, `transfer_ownership.sql`, `grants.sql`, `.env`, init_db for migration 017, verification, rollback incl. `rollback_ownership.sql`). Roles `eba_owner` (owns, migrations), `eba_app` (DML; audit_log SELECT/INSERT only; staging tables), `eba_bnm_ro` (SELECT bank/dataset_version/panel_row on eba_bnm). Settings: `DATABASE_URL`=eba_app, `MIGRATION_DATABASE_URL`=eba_owner (fallback DATABASE_URL), `connect(owner=True)`, `select_target(owner=True)` for init_db/reset_data/rebuild_all/smoke, BNM load scripts derive the owner URL; `app/core/database/role_check.py` refuses superuser/owner in production at API and worker start. Migration 017: statement trigger refuses TRUNCATE of audit_log unless an owner session sets `eba.allow_audit_truncate='on'`. Tests: `TEST_DATABASE_URL`=eba_app, `TEST_MIGRATION_DATABASE_URL`=eba_owner, `TEST_BNM_RO_DATABASE_URL`=eba_bnm_ro (all eba_test; my local `.env` was changed to these, mode 600; old file kept outside the repo); `db.admin` is the owner cursor for TRUNCATE/DDL in tests; `test_db_roles.py`.

## FIX-A (2026-11-30): thesis results and data integrity (BACKEND-AUDIT-1)
Fixed: DAT-01 (importer: edition allowlist `config/editions.yaml`, `EBA_JURISDICTION` per database default `eu`, `scripts/bnm` set `bnm`; unknown/foreign editions refused before any write; a load never deactivates a version of another family; `app/modules/eba_ingest/{domain/edition_policy,application/edition_guard}.py`), SEC-06 (`assert_writable` in `app/core/protected.py`, H4_run protected, script defaults moved to `data/ml/current/...`), DAT-06 (`make thesis-check`: `THESIS_DATABASE_URL`=eba_archive_t3 for T3, `THESIS_T7_DATABASE_URL`=eba for T-7; both pass, read-only, deselected by default), DAT-02 (`recover_stale_jobs` handles NULL heartbeat+start via created_at, `--orphan-after`; job 37 of eba_archive_t3 left as historical), OPS-02 (`ruff check app tests` passes), plus SEC-05 and OPS-05. BNM strict path re-verified at this HEAD in eba_test configured as bnm (489 rows, identical to eba_bnm and to the H4 record). Status per finding: `docs/audit/BACKEND-AUDIT-1.md`. Still open from the audit top 10: SEC-01 (app role is superuser), SEC-02 (audit_log TRUNCATE), DAT-07 (tag h4-result missing), TST-01 (CI without Postgres), ARC-04 (Dockerfile). Tests that load data now run with an allowlist extended by fixture labels (`tests/data/editions_test.yaml` via `EBA_EDITIONS_FILE`, set in `tests/data_processing/conftest.py`).

## STAGE-6 AUTH (2026-11-29)
JWT authentication + roles `user`/`admin`: `app/modules/auth/`, migration `core/016_auth.sql` (applied to `eba_test`; **not yet to `eba`**: owner runs `python -m scripts.data.init_db --target prod`), `config/auth.yaml`, `JWT_SECRET` in `.env` (required), first admin `python -m app create-admin --username NAME`. Every route needs a login except login/refresh/logout and `GET /api/health` (status only); admin-only routes = import upload/load/validation/drop staging, ML dataset/train/cancel/promote/archive/delete, user management, audit. Browser: HttpOnly cookies + `X-CSRF-Token`; scripts: Bearer. `audit_log` append-only (row trigger). Design `docs/design/auth.md`, UI contract `docs/design/ui_auth_contract.md`. Dependencies `argon2-cffi`, `PyJWT` (`requirements.txt`).

## T-7 (2026-11-29)
Revised design (post-hoc) on the rebuilt `eba`: `python -m scripts.ml.t7.run --scratch DIR`; outputs only in `data/ml/T7_final/` (README there). Checkpoint reproduced exactly (2,099 / 88 / 49 / 37 / 23; test 529 rows, 21 events). Selected XGB by best mean CV PR-AUC (0.221; LR 0.210, RF 0.202); test ROC 0.753, PR-AUC 0.099 (base 0.040), wide CIs. H1a, H1b, H3 not supported (H3 as chapter 3 defines it (trend = loan_growth_yoy): mean CV dROC-AUC +0.008, Wilcoxon exploratory, test dROC -0.019 CI includes 0), H2 descriptive only, H5 not supported (Table 3.6 families: Earnings > Asset quality > Concentration > Capital, Liquidity empty; H1a, H3, H5 aligned with chapter 3 in T-7e; T-7d also publication-aligned and implausible-value sensitivities, numbers in results.json). Results `docs/audit/T-7_results.md`, choices `docs/ml/T-7_decisions.md` (rows 4, 6, 9 confirmed: test-period data visible when chosen). Code `scripts/ml/t7/`, tests `tests/unit/test_t7_dataset.py`. Nothing registered; T3 (`data/ml/reference`) stays the pre-specified result.

## ML-CLEAN (2026-11-29)
`data/ml/` holds only `reference/` (thesis-T3-primary-lr, T3_primary proof files) and `README.md`; the rest is archived in `/home/enigma/backups/ml_archive_20261129_143841.tar.gz` (sha256 in `docs/ml/MODEL_INVENTORY.md`). `data/ml/T7_final/` added by T-7.

## REBUILD-1 (2026-11-29)
Production `eba` rebuilt from the raw files in 33 min with `scripts.data.rebuild_all` (AUD-5 identity, 24 approved crosswalk groups, panel + v1.1 alerts). Old database kept read-only as `eba_archive_t3` (T3 registry, historical alerts, old audit trail); dumps in `/home/enigma/backups/` (`eba_prod_20261129_130336`, `_130833`). ML registry in the new `eba` is empty (not re-registered). App server and worker were stopped for the run: restart them. Final label numbers (economic bank): 179 banks, E4 26, episodes 49, banks with an episode 38. See `docs/audit/REBUILD-1.md`.

## AUD-5 (2026-11-29)
Bank identity audited (106,196 fact rows of `eba` in the bank of another LEI; `eba` itself unchanged), importer fixed (D009), `scripts.data.rebuild_all.py` rebuilds from raw in 35.5 min (resumable). Next: REBUILD-1 (rebuild into a new database, compare, swap); export first what `docs/design/rebuild_from_raw.md` flags. See `docs/audit/AUD-5_bank_identity.md`.

## PROD-1 (2026-11-28)
Prod `eba` restored from `/home/enigma/backups/eba_prod_20261128_115140.dump` after the 2020S reload corrupted bank metadata/versions; verified identical to the pre-reload snapshot. Failed copy kept as DB `eba_failed_reload_20261128`. Next: fix importer (no bank-metadata merge, no active-version flip on reload) before any 2020S re-import. See `docs/audit/PROD-1_rebuild.md`.

## AUD-4
Missing-value audit (read-only): leverage 2015-12/2016-06 absent from the 2016 edition files; yoy 2020-06…2021-03 NULL by the series-break guard in `core/panel.py:403` (median −9 % across the break); 2016-12 and 2025-03 gaps are source gaps. See `docs/audit/AUD-4_missing_gaps.md`. AUD-4b done: `loan_series_break` (required). AUD-4c done (2026-11-28): both breaks now in `config/panel.yaml` (read via `core/panel_reader.py:npl_series_break/loan_series_break`; eba_ml uses the same; panel build roots need `panel.yaml`); quarterly loan growth uses the loan break; `npl_delta_qoq` NULL + series_break across the NPL break (119 rows, 12 more flag-only).; ROE sets `numerator_missing` / `denominator_missing`. Values identical (eba_test check). Prod panel not rebuilt (flags change on next rebuild).

## AUD-3 (2026-11-28)
Importer: owner exclusions are applied per file at the insert (they were never applied before: SQL template dropped them); conflicting amounts refuse the load for all tables, equal-amount copies collapse deterministically. Only 2020S differs from prod (2 BNG `fact_cre` rows, items 2520501/2520502); panel, rules and T3 unchanged; 2020S prod re-import optional. Rules read the NPL break from `config/panel.yaml` (`rule_evaluation.npl_break()`). `db` fixture empties eba_test after each test. See `docs/audit/AUD-3_import_determinism.md`.

## AUD-2
Hooks (`core/hooks.py`) run after `build_panel`: eba_rules re-evaluates, eba_ml queues score jobs. One panel reader `core/panel_reader.py:load_panel` (ML, rules, public analysis). Alerts upserted (ids kept). (Exclusion defect fixed in AUD-3.) See `docs/audit/data_flow.md`, `AUD-1b_call_flow.md`.

## AUD-1-fix
Alert API default = active profile (module.yaml), labels by sha; F5/F6 in eba_rules; v1.1 alerts rewritten in prod 2026-11-25. Open: no job/hook triggers `evaluate_rules` after a panel rebuild (run `build_reference rules`). Details: `docs/audit/AUD-1-fix.md`, `AUD-1b_call_flow.md`.

## R-3 (rule engine module)
`app/modules/eba_rules/` owns profiles, R0/R1, alert evaluation and the alert API; import only `eba_rules.public`. Config in its `config/` (module.yaml, profiles/, regulatory_levels.yaml); R0 levels and R1 margin grid no longer in `config/ml.yaml`. Frozen profile verified by sha256 at load. Boundary tests: `tests/unit/architecture/test_rules_module_boundary.py`.

## R-1 layout
- `scripts/hypotheses/` main, h1a, h1b, h2, h3, h5, stats, report, context; settings in `config/ml.yaml: hypotheses`.
- `scripts/ml/` train_thesis, sensitivity, compare_runs, r1_margin_grid, update_model_cards, smote_comparison (hook `fold_diagnostic` of `train()`), event_evaluation, evaluate_rules.
- `scripts/data/` init_db, export_openapi, import_data, reset_data, build_reference, smoke(+smoke_sample), preflight, audit_files, count_events, download_eba, ingest_cli, processing_cli. `scripts/figures/` generate, figures. `scripts/common.py` shared helpers.
- Rule: scripts import app, app never imports scripts (`tests/unit/architecture/test_scripts_dependency.py`).
- Known unrelated: `tests/integration` cannot be collected as one directory (conftest name clash, `helpers` path); `test_migrations.py` has 2 stale migration-list assertions (013/014).

## Verified environment
- Branch: `fix/bugs`
- Python: 3.12
- Backend: FastAPI + PostgreSQL
- Registered modules: `eba_ingest`, `eba_processing`,
  `eba_public_analysis`, `eba_ml`

## Current work
- T-4 complete: thesis-T3-primary experiment (id=3) registered, 3 models (LR=champion, RF/XGB=validated), all protected.
- Old stage5c models (T5): all validated with superseded note.
- score_panel last run: 2502 rows scored at operating_point_f2 (threshold=0.4916), 14 R0-breach rows.
- DB migration 013 applied: threshold constraint updated to operating_point_f2 / r0_breach.

## Active files (T-4c additions)
- `tests/conftest.py` — pytest_configure: sets DATABASE_URL=TEST_DATABASE_URL unconditionally; aborts if TEST_DATABASE_URL missing/not eba_test
- `tests/unit/test_storage_hygiene.py` — added test_no_test_module_reads_database_url_directly; fails on direct os.environ["DATABASE_URL"] in any test file

## Active files (T-4b additions)
- `tests/integration/conftest.py` — pytest_configure guard: aborts session if TEST_DATABASE_URL DB != eba_test (defense-in-depth)
- `tests/integration/test_ml_shap.py` — both tests now use DATABASE_URL (locked to eba_test); model card test skips if thesis models not seeded in test DB
- `app/core/database/migrations/core/014_ml_top10pct_threshold.sql` — adds top_10pct_per_period to CHECK; backfills migration_013_delete audit
- `app/modules/eba_ml/domain/constants.py` — THRESHOLDS now includes top_10pct_per_period
- `config/ml.yaml` — top_alert_share: 0.10
- `app/modules/eba_ml/application/worker_handlers.py` — _score: second pass inserts top_10pct_per_period rows per period
- `app/modules/eba_ml/application/service.py` — options() exposes top_alert_share; list_predictions accepts threshold_setting param
- `app/modules/eba_ml/presentation/api.py` — response_model on all 7 ML GET endpoints; threshold_setting param on /predictions
- `docs/openapi.yaml` — regenerated; all ML GET responses now have typed schemas (POST/DELETE remain {})

## Active files in eba_ml (T-4/T-7 additions)
- `app/modules/eba_ml/domain/constants.py` — THRESHOLDS=("operating_point_f2",), LABEL_OPTIONS, TAIL_QUANTILES
- `app/modules/eba_ml/application/registry.py` — import_t3_primary_experiment(); update_t3_shap_model_cards(); _global_oof_shap()
- `app/modules/eba_ml/application/worker_handlers.py` — _score: R0 filter, LinearExplainer with stored background, {"feature","value","shap"} payload
- `app/core/database/migrations/core/013_ml_operating_point.sql` — clears stale predictions, updates CHECK constraint
- `docs/openapi.yaml` — regenerated with label/tail_quantile fields in ExperimentRequest
- `tests/unit/test_ml_score_shap.py` — 2 unit tests: _global_oof_shap structure + LR determinism
- `tests/integration/test_ml_shap.py` — 2 integration tests: model card families match H5; reproducible SHAP

## Active files in eba_ml (T-2 additions)
- `app/modules/eba_ml/domain/labels.py` — E1/E2/E3/E2_or_E3 label construction, tail thresholds
- `app/modules/eba_ml/domain/rules.py` — R0/R1 alert, choose_r1_margin
- `app/modules/eba_ml/domain/operating_point.py` — F2-maximising threshold, frozen on OOF
- `config/ml.yaml` — r0_levels, label, tail_quantile, margins grid, operating_point
- `app/modules/eba_ml/application/training/train.py` — full orchestrator with build_labels
- `app/modules/eba_ml/application/training/assembly.py` — extended result dict
- `app/modules/eba_ml/application/training/final_test.py` — returns test_predictions
- `app/modules/eba_ml/application/worker_handlers.py` — _train re-enabled
- `docs/design/thesis_alignment.md` — key design decisions
- `tests/unit/test_ml_labels.py` — 12 new tests including T-0 reproduction

## Deleted in T-1
- `app/modules/eba_ml/domain/thresholds.py`
- `app/modules/eba_ml/domain/lead_time.py`
- `app/modules/eba_ml/application/pipeline.py` (deprecated shim)
- `app/modules/eba_ml/application/training/comparators.py`

## Test structure
- `tests/unit/` — 95 tests, no DB; runs in CI.
- `tests/integration/` — test_ml_e2e.py skips if eba_test is empty.
- `tests/conftest.py` — shared fixtures (`db`, `database_url`, `write_csv`).

## Important constraints
- Keep `.github/prompts/prompt.txt` as the single task prompt.
- Never expose `.env` secrets.
- `TEST_DATABASE_URL` must point only to a disposable test database.
- Test setup drops and recreates `public` and `staging`.
- Do not commit or push unless explicitly requested.

## Verification
- 111 unit tests pass: `pytest tests/unit/`
- GitHub Actions runs `pytest tests/unit/ tests/integration/ -v`.

## Bugs fixed (T-2c → T-2e)
- `io.py:write_json`: `os.chmod(tmp, 0o644)` before rename — mkstemp created 600 files
- `smote.py:34`: guard `if n_pos < 6: return None` was already in place (prior fix)
- `h5.py` (T-2e): `get_feature_names_out()` per fold replaces `[:, :n_base]` slicing — `SimpleImputer` drops all-NaN columns from output entirely (confirmed by unit test); positional slicing misaligned SHAP for LR. Indicator columns dropped from family sums.

## Key T-2e/T-2f findings
- LR folds 1–3: 0/1/1 non-zero coefs → near-constant predictions → ROC-AUC ≈ 0.50 explained
- Final LR: 3 coefs (cet1_ratio +0.349, total_capital_ratio +0.049, npl_ratio +0.208)
- H5 after fix: Asset_quality #1 > Capital #2 > Earnings #3 (unchanged ranking)
- R1 alert share at 20pp margin: 98.2% → degenerate; 5 missed positives all have headroom > 20pp
- Fixed-share sensitivity: ML recall 0.282 vs R1 0.026 at 10% share, CI [+0.056, +0.487]
- E2_rel (forward CET1 rel ≤ −12.80%): 105 rows, 61 banks, mean CET1 21.3%
- Reproducibility: `random_state=SEED` added to LR in model_factory; hypotheses.json now byte-identical

## T-7 summary (SHAP in the app)
- `update_t3_shap_model_cards()` computes OOF SHAP fold-by-fold (matches H5 primary exactly, bit-identical).
- LR background (all training rows, imputer+scaler transformed) stored in ArtifactStore; sha in model_card as `shap_background_sha256`.
- _score uses LinearExplainer with stored background for LR; TreeExplainer for RF/XGB.
- Payload format: `[{"feature": base_name, "value": raw_float_or_null, "shap": signed_float}]` (positive = raises risk).
- Model card `shap_note` explains E2_or_E3 vs E3-only sign difference (thesis §3.4).
- Global SHAP families verified bit-identical to T3_primary/hypotheses.json H5.primary.

## Next step
T-4b complete. All 5 items done.

## DOCS-AUTH (2026-11-29)
`/api/auth/token` returns the access token only (no refresh token; `/api/auth/token/refresh` removed). OpenAPI has an `HTTPBearer` scheme on every non-public operation. `/docs`, `/redoc`, `/openapi.json` need no login only with `EBA_ENABLE_DOCS=1` and `EBA_ENV=development`; otherwise login (off by default). New setting `EBA_ENV` (default production). Tests in `tests/data_processing/database/auth/test_auth_api.py`.

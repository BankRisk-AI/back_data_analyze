# Chapter 5 inputs (CH5-DATA, 2026-11-30)

Read-only collection. Repository HEAD `c6cc4ac` (merge of PR #11, which contains the T7-REG code; it was committed after my T7-REG report). Database access: SELECT only (`eba`); nothing was written.
Copies (unchanged) are in `docs/thesis/ch5_files/`: `Dockerfile`, `.dockerignore`, `Makefile`, `pyproject.toml` (holds the ruff configuration), `requirements.txt`,
`requirements-dev.txt`, `wf_*.yaml` (= `.github/workflows/*.yaml`, prefix `wf_` added to the file name), `design_auth.md`, `design_rebuild_from_raw.md`, `design_bnm_h4.md`
(= `docs/design/*`), `BACKEND-AUDIT-1.md`, `T-7_decisions.md`, `eu_eba_v1.1.yaml`, `bnm_v1_old.yaml`, `bnm_v1_basel3.yaml`.
**There is no `docker-compose.yml`** (none in the repository root; `docs/ops/docker.md:39-44` uses `docker run` commands, although `Dockerfile:6` says "a compose example").
There is no separate ruff file (`ruff.toml`/`.ruff.toml` absent): the configuration is `pyproject.toml:2-14` (py312, line length 199, rules E, F, I, src app and tests).

> **Update T7-FIX (same day):** items B2, C5 and C6 below describe the state before T7-FIX. Now: fixed mode `operating_point_validation_f2` = 0.172820 (validation F2, not test derived), default mode `top_10pct_per_period`; the refit mismatch is explained (training-row order) and fixed; registry/scoring code has tests. See `docs/memory/CURRENT.md` (T7-FIX).

## A. Structure

### A1. Migrations 001-017 (`app/core/database/migrations/core/`)
| file | what it does |
|---|---|
| 001_baseline.sql | Creates the 13 base tables (`app_user`, `audit_log`, `bank`, `indicator`, `import_batch`, `source_file`, `job`, `decision_log`, `dataset_version`, `fact_oth`, `fact_cre`, `fact_mrk`, `panel_row`; lines 6-119). |
| 002_job_heartbeat.sql | Adds progress, message, started_at and heartbeat_at to `job`, new job states and module-defined job kinds (idempotent upgrade of older states). |
| 003_chapter4_views.sql | Creates the file-shaped views `v_tr_oth` ... for chapter 4; no table is added or changed. |
| 004_fact_unique.sql | Refuses to run if duplicates exist, then adds unique indexes `fact_oth_unique`, `fact_cre_unique`, `fact_mrk_unique` (lines 18, 39, 58). |
| 005_job_attempts.sql | Adds `job.attempts` (retry counter of the worker). |
| 006_job_kind_stage.sql | Renames job kind `validate` to `stage`, maps status `done` to `completed`, drops the fixed kind check. |
| 007_fact_source_location.sql | Adds source row, column and sheet columns to the fact tables (provenance of every amount). |
| 008_fact_sov.sql | Creates `fact_sov` (sovereign exposures) with its unique index. |
| 009_indicator_code_map.sql | Adds first/last seen edition to `indicator` and creates `indicator_code_map` (edition, dataset, source item to indicator), with a duplicate guard. |
| 010_panel_provenance.sql | Adds `panel_row.build_provenance` (jsonb). |
| 011_alert.sql | Creates `alert` (bank, version, profile name and sha256, score, ...) and its profile/period index. |
| 012_ml.sql | Creates the ML registry: `ml_dataset`, `ml_experiment`, `ml_model` (one champion per target and grid), `ml_prediction`. |
| 013_ml_operating_point.sql | Deletes the old predictions and restricts `threshold_setting` to `operating_point_f2` and `r0_breach`. |
| 014_ml_top10pct_threshold.sql | Adds the setting `top_10pct_per_period` and back-fills the audit entry of 013. |
| 015_bank_metadata_edition.sql | Adds `bank.metadata_edition`: the newest edition decides bank metadata (AUD-5). |
| 016_auth.sql | Roles `user`/`admin`, case-insensitive unique user name, `refresh_token`, append-only `audit_log` (row trigger), authors of jobs and experiments. |
| 017_audit_log_no_truncate.sql | Statement trigger that refuses `TRUNCATE` of `audit_log` unless an owner session sets `eba.allow_audit_truncate` (FIX-B). |

(012 also adds the `protected` flag to `ml_model`, `ml_dataset` and `ml_experiment`, lines 41, 64, 65.)

### A2. Validation rules V01-V13
Definitions: `app/modules/eba_processing/domain/rules.py:16-28` (code, name, severity, description); checks: `app/modules/eba_processing/infrastructure/validation_sql.py` (function per rule, list at lines 213-214).
| code | severity | what it checks | code line |
|---|---|---|---|
| V01 | error | lei_code, period and item are not empty | validation_sql.py:59 |
| V02 | error | no duplicate identity (LEI, country, period, item, dimensions); conflicting amounts are errors unless a data decision resolves them; exact copies are info | :91-116 |
| V03 | error | every non-empty amount is a number | :126 |
| V04 | warning | rows with an empty amount | :131 |
| V05 | error | period is YYYYMM with month 01-12 | :136 |
| V06 | warning | period is a quarter end (03, 06, 09, 12) | :141 |
| V07 | error | LEI is 20 alphanumeric characters (aggregate bucket exempt) | :146 |
| V08 | warning | country code is two upper-case letters | :151 |
| V09 | warning | one label per item | :161 |
| V10 | info | panel balance: number of banks between periods; banks entering or leaving are listed | :174 |
| V11 | info | outliers: amount more than 3 IQR outside the quartiles of its (item, period); listed, never removed | :193 |
| V12 | info | rows of the aggregate bucket "All other banks" are counted (excluded in the next step) | :198 |
| V13 | warning | columns with no value at all | :210 |

### A3. `app/` tree (two levels)
- `app/`: `__main__.py`, `main.py` (API), `worker.py` (worker composition root).
- `app/core/`: `api/`, `config`, `database/` (`connection.py`, `migrator.py`, `schema_manager.py`, `role_check.py`, `migrations/`), `worker/` (`worker.py`, `registry.py`), `panel.py`, `panel_reader.py`, `read_session.py`, `protected.py`, `hooks.py`, `module.py`, `specialists.py`, `dimensions.py`, `dictionary.py`, `data_decisions.py`, `preflight.py`, `exceptions.py`, `logging.py`.
- `app/shared/`: `sql/`, `staging.py`.
- `app/modules/` (each with `module.py` and the layers `application/ domain/ infrastructure/ presentation/`, except where noted):
  - `auth/` (also `public.py`), `bnm_view/`, `eba_ingest/` (also `config.py`), `eba_processing/`, `eba_public_analysis/`, `eba_ml/` (also `README.md`), `eba_rules/` (also `config/`, `public.py`, `README.md`).
- **`eba_ml`** layers: `application/` (`config.py`, `dataset.py`, `hooks.py`, `io.py`, `lifecycle.py`, `models.py`, `registry.py`, `registry_t7.py`, `score_t7.py`, `service.py`, `worker_handlers.py`, `training/` = `assembly, final_test, metrics, oof, search, trainers, train`), `domain/` (`constants, exceptions, labels, metrics, operating_point, t7_features`), `infrastructure/` (`artifacts.py`), `presentation/` (`api.py`). There is **no** `evaluation/` subfolder (the auto-memory note that mentions one is out of date).
- **`eba_rules`** layers: `application/` (`alert_queries, evaluate, handler, hooks, profiles`), `domain/` (`alert_level, constants, levels, profile_schema, rule_evaluation`), `infrastructure/` (`alert_repository.py`), `presentation/` (`router.py, schemas.py`), `config/` (`module.yaml`, `regulatory_levels.yaml`, `profiles/`), `public.py` (the only import surface for other modules).

### A4. Docker as it is now (no compose file)
- **Image** (`Dockerfile`): `python:3.12-slim` (:7); installs `libgomp1` for xgboost/scikit-learn (:18-20); copies only `requirements.txt`, `app/`, `config/`, `scripts/__init__.py`, `scripts/common.py`, `scripts/data/`, `scripts/db/`, `scripts/bnm/` (:25-36); non-root user `appuser` (:38-42); `EXPOSE 8000` (:44); `HEALTHCHECK` on `GET /api/health` every 30 s (:47-48); default command `python -m app serve --host 0.0.0.0 --port 8000` (:51); the worker is the same image with `python -m app worker` (:50).
- **Environment baked in** (:9-15): `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, `PIP_NO_CACHE_DIR=1`, `MPLCONFIGDIR=/tmp/matplotlib`, `EBA_ENV=production`, `EBA_UI_DIR=/app/ui`, `EBA_STORAGE=/data/storage`.
- **Environment from outside** (`docs/ops/docker.md:15-25`): `DATABASE_URL` (role `eba_app`), `MIGRATION_DATABASE_URL` (owner, migrations only), `JWT_SECRET` (>= 32 bytes), optional `BNM_DATABASE_URL`, `EBA_COOKIE_SECURE`, `EBA_CORS_ORIGINS`, `EBA_JURISDICTION`.
- **Volumes** (docker.md:22-25, 39-44): `/app/ui` (read-only UI build), `/app/data/bnm` (read-only), `/app/data/ml` (read-write, worker), `/data/storage` (named volume `eba_storage`, uploads). Created in the image: `/app/logs /app/data /app/ui /data/storage` (Dockerfile:39).
- **Containers described** (docker.md:39-44): `eba-api` (port 8000) and `eba-worker` (`--no-healthcheck`). **No database container**: PostgreSQL is external (`--network host` in the examples). No services are defined by any compose file.
- **Not in the image**: `data/`, `.env`, `tests/`, `docs/`, dumps (`.dockerignore:12-33`). Production start refuses a superuser or owner role (docker.md:17, 61).

## B. Numbers

### B1. Test suite
- `pytest -q` (default; `pytest.ini` `addopts = -m "not slow and not thesis"`): **599 of 607 tests collected, 8 deselected** (marked slow or thesis).
- `pytest -q -m "" --co`: **607 tests collected**.
- Result and runtime of `pytest -q` (run on `eba_test`; `pytest_configure` locks the database to `TEST_DATABASE_URL`): **599 passed, 8 deselected, 3 warnings, 171.43 s (wall clock 2 m 53 s)**, 0 failed.
- `-m "slow or thesis or data_processing"` selects 263 tests (the `data_processing` marker is not deselected by default).

### B2. T-7 on `eba` (model_id 1, `thesis-T7-final-xgb`), period 2025-06-30 (latest)
- Panel rows in the active version at 2025-06-30: 119; scored: **112** (the 7 other rows are specialist institutions, excluded in `score_t7.py:34`; row count 119 from `panel_row` joined to the active `dataset_version`).
- Fixed threshold (stored as `operating_point_f2`, threshold 0.117752): **13 alerts of 112**.
- `top_10pct_per_period`: **12 alerts of 112** (`ceil(0.10 x 112) = 12`).
- **R0 marking**: none. `ml_prediction` has 0 rows with `threshold_setting='r0_breach'` for any period (counts: 2,513 rows `operating_point_f2`, 2,513 rows `top_10pct_per_period`, 0 `r0_breach`). `score_t7.py` has no R0 branch; the T3 branch does (`worker_handlers.py:209-210`).
- Whole panel: 2,513 scored rows, 527 alerts at the threshold, 259 in top 10% per period.

### B3. Random Forest search budget
- Both T-7 and T3 use the same code: `SEARCH_CONFIGURATIONS = 60` (`app/modules/eba_ml/application/models.py:7`), 60 random draws per algorithm (`models.py:84-86`), also `search_budget: 60` in `config/ml.yaml:8`. Space `table35` (Table 3.5) for RF: `max_depth` {None,5,10,15,20} x `min_samples_leaf` {1,2,5,10} x `max_features` {sqrt, log2, 0.5} (`models.py:61-64`) = 60 grid points; the 60 draws are made **with replacement**, so the RF search holds **36 distinct** configurations (checked by running `_search_configs("RF","table35")`). XGB: 60 draws, 60 distinct. LR: the full grid of 10 (`models.py:58-60`).
- T-7: `scripts/ml/t7/models.py:72-80` `search` uses `_search_configs(algorithm, SPACE)` with `SPACE = "table35"` (:18); `results.json` `cv` has `n_configurations` LR 10, RF 60, XGB 60. T-7 does not tune RF `n_estimators` (default 150, `models.py:25`).
- T3: same 60 configurations (`data/ml/reference/results_E2_or_E3_semiannual_robust.json` `search_configurations: 60`, space `table35`); in addition `n_estimators` is chosen by minimum OOB log-loss from `oob_n_estimators: [50, 100, 150]` (`config/ml.yaml:23`; `training/train.py:119-125`).

### B4. Registry (`ml_model` in `eba`)
| model_id | name | algorithm | status | protected | champion |
|---|---|---|---|---|---|
| 1 | thesis-T7-final-xgb | XGB | champion | true | yes (target `weak_12m_e3weak_exits_noscope`, grid semiannual) |
This is the only row. The T3 models (thesis-T3-primary-lr/rf/xgb) are in the archive database `eba_archive_t3`, which I did not query (outside the databases listed for this task).

## C. Confirmations

1. **R0 restriction in T-7: none in training, evaluation or scoring.**
   - Label: `scripts/analyses/events.py:168` computes `"e1": any(r[k] is not None and r[k] < v for k, v in E1_MINIMA.items())` (minima 7 %, 8.5 %, 10.5 %, `events.py:30`) but `event` is built from E2, E3, E4 only: `known = [x for x in (i["e2"], i["e3"], i["e4"]) if x is not None]` (`events.py:190`). E1 enters only through the weak-exit test of E4 (`events.py:116-120`). No row is removed because of E1.
   - Training and CV: `scripts/ml/t7/models.py:34-41` (`fold_masks`) uses year and bank group only.
   - Scoring: `app/modules/eba_ml/application/score_t7.py` contains no R0 code; every non-specialist June/December row with at least one feature is scored (`:34-41`).
   - R0 is used in T-7 only for hypotheses: H1b (R1 comparison, `scripts/ml/t7/hypotheses.py:69-71`) and H2 (lead time before the first R0 breach, `:88-97`).
   - Contrast, T3 (`eba_ml` pipeline): `app/modules/eba_ml/README.md` ("Labels and the R0-compliant sample are applied afterwards by training ... R0-breach rows are flagged, not scored") and `worker_handlers.py:209-210` (`if r0_alert(...)`: write `r0_breach`, probability 0.0). `domain/labels.py:3-10`: labels defined on compliant rows, "Prediction sample = compliant rows".

2. **Single-column leakage guard (PR-AUC > 0.95): only in `eba_ml`, not in T-7.**
   `app/modules/eba_ml/application/training/train.py:111` calls `_check_leakage(pred_dataset, y, logger)`; the function (`:214-230`) raises `ValueError("possible label leakage: {col} (PR-AUC=...)")` when `average_precision_score` of a column, in either sign, exceeds 0.95 (`:229-230`). `scripts/ml/t7/` has no such call (`grep -i leak scripts/ml` finds nothing); T-7 never calls `train()`. T-7 has other single-feature checks (baseline `npl_rank_alone`, `results.json`) but they are baselines, not a guard.

3. **T-7 and `eba_ml`.** The T-7 scripts do **not** call `eba_ml` training (`train.py`, `training/*`). They import from `app` only: `scripts/ml/t7/models.py:15` `from app.modules.eba_ml.application.models import _search_configs, model_factory` (the same model factory and search space as T3, a private function); `scripts/ml/t7/hypotheses.py:16-17` `compute_f2_threshold` (`eba_ml.domain.operating_point`) and `eba_rules.public` (R0/R1); `scripts/ml/t7/dataset.py:13` `app.core.panel_reader` (`load_panel`, `continuity_keys`); `app.core.protected`. Labels, features and folds are T-7's own (`scripts/analyses/*`, `t7/models.py`). The app's T-7 code (`registry_t7.py`, `score_t7.py`, `domain/t7_features.py`) only registers and scores the stored `model.joblib`; `registry_t7.py` does not train; `t7_features.py` is a port of `scripts/analyses/features.py` (equality tested in `tests/unit/test_t7_features.py`; also 14,693 of 14,693 feature cells equal `dataset.csv` on live `eba`).

4. **Per-bank SHAP in T-7 scoring: yes.** `score_t7.py:15-23` (`_shap_top`: `TreeExplainer`, five largest |SHAP|, fields `feature`, `value`, `shap`) and `:44` store it for every `operating_point_f2` row: 2,513 rows, each with exactly 5 entries (min = max = 5 by query). `top_10pct_per_period` rows have `shap` NULL (2,513 rows), the same as in the T3 branch (`_store_top_share` writes `None`, `worker_handlers.py:224-264`). Difference: the T3 branch groups SHAP by base feature through `_shap_payload`; T-7 uses the 7 feature columns directly. `value` is `null` when the feature is missing.

5. **Threshold 0.117752.**
   - Derivation (my code, `app/modules/eba_ml/application/registry_t7.py:41-50`): score the 529 test rows of `dataset.csv` (`split == "test"`, 2022-2024) with the stored model, `k = ceil(0.10 x 529) = 53`, `cut = sorted(scores, desc)[k-1]`, alert if `score >= cut`. It was then checked against `results.json` (53 alerts, 8 caught, precision 0.1509, recall 0.3810). **So the threshold is a pooled-test top-10% cut, chosen on the test scores themselves, not a pre-specified or validation-derived operating point.** `results.json` stores recall and precision at top 10% (`candidates.XGB.recall_top10`, `precision_top10`), not a threshold value; the number 0.117752 appears only in the registry model card and in `ml_model.model_card`. In the registry it is stored under the setting name `operating_point_f2`, although it is not an F2 optimum (the name comes from T3).
   - Top 10% of the **out-of-fold validation predictions 2016-2020** (computed now, not stored; scratch script, `dataset.csv` read only): the OOF predictions of the T-7 folds (`fold_masks`: validation year Y, train years <= Y-2, other bank group) were recomputed with the card's XGB hyperparameters: 1,074 OOF rows (39 events; the other 301 training rows are never in a validation fold). Top 10%: k = 108, **validation threshold 0.4415**. With the stored model on the test rows this threshold gives **5 alerts of 529, 0 events caught: precision 0.000, recall 0.000** (the refit model: 6 alerts, 0 caught). For comparison, the F2-optimal OOF threshold (`compute_f2_threshold`, as used for H2) is 0.1882 (OOF F2 0.381) and gives, on the stored model, 34 alerts, 4 caught: precision 0.118, recall 0.190 (refit model: 30 alerts, 3 caught).
   - Caveats: (a) the OOF predictions of the original run are not stored, so I recomputed them; a refit of the final model on `dataset.csv` order does not reproduce the stored `model.joblib` exactly (max score difference 0.056; correlation 0.9986), probably because XGB `subsample=0.9` depends on the row order of the training matrix, which differs from the run's. The validation threshold is therefore reproducible in kind, not to the last digit. (b) The scores in 2016-2020 come from models trained on few rows (train years <= Y-2), so their scale (0.44) differs from the final model's scale on the test years (the test score distribution is lower: only 5 of 529 rows reach 0.44).

6. **Determinism of the T-7 path: partly tested, not byte-identical.**
   - `tests/data_processing/database/test_thesis_t7.py:23-80` (deselected, `make thesis-check`, needs `THESIS_T7_DATABASE_URL`): sha256 of `model.joblib` equals the card, panel hash equal, checkpoint counts equal, test ROC-AUC and PR-AUC equal to `results.json` within `TOLERANCE_AUC = 1e-6` (:18). Tolerance, not byte equality; no comparison of two scoring runs.
   - `tests/unit/test_t7_features.py`: features equal the analysis code (1e-12).
   - `tests/unit/test_t7_dataset.py`: dataset checks. `tests/unit/test_ml_score_shap.py:99-124`: determinism of the T3 global SHAP (called twice).
   - **No test covers `registry_t7.py` or `score_t7.py`** (`grep -rn "score_t7\|registry_t7" tests` finds nothing) and none compares two `score_panel` runs byte for byte. One observed fact (scratch run): fitting the same XGB twice on the same matrix gives identical test scores (`np.array_equal` True).

7. **CI** (`.github/workflows/`, copies `wf_*.yaml`). `main.yaml:3-25` triggers on push and pull request to `main`; jobs run in sequence through `needs`: `dependency_audit` (`audit_library.yaml`) -> `security_scan` (`security.yaml`) -> `code_formatter` (`structure.yaml`) -> `test` (`test.yaml`).
   - Dependency audit (`audit_library.yaml:8-35`): install `requirements-dev.txt`, `pip check`, `pip-audit`, `pip list --outdated`.
   - Security scan (`security.yaml`): job `bandit` (:11): `bandit -r app -ll -ii -f json -o bandit-report.json || test $? -eq 1` (:31), uploads the report; job `gitleaks` (:40): installs v8.30.0 and runs `gitleaks git . --redact --verbose` (:60).
   - Lint (`structure.yaml:5-24`): `pip install ruff==0.17.6`, `ruff check app tests` (nothing is formatted despite the job name `code_formatter`).
   - Tests (`test.yaml:6-55`): service container **`postgres:16` (present)** with `POSTGRES_HOST_AUTH_METHOD: trust`, health check `pg_isready` (:14-23); installs `requirements-dev.txt` (:42); `bash scripts/ci/setup_test_db.sh` creates `eba_test` and the roles `eba_owner`, `eba_app`, `eba_bnm_ro` (:46-48); `python -m scripts.data.init_db --target test` (:51); `python -m pytest tests -ra --ignore=tests/data_processing/real_files -p no:cacheprovider` (:55). The slow and thesis tests stay deselected through `pytest.ini`. No Docker build, no deployment and no coverage step. Per `docs/memory/CURRENT.md` (FIX-C) the workflow has not yet run on GitHub; it was rehearsed in a clean copy (590 passed, 1 skipped, at that time).

8. **`git check-ignore` and tracking.**
   `git check-ignore -v docs/memory/CURRENT.md docs/thesis/ch5_inputs.md` prints nothing and exits 1: **neither path is ignored**. `docs/` is tracked: `git ls-files docs | wc -l` = 124 files, including `docs/memory/CURRENT.md`, `DECISIONS.md`, `PROJECT.md`; nothing under `docs/thesis/` was tracked before this task (the new files will appear as untracked). Correction to my T7-REG report: I wrote there that `docs/` is not tracked or is ignored. That was wrong; the T7-REG edit of `docs/memory/CURRENT.md` is now part of commit `e8f0a76`/`c6cc4ac`. `data/ml/T7_final/` is tracked (`.gitignore:17-20` ignores `data/ml/*` except `README.md`, `reference/`, `T7_final/`).

## D. Findings to carry into chapter 5
- The T-7 operating threshold (0.117752) is a test-set top-10% cut; a validation-derived threshold (0.4415) gives 5 alerts and no event caught on the test period. The registry label `operating_point_f2` is a T3 name for a different thing.
- The leakage guard exists only in the T3 `eba_ml` training path; T-7 has no equivalent.
- T-7 scoring has no R0 branch; T3 scoring does. The champion's predictions therefore have no `r0_breach` rows.
- The RF search is 60 draws with replacement from a 60-point grid (36 distinct configurations).
- There is no compose file; CI has PostgreSQL but has not yet run on GitHub; registry/scoring code of T-7 has no test.

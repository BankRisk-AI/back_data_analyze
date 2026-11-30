# BACKEND-AUDIT-1: read-only audit of the backend

Date: 2026-11-30. Scope: `app/`, `scripts/`, `config/`, migrations, tests, CI, Docker, docs; databases eba, eba_archive_t3, eba_bnm (SELECT/EXPLAIN only) and eba_test. Nothing was fixed: the only files written are this report and one session note. HEAD `3fe7432`, branch `feature/acceptance-of-the-hypothesis`, working tree clean before this report was written.

## Summary

| severity | count |
|---|---|
| critical | 0 |
| high | 3 |
| medium | 15 |
| low | 23 |
| info | 1 |
| **total** | **42** |

| area | count |
|---|---|
| API contract | 4 |
| Architecture | 5 |
| Data integrity | 7 |
| Documentation | 3 |
| Operations | 6 |
| Performance | 2 |
| Security | 11 |
| Tests | 4 |

**Status after FIX-A, FIX-B and FIX-C (2026-11-30): 11 of 42 findings fixed (ARC-04, DAT-01, DAT-02, DAT-06, OPS-02, OPS-05, SEC-01, SEC-02, SEC-05, SEC-06, TST-01); the others are open. SEC-01 and SEC-02 are fixed in the repository and on eba_test; the production roles still have to be created by running docs/ops/db_roles.md.** Fixed findings keep their original evidence below (as found) and carry the fix in the last column.


No critical finding: no auth bypass, no SQL injection, no data loss and no wrong thesis number was found. The two high security findings share one root cause (the app runs as the database superuser); the third high finding is the missing guard against foreign data in the importer.

### Top 10 to fix first

1. **SEC-01** (high, effort M) [FIXED in FIX-A]: The application connects to PostgreSQL as the superuser `postgres`, which owns every table (eba and eba_bnm).
2. **SEC-02** (high, effort S) [FIXED in FIX-A]: audit_log append-only protection does not cover TRUNCATE and the app role can bypass it.
3. **DAT-01** (high, effort M, thesis) [FIXED in FIX-A]: No guard in the importer against foreign data: any edition label, any LEI shape and any period is accepted, and a load silently supersedes the active version of the same quarter.
4. **SEC-06** (medium, effort S, thesis) [FIXED in FIX-A]: Frozen artefacts are protected only against deletion, in one code path, and scripts can write into them.
5. **DAT-06** (medium, effort M, thesis) [FIXED in FIX-A]: The thesis regression test is skipped everywhere: no safety net for wrong thesis numbers.
6. **DAT-07** (medium, effort S, thesis) [open]: The tag `h4-result` is cited in the docs but does not exist.
7. **TST-01** (medium, effort M) [FIXED in FIX-A]: CI runs 295 of 507 tests: the 208 database tests (auth API, importer, load, panel, rules persistence, ML registry, BNM API) never run in CI.
8. **ARC-04** (medium, effort M) [FIXED in FIX-A]: The Docker image cannot run the panel, the rules or the BNM view.
9. **OPS-02** (medium, effort S) [FIXED in FIX-A]: The CI lint step fails on the current tree.
10. **DAT-02** (medium, effort S) [FIXED in FIX-A]: `recover_stale_jobs` never recovers a `processing` job whose heartbeat and start are both NULL.

By effort, the cheapest wins among them were SEC-02, SEC-06, DAT-07, OPS-02 and DAT-02 (all S); of these SEC-06, OPS-02 and DAT-02 are now fixed, SEC-02 and DAT-07 remain open.

## Findings

Severity guide: critical = data loss, auth bypass, wrong thesis numbers; high = security weakness or corruption risk with a plausible trigger; medium = correctness or reliability gap; low = quality/maintainability; info = observation. Effort: S under a day, M a few days, L a week or more.

| id | area | severity | title | evidence | impact | recommendation | effort | thesis | status |
|---|---|---|---|---|---|---|---|---|---|
| DAT-01 | Data integrity | high | No guard in the importer against foreign data: any edition label, any LEI shape and any period is accepted, and a load silently supersedes the active version of the same quarter | `load_executor.py:333-340`: `UPDATE dataset_version SET is_active=false` for an existing active version of the quarter; only a *reload* checks `replaces_import`. `POST /api/imports` takes `edition` as free text (`eba_ingest/presentation/api/router.py`: `edition: str \| None = Form(None)`); `bank_identity.EDITION_ORDER` is only a sort order. BNM data were kept out of `eba` by a separate database and `scripts/bnm/guard.py` only; nothing in `app/` refuses them. Synthetic ids (`BNMMD…`) match `LEI_SHAPE` (`load_executor.py:103`). | An admin (or a script run with `--target prod`) loading non-EBA or mis-labelled files into `eba` deactivates EBA versions of the same quarters; panel, alerts and ML inputs change without a visible error. This is the main way the thesis database could be corrupted by a plausible mistake. | Refuse a load whose edition is not in an explicit list in config (EBA editions) unless the database is declared a different jurisdiction; refuse supersede across editions unless the reload path is used; add a `jurisdiction`/source check to `import_batch`. | M | yes | **fixed** FIX-A 2026-11-30: `config/editions.yaml` allowlist (eu: the 12 EBA editions, bnm: BNM); `EBA_JURISDICTION` (default eu) per database; unknown or foreign editions refused before any write (upload, `ingest`, `enqueue_load`, `run_load`, `_lock_import`) with Problem codes `unknown-edition` 422 / `jurisdiction-mismatch` 409; a plain load that would deactivate a version of another family (or an unknown edition) is refused with `foreign-version-supersede` 409, the scoped `--replace-loaded` reload is unchanged. Code `app/modules/eba_ingest/{domain/edition_policy.py,application/edition_guard.py}`; tests `tests/unit/test_edition_policy.py`, `tests/data_processing/database/test_edition_guard_load.py`. BNM strict path re-run at the new HEAD in eba_test configured as bnm: 489 panel rows, 0 differences against eba_bnm, 489 statuses identical to the H4 record, H4_run byte-identical; the same load with EBA_JURISDICTION=eu is refused. |
| SEC-01 | Security | high | The application connects to PostgreSQL as the superuser `postgres`, which owns every table (eba and eba_bnm) | `SELECT current_user, rolsuper` on eba and eba_bnm returned `postgres, true`; `pg_tables.tableowner` of audit_log, app_user, job, panel_row, alert = postgres; `has_table_privilege(current_user,'audit_log','TRUNCATE')` = true. eba_test uses a separate non-superuser role `eba_test` (rolsuper false), so the pattern exists. | Any SQL injection or code-execution bug in the app is a full database/server compromise; the append-only audit trigger can be disabled by the owner; the BNM view's "read-only" is only a client session option (`panel_source.py` `default_transaction_read_only=on`), not a privilege. | Create `eba_app` (DML on application tables only, no DDL, no TRUNCATE, no TRIGGER, not owner), `eba_migrate` (owner, used only by `init_db`), `eba_bnm_ro` (SELECT on eba_bnm for `bnm_view`). Point DATABASE_URL / BNM_DATABASE_URL at them. | M | no | **fixed** FIX-B 2026-11-30 (repository, scripts and eba_test; **production not yet applied**: the steps are in `docs/ops/db_roles.md`): roles `eba_owner` / `eba_app` / `eba_bnm_ro` (`scripts/db/roles.sql`, `grants.sql`, `transfer_ownership.sql`, `rollback_ownership.sql`, rehearsed on a scratch database); `DATABASE_URL` = app role, `MIGRATION_DATABASE_URL` = owner (`connect(owner=True)` in the migrator/init_db; `select_target(owner=True)` for init_db, reset_data, rebuild_all, smoke; the BNM load scripts derive the owner URL, run_h4 reads with `BNM_DATABASE_URL`); the API and the worker refuse to start as a superuser, a role that can create roles/databases, or the owner of the application tables when EBA_ENV=production (warning in development). The whole suite now runs as `eba_app` on eba_test with the owner only for setup and cleanup (`db.admin`). Until the production steps are run, production still uses the superuser. |
| SEC-02 | Security | high | audit_log append-only protection does not cover TRUNCATE and the app role can bypass it | Trigger: `audit_log_no_update_delete BEFORE DELETE OR UPDATE ... FOR EACH ROW` (pg_trigger on eba); row triggers do not fire on TRUNCATE; app role has TRUNCATE (SEC-01). `tests/data_processing/conftest.py` itself runs `TRUNCATE audit_log, ...` on eba_test, proving it works. `tests/unit/test_audit_log_never_cleared_by_the_app.py` only greps the code for the SQL text. | The audit trail (admin actions, login failures, refresh reuse) can be erased by anyone holding the app credentials or by a bug; the claim "append-only" is not enforced by the database. | Add a statement-level `BEFORE TRUNCATE` trigger raising an error; REVOKE TRUNCATE/UPDATE/DELETE on audit_log from the app role (SEC-01); optionally a hash chain. | S | no | **fixed** FIX-B (repository and eba_test; production with the same steps): migration 017 adds a statement-level `BEFORE TRUNCATE` trigger on `audit_log` that raises unless the owner session set `eba.allow_audit_truncate = 'on'`; `eba_app` has only SELECT/INSERT on `audit_log` (no UPDATE, DELETE, TRUNCATE); tests `test_db_roles.py`, `test_audit_log_is_append_only`. The test cleanup sets the switch through the owner connection only. |
| API-04 | API contract | medium | The public datasets endpoints bypass the read-only session and its statement timeout, and `scatter` is unbounded | `eba_public_analysis/application/datasets.py` opens `connect(schema)` in six functions (lines 23, 42, 60, 88, 118, 132) while `panel.py` and the alert queries use `read_session` (`core/read_session.py`: `SET LOCAL statement_timeout` 10 s, rollback). `scatter` returns every row for two items (no LIMIT); `histogram`/`aggregate` scan views over `fact_cre` (5.7 M rows). | A slow or large request can run without limit and hold a connection; these sessions are read/write sessions. | Use `read_session` everywhere in that module and cap `scatter`. | S | no | open |
| ARC-04 | Architecture | medium | The Docker image cannot run the panel, the rules or the BNM view | `Dockerfile`: `COPY app/ ./app/` only (no `config/`, `data/`, `scripts/`); `app/core/panel_reader.py:36,41` and `panel.py` read `config/panel.yaml` and `config/dimensions` relative to the working directory (`WORKDIR /app`); `auth/application/config.py` falls back to defaults without `config/auth.yaml`; `bnm_view` needs `config/bnm` and `data/bnm`. No `.dockerignore`, no HEALTHCHECK; `requirements.txt` also installs pytest, ruff and httpx in the image. | A container starts but fails on the first panel rebuild, rule evaluation or ML scoring, and uses default auth settings silently. | Copy `config/` (and the BNM data if the view is wanted), make the config root explicit (env), add `.dockerignore` and a HEALTHCHECK, install only runtime requirements. | M | no | **fixed** FIX-C: the Dockerfile copies `app/`, `config/` and the operator scripts (`scripts/data`, `db`, `bnm`, `common.py`), installs runtime requirements only (pytest, httpx, ruff moved to `requirements-dev.txt`), installs libgomp1, listens on 0.0.0.0, has a HEALTHCHECK, `EBA_UI_DIR=/app/ui`, volumes for `data/bnm`, `data/ml` and `/data/storage`, runs as `appuser`, `EBA_ENV=production`; `.dockerignore` keeps data/, bnm_data/, .env, .venv, docs/, tests/ out of the context. Image built (1.61 GB) and smoke-checked in containers (health, login, /api/bnm/banks with the mounted run folder, worker, refusal as the owner role): `docs/ops/docker.md`. |
| DAT-02 | Data integrity | medium | `recover_stale_jobs` never recovers a `processing` job whose heartbeat and start are both NULL | `app/core/worker/worker.py:81`: `COALESCE(heartbeat_at, started_at) < now() - ...` is NULL for such a row, so it is excluded. Evidence: eba_archive_t3 job 37 `score_panel`, status `processing`, attempts 0, started_at NULL, heartbeat_at NULL, created 2026-11-21 (the only non-completed job; the current eba has 36 completed jobs, none stuck, max job_id 36). The hook inserts jobs as `pending` (`eba_ml/application/hooks.py:17`), so the row was created outside the current code path. `/api/health` reports a degraded worker only when jobs are pending and none processing (`system.py:117`), so it is invisible. | A job in that state blocks nothing but is never retried, never failed, never reported. | Use `COALESCE(heartbeat_at, started_at, created_at)`; add a CHECK (status='processing' implies started_at is not null); list stuck jobs in health details. Note: job 37 lives in the read-only archive, no action there. | S | no | **fixed** FIX-A: `recover_stale_jobs` judges a processing job with no heartbeat and no start by `created_at` and `orphan_after` (default = stale_after; `--orphan-after` on the worker); requeued with message `requeued: processing without heartbeat or start`, failed with a clear error after max attempts. Tests in `test_worker_core.py` (3). Job 37 of eba_archive_t3 was not touched: it is historical (created 2026-11-21, status processing, attempts 0, no start, no heartbeat); the archive is read-only and no worker runs against it. |
| DAT-03 | Data integrity | medium | Job state changes are not fenced: a requeued job can run twice and `mark_failed` is unguarded; no SIGTERM handling | `worker.py:141-145` `mark_failed` has no `AND status='processing'` (mark_completed has, line 149); `recover_stale_jobs` requeues after `stale_after=900` s even if the original handler is still running (the heartbeat thread swallows errors, lines 24-29); `run()` has no signal handler, so a stopped worker leaves `processing` rows until the 15 min timeout. | A slow handler whose heartbeat failed can be executed twice and overwrite the second run's status; shutdowns delay jobs by 15 minutes. | Fence with the attempts value claimed (`WHERE job_id=%s AND attempts=%s`), handle SIGTERM by finishing or requeueing the current job. | M | no | open |
| DAT-04 | Data integrity | medium | The registered `bnm` skeleton profile cannot be evaluated: it crashes the engine | `app/modules/eba_rules/config/module.yaml` registers `bnm` (frozen: false); `profiles/bnm.yaml` has `threshold: null` on every rule; `profile_schema.py:53-56` accepts `to_verify` rules without a threshold; `evaluate_rows` raised `TypeError: '<' not supported between instances of 'float' and 'NoneType'` (run in this audit with `load_profile('bnm')` and one row). | `active_profile: bnm` or `EBA_RULE_PROFILE=bnm` makes the after-rebuild hook and the `evaluate_rules` job fail; the H4 profiles live elsewhere (`config/profiles/bnm_v1_*`), so the skeleton is dead and misleading. | Remove the skeleton from module.yaml (or make `validate_profile` reject null thresholds for evaluable rules). | S | no | open |
| DAT-06 | Data integrity | medium | The thesis regression test is skipped everywhere: no safety net for wrong thesis numbers | `pytest -m thesis ... -rs`: `SKIPPED tests/data_processing/database/test_thesis_hypotheses.py:26: the test database does not hold the thesis panel (panel_hash differs)`. The test is also deselected by default (`pytest.ini addopts`) and not in CI. `tests/integration/test_thesis_alerts.py` (v1.1 alerts on a synthetic panel) passes. | A change that alters the panel, rules or ML inputs would not be detected by any automatic check against the stored thesis results. | Store a small frozen panel fixture (or its hash + a golden JSON) in tests/ and run the comparison in CI without the production panel. | M | yes | **fixed** FIX-A: `THESIS_DATABASE_URL` (eba_archive_t3, read-only) runs the T3 reproduction; new `test_thesis_t7.py` reproduces the T-7 checkpoint counts, cut-offs and the stored model's test ROC/PR-AUC on `eba` (`THESIS_T7_DATABASE_URL`), model loaded only after its sha256 matches. Both deselected by default; `make thesis-check`. Run once: 2 passed (T3 hypotheses identical, 44 s; T-7 numbers identical, 2 s; panel hashes equal). Open: not in CI (needs the thesis databases). |
| DAT-07 | Data integrity | medium | The tag `h4-result` is cited in the docs but does not exist | `git tag -l` = stage-1 stage-2 stage-4 stage-5 v0.0 v0.1. `grep -rn h4-result docs`: `docs/audit/H4_results.md:158`, `docs/design/ui_auth_contract.md:77`, `docs/memory/CURRENT.md`. `data/bnm/H4_run` was changed in two commits (24325c4, 3fe7432). | The H4 record cannot be reproduced from a tag; "frozen" rests on convention and a test that only checks one run. | Create the tag at the intended commit (owner action) or reword the docs; record the commit hash in `summary.json`. | S | yes | open |
| OPS-02 | Operations | medium | The CI lint step fails on the current tree | `ruff check .` = 14 errors: 7 I001, 6 E501, 1 F841. In the paths CI lints (`ruff check app tests`, `structure.yaml`): `app/modules/bnm_view/application/service.py:2` I001, `tests/data_processing/database/test_bnm_view_api.py:2,29`, `tests/unit/test_bnm_convert.py:2`, `test_bnm_drsb1.py:2`, `test_bnm_guard.py:2`, `test_bnm_view.py:2`. `scripts/` is not linted by CI (E501 x6 in `scripts/bnm/run_h4.py`, I001 in `scripts/bnm/load_bnm.py:56`). | `main.yaml` stops at `code_formatter` before `test` on the next PR (the errors come from the BNM work of this session). | `ruff check --fix` for the 7 import blocks, wrap or ignore the long lines, remove `got`; lint `scripts` too. | S | no | **fixed** FIX-A: `ruff check app tests` passes (7 import blocks, 1 unused variable; no behaviour change; scope not widened). `scripts/` still has E501 x6 (`run_h4.py`) and I001 x1 (`load_bnm.py`): outside the CI lint scope, left open. |
| OPS-04 | Operations | medium | Migrations have no checksum and nothing checks the schema version at start-up or in health | `app/core/database/migrator.py:41` `schema_migrations(version, applied_at)` only; `grep schema_migrations app` finds only the migrator; `/api/health` does not read it. Applied versions equal the 16 files on eba, eba_test and eba_bnm (Appendix), so there is no drift today. | An edited migration file is not detected; a database that is behind runs and fails later with 500s. | Store the sha256 per migration and refuse a mismatch; compare applied vs files at start-up and report in health details. | M | no | open |
| PERF-01 | Performance | medium | No connection pooling: each call opens a new connection, and each authenticated request opens at least two | `app/core/database/connection.py:9` `psycopg2.connect` per call; `auth/application/sessions.py:134` `authenticate` connects once per request, the handler connects again. Measured on eba: `connect + SET search_path + SELECT 1` median 18.8 ms, max 27.1 ms (20 runs). | A fixed ~20-40 ms of overhead per authenticated request and a connection storm under load. | A `psycopg2.pool.ThreadedConnectionPool` (or pgbouncer) behind `connect()`. | M | no | open |
| SEC-03 | Security | medium | No rate limiting; per-account lockout can be used to lock a known user out, and unauthenticated argon2 work is unbounded | `grep -ri 'ratelimit\|throttl\|slowapi' app` finds nothing. `sessions.login` runs argon2id (64 MiB, t=3, p=2: `auth/application/config.py`) for every attempt, including unknown users (`burn_time`). `after_failed_login` locks the account for 15 minutes after 5 failures (`domain/rules.py`), per username only. | Anyone who knows a username (e.g. `admin`) can keep it locked; many parallel login requests exhaust CPU and memory. | Throttle per IP and per username (reverse proxy or middleware), increasing delay instead of a hard lock, concurrency cap on password verification. | M | no | open |
| SEC-04 | Security | medium | No security response headers | `grep -ri 'x-frame\|content-security\|strict-transport\|nosniff' app` finds nothing; the SPA is served from the same app (`mount_ui`). | No clickjacking protection, no MIME sniffing protection, no HSTS or CSP defence in depth for the UI. | Add a small ASGI middleware (nosniff, frame-ancestors/X-Frame-Options, Referrer-Policy, HSTS when secure, CSP for the SPA). | S | no | open |
| SEC-05 | Security | medium | The upload `edition` label is unvalidated and is used to build a file path | Route: `edition: str \| None = Form(None)` is stored as `import_batch.edition_label`; `app/core/panel.py:95-98` reads `root / f"{edition}.yaml"` (config/dimensions) for every active version. `edition = '../../config/auth'` would make the panel build read another YAML file as a dimension file. | Admin-only and read-only (yaml.safe_load, only labels are matched), so the impact is limited to wrong NPL/stage codes or an unexpected exception during the panel build, but it is a path-injection pattern. | Validate with `^[0-9]{4}[SA]?$` (or the EDITION_ORDER list) at the API and resolve-and-check the path in `_dimension_codes`. | S | no | **fixed** FIX-A (side effect of DAT-01): a label must be an exact allowlist entry before a file is stored or a load starts, so no path can be an edition label. Labels already stored in `import_batch` are the EBA editions. |
| SEC-06 | Security | medium | Frozen artefacts are protected only against deletion, in one code path, and scripts can write into them | `app/core/protected.py:8-14` lists data/ml/reference, T7_final, eu_eba_v1.1.yaml, eba_data, eba_prepared; `assert_deletable` is called only in `eba_ml/infrastructure/artifacts.py:72`. Not listed: `data/bnm/H4_run`, `config/profiles/bnm_*`, `config/bnm/sources.yaml`, `bnm_data/`. `scripts/ml/train_thesis.py` documents `--out data/ml/reference` and `scripts/ml/t7/chapter3.py:68` defaults `--out data/ml/T7_final` with no exists/protected check (only `run_h4` refuses `H4_run`). | A re-run of a script can overwrite the thesis reference or the final run; recovery depends on git (data/ml/reference has 10 tracked files). | One `assert_writable(path)` in `app/core/protected.py` used by every script that takes `--out`; add the BNM record paths. | S | yes | **fixed** FIX-A: `app/core/protected.py` `assert_writable` (resolves `..` and symlinks, also through parents that do not exist) and H4_run added to the protected list; used by `train()`, `write_json`, `save_dataset`, train_thesis, sensitivity, the six T7 scripts (defaults changed to `data/ml/current/T7`), hypotheses (the default output is the run directory: refused for frozen runs), figures, analyses, export_openapi, `scripts/bnm` (run_h4, convert_drsb1). `assert_deletable` also refuses a folder that contains a protected one. Tests `tests/unit/test_protected_paths.py` (27). |
| TST-01 | Tests | medium | CI runs 295 of 507 tests: the 208 database tests (auth API, importer, load, panel, rules persistence, ML registry, BNM API) never run in CI | `.github/workflows/test.yaml` has no Postgres service and runs `pytest tests/unit/` and `tests/integration/` only. Collected: unit 273, integration 22, data_processing/database 208, real_files 4. `tests/data_processing/conftest.py` skips without TEST_DATABASE_URL. | Regressions in authentication, import, load, panel and alert persistence are only caught locally. | Add a `postgres:18` service, `TEST_DATABASE_URL=.../eba_test`, run `tests/data_processing/database`. | M | no | **fixed** FIX-C 2026-11-30 (repository; **not yet run on GitHub**): `.github/workflows/test.yaml` has a `postgres:16` service, `scripts/ci/setup_test_db.sh` creates `eba_test` and the roles with `scripts/db/roles.sql` (passwords generated in the job, masked, kept only in the job environment), `init_db --target test` migrates as the owner, and `pytest tests --ignore=tests/data_processing/real_files` runs the whole default suite (database tests included) as the application role; the real-file and thesis tests stay out. Rehearsed in a clean copy of the tree without `.env` against a `postgres:16` container: 590 passed, 1 skipped (the live-BNM isolation test), 5 deselected. |
| API-02 | API contract | low | Authenticated operations do not document 401/403 | In `docs/openapi.yaml` 12 of 70 operations list no 4xx (e.g. `GET /api/imports`, `GET /api/meta`, `GET /api/admin/users`) although the middleware returns 401 and admin routes 403; the bearer scheme is declared on every non-public operation. | Generated clients do not model the most common error. | Add 401 (and 403 on admin routes) through a shared `responses` default. | S | no | open |
| API-03 | API contract | low | `GET /api/admin/audit` accepts unbounded `limit`/`offset` in the contract | `auth/presentation/router.py:160` `limit: int = 100, offset: int = 0`; clamped silently to 1..500 in `users.py:107`, unlike the other routes that declare `ge/le`. | Contract and behaviour disagree. | Declare `Query(ge=1, le=500)` and `ge=0`. | S | no | open |
| API-05 | API contract | low | `GET /api/health` answers 200 when the database is down | `app/core/api/system.py:106-107`: on connection error `health()` returns `Health(status="degraded", database=False)` with HTTP 200; the public route returns only `{"status": ...}`. | A load balancer or orchestrator cannot tell a dead database from a healthy service by status code. | Return 503 from the public route when `database` is false (keep the body). | S | no | open |
| ARC-01 | Architecture | low | Architecture tests enforce imports and layers but miss several rules | Enforced (`tests/unit/architecture`): modules import no other module except `public`; layers look inward; domain free of frameworks; core/shared know no module; `panel_row` read/written only in core; app never imports scripts; every non-public route has require_user/admin. Not enforced: presentation code opening `connect()` or SQL directly; modules using `read_session` for reads; every read route having a statement timeout; no `os.getenv` outside config. | API-04 and PERF-01 patterns can reappear unnoticed. | Add AST tests for the missing rules. | S | no | open |
| ARC-02 | Architecture | low | Duplicated BNM helpers between app and scripts | `regime_of`/`quarter_of` in `app/modules/bnm_view/domain/model.py` and `regime_of_date`/`quarter_label` in `scripts/bnm/run_h4.py`; the run-folder layout is known by both `bnm_view/infrastructure/files.py` and `run_h4.py`; two readers of `config/bnm/banks.yaml`. | A change of the regime boundary or the layout must be made twice. | Let the scripts import the app domain helpers (allowed direction). | S | no | open |
| ARC-03 | Architecture | low | Configuration is spread over two roots and some paths depend on the working directory | Root `config/` (auth, panel, ml, dimensions, bnm, profiles/bnm_*) versus `app/modules/eba_rules/config/` (module.yaml, eu_eba profile, bnm.yaml skeleton, regulatory_levels.yaml). `profiles.py:17` fixes the profile directory to the module, so the BNM profiles are outside the registry. `panel_reader.py:36,41` default `root="config"` is CWD-relative. | Two registries, behaviour that changes with the process directory (see ARC-04). | One config root resolved from `PROJECT_ROOT` (or an env var) for all readers. | M | no | open |
| ARC-05 | Architecture | low | Size and dead code | .py files over 600 lines: `scripts/analyses/validity.py` (905). Dead: the `bnm` skeleton profile (DAT-04). | Maintainability only. | Split validity.py by report; delete the skeleton. | M | no | open |
| DAT-05 | Data integrity | low | `min_headroom` is always NULL | `app/core/panel.py:475` inserts the literal `NULL` for `min_headroom`; counts: eba 0 of 4,367 rows, eba_bnm 0 of 489, eba_test 0 of 3. Readers: `panel_reader.py:18-22` (INDICATORS), `eba_public_analysis/application/panel.py:86` (API field), `scripts/analyses/panel_data.py:52`. No code computes it; `docs/design/panel_design.md:14` calls it "derived/auxiliary". | A permanently empty feature is part of `panel_hash` and of the public API; clients may treat NULL as missing data. | Drop the column from the reader and API (migration), or implement and test it. | S | no | open |
| DOC-01 | Documentation | low | `docs/memory/CURRENT.md` contains stale statements | Line 5 "110 unit tests pass" and line 122 "111 unit tests pass" (now 273 unit, 507 collected); line 52 "`tests/integration` cannot be collected as one directory" (collects 22 tests, 21 pass); line 55 "Branch: `fix/bugs`" (current: `feature/acceptance-of-the-hypothesis`); lines 58-59 "Registered modules: eba_ingest, eba_processing, eba_public_analysis, eba_ml" (registry has auth, eba_rules, bnm_view too); lines 72, 73, 89 cite `tests/integration/conftest.py` and `test_ml_shap.py` (absent); lines 93, 104, 105, 106, 107 cite `app/modules/eba_ml/domain/rules.py`, `thresholds.py`, `lead_time.py`, `application/pipeline.py`, `training/comparators.py` (absent). | Agents and readers are misled by memory that contradicts the code (AGENTS.md says trust the code). | Update the lines. | S | no | open |
| DOC-02 | Documentation | low | README does not mention required settings and newer features | `README.md:16` says to set `DATABASE_URL` and `EBA_STORAGE`; `JWT_SECRET` (the server and the worker refuse to start without it, `app/__main__.py`), `create-admin`, the BNM view and `BNM_DATABASE_URL` appear only in `scripts/README.md`; `README.md:22` exports the OpenAPI to `openapi.yaml` while the Makefile and tests use `docs/openapi.yaml`. | A new setup fails to start without the hint. | Add a short setup section. | S | no | open |
| DOC-03 | Documentation | low | Design docs reference files that do not exist | `docs/design/ml_module.md:195` `app/ml.py`; `docs/design/bnm_h4.md:162` `config/profiles/eu_eba_v1.1.yaml` (the file is `app/modules/eba_rules/config/profiles/eu_eba_v1.1.yaml`) and `:173` `config/profiles/bnm_v1.yaml` (replaced by `bnm_v1_old/basel3.yaml`; the design predates them). | Broken pointers. | Fix or mark as superseded. | S | no | open |
| OPS-03 | Operations | low | The Bandit step cannot fail the build | `security.yaml`: `bandit -r app -ll -ii -f json -o bandit-report.json \|\| test $? -eq 1` (exit 1 = findings is accepted). Local run: 0 high, 51 medium (41 SQL-string sites, see Appendix), 20 low. | New medium findings pass CI. | Fail on new findings against a baseline, or on high only. | S | no | open |
| OPS-05 | Operations | low | `.env.example` is incomplete | Read by the code but missing from `.env.example`: `BNM_DATABASE_URL` (`bnm_view/infrastructure/panel_source.py`), `BNM_RUN_DIR` (`files.py`), `EBA_RULE_PROFILE` (`eba_rules/application/handler.py`), `EBA_TEST_STORAGE` (`scripts/common.py`). Present but unused in app code: `EBA_REAL_DIR` (tests only). The log level is not configurable. | A new installation misses settings; BNM routes answer 503 with no hint. | Add them with comments. | S | no | **fixed** FIX-A: `.env.example` now lists BNM_DATABASE_URL, BNM_RUN_DIR, EBA_JURISDICTION, EBA_RULE_PROFILE, EBA_TEST_STORAGE, THESIS_DATABASE_URL, THESIS_T7_DATABASE_URL. |
| OPS-06 | Operations | low | No backup/restore runbook; dumps are kept in the project tree | `backups/` holds two dumps from 2026-11-15 (93 MB); restore steps appear only in session notes (`docs/memory/sessions/2026-11-28-prod-1-restore.md`, `docs/audit/REBUILD-1.md`); README has no ops section; no automated backup. | Recovery depends on memory of past sessions. | Write `docs/ops/backup-restore.md` (pg_dump/pg_restore, migration procedure `init_db --target prod`, rebuild order) and schedule dumps outside the repo. | S | no | open |
| OPS-07 | Operations | low | Local tooling for coverage and dependency audit is missing | `pip list`: pytest-cov and pip-audit are not installed (bandit and ruff are); CI runs pip-audit (`audit_library.yaml`) but nothing reports coverage. Network not needed for this finding; pip-audit was not run. | Coverage is unknown; known-vulnerability status of the pins is unverified here. | Install both in requirements-dev and run them in CI. | S | no | open |
| PERF-02 | Performance | low | Deep OFFSET pages and counts on the 5.7 M-row fact tables are slow | EXPLAIN ANALYZE (SELECT only): `v_tr_cre` page 1 7 ms, `OFFSET 100000` 645 ms, `count(*)` 93 ms; `v_tr_sov` OFFSET 100000 461 ms, count 346 ms; `v_tr_oth` and `v_tr_mrk` under 70 ms. Panel load 20.4 ms, alert list 0.7-4.7 ms. | Interactive paging far into a large dataset is slow; the main panel/alert/BNM paths are fast. | Keyset pagination or a page cap for the public dataset views. | M | no | open |
| SEC-07 | Security | low | Upload size is enforced after the whole multipart body is received; no limit on the number of files | `eba_ingest/presentation/api/router.py:78` checks `written > max_bytes` while copying from the already parsed `UploadFile` (Starlette spools the body first); `EBA_MAX_MB` default 200; `files: list[UploadFile]` unbounded. | Disk/memory pressure from a large request, admin-only. | Body-size limit at the reverse proxy (document it) or an ASGI middleware checking Content-Length; cap file count. | S | no | open |
| SEC-08 | Security | low | `assert` used as a runtime check | `app/modules/auth/infrastructure/repository.py:58` `assert set(fields) <= allowed` guards a dynamic `UPDATE app_user SET ...` (bandit B101). Callers pass fixed keys today. | Under `python -O` the guard disappears. | Replace with an explicit `if ...: raise ValueError`. | S | no | open |
| SEC-09 | Security | low | Secret-bearing files are group-readable and a production dump sits in the repository directory | `stat`: `.env` mode 664; `backups/` mode 775 with `prod_before_2e_20261115.dump` (72 MB, 664; a full production dump, which may contain password hashes); `backups/` is gitignored. | Other local users in the group can read credentials and a data dump. | chmod 600 `.env`, 700 `backups/` and 600 the dumps, or move them out of the project tree. | S | no | open |
| SEC-10 | Security | low | Password policy is minimal | `auth/domain/rules.py`: min length 12, max 128, a 12-entry common-password set, must differ from the username. | Weak but long passwords (e.g. `Password123456`) are accepted. | Check against a larger breached-password list or zxcvbn-style scoring. | S | no | open |
| TST-02 | Tests | low | The slow real-file test takes 71-73 s and logs no staging time; the "intermittent 60 s limit" cannot be diagnosed | `pytest ... test_real_files.py::test_original_2020_files -m slow` three times: call 72.96 s, 72.37 s, 71.26 s, passed 3/3. The 60 s assertion (`test_real_files.py:48`) covers only `stage_seconds`, which is not printed. | A failure gives only `assert stage_seconds <= 60` without the value. | Print or attach the measured stage time to the assertion message; keep the test out of the default run (it is). | S | no | open |
| TST-03 | Tests | low | One test connects to the real BNM database | `tests/data_processing/database/test_bnm_run_isolation.py` reads `BNM_DATABASE_URL` from .env and runs `scripts.bnm.run_h4` (read-only) against `eba_bnm`; every other database test is pinned to eba_test by conftest. | A non-test database is touched by the suite; safe today because run_h4 only reads. | Mark it explicitly (`bnm_live`) and deselect by default, or load a fixture panel into eba_test. | S | no | open |
| TST-04 | Tests | low | Behaviours without a test | No test for: NULL-heartbeat recovery (DAT-02), unfenced `mark_failed` (DAT-03), edition path traversal (SEC-05), login lockout abuse/throttling (SEC-03), security headers (SEC-04), upload file-count/body limits (SEC-07), migration checksum drift (OPS-04), public datasets timeout (API-04), Docker image start. `tests/unit/test_alert_profiles.py` does not evaluate the registered `bnm` profile (DAT-04). | These risks are invisible to CI. | Add tests with the fixes. | M | no | open |
| SEC-11 | Security | info | The local `.env` runs in development mode | Presence/shape only: `JWT_SECRET` present, 64 bytes; `EBA_COOKIE_SECURE=false`, `EBA_ENV=development`, `EBA_ENABLE_DOCS=1`, `EBA_CORS_ORIGINS` empty. Code defaults are the safe ones (secure cookies, production, docs off). | Fine for a workstation; must not be copied to a server. | Keep a production `.env` template with the safe values. | S | no | open |

## Verified correct

- Authentication: `AuthMiddleware` is deny-by-default (`middleware.py:27-35`: everything under `/api` is non-public except 6 listed routes); `tests/unit/architecture/test_auth_routes.py` walks the real routes (re-run: 34 architecture tests pass) and requires `require_user`/`require_admin` on every non-public route; the admin matrix is asserted.
- Tokens: HS256 only (`algorithms=["HS256"]`), required claims `sub role ver jti iat exp iss aud typ sid`, issuer and audience verified, `typ` checked, `sid` must be a UUID (`tokens.py:48-67`); `alg: none` and other algorithms are rejected by a test; secret must be at least 32 bytes (`config.py` `jwt_secret`), the local one is 64.
- Authorisation data come from the database on every request: role, `is_active`, `token_version` and a live session (`sessions.authenticate`, lines 132-142); the role claim in the token is ignored; password change, role change and disable bump `token_version`.
- Refresh rotation with reuse detection: a revoked or rotated token revokes the whole family and bumps `token_version` (`sessions.py:94-99`); refresh checks CSRF and Origin itself (`router.py:_cookie_csrf_check`).
- CSRF/Origin: unsafe cookie requests need `X-CSRF-Token` = HMAC(JWT_SECRET, sid) compared in constant time and an allowed Origin (`middleware.py:80-82`); bearer clients are exempt. Cookies: HttpOnly, SameSite=Lax, `Secure` default true, refresh cookie path-scoped to `/api/auth`.
- Login: generic `invalid-credentials` for unknown, disabled, locked and wrong password; `burn_time()` equalises the cost; failures and locks audited; argon2id 64 MiB/3/2 with rehash on login.
- SQL injection: all 41 bandit B608 sites were read or classified. User-reachable ones use whitelists (`_view()`, aggregate function set, ML `table` set, `Dataset.col()` checks `sort`/filter columns against the table, `order` mapped to constants) or bound parameters; `psycopg2.sql.Identifier` is used in the processing analytics; the rest build SQL from constants or internal ids. No injectable path found.
- Files: uploads are stored content-addressed (`sha256[:2]/sha256.ext`, read-only 0444), client file names are reduced with `os.path.basename` and never form a storage path; temp directory removed in `finally`; size limit streamed.
- Errors: one handler renders `application/problem+json`; the 500 handler hides internals (`errors.py:55-58`); validation messages carry field names and rules, not input values; request ids are validated (`^[A-Za-z0-9_.-]{1,64}$`) and logs record method/path/status/duration only (no query string, no body).
- CORS: no origin allowed unless `EBA_CORS_ORIGINS` is set; docs/openapi off by default and, when on, behind login unless `EBA_ENV=development`.
- API contract: `docs/openapi.yaml` is identical to a fresh export (`export_openapi` to a scratch file, `diff`: identical) and a test keeps it so; every non-public operation declares the bearer scheme.
- Transactions: `build_panel` deletes and rewrites `panel_row` in one transaction and runs hooks after commit; the import load is one transaction (`load_executor._load`); one active version per quarter is enforced by the partial unique index `one_active_version_per_quarter`; job claiming uses `FOR UPDATE SKIP LOCKED`.
- Frozen artefacts: the v1.1 profile is verified by sha256 on every load (`profiles.py:68-71`; `make_npl_sensitivity.py` also checks it before reading); `H4_run` byte-identity is tested; the audit trigger blocks row UPDATE/DELETE (not TRUNCATE: SEC-02).
- BNM view: read-only session options, refusal of eba/eba_archive_t3/eba_prepared, no write statement in the module (test), 503 `bnm-unavailable` and login required (tests).
- Test isolation: unit and integration tests cannot open a database connection (`tests/conftest.py` replaces `psycopg2.connect`), `DATABASE_URL` is a sentinel, and `data_processing` verifies the database name `eba_test` before dropping anything.
- Migrations: the 16 core migrations are applied, in the same order, on eba, eba_test and eba_bnm (no drift by name). Dependencies: every pin of `requirements.txt` equals the installed version except `PyJWT>=2.8.0` (installed 2.15.1).
- Architecture: modules import each other only through `public`; scripts never imported by app; `panel_row` has one writer and one reader; page_size is validated (1..1000) on the public and alert APIs.

## Appendix: Phase 1 outputs

### Git
```
3fe743237d71a2713069ec86b2bfeb753b2877c6
feature/acceptance-of-the-hypothesis
stage-1 stage-2 stage-4 stage-5 v0.0 v0.1 
 M app/core/api/schemas.py
 M app/modules/__init__.py
 M config/bnm/banks.yaml
 M docs/audit/H4_results.md
 M docs/design/ui_auth_contract.md
 M docs/memory/CURRENT.md
 M docs/openapi.yaml
 M scripts/bnm/run_h4.py
 M tests/data_processing/database/processing/test_processing_api.py
 M tests/unit/test_openapi.py
?? app/modules/bnm_view/
?? data/bnm/current/
?? docs/memory/sessions/2026-11-30-bnm-ui-1b.md
?? docs/memory/sessions/2026-11-30-bnm-view-api.md
?? tests/bnm_fixture.py
?? tests/data_processing/database/test_bnm_run_isolation.py
?? tests/data_processing/database/test_bnm_view_api.py
?? tests/unit/test_bnm_view.py
3fe7432 descriptive h4
24325c4 bnm rules
72d043a design h4
fd840f2 Merge pull request #9 from BankRisk-AI/feature/add_docker_file
7616f49 add workflow

```
Tags: `h4-result` absent (DAT-07). Before this report was added `git status --short` printed nothing.

### Full test suite (`python3 -m pytest --durations=25 -p no:cacheprovider -q`)
```
500 passed, 7 deselected, 3 warnings in 150.39s (0:02:30)

============================= slowest 25 durations =============================
10.56s call     tests/unit/test_validity_units.py::test_every_validity_printer_takes_units_and_finds_the_countries
5.71s call     tests/unit/test_ml_synthetic_e2e.py::test_hypotheses_synthetic_quick
3.64s call     tests/unit/test_openapi.py::test_the_description_is_valid_openapi
3.52s call     tests/data_processing/database/test_bank_identity_load.py::test_any_import_order_gives_identical_banks_and_facts
3.50s call     tests/data_processing/database/test_bnm_run_isolation.py::test_a_current_run_leaves_the_h4_record_byte_identical
2.07s call     tests/data_processing/database/test_ml_registry_scoring.py::test_score_panel_writes_all_modes_and_r0_breach_rows_with_reprodu
1.62s call     tests/unit/test_openapi.py::test_the_committed_file_is_up_to_date
1.57s call     tests/data_processing/database/auth/test_auth_api.py::test_docs_are_off_by_default_and_need_a_user_when_enabled
1.21s call     tests/data_processing/database/processing/test_processing_api.py::test_upload_process_and_validate_through_the_api
1.16s setup    tests/data_processing/database/test_ml_registry_scoring.py::test_a_tampered_artefact_is_refused_on_load
1.14s setup    tests/data_processing/database/auth/test_auth_api.py::test_cookie_login_sets_httponly_cookies_and_me_returns_the_db_role
1.14s setup    tests/data_processing/database/test_ml_registry_scoring.py::test_score_panel_writes_all_modes_and_r0_breach_rows_with_reprodu
1.14s call     tests/data_processing/database/processing/test_processing_api.py::test_a_slow_query_becomes_a_504_problem
1.13s setup    tests/data_processing/database/test_ml_registry_scoring.py::test_protected_and_champion_models_cannot_be_archived_or_deleted
1.12s setup    tests/data_processing/database/test_ml_registry_scoring.py::test_promoting_replaces_the_champion_protected_goes_back_to_valid
1.11s setup    tests/data_processing/database/test_ml_registry_scoring.py::test_api_ml_contract_422_409_pagination_and_problem_json
1.10s setup    tests/data_processing/database/test_ml_registry_scoring.py::test_one_champion_per_label_and_grid_is_enforced_by_the_database
1.05s setup    tests/data_processing/database/test_ml_registry_scoring.py::test_an_unprotected_archived_model_can_be_deleted_with_its_exact_
1.05s call     tests/data_processing/database/auth/test_auth_api.py::test_openapi_declares_the_bearer_scheme_on_every_non_public_operation
1.02s setup    tests/data_processing/database/test_panel_consistency.py::test_the_values_entering_rules_equal_the_values_entering_the_ml_dat
1.00s call     tests/unit/test_openapi.py::test_error_responses_are_declared_as_problem_json[/api/datasets/{file_id}/histogram-get]
0.99s call     tests/unit/test_openapi.py::test_error_responses_are_declared_as_problem_json[/api/imports/{import_id}/validation-post]
0.90s call     tests/unit/test_openapi.py::test_error_responses_are_declared_as_problem_json[/api/imports/{import_id}-get]
0.89s call     tests/data_processing/database/test_ml_registry_scoring.py::test_api_ml_contract_422_409_pagination_and_problem_json
0.84s call     tests/data_processing/database/test_api.py::test_problem_details_for_refusals
500 passed, 7 deselected, 3 warnings in 150.39s (0:02:30)

```
Deselected by `pytest.ini` (`-m "not slow and not thesis"`): test_ml_e2e::test_ml_train_and_hypotheses_quick, test_set_based_load::test_set_based_load_100k_rows_under_five_seconds, test_thesis_hypotheses::test_t3_primary_hypotheses_are_reproduced, test_bank_identity_orders::test_chronological_reversed_and_shuffled_import_give_the_same_banks_and_facts, test_processing_real_files::test_original_2020_files, test_real_files::test_original_2020_files, test_thesis_alerts::test_v1_1_alerts_on_the_fixed_synthetic_panel_match_the_stored_file. Run with `-m "thesis or slow"` on three of them: `2 passed, 1 skipped in 14.57s` (the skip is DAT-06).

Collected: unit 273, integration 22, data_processing/database 208, real_files 4.

### test_original_2020_files x3 (`-m slow`, default is deselected)
```
72.96s call     tests/data_processing/real_files/test_real_files.py::test_original_2020_files
1 passed in 74.25s (0:01:14)
run 1 wall 74.97s
72.37s call     tests/data_processing/real_files/test_real_files.py::test_original_2020_files
1 passed in 73.93s (0:01:13)
run 2 wall 74.69s
71.26s call     tests/data_processing/real_files/test_real_files.py::test_original_2020_files
1 passed in 72.88s (0:01:12)
run 3 wall 73.67s

```
The 60 s limit applies to the staging phase only and was not exceeded in 3 runs; the intermittent failure was not reproduced.

### Coverage
pytest-cov is not installed: no coverage figure (OPS-07). The module-by-module test inventory above is by collection and by reading, not by lines covered.

### Ruff and size
```
$ ruff check . --statistics
7	I001	[*] unsorted-imports
6	E501	[ ] line-too-long
1	F841	[ ] unused-variable
Found 14 errors.
[*] 7 fixable with `--fix` (1 unsafe fix available with `--fix --unsafe-fixes`).

$ ruff check . --output-format concise (first 14)
app/modules/bnm_view/application/service.py:2:1: I001
scripts/bnm/load_bnm.py:56:5: I001
scripts/bnm/run_h4.py:41,43,44,46,47,49: E501 (x6)
tests/data_processing/database/test_bnm_view_api.py:2:1 I001, :29:9 F841
tests/unit/test_bnm_convert.py, test_bnm_drsb1.py, test_bnm_guard.py, test_bnm_view.py: I001

.py files over 600 lines (345 .py files in app, scripts, tests):
    905 scripts/analyses/validity.py

```

### Bandit (`bandit -r app scripts -x tests`)
Total: 0 high, 51 medium, 20 low. Medium = 41 distinct B608 (string-built SQL) sites, reviewed in the "Verified correct" section; low = B101 assert (1), B112/B110 try/except continue/pass (2), B311 random (1), B404/B603/B607 subprocess in `eba_ml/application/registry.py` (3 sites, fixed arguments).
B608 sites: app/core/api/system.py:139, app/core/api/system.py:152, app/core/panel_reader.py:65, app/core/preflight.py:52, app/modules/auth/application/authorship.py:15, app/modules/auth/infrastructure/repository.py:60, app/modules/auth/infrastructure/repository.py:79, app/modules/auth/infrastructure/repository.py:8, app/modules/eba_ingest/application/load_executor.py:305, app/modules/eba_ingest/application/load_executor.py:350, app/modules/eba_ingest/application/load_executor.py:514, app/modules/eba_ingest/infrastructure/staging/period_report.py:22, app/modules/eba_ml/application/service.py:206, app/modules/eba_ml/application/service.py:63, app/modules/eba_ml/application/service.py:65, app/modules/eba_ml/application/service.py:74, app/modules/eba_processing/infrastructure/sql_analytics.py:117, app/modules/eba_processing/infrastructure/sql_analytics.py:140, app/modules/eba_processing/infrastructure/sql_analytics.py:153, app/modules/eba_processing/infrastructure/sql_analytics.py:169, app/modules/eba_processing/infrastructure/sql_analytics.py:188, app/modules/eba_processing/infrastructure/sql_analytics.py:206, app/modules/eba_processing/infrastructure/sql_analytics.py:85, app/modules/eba_processing/infrastructure/validation_sql.py:165, app/modules/eba_processing/infrastructure/validation_sql.py:179, app/modules/eba_public_analysis/application/datasets.py:100, app/modules/eba_public_analysis/application/datasets.py:122, app/modules/eba_public_analysis/application/datasets.py:137, app/modules/eba_public_analysis/application/datasets.py:46, app/modules/eba_public_analysis/application/datasets.py:48, app/modules/eba_public_analysis/application/datasets.py:64, app/modules/eba_public_analysis/application/datasets.py:92, app/modules/eba_public_analysis/application/panel.py:61, app/modules/eba_public_analysis/application/panel.py:63, app/modules/eba_rules/application/alert_queries.py:145, scripts/data/rebuild_all.py:143, scripts/data/rebuild_all.py:197, scripts/data/rebuild_all.py:221, scripts/data/rebuild_all.py:224, scripts/data/rebuild_all.py:226, scripts/figures/figures.py:58

### Dependencies
```
fastapi==0.162.0 uvicorn==0.54.0 psycopg2-binary==2.9.13 python-multipart==0.0.33 openpyxl==3.1.5 python-dotenv==1.2.4 PyYAML==6.0.3 matplotlib==3.10.8 scikit-learn==1.7.2 xgboost==2.1.4 shap==0.49.1 imbalanced-learn==0.14.0 pytest==9.2.0 httpx==0.28.1 ruff==0.17.6 argon2-cffi==25.1.0  -> all installed at the pinned version
PyJWT>=2.8.0 -> installed 2.15.1 (range, not a pin)
not pinned but imported directly: numpy 2.5.5 (eba_rules/levels.py, ML), pandas 3.1.1, scipy 1.18.1 (transitive via scikit-learn); starlette 1.10.0, pydantic 2.14.3 (transitive via fastapi)
pip freeze lines: 80
```
pip-audit is not installed and was not run (no network use attempted); the 17 direct requirements above are the packages to check. requirements.txt also lists pytest, httpx and ruff (dev tools) as runtime requirements (ARC-04).

### Migrations
```
a7c8af338fd1 app/core/database/migrations/core/001_baseline.sql
60d3c048d58c app/core/database/migrations/core/002_job_heartbeat.sql
e0ebfc9b4b3c app/core/database/migrations/core/003_chapter4_views.sql
ab9ca13284b8 app/core/database/migrations/core/004_fact_unique.sql
e41188c44500 app/core/database/migrations/core/005_job_attempts.sql
070e22da62bf app/core/database/migrations/core/006_job_kind_stage.sql
5b747f037448 app/core/database/migrations/core/007_fact_source_location.sql
9e79cc65f3b4 app/core/database/migrations/core/008_fact_sov.sql
3a0d39bd1290 app/core/database/migrations/core/009_indicator_code_map.sql
9ce55e069bc6 app/core/database/migrations/core/010_panel_provenance.sql
29a6767b3c82 app/core/database/migrations/core/011_alert.sql
68548c516bad app/core/database/migrations/core/012_ml.sql
9c67e3393dae app/core/database/migrations/core/013_ml_operating_point.sql
3a35263412c2 app/core/database/migrations/core/014_ml_top10pct_threshold.sql
0e65164bec62 app/core/database/migrations/core/015_bank_metadata_edition.sql
1e54b1e61fc4 app/core/database/migrations/core/016_auth.sql

```
Applied on eba, eba_test, eba_bnm: 16 versions each, last three `core/014_ml_top10pct_threshold`, `core/015_bank_metadata_edition`, `core/016_auth`; no drift by name. Content drift cannot be checked: no checksum is stored (OPS-04).

### Database state (SELECT only)
```
eba:        user postgres (superuser), PostgreSQL 18.4, jobs: 36 completed, 0 processing, ml_experiment 0 rows, panel_row 4,367 (min_headroom non-null 0), audit_log 19 rows
eba_test:   user eba_test (not superuser), panel_row 3, no jobs
eba_bnm:    user postgres (superuser), jobs 3 completed, panel_row 489 (min_headroom non-null 0)
eba_archive_t3: job 37 score_panel status=processing attempts=0 started_at=NULL heartbeat_at=NULL created 2026-11-21 (max job_id 37; 36 completed)
audit_log trigger: audit_log_no_update_delete BEFORE DELETE OR UPDATE ON public.audit_log FOR EACH ROW
privileges of postgres on audit_log: DELETE INSERT REFERENCES SELECT TRIGGER TRUNCATE UPDATE
table sizes: fact_cre 5,711,126 rows 1069 MB; fact_sov 5,935,000 rows 919 MB; fact_oth 748,029 rows 135 MB; fact_mrk 222,258 rows 38 MB; alert 4,367; panel_row 4,367; bank 206; dataset_version 36
indexes (22 on the main tables): partial unique one_active_version_per_quarter, fact_*_unique, fact_*_version_id_indicator_id_bank_id_idx, fact_sov_identity, alert_profile_period, bank_lei_key, bank_previous_leis_gin, job_pending, job_import_kind
```

### EXPLAIN (ANALYZE, SELECT only, on eba)
```
panel (load_panel query)            exec 20.4 ms   seq scan panel_row + dataset_version
alert list (profile+period)         exec 0.7-4.7 ms index scan alert_profile_period
bank search ILIKE (206 rows)        exec 1.2 ms    seq scan bank
v_tr_cre  page1 7.2 ms | OFFSET 100000 645 ms | count 92.7 ms
v_tr_mrk  page1 1.6 ms | OFFSET 100000 35 ms  | count 4.8 ms
v_tr_oth  page1 1.2 ms | OFFSET 100000 61 ms  | count 11.5 ms
v_tr_sov  page1 20.3 ms | OFFSET 100000 461 ms | count 345.5 ms
connect + SET search_path + SELECT 1: median 18.8 ms, max 27.1 ms (20 runs)
```
The BNM view reads the panel through `load_panel` (same query as the panel row above, 489 rows): not separately explained.

### Configuration and CI
- Settings read by code: BNM_DATABASE_URL DATABASE_URL EBA_COOKIE_SECURE EBA_CORS_ORIGINS EBA_DROP_STAGING_AFTER_LOAD EBA_ENABLE_DOCS EBA_ENV EBA_MAX_MB EBA_RULE_PROFILE EBA_SCHEMA EBA_STORAGE EBA_TEST_STORAGE EBA_UI_DIR EBA_USER_ID JWT_SECRET TEST_DATABASE_URL  (plus `BNM_RUN_DIR`, `BNM_DATABASE_URL` through constants). In `.env.example`: all except `BNM_DATABASE_URL`, `BNM_RUN_DIR`, `EBA_RULE_PROFILE`, `EBA_TEST_STORAGE`.
- Workflows: `main.yaml` (push/PR to main) calls audit_library (pip check, pip-audit, outdated), security (bandit, gitleaks), structure (`ruff check app tests`), test (`pytest tests/unit/`, `tests/integration/`; no Postgres).
- Makefile targets: dev, start, worker, initdb, openapi, test.
- Dockerfile: python:3.12-slim, installs requirements.txt, `COPY app/`, non-root user, CMD `python -m app serve`.

### Commands run for the checks above
`git rev-parse HEAD; git tag -l; git status --short`; `python3 -m pytest --durations=25 -p no:cacheprovider -q`; `python3 -m pytest <test_original_2020_files> -m slow` x3; `ruff check . --statistics`; `find app scripts tests -name '*.py' | xargs wc -l`; `pip freeze`; `bandit -r app scripts -x tests`; `sha256sum` of the migrations; read-only psycopg2 sessions (`default_transaction_read_only=on`) running the SELECT/EXPLAIN statements shown; `python3 -m scripts.data.export_openapi --out <scratch>` and `diff`; `load_profile('bnm')` + `evaluate_rows` in a scratch process; `stat` on `.env` and `backups/`. Scratch scripts and outputs are outside the repository, in the session scratchpad.

# Scripts

Everything run from the terminal. `app/` holds the API, worker, services and domain logic only;
the one entry point left there is the server/worker startup:

```
python -m app serve [--reload]      # HTTP API (make dev / make start)
python -m app worker                # job worker (make worker)
python -m app create-admin --username NAME   # first admin; the password is asked on the terminal (never an argument)
```

Authentication (STAGE-6, `docs/design/auth.md`): `JWT_SECRET` in `.env` is required (>= 32 bytes; `python -c "import secrets; print(secrets.token_urlsafe(48))"`), the server and the worker refuse to start without it. `EBA_COOKIE_SECURE=false` only for local http, `EBA_ENABLE_DOCS=1` to serve `/docs` (with `EBA_ENV=development` the docs pages need no login; get a token with `POST /api/auth/token` and paste it under *Authorize*). Apply migration 016 with `python -m scripts.data.init_db --target test|prod`. The terminal scripts talk to the database directly and need no login.

Dependency direction: `scripts` may import `app`; `app` never imports `scripts`
(enforced by `tests/unit/architecture/test_scripts_dependency.py`).
Run every script from the repository root as a module (`python -m scripts....`).
`--target test|prod` selects `TEST_DATABASE_URL` or `DATABASE_URL`.

## scripts/data - loading and checking the data

| Command | Purpose / when | Example |
|---|---|---|
| `scripts.data.init_db` | Create or upgrade tables (migrations). After a new migration or on a new database. | `python -m scripts.data.init_db --target test` |
| `scripts.data.export_openapi` | Regenerate `docs/openapi.yaml` after an API change (a test fails when stale). | `python -m scripts.data.export_openapi --out docs/openapi.yaml` |
| `scripts.data.import_data` | Stage -> validate -> load prepared editions through the normal pipeline. | `python -m scripts.data.import_data all eba_prepared --target prod`; reload of an unchanged loaded edition after an importer fix: `edition DIR --edition E --replace-loaded --reason TEXT` (see `docs/design/ingest_reload.md`) |
| `scripts.data.rebuild_all` | Rebuild the whole database from the raw files: migrations, dictionary, 12 editions, seeds, panel, rules. Empty database only; `eba` needs `--confirm-prod`. See `docs/design/rebuild_from_raw.md`. | `python -m scripts.data.rebuild_all --target test` |
| `scripts.data.reset_data` | DESTRUCTIVE: empty application tables, keep schema. Before a full reload. | `python -m scripts.data.reset_data --target test --confirm eba_test` |
| `scripts.data.build_reference` | Build dictionary / dimensions / panel, or evaluate a rule profile. After a load. | `python -m scripts.data.build_reference panel --target prod` |
| `scripts.data.smoke` | Stage 2 rehearsal on a sample, TEST only (wipes it). | `python -m scripts.data.smoke --target test` |
| `scripts.data.preflight` | Report fact collisions of editions without loading. Before a first load. | `python -m scripts.data.preflight all eba_prepared --target test` |
| `scripts.data.audit_files` | Inventory of downloaded EBA files (+ optional prepared copy). | `python -m scripts.data.audit_files eba_data --deep` |
| `scripts.data.count_events` | Read-only event counts per label definition. | `python -m scripts.data.count_events` |
| `scripts.data.download_eba` | Download the EBA transparency databases. | `python -m scripts.data.download_eba --years 2024 --dry-run` |
| `scripts.data.ingest_cli` | Standalone ingest module CLI (load, show, serve, drop-staging). | `python -m scripts.data.ingest_cli show 12` |
| `scripts.data.processing_cli` | Standalone processing CLI (validate an import, print config). | `python -m scripts.data.processing_cli validate 12` |

## scripts/ml - thesis training and diagnostics

| Command | Purpose / when | Example |
|---|---|---|
| `scripts.ml.train_thesis` | Primary thesis run (§3.5): search, OOF, final test, SMOTE comparison. Hours; run with nohup. | `python -m scripts.ml.train_thesis --out data/ml/current/<run>` (`data/ml/reference` and `data/ml/T7_final` are frozen results: every `--out` into or below them is refused) |
| `scripts.ml.sensitivity` | Sensitivity runs: label E3, or tail quantile 0.975. | `python -m scripts.ml.sensitivity --which q975 --out data/ml/<run>` (the T3 sensitivity runs are in the ML archive, see `data/ml/README.md`) |
| `scripts.ml.t7.run` | T-7 revised design (post-hoc): checkpoint, CV search, selected model, baselines, sensitivities, hypotheses; writes `--out` (default `data/ml/current/T7`; `data/ml/T7_final` is the frozen result and is refused). About 25 min. | `python -m scripts.ml.t7.run --scratch <dir outside the repo> [--stage checkpoint]` |
| `scripts.ml.compare_runs` | Golden check: two run directories identical (results + hypotheses), exit 1 otherwise. | `python -m scripts.ml.compare_runs data/ml/reference <other run>` (the R1 golden run is in the ML archive) |
| `scripts.ml.r1_margin_grid` | R1 margin diagnostic grid on the final test of a run. | `python -m scripts.ml.r1_margin_grid --run data/ml/reference` |
| `scripts.ml.update_model_cards` | One-off, WRITES to the DB: register T3_primary and add SHAP model cards. | `python -m scripts.ml.update_model_cards --target test --register` |
| `scripts.ml.evaluate_rules` | Evaluate a rule profile against the event catalogue. | `python -m scripts.ml.evaluate_rules --profile eu_eba --events config/events.yaml --target prod` |

## scripts/hypotheses - thesis hypotheses (§3.6)

`main.py` is the recipe: load run -> `h1a` -> `h1b` -> `h2` -> `h3` -> `h5` -> `report`;
`stats.py` holds the bank-cluster bootstrap, exact Wilcoxon and Holm; settings are in the
`hypotheses:` section of `config/ml.yaml`. Read-only on the database.

```
python -m scripts.hypotheses.main --run data/ml/reference [--out DIR] [--quick]
```

Writes `hypotheses.json` and `hypotheses.md` (`hypotheses_quick.*` with `--quick`) into `--out`
(default: the run directory).

## scripts/analyse - look at the data

| Command | Purpose | Example |
|---|---|---|
| `scripts.analyse.main --hist …` | Histograms (`draw_graph.py`): `--hist indicator --indicator cet1_ratio` = one indicator over all banks; `--hist bank --bank 68` = every indicator of one bank; `--bins`, `--graph-out file.png`. | `python -m scripts.analyse.main --hist indicator --indicator cet1_ratio --graph-out /tmp/cet1.png` |
| `scripts.analyse.main` | Panel rows from `load_panel` (read-only), counts + first rows, optional CSV. Function `get_panel(bank_id, period, date_from, date_to)` in `panel_data.py`. | `python -m scripts.analyse.main --bank 68 --from 2016-01-01 --to 2017-12-31 --out /tmp/mps.csv` |

## scripts/figures

| Command | Purpose | Example |
|---|---|---|
| `scripts.figures.generate` | Figures F1-F12 for the thesis. | `python -m scripts.figures.generate --target prod --out docs/figures --only F1,F3` |

## Docs tooling

`python scripts/validate_memory.py` checks `docs/memory/` (run by a unit test).

## Frozen thesis artefacts and the importer guard (FIX-A)

- Protected paths (`app/core/protected.py`): `data/ml/reference`, `data/ml/T7_final`, `data/bnm/H4_run`, the frozen v1.1 profile, `eba_data`, `eba_prepared`. Every `--out` of a script and the ML writers refuse to write into or below them (also via `..` and symbolic links); defaults are `data/ml/current/...` and `data/bnm/current`.
- Thesis regression (read-only, deselected by default): `make thesis-check` with `THESIS_DATABASE_URL` (eba_archive_t3: T3) and `THESIS_T7_DATABASE_URL` (eba: T-7 checkpoint counts and the stored model's test metrics).
- Importer: edition labels come from `config/editions.yaml` (eu: the 12 EBA editions, bnm: BNM). `EBA_JURISDICTION` (default `eu`) says which kind of data a database holds; the scripts of `scripts/bnm` set `bnm`. A server or worker on `eba_bnm` needs `EBA_JURISDICTION=bnm`.
- Worker: `python -m app worker --orphan-after <s>` requeues a `processing` job that has no heartbeat and no start by its `created_at`.

## Database roles (FIX-B, `docs/ops/db_roles.md`)

`scripts/db/roles.sql` (roles + grants, idempotent, psql, run as superuser per database), `grants.sql` (plain SQL: object privileges, also run by the test setup), `transfer_ownership.sql` / `rollback_ownership.sql` (explicit `ALTER ... OWNER`, never `REASSIGN OWNED`). `DATABASE_URL` is the application role (`eba_app`), `MIGRATION_DATABASE_URL` the owner (`eba_owner`): `init_db`, `reset_data`, `rebuild_all`, `smoke` and the BNM load run as the owner, everything else as the application role.


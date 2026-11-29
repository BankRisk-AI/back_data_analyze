# STAGE-6 (AUTH): authentication and authorisation

Status: **implemented (STAGE-6)**. Sections 1 and 2 are the approved design; section 6 lists the owner's decisions (D1-D6) and every place where the implementation differs from the proposal. The UI contract is `docs/design/ui_auth_contract.md`.

## 1. Inventory (verified on the code, 2026-11-29)

### 1.1 HTTP routes (55, from `create_app().openapi()`)
Everything is under `/api`; there is no authentication today. `EBA_USER_ID` (env) is recorded as author of imports.

| module | routes | state-changing |
|---|---|---|
| system | GET `/health`, `/meta`, `/jobs/{job_id}`, `/imports/{import_id}/jobs` | no |
| ingest | GET `/config`, `/imports`, `/imports/{id}`; POST `/imports` (upload), POST `/imports/{id}/load`; DELETE `/imports/{id}/staging` | POST x2, DELETE |
| processing | GET `/datasets/{file_id}` (+ `/histogram`, `/items`, `/nulls`, `/preview`, `/profile`, `/scatter`), `/imports/{id}/datasets`, `/imports/{id}/validation`, `/processing/config`; POST `/imports/{id}/validation` | POST (enqueues a validation job) |
| public-analysis (+ rules alerts) | 21 GET: banks, periods, panel (cross-section, features, bank panel), indicator series, report types/years/quarters, versions/datasets (aggregate, histogram, preview, profile, scatter), alerts (list, summary, profiles, one, per bank) | none |
| ml | GET `/ml/options`, `/datasets`, `/datasets/{id}`, `/experiments`, `/experiments/{id}`, `/models`, `/models/{id}`, `/predictions`; POST `/ml/models/compare` (read-only computation); POST `/ml/datasets`, `/ml/experiments` (enqueue), `/ml/experiments/{id}/cancel`, `/ml/models/{id}/champion`, `/ml/models/{id}/archive`; DELETE `/ml/models/{id}` | yes, except `compare` |

Also: `/docs`, `/redoc`, `/openapi.json` (FastAPI defaults, public today) and the static mount `/` (built UI, `SpaStaticFiles`, fallback to `index.html`).

### 1.2 UI
The UI is **a separate React repository** (`docs/PROGRESS.md`: "The UI is a separate React repository"). The API serves its build as static files at `/` when `EBA_UI_DIR` is set (same origin); during development it runs on another port and calls the API with `fetch` over CORS (`EBA_CORS_ORIGINS`). No server-rendered templates exist in this repository. So the UI is a single-page application using `fetch`/JS.

### 1.3 Worker
`python -m app worker` (`app/worker.py`, `app/core/worker/`). Job kinds: ingest `stage`, `load`; processing `validate_data`; rules `evaluate_rules`; ml `build_ml_dataset`, `train_model`, `tune_model`, `evaluate_model`, `score_panel`. **Training:** `POST /api/ml/experiments` inserts `ml_experiment` (queued) and a `build_ml_dataset` job; the handlers (`eba_ml/application/worker_handlers.py`) continue into `train_model`/`tune_model`. `score_panel` and `evaluate_rules` are started by hooks after a panel rebuild, not by an API route. The `job` table has no author column, `ml_experiment` has none either.

### 1.4 Delete / destructive operations
| where | operation | protection today |
|---|---|---|
| route DELETE `/api/ml/models/{id}` (`eba_ml/application/lifecycle.py: hard_delete`) | hard delete of a model row and, when unreferenced, its artifact file | refuses `protected` and `champion`; needs the exact model name as confirmation; writes `audit_log` |
| route DELETE `/api/imports/{id}/staging` (`eba_ingest/.../repositories.py:160`) | drops the staging tables of an import | none beyond import state |
| route POST `/api/ml/models/{id}/archive` | soft retire | refuses protected |
| route POST `/api/ml/experiments/{id}/cancel` | cancels a running job | — |
| internal (no route) | `DELETE FROM panel_row` (`core/panel.py:472,494`), `DELETE FROM alert` (`eba_rules/.../alert_repository.py:25`), `DELETE FROM ml_prediction` before re-scoring (`worker_handlers.py:254`), dictionary rows | part of rebuilds |
| CLIs (`scripts/`) | `scripts.data.reset_data` (TRUNCATE everything except `audit_log`, `app_user`, `schema_migrations`), `scripts.data.rebuild_all` (needs `--confirm-prod` on `eba`), `scripts.data.smoke` (test DB) | confirmation flags; terminal only |

### 1.5 Middleware and logging
`create_base_app` (`app/core/api/app_factory.py`): Problem+JSON error handlers; a `@app.middleware("http")` request-id middleware (sets `request.state.request_id`, header `X-Request-ID`, logs start/end); optional CORS (`allow_origins` from env, `allow_methods/headers="*"`, **no credentials**). Logging: one console handler, format `%(asctime)s %(levelname)s %(name)s %(message)s`, no context fields.

### 1.6 Existing auth-related schema and code
- `app_user` and `audit_log` **already exist** (migration `core/001_baseline.sql`): `app_user(user_id serial PK, username unique, password_hash, role CHECK IN ('analyst','administrator'), created_at)`; `audit_log(audit_id, user_id → app_user, action, entity, entity_id, detail jsonb, at)`. `import_batch.created_by → app_user(user_id)`. Used by `eba_ingest` repositories (3 queries) and by tests (`tests/data_processing/conftest.py` inserts role `'administrator'`).
- Production `eba`: `app_user` has 0 rows; `audit_log` has 14 rows (import created, rebuild, migration_013_delete).
- Next migration number: `core/016` (015 is the last). `argon2-cffi` and `PyJWT` are **not installed** and not in `requirements.txt`.
- Latest migration lives in `app/core/database/migrations/core/`; module migrations use `ModuleSpec.migrations_dir`.

## 2. Design

### 2.1 Module layout `app/modules/auth/`
Follows the existing layout (`module.py` with a `ModuleSpec`, `public.py` as the only import surface, domain / application / infrastructure / presentation):
- `domain/`: `AuthUser(id, username, role, jti)`, `Role`, password policy, lockout rules, exceptions (pure, no I/O).
- `application/`: `password_service` (argon2id), `token_service` (JWT), `auth_service` (login, refresh, logout, rotation, lockout), `user_admin_service` (create, disable, role, reset), `audit.py`.
- `infrastructure/`: repositories for `app_user` and `refresh_token`.
- `presentation/`: `router.py` (`/api/auth/*`, `/api/admin/users`), `middleware.py` (AuthMiddleware), `dependencies.py` (`require_user`, `require_admin`), `csrf.py`.
- `python -m app create-admin --username X` in `app/__main__.py` (calls the application service).
Note: the module directory is `auth/` as requested (the others are prefixed `eba_`); it is registered in `app/modules/__init__.py` like the others, but because it must run before every other router it is wired in `app/main.py` explicitly.

### 2.2 Tables — migration `core/016_auth.sql`
`app_user` and `audit_log` exist, so 016 **alters** instead of creating (decision for the owner, see section 5, D1):
- `app_user`: add `is_active boolean NOT NULL DEFAULT true`, `token_version int NOT NULL DEFAULT 0`, `last_login_at timestamptz`, `failed_logins int NOT NULL DEFAULT 0`, `locked_until timestamptz`; replace the role CHECK by `role IN ('user','admin')` (map `analyst`→`user`, `administrator`→`admin`; production has no rows); `username` stays unique (case-insensitive unique index on `lower(username)`). The primary key keeps the name `user_id` (not `id`): `import_batch.created_by`, `audit_log.user_id` and three queries reference it.
- new `refresh_token(jti uuid PK, user_id → app_user ON DELETE CASCADE, family_id uuid, token_hash char(64) UNIQUE, issued_at, expires_at, revoked_at, replaced_by uuid)`. `family_id` (added to the requested columns) identifies the rotation chain so a reuse revokes the whole chain in one UPDATE.
- `audit_log`: add `request_id text`, `outcome text` (`success|denied|error`); `user_id`, `action`, `entity` (target), `entity_id` already exist. Append-only: a trigger refuses UPDATE and DELETE on `audit_log` (`reset_data` truncates only other tables; its exclusion list stays).
- `job`: add `created_by integer REFERENCES app_user`; `ml_experiment`: add `created_by integer REFERENCES app_user`.
- No default user, no seed: the migration inserts nothing.

### 2.3 Passwords
`argon2-cffi` `PasswordHasher` (argon2id, library defaults raised to memory 64 MiB, time 3, parallelism 2; parameters in `config/auth.yaml`, with `check_needs_rehash` on login). Minimum 12 characters (maximum 128), not equal to the username, not in a small built-in common-password list; no composition rules. Login error is always the generic "invalid username or password" (also for unknown user, disabled user and locked user), with a constant-time dummy hash verify for unknown users. Lockout: 5 failed attempts per username lock the account for 15 minutes (`failed_logins`, `locked_until`; reset on success); the response stays generic, the audit log records `login` / `denied` with the reason.

### 2.4 JWT
PyJWT, HS256 only. `JWT_SECRET` in `.env`, at least 32 bytes; **startup fails** (app and worker entry points) when it is missing or short; generated with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Decoding always passes `algorithms=["HS256"]` (no header-driven algorithm; `none` and every other algorithm are rejected) and `options={"require": [sub, role, ver, jti, iat, exp, iss, aud]}`, with `issuer` and `audience` checked and `leeway` 0. Claims: `sub` (user id), `role` (informational only), `ver` (token_version), `jti`, `iat`, `exp`, `iss` (`eba-analyst`), `aud` (`eba-analyst-api`), plus `typ` (`access|refresh`) to prevent token confusion.
- Access token: 15 minutes. Refresh token: 8 hours, opaque to the client but a JWT as well; only its SHA-256 is stored (`token_hash`).
- Rotation on every refresh: the used token is marked revoked with `replaced_by`, a new one in the same `family_id` is issued. Presenting an already rotated or revoked refresh token revokes every token of its family and bumps the user's `token_version`, which also invalidates their live access tokens at once (D3).
- Logout revokes the presented refresh token (its family) and clears the cookies.

### 2.5 Transport — both, chosen from the inventory
The only browser client is the React SPA, served from the same origin in production (`EBA_UI_DIR`) and from a dev server on another port (same site `localhost`) in development; other clients are scripts. Therefore:
- **Browser (SPA): HttpOnly cookies.** `eba_access` (Path `/`), `eba_refresh` (Path `/api/auth/refresh`, so it is sent only to the refresh endpoint), both `HttpOnly`, `SameSite=Lax`, `Secure` controlled by `EBA_COOKIE_SECURE` (default true; `false` allowed for local http). Tokens never reach JavaScript and are never put in localStorage or sessionStorage (XSS cannot read them).
- **CSRF (cookie requests only):** signed double-submit. The login/refresh response sets a readable (not HttpOnly) cookie `eba_csrf` = HMAC-SHA256(`JWT_SECRET`, access `jti`), rotated with every access token; the SPA copies it into the `X-CSRF-Token` header on every POST/PUT/PATCH/DELETE; the middleware recomputes it from the verified `jti` and compares in constant time. Additionally `Origin` (or `Referer`) must match an allowed origin when present. A missing/invalid token gives 403 `csrf_failed`. Safe methods (GET/HEAD/OPTIONS) are exempt, and so are requests that authenticate with `Authorization: Bearer` (no ambient credential, so no CSRF).
- **Pure API clients and scripts: `Authorization: Bearer <access token>`** from `POST /api/auth/token` (username + password; the JSON body has the access token only, never a refresh token, and no cookies are set). A token lasts 15 minutes: log in again when it expires. There is no bearer refresh route (DOCS-AUTH). A request carrying both a Bearer header and cookies uses the Bearer header.
- CORS: when `EBA_CORS_ORIGINS` is set, `allow_credentials=True` with an explicit origin list (never `*`) and the `X-CSRF-Token` header allowed. Auth responses carry `Cache-Control: no-store`.

### 2.6 AuthMiddleware
Pure ASGI middleware (not `BaseHTTPMiddleware`, which breaks context variables), installed in this order: RequestId → CORS → Auth. Steps for each HTTP request:
1. `request_id`: from `X-Request-ID` if it is a safe short string, else generated; stored in `scope["state"]["request_id"]` and a `contextvars` variable.
2. Public paths (exact list): `POST /api/auth/login`, `/api/auth/token`, `/api/auth/refresh`, `/api/auth/logout`, `GET /api/health`, and every non-`/api` path (the built UI and its assets; `SpaStaticFiles` only serves files, no data). `/docs`, `/redoc`, `/openapi.json` are **not** public: they are disabled unless `EBA_ENABLE_DOCS=1` and then need a valid user (decision D4); only with `EBA_ENABLE_DOCS=1` **and** `EBA_ENV=development` are the three paths served without a login (DOCS-AUTH), the API calls they make still need the bearer token. OpenAPI declares an `HTTPBearer` scheme on every non-public operation, so Swagger UI shows *Authorize*. `/api/meta` requires a user.
3. Any other path: read the token (Bearer header, else `eba_access` cookie), verify signature/claims (section 2.4), load the user from the database (`is_active`, `role`, `token_version`), reject if inactive or `ver != token_version`; set `request.state.user = AuthUser(id, username, role, jti)` with the **role from the database**, never from the token. No/invalid token → 401 `unauthorized`; expired access token → 401 with code `token_expired` (the SPA calls `/api/auth/refresh` and retries once); inactive/ver mismatch → 401 `token_revoked`. Deny by default: an unknown route without a user also gets 401, not 404.
4. Adds `user_id` and `request_id` to the logging context (a `logging.Filter` reading the contextvars, format extended with `user_id=%(user_id)s request_id=%(request_id)s`); the existing start/end request log lines move into this middleware. Tokens, cookies, passwords and hashes are never logged.
The user is loaded once per request (one primary-key query); no caching, so a role change or disabling takes effect at once.

### 2.7 Authorisation dependencies
`require_user` and `require_admin` (FastAPI dependencies reading `request.state.user`; 401 if absent, 403 `forbidden` if the role is insufficient). **Every** route declares one of them (router-level `dependencies=[Depends(require_user)]` for the read routers, per-route `require_admin` for state-changing ones). The middleware identifies, the dependencies authorise. A test walks the application routes and fails if a non-public route has neither dependency.

### 2.8 Role matrix
| capability | user | admin |
|---|---|---|
| dashboards, banks, panel, periods, indicator series, alerts, public analysis GETs | yes | yes |
| model results, experiments, datasets, predictions (GET), `POST /ml/models/compare` | yes | yes |
| explanations (SHAP outputs through the ML GETs), exports | yes | yes |
| `GET /jobs/*`, `/imports*` (read) | yes | yes |
| upload an import, load, validation POST, delete staging | no | yes |
| create an ML dataset, **train a model** (`POST /ml/experiments`, with `created_by`), cancel experiment | no | yes |
| promote champion / archive a model | no | yes |
| delete a model (proposed delete list, 2.9) | no | yes |
| user management (create, disable, change role, reset password) | no | yes |
| audit log read (`GET /api/admin/audit`) | no | yes |
Training rules: one training job at a time (a second `POST /ml/experiments` while an experiment is `queued` or `running` gets 409 `training_in_progress`, checked under a row/advisory lock); the model produced is registered as a **candidate** (status `validated`/candidate as today), never `champion` automatically; promotion stays a separate admin action. User-management rules: each of create-role-change, disable, password reset bumps `token_version` (and revokes the user's refresh tokens); an admin cannot demote or disable the last active admin (409 `last_admin`); a password reset sets a new password supplied in the request (policy-checked, never echoed or logged); the audit log records only that it happened.

### 2.9 Delete operations — proposed list and never-deletable list
Proposed to stay available through the app, **admin only**, each with audit_log and an exact-name/ID confirmation in the body:
1. `DELETE /api/ml/models/{id}` — only models that are not `protected` and not `champion`; refusing models whose artifact lies under a protected path.
2. `DELETE /api/imports/{id}/staging` — drops staging tables only (never `source_file` rows or stored raw files).
3. `POST /api/ml/models/{id}/archive` (soft, reversible by status).
Not exposed in the app (stay terminal-only, with their existing confirmation flags): `reset_data`, `rebuild_all`, panel / alert / prediction rebuild deletes, `smoke`.
**Never deletable through the app, even by an admin:** `data/ml/reference/`, `data/ml/T7_final/`, the frozen v1.1 profile, raw source files (uploaded `source_file` payloads and `eba_data/`), `audit_log` rows (append-only trigger, section 2.2). A central `protected_paths` guard (resolved real paths, symlink-safe) is called by every code path that removes a file; the existing `protected` flag on `ml_model` continues to cover the T3 registry models.

### 2.10 Audit
Every admin action (train, cancel, promote, archive, delete, user create/disable/role/reset, import upload/load/validate/delete staging) writes `audit_log(user_id, request_id, action, entity, entity_id, detail, outcome)`, including denied attempts (403 by a user on an admin route: `outcome='denied'`, written by the dependency). Login success/failure/lockout and refresh-reuse detection are audited too (without secrets). Writes happen in the same transaction as the action where there is one.

### 2.11 Bootstrap
`python -m app create-admin --username X`: password read with `getpass` (twice), never an argument or environment variable, policy-checked; refuses if the username exists; writes the audit row `create_user` with `user_id` NULL and `detail={"bootstrap": true}`. No default users in migrations or code; the old `EBA_USER_ID` fallback is removed once `request.state.user` provides the author (ingest `created_by`, ml `created_by`, job `created_by`).

### 2.12 UI (React repository; this repo provides the API contract)
Login page (`POST /api/auth/login`, cookies set), logout, silent refresh on `token_expired` (single retry, single-flight), current user and role from `GET /api/auth/me`, admin-only controls hidden for `user` (enforcement stays server-side), an admin page for users and training. The UI repo changes are listed in `docs/openapi.yaml` (regenerated, with the 401/403 problem types and the security schemes: cookie + bearer); they are outside this repository.

### 2.13 Configuration and dependencies
`.env`: `JWT_SECRET` (required), `EBA_COOKIE_SECURE`, `EBA_ENABLE_DOCS`; `config/auth.yaml` (only auth settings are added to `config/`: token lifetimes, issuer/audience, lockout, argon2 parameters, password policy). `requirements.txt`: `argon2-cffi`, `PyJWT`. Tests run on `eba_test` with a test-only secret set by `tests/conftest.py`.

### 2.14 Test plan (phase B)
Passwords (hash, policy, lockout); JWT (valid, expired, bad signature, `alg=none` and non-HS256, wrong iss/aud, `ver` mismatch after a bump, disabled user with a valid token, role from DB after demotion); refresh (rotation, reuse revokes the chain, logout revokes); middleware (state.user with the DB role, public paths, a route-walk test for `require_user`/`require_admin`); CSRF; role matrix (every admin route returns 403 for a user, passes for an admin, last-admin protection); protected artefacts cannot be deleted; training enqueue creates one job, refuses a second, records `created_by`; audit_log rows for admin actions. Existing tests that insert `role='administrator'` are updated to `admin`.

## 3. Risks and what changes for existing code
- All 55 routes become 401 without a token; the existing integration tests and the UI must authenticate (test client fixture issuing a token for a test user).
- The request-id middleware is replaced by the ASGI one (same header and log lines).
- `docs/openapi.yaml` changes (a test fails when it is stale: regenerated in phase B).
- `create_experiment` today inserts without a user; `created_by` columns are nullable for historic rows.

## 4. Out of scope
SSO/OIDC, password reset by email, MFA, per-resource ACLs, rate limiting by IP (lockout is per username only), the UI code itself.

## 5. Decisions for the owner before phase B
- **D1** keep the primary key name `user_id` (proposed, avoids touching FKs and queries) or rename to `id`.
- **D2** `family_id` column in `refresh_token` (proposed) in addition to the requested columns.
- **D3** bump `token_version` on refresh-token reuse detection (proposed: yes).
- **D4** `/docs`, `/redoc`, `/openapi.json` disabled by default, user-only when enabled (proposed) versus public.
- **D5** training, ML dataset creation, import upload/load/validation as admin-only (proposed, since the user role is "read and analyse"); `POST /ml/models/compare` stays user.
- **D6** `GET /api/health` public with a minimal body (status only), details for users (proposed) versus the current full body.


## 6. As implemented: decisions and differences from the proposal

Owner decisions: **D1** the primary key stays `user_id`; roles `user` / `admin` (migration maps `analyst`/`administrator`). **D2** `refresh_token.family_id` added. **D3** reuse of a rotated refresh token revokes the family and bumps `token_version`. **D4** `/docs`, `/redoc`, `/openapi.json` are off unless `EBA_ENABLE_DOCS=1`, then they need a logged-in user; `docs/openapi.yaml` is generated from the app (`make openapi`, script sets a placeholder secret). **D5** admin-only routes are exactly the list of section 2.8 (a route-walk test fails on any other choice); `POST /ml/models/compare` and every GET need only a login. **D6** `GET /api/health` is public and returns `{"status": ...}`; the old body is `GET /api/health/details` (login).

Differences from the text above:
- **Where the code is.** `app/modules/auth/` (domain: `models`, `rules`, `exceptions`; application: `config`, `passwords`, `tokens`, `sessions`, `users`, `audit`, `authorship`; infrastructure: `repository`; presentation: `middleware`, `dependencies`, `router`, `install`, `schemas`). Migration `core/016_auth.sql`. `config/auth.yaml` holds the non-secret settings. The core knows no module: `create_base_app(..., auth_installer=...)` receives `install_auth`; the composition root `app/main.py` and the two standalone apps (ingest, processing) pass it, so every application is protected. The eba_rules router (which may import no other module) receives the guard through the `guard` option of its factory.
- **Middleware order** (outermost first): CORS, request context (pure ASGI: same `X-Request-ID` header and the same two log lines; an incoming id must match `[A-Za-z0-9_.-]{1,64}`, otherwise a new one is generated), authentication. The log format is `... %(name)s user_id=%(user_id)s %(message)s` (`-` outside an authenticated request).
- **CSRF** is bound to the login session, not to each access token: `eba_csrf` = HMAC-SHA256(`JWT_SECRET`, `"csrf:" + sid`), constant for the session and also valid for `/api/auth/refresh` and `/api/auth/logout` (the access token may be expired there). The access, refresh and CSRF cookies are set by login and refresh. The refresh cookie has `Path=/api/auth` (not only `/api/auth/refresh`), so logout receives it too.
- **Extra claims:** `typ` (`access`/`refresh`) and `sid` (the refresh-token family, i.e. the login session). The middleware also checks that the session is still alive (one query together with the user): logout and reuse detection take effect at once.
- **Error codes** use the repository's hyphen style: `unauthorized`, `token-expired`, `token-invalid`, `token-revoked`, `invalid-credentials`, `forbidden`, `csrf-failed`, `weak-password`, `user-exists`, `last-admin`, `training-in-progress`, `protected-resource`. Logout answers 200 `{"status": "logged_out"}` (the OpenAPI contract test requires a 2xx of 200/201/202).
- **Deletes need confirmation:** `DELETE /api/imports/{id}/staging?confirm={id}`, `POST /api/ml/models/{id}/archive?confirm={id}`, `DELETE /api/ml/models/{id}` with the exact `model_name` (as before). `app/core/protected.py` lists the protected paths (`data/ml/reference`, `data/ml/T7_final`, the frozen v1.1 profile, `eba_data`, `eba_prepared`; symlink-safe) and `ArtifactStore.remove` calls it. `hard_delete` of an unknown model now raises 404 (it was a bare `ValueError` and a 500).
- **Authors:** `job.created_by` + `job.source` (`user`/`system`), `ml_experiment.created_by`, `import_batch.created_by` (the admin, replacing the `EBA_USER_ID` fallback in the routes). Jobs started by hooks (`score_panel`, `evaluate_rules`) keep `created_by NULL`, `source 'system'`. Training: `POST /api/ml/experiments` takes an advisory lock, refuses with 409 `training-in-progress` while an experiment is queued or running, writes `created_by`; nothing activates the resulting model.
- **Audit:** `audit_log` has `request_id` and `outcome` (`success`, `denied`, `error`). Every admin route writes a row (`audited(...)`), a 403 by a user writes `action='access', outcome='denied'`, login outcomes and refresh reuse are logged, user management writes its rows in the same transaction. Existing service-level rows (`ml_model` create/promote...) remain and have no user.
- **Append-only:** a row trigger refuses UPDATE and DELETE on `audit_log` for every role, the application role included. TRUNCATE is not covered by a row trigger: it stays possible for the database owner (the test cleanup in `tests/data_processing/conftest.py` and `scripts.data.smoke` on the test database); `scripts.data.reset_data` excludes `audit_log` and `app_user`; `rebuild_all` deletes only import-scoped tables; a unit test fails if any code in `app/` or `scripts/` updates, deletes or truncates `audit_log`. Production note: if the application should not be able to TRUNCATE either, run it with a database role that is not the table owner and without TRUNCATE.
- **Not changed:** the application uses the database user of `DATABASE_URL`; the worker needs no secret but `python -m app worker` checks `JWT_SECRET` like `serve`.

## 7. Operating it

- `JWT_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(48))"` into `.env` (>= 32 bytes; the application and the worker refuse to start otherwise). Never commit it, never log it.
- Apply the migration: test `python -m scripts.data.init_db --target test`; production `python -m scripts.data.init_db --target prod` (run by the owner).
- First admin: `python -m app create-admin --username NAME` (prompts twice for the password; no default users exist).
- Local http: `EBA_COOKIE_SECURE=false` in `.env`; production keeps the default (`Secure` cookies, serve over https).
- Dependencies: `argon2-cffi`, `PyJWT` (`requirements.txt`).

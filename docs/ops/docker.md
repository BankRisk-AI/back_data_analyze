# Running EBA Analyst in a container (FIX-C, BACKEND-AUDIT-1 ARC-04)

> The whole platform (frontend, api, worker, postgres, file browser) runs with `deploy/docker-compose.yml`: see `deploy/README.md`. This page describes the single backend image.

One image, two commands: the API (`python -m app serve`, the default) and the worker (`python -m app worker`). The image holds the code (`app/`), the
configuration (`config/`), the operator scripts (`scripts/data`, `scripts/db`, `scripts/bnm`, `scripts/common.py`) and the runtime requirements only.
Data and secrets are never in the image (`.dockerignore`).

## Build

```bash
docker build -t eba-analyst .
```

## What the container needs

| what | how | why |
|---|---|---|
| `DATABASE_URL` | environment | the **application role** `eba_app` (docs/ops/db_roles.md). With `EBA_ENV=production` (the image default) the API and the worker refuse to start as a superuser or as the table owner |
| `MIGRATION_DATABASE_URL` | environment, only for the one-off migration command | the owner role `eba_owner` |
| `JWT_SECRET` | environment, at least 32 bytes | required; the server and the worker refuse to start without it |
| `BNM_DATABASE_URL` | environment (optional) | the read-only role `eba_bnm_ro`; without it `/api/bnm/*` answers 503 `bnm-unavailable` |
| `EBA_COOKIE_SECURE`, `EBA_CORS_ORIGINS`, `EBA_JURISDICTION`, ... | environment | see `.env.example` |
| the built UI | mount a folder at `/app/ui` (`EBA_UI_DIR=/app/ui`, read-only) | the API serves it; without it only `/api` answers |
| the BNM run folder | mount `data/bnm` at `/app/data/bnm` (read-only) | the BNM view reads `data/bnm/current` (else `H4_run`, the thesis record) and `BNM_RUN_DIR` can name another folder |
| ML runs | mount `data/ml` at `/app/data/ml` (read-write for the worker) | the ML registry reads `data/ml/reference`; datasets are written there |
| uploads | mount a volume at `/data/storage` (`EBA_STORAGE`) | immutable originals |

The container runs as the unprivileged user `appuser`. `config/` is part of the image, so a change of configuration needs a rebuild (or a bind mount of `config/`).

## Commands

```bash
# migrations (once per version; owner role)
docker run --rm --network host -e DATABASE_URL="$OWNER_URL" -e MIGRATION_DATABASE_URL="$OWNER_URL" eba-analyst python -m scripts.data.init_db --target prod

# first administrator (the password is asked, never an argument)
docker run --rm -it --network host -e DATABASE_URL="$APP_URL" -e JWT_SECRET="$JWT" eba-analyst python -m app create-admin --username NAME

# the API
docker run -d --name eba-api -p 8000:8000 --env-file container.env \
  -v "$PWD/ui_dist:/app/ui:ro" -v "$PWD/data/bnm:/app/data/bnm:ro" -v eba_storage:/data/storage eba-analyst

# the worker (no HTTP port: the image health check is switched off)
docker run -d --name eba-worker --no-healthcheck --env-file container.env \
  -v "$PWD/data/ml:/app/data/ml" -v eba_storage:/data/storage eba-analyst python -m app worker
```

`container.env` holds `DATABASE_URL`, `JWT_SECRET`, `BNM_DATABASE_URL`, ... (mode 600, never committed). `--network host` is for a PostgreSQL on the same machine;
otherwise use the host name of the database server in the URLs.

Health: the image checks `GET /api/health` (HTTP 200). Note that `/api/health` answers 200 with `"status": "degraded"` when the database is down (audit finding API-05).

## Smoke check (run for FIX-C)

Image `eba-analyst` built from this tree (1.61 GB; no `.env`, no `data/`, no `tests/`, no dev tools inside). Against a disposable PostgreSQL 16 container with the database `eba_test`
and the three roles of `scripts/ci/setup_test_db.sh`, all with `EBA_ENV=production`:

- migrations as the owner in a container (`init_db --target prod`), `grants.sql`, `create-admin` (password piped, not an argument);
- API container as `eba_app`: Docker health `healthy`; `GET /api/health` 200 `{"status":"ok"}`; `/api/auth/me` without login 401; login by `POST /api/auth/token` then `/api/auth/me` (admin) and `/api/health/details` (database true, 7 modules);
  `GET /api/bnm/banks` 200 (14 banks, run `current`) with `data/bnm` mounted read-only and `BNM_DATABASE_URL` the read-only role; `GET /api/public/alerts/profiles` 200 (config read from the image);
- worker container: starts and polls;
- a container started with the **owner** role as `DATABASE_URL` exits with code 3 and `DatabaseRoleError: refusing to start: role eba_owner owns 22 table(s) ...`;
- the same image against the local `eba_test` (host network): health ok, create-admin and login worked; the table contents were truncated afterwards.

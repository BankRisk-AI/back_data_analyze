# Running the whole platform with docker compose

Runtime as in thesis Figure 4.3: four long-running services (**frontend**, **api**, **worker**, **postgres**) and the upload volume
(`eba_storage`). `migrate` is a one-shot init task that exits; `files` (file browser) is behind the profile `tools` and off by default.

```
browser -> frontend (nginx :8080, 127.0.0.1) -> api (:8000, no public port) <- worker
                                                  \-> postgres (eba, eba_bnm, eba_archive_t3; 127.0.0.1:5433)
```

| service | image | what |
|---|---|---|
| postgres | `postgres:16.16` | databases `eba`, `eba_bnm`, `eba_archive_t3`, roles `eba_owner`, `eba_app`, `eba_bnm_ro` (created on the first start); volume `eba_pgdata`; `127.0.0.1:5433` (the host PostgreSQL keeps 5432) |
| migrate | `eba-backend:local` | one-shot: migrations as `eba_owner` on `eba` and `eba_bnm`, then grants; api and worker wait for it |
| api | `eba-backend:local` | `DATABASE_URL` as `eba_app`, `BNM_DATABASE_URL` as `eba_bnm_ro`; volume `eba_storage`; read-only mounts; no published port |
| worker | `eba-backend:local` | `python -m app worker`, same env and volumes |
| frontend | `eba-frontend:local` | built from `FRONTEND_DIR` (React + nginx), proxies `/api/` to `api:8000`; `127.0.0.1:8080` |
| files (profile `tools`) | `filebrowser/filebrowser:v2.32.0` | read-only view of `eba_storage`, `data/ml`, `data/bnm`, `bnm_data`; `127.0.0.1:8081` |

`data/ml`, `data/bnm` (with `H4_run`) and `bnm_data` are **bind-mounted read-only** into api and worker (never copied into an image, `.dockerignore`).
So the worker cannot write thesis runs from inside the container: training and thesis scripts are run on the host.
Secrets live only in `.env.docker` (gitignored; names in `.env.docker.example`).

All commands are run from the repository root. Shorthand used below:

```bash
alias dc='docker compose --env-file .env.docker -f deploy/docker-compose.yml'
```

## First start

```bash
scripts/docker/make_env.sh /path/to/eba-ingest-ui   # writes .env.docker (mode 600) with generated secrets; FRONTEND_DIR = the React project
dc up -d                                            # builds the images, starts postgres, runs migrate, then api, worker, frontend
scripts/docker/migrate_data.sh                      # once: copies the host databases and the file storage into the stack (see below)
```

Without `migrate_data.sh` the stack starts empty (fresh databases, no users): create the first admin and import data through the UI.
Stop the host API and worker before `migrate_data.sh` (it checks that the container rows equal the host rows).

Settings worth knowing (`.env.docker`):

- `EBA_COOKIE_SECURE=false` is needed for the local **plain http** (the browser drops a `Secure` cookie on http://127.0.0.1:8080). Behind TLS set `true`.
- `EBA_ENV=production` (default): the api and worker refuse to start as a superuser or table owner. Keep it.
- Passwords are URL-safe strings (letters, digits, `-`, `_`) because they are put into database URLs unescaped.

### migrate_data.sh

```bash
scripts/docker/migrate_data.sh [--replace] [--skip-storage] [--skip-thesis] [--scratch DIR]
```

- Host side is read only: `pg_dump -Fc --no-owner --no-acl` of `eba`, `eba_bnm`, `eba_archive_t3` with `default_transaction_read_only=on`,
  the storage folder (`EBA_STORAGE` of `.env`) mounted `:ro`. Dumps go to `~/backups/docker_migration` (kept: they are also a backup).
- Container side: schemas reset, restore as `eba_owner`, `scripts/db/grants.sql`, `eba_archive_t3` set `default_transaction_read_only = on`,
  storage copied into the `eba_storage` volume.
- The host server may be newer than the container's PostgreSQL 16 (a PostgreSQL 18 host was the case here). A custom-format archive of a
  newer version cannot be read by an older `pg_restore`, so the host `pg_restore` turns it into SQL (`pg_restore -f -`), the one line that
  16 does not know (`SET transaction_timeout`) is dropped, and `psql` loads it in one transaction as `eba_owner`.
- It refuses to run when a container database holds data (anything but `schema_migrations`) unless `--replace` is given; with `--replace`
  it can be re-run any number of times and ends in the same state.
- Verification (non-zero exit on any difference): row count of every table host vs container, latest migration, the registry (3 T-7
  models, `thesis-T7-final-xgb` champion, all protected), the storage file count, and `make thesis-check` against the container databases.

## Daily use

```bash
dc up -d                  # start (or: dc start)
dc stop                   # stop, data stays in the volumes
dc ps                     # state and health
dc logs -f api worker     # logs (json-file, 3 x 10 MB per service)
dc down                   # remove the containers and the network; the volumes (eba_pgdata, eba_storage) stay
```

Open http://127.0.0.1:8080 (the frontend). The API is only reached through it (`/api/...`); `GET /api/health` shows `ok`.

First administrator (the password is asked twice, never an argument):

```bash
dc exec api python -m app create-admin --username NAME
```

## Backups

```bash
# databases (custom format, from inside the container)
mkdir -p ~/backups/docker && for db in eba eba_bnm eba_archive_t3; do
  dc exec -T postgres pg_dump -U postgres -Fc --no-owner --no-acl "$db" > ~/backups/docker/${db}_$(date +%Y%m%d_%H%M%S).dump; done

# volumes (tar of the file storage; the same for eba_pgdata with the stack stopped)
docker run --rm -v eba_storage:/data:ro -v ~/backups/docker:/backup alpine tar czf /backup/eba_storage_$(date +%Y%m%d).tgz -C /data .
```

Restore a database dump: stop `api worker frontend`, then `dc exec -T postgres pg_restore -U postgres --no-owner -d eba --clean --if-exists < file.dump`
and run `scripts/db/grants.sql` as `eba_owner` again (`dc exec -T postgres psql -U eba_owner -d eba < scripts/db/grants.sql`).

## Upgrading

```bash
git pull                                  # new code
dc build                                  # backend image (and the frontend from FRONTEND_DIR)
dc up -d                                  # recreates what changed; migrate runs first and applies new migrations as eba_owner
```

Back up before an upgrade. Image versions of postgres and the file browser are pinned in `deploy/docker-compose.yml`; change the tag there
to upgrade (a new PostgreSQL major version needs a dump and restore, not a tag change).

## File browser (optional)

```bash
dc --profile tools up -d files           # http://127.0.0.1:8081, user admin, password FILEBROWSER_ADMIN_PASSWORD of .env.docker
dc --profile tools stop files            # switch it off again
```

It shows `eba_storage`, `data/ml`, `data/bnm` and `bnm_data`, all mounted read-only, and the user cannot create, modify, rename or delete.

## LAN access

Other devices on the same Wi-Fi or hotspot can open the app at `http://SERVER_IP:8080`. Only the frontend is published to the LAN; postgres (5433),
the file browser (8081), api and worker stay on loopback or unpublished. The frontend calls `/api/` with relative URLs and nginx passes `Host`, so no
CORS or cookie change is needed (cookies are `samesite=lax`, `EBA_COOKIE_SECURE=false`, plain http works).

**Warnings.** Traffic is plain HTTP: on a shared network passwords and session cookies can be read by others. There is no login rate limiting yet
(SEC-03). Docker-published ports bypass `ufw` INPUT rules, so `ufw deny 8080` does not protect the port: use the DOCKER-USER rule below. Use a network
you trust, never forward the port on the router.

```bash
# a. validate
docker compose --env-file .env.docker -f deploy/docker-compose.yml config --quiet
# b. recreate only the frontend with LAN binding (or set FRONTEND_BIND=0.0.0.0 in .env.docker)
FRONTEND_BIND=0.0.0.0 docker compose --env-file .env.docker -f deploy/docker-compose.yml up -d --no-deps frontend
# c. check: the frontend must show 0.0.0.0:8080; 5433 and 8081 must still show 127.0.0.1
docker compose --env-file .env.docker -f deploy/docker-compose.yml port frontend 8080
ss -tlnp | grep -E ':(8080|5433|8081)\b'
# d. server IP (the address on the Wi-Fi interface, e.g. 192.168.x.y)
hostname -I          # or: ip -4 addr show
```

**e. Firewall (restrict to the LAN subnet).** `<SUBNET>` is the network of the Wi-Fi address from `ip -4 addr show` (e.g. `192.168.1.23/24` -> `192.168.1.0`;
a phone hotspot is often `192.168.43.0/24` or `172.20.10.0/28`: use the prefix shown). `--ctorigdstport` matches the published port before Docker's NAT:

```bash
sudo iptables -I DOCKER-USER -p tcp -m conntrack --ctorigdstport 8080 ! -s <SUBNET>/24 -j DROP
sudo iptables -L DOCKER-USER -n -v --line-numbers          # list (note the rule number)
sudo iptables -D DOCKER-USER <number>                      # remove
```

The rule is not persistent: it is lost at reboot unless saved (`sudo apt install iptables-persistent`, then `sudo netfilter-persistent save`). Docker may
recreate the DOCKER-USER chain empty after a Docker restart or reboot, so check the list again.

**f. Test from another device.** Open `http://SERVER_IP:8080`; `http://SERVER_IP:8080/api/health` must answer ok; log in and open a bank page; do not
start anything destructive. Negative check: `SERVER_IP:5433` and `SERVER_IP:8081` must refuse the connection.

**g. Back to local only.** Run b again without `FRONTEND_BIND` (and remove it from `.env.docker` if you set it there); remove the iptables rule (e).

## Going back to the host setup

The host databases and files were only read, never changed. To use the host setup again: `dc stop` (or `dc down`) and start the application
as before (`make dev` / `python -m app serve`, `python -m app worker`) with the host `.env`. Data written in the stack after the migration
is only in the stack: dump it first (Backups) if you want to keep it. `dc down -v` deletes the volumes (all stack data): never run it by accident.

## Tests of the stack

CI builds the backend image and starts postgres + migrate + api from a generated `.env.docker` (no real data), checks `GET /api/health`,
creates an admin, logs in and makes one authenticated request: `scripts/ci/docker_smoke.sh` (`.github/workflows/docker.yaml`).
The script runs as its own compose project (`ebaci`, volumes `ebaci_pgdata`/`ebaci_storage` via `EBA_VOLUME_PREFIX`) and ends with `down -v`, so a local
rehearsal can never remove the volumes of the real stack. Never run `down -v` yourself with the default project.

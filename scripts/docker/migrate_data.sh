#!/usr/bin/env bash
# Copy the host databases and the file storage into the compose stack (deploy/docker-compose.yml). Run from anywhere; re-runnable.
#
#   scripts/docker/migrate_data.sh [--replace] [--env-file .env.docker] [--scratch DIR] [--skip-storage] [--skip-thesis] [--verify-only]
#
# Host side is READ ONLY: pg_dump with default_transaction_read_only=on, a read-only mount of the storage folder. Nothing on the host
# is written or dropped (the dumps go to the scratch folder, default ~/backups/docker_migration). Writes go only to the container
# databases and the eba_storage volume.
#
#   1. refuses to run when a container database holds data (anything but schema_migrations) unless --replace
#   2. pg_dump -Fc --no-owner --no-acl of eba, eba_bnm, eba_archive_t3 (host)
#   3. resets the container schemas, restores as eba_owner (pg_restore --no-owner --no-acl: the archive keeps the host owners), applies scripts/db/grants.sql, sets eba_archive_t3 read only
#      (the host server may be newer than the container's PostgreSQL 16: the custom-format archive is turned into SQL by the host
#       pg_restore and loaded with psql in one transaction; the one line a newer server adds that 16 does not know is dropped)
#   4. copies the host storage folder (EBA_STORAGE of .env) into the eba_storage volume
#   5. starts the stack and verifies: row counts per table (all must match; schema_migrations is compared as a set: the container may be
#      AHEAD of the host, the migration task applies migrations the host copy lacks), latest migration, the T-7 registry, the file count and
#      make thesis-check against the container databases
#
# Stop the host API and worker first (a write between the dump and the count check would show as a difference).
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"

ENV_FILE=".env.docker"; REPLACE=0; SCRATCH="${EBA_SCRATCH:-$HOME/backups/docker_migration}"; STORAGE=1; THESIS=1; VERIFY_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --replace) REPLACE=1 ;;
    --env-file) ENV_FILE="$2"; shift ;;
    --scratch) SCRATCH="$2"; shift ;;
    --skip-storage) STORAGE=0 ;;
    --skip-thesis) THESIS=0 ;;
    --verify-only) VERIFY_ONLY=1 ;;
    -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done
[ -f "$ENV_FILE" ] || { echo "$ENV_FILE not found (scripts/docker/make_env.sh creates it)" >&2; exit 2; }
for tool in docker pg_dump pg_restore psql; do command -v "$tool" > /dev/null || { echo "$tool is required" >&2; exit 2; }; done

COMPOSE=(docker compose --env-file "$ENV_FILE" -f deploy/docker-compose.yml)
DATABASES=(eba eba_bnm eba_archive_t3)

# host connection: the URL of .env (DATABASE_URL) or HOST_DATABASE_URL; never printed; every session is read only
HOST_URL="${HOST_DATABASE_URL:-$(set -a; . ./.env; printf %s "${DATABASE_URL:-}")}"
[ -n "$HOST_URL" ] || { echo "no host DATABASE_URL (.env) and no HOST_DATABASE_URL" >&2; exit 2; }
HOST_BASE="${HOST_URL%/*}"
export PGOPTIONS='-c default_transaction_read_only=on'
host_psql() { psql -X -q -v ON_ERROR_STOP=1 "$HOST_BASE/$1" "${@:2}"; }

SUPER=("${COMPOSE[@]}" exec -T postgres psql -X -q -v ON_ERROR_STOP=1 -U postgres)
OWNER=("${COMPOSE[@]}" exec -T postgres psql -X -q -v ON_ERROR_STOP=1 -U eba_owner)

step() { printf '\n== %s\n' "$*"; }
rows_present_sql() {   # SQL that says whether any user table (not schema_migrations) has a row
  cat <<'SQL'
SELECT coalesce(string_agg(format('SELECT EXISTS (SELECT 1 FROM %I.%I)', schemaname, tablename), ' UNION ALL '), 'SELECT false')
  FROM pg_tables WHERE schemaname IN ('public', 'staging') AND tablename <> 'schema_migrations'
SQL
}
container_has_data() {   # $1 database
  local q; q="$("${SUPER[@]}" -d "$1" -Atc "$(rows_present_sql)")"
  [ "$("${SUPER[@]}" -d "$1" -Atc "SELECT bool_or(e) FROM ($q) t(e)")" = "t" ]
}
COUNT_GEN="SELECT 'SELECT * FROM (' || coalesce(string_agg(format('SELECT %L AS t, count(*) AS n FROM %I.%I', schemaname || '.' || tablename, schemaname, tablename), ' UNION ALL ' ORDER BY schemaname, tablename), 'SELECT NULL::text, 0 WHERE false') || ') x ORDER BY 1' FROM pg_tables WHERE schemaname IN ('public', 'staging')"
host_counts() { host_psql "$1" -Atc "$COUNT_GEN" | host_psql "$1" -At -F'|'; }
container_counts() { "${SUPER[@]}" -d "$1" -Atc "$COUNT_GEN" | "${SUPER[@]}" -d "$1" -At -F'|'; }

step "container postgres"
"${COMPOSE[@]}" up -d --wait postgres > /dev/null
"${COMPOSE[@]}" build migrate > /dev/null

if [ "$VERIFY_ONLY" = 0 ]; then
step "1. the container databases must be empty"
for db in "${DATABASES[@]}"; do
  if container_has_data "$db"; then
    if [ "$REPLACE" = 1 ]; then echo "$db holds data: replaced (--replace)"
    else echo "refusing: the container database $db holds data; run again with --replace to overwrite it" >&2; exit 3; fi
  else echo "$db is empty"
  fi
done

step "2. dumps of the host databases (read only) into $SCRATCH"
umask 077; mkdir -p "$SCRATCH"; STAMP="$(date +%Y%m%d_%H%M%S)"
for db in "${DATABASES[@]}"; do
  pg_dump -Fc --no-owner --no-acl "$HOST_BASE/$db" -f "$SCRATCH/${db}_$STAMP.dump"
  echo "$db: $(du -h "$SCRATCH/${db}_$STAMP.dump" | cut -f1)"
done

for db in "${DATABASES[@]}"; do
  host_counts "$db" > "$SCRATCH/${db}_$STAMP.counts"
  HOST_MIGRATION[$db]="$(host_psql "$db" -Atc "SELECT coalesce(max(version), '') FROM schema_migrations")"
done

step "3. restore into the container as eba_owner, grants, archive read only"
"${COMPOSE[@]}" stop frontend api worker > /dev/null 2>&1 || true
for db in "${DATABASES[@]}"; do
  "${SUPER[@]}" -d "$db" -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$db' AND pid <> pg_backend_pid()" > /dev/null
  "${SUPER[@]}" -d "$db" -c "ALTER DATABASE $db RESET default_transaction_read_only" > /dev/null
  "${SUPER[@]}" -d "$db" -c "DROP SCHEMA IF EXISTS staging CASCADE; DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public AUTHORIZATION eba_owner" > /dev/null
  pg_restore --no-owner --no-acl -f - "$SCRATCH/${db}_$STAMP.dump" | grep -v '^SET transaction_timeout' \
    | "${OWNER[@]}" -d "$db" -1 -o /dev/null
  "${OWNER[@]}" -d "$db" -f - < scripts/db/grants.sql > /dev/null
  echo "$db restored"
done
"${SUPER[@]}" -d postgres -c "ALTER DATABASE eba_archive_t3 SET default_transaction_read_only = on" > /dev/null
echo "eba_archive_t3: default_transaction_read_only = on"

if [ "$STORAGE" = 1 ]; then
  step "4. file storage into the eba_storage volume"
  SRC="$(set -a; . ./.env; printf %s "${EBA_STORAGE:-}")"
  case "$SRC" in /*) ;; *) SRC="$ROOT/$SRC" ;; esac
  [ -d "$SRC" ] || { echo "host storage folder not found: $SRC" >&2; exit 2; }
  docker volume inspect eba_storage > /dev/null 2>&1 || docker volume create eba_storage > /dev/null
  docker run --rm --user root --entrypoint sh -v "$SRC:/src:ro" -v eba_storage:/dst eba-backend:local \
    -c 'cp -a /src/. /dst/ && chown -R appuser:appuser /dst'
  echo "copied $(find "$SRC" -type f | wc -l) files from the host storage folder (read-only mount)"
fi

step "5. start the stack"
"${COMPOSE[@]}" up -d --wait --build > /dev/null
"${COMPOSE[@]}" ps --format 'table {{.Service}}\t{{.Status}}'
else
  umask 077; mkdir -p "$SCRATCH"; STAMP="verify_$(date +%Y%m%d_%H%M%S)"
  declare -A HOST_COUNTS HOST_MIGRATION
  for db in "${DATABASES[@]}"; do host_counts "$db" > "$SCRATCH/${db}_$STAMP.counts"; done
  STORAGE_SRC="$(set -a; . ./.env; printf %s "${EBA_STORAGE:-}")"; case "$STORAGE_SRC" in /*) ;; *) STORAGE_SRC="$ROOT/$STORAGE_SRC" ;; esac
  SRC="$STORAGE_SRC"
fi

step "6. verification"
FAIL=0
for db in "${DATABASES[@]}"; do
  container_counts "$db" > "$SCRATCH/${db}_$STAMP.container.counts"
  grep -v '^public.schema_migrations|' "$SCRATCH/${db}_$STAMP.counts" > "$SCRATCH/${db}_$STAMP.counts.cmp"
  grep -v '^public.schema_migrations|' "$SCRATCH/${db}_$STAMP.container.counts" > "$SCRATCH/${db}_$STAMP.container.counts.cmp"
  if diff -q "$SCRATCH/${db}_$STAMP.counts.cmp" "$SCRATCH/${db}_$STAMP.container.counts.cmp" > /dev/null; then
    echo "row counts $db: $(wc -l < "$SCRATCH/${db}_$STAMP.counts") tables, $(awk -F'|' '{s+=$2} END {print s}' "$SCRATCH/${db}_$STAMP.counts.cmp") rows (without schema_migrations): all equal"
  else
    echo "ROW COUNT DIFFERENCES in $db (host < > container):" >&2
    diff "$SCRATCH/${db}_$STAMP.counts.cmp" "$SCRATCH/${db}_$STAMP.container.counts.cmp" >&2 || true; FAIL=1
  fi
done
for db in eba eba_bnm; do
  host_set="$(host_psql "$db" -Atc "SELECT version FROM schema_migrations ORDER BY 1")"
  container_set="$("${SUPER[@]}" -d "$db" -Atc "SELECT version FROM schema_migrations ORDER BY 1")"
  missing="$(comm -23 <(printf '%s\n' "$host_set") <(printf '%s\n' "$container_set"))"
  host_latest="$(printf '%s\n' "$host_set" | tail -1)"; container_latest="$(printf '%s\n' "$container_set" | tail -1)"
  if [ -n "$missing" ]; then echo "MIGRATIONS of the host missing in the container $db: $missing" >&2; FAIL=1
  elif [ "$host_latest" = "$container_latest" ]; then echo "latest migration $db: $container_latest (= host)"
  else echo "latest migration $db: $container_latest (host copy was at $host_latest; the migration task applied the newer ones)"; fi
done
registry="$("${SUPER[@]}" -d eba -Atc "SELECT count(*) || ' models, ' || count(*) FILTER (WHERE status = 'champion') || ' champion (' || coalesce(string_agg(name, ',') FILTER (WHERE status = 'champion'), '-') || '), ' || count(*) FILTER (WHERE protected) || ' protected' FROM ml_model")"
echo "registry eba: $registry"
[ "$registry" = "3 models, 1 champion (thesis-T7-final-xgb), 3 protected" ] || { echo "REGISTRY differs from the expected T-7 registry" >&2; FAIL=1; }
if [ "$STORAGE" = 1 ]; then
  inside="$(docker run --rm --entrypoint sh -v eba_storage:/dst:ro eba-backend:local -c 'find /dst -type f | wc -l')"
  outside="$(find "$SRC" -type f | wc -l)"
  [ "$inside" = "$outside" ] && echo "storage files: $inside (= host)" || { echo "STORAGE file count differs: host $outside volume $inside" >&2; FAIL=1; }
fi
if [ "$THESIS" = 1 ]; then
  PORT="$(set -a; . "$ENV_FILE"; printf %s "${POSTGRES_HOST_PORT:-5433}")"
  APP_PW="$(set -a; . "$ENV_FILE"; printf %s "$EBA_APP_PASSWORD")"
  echo "make thesis-check against the container databases:"
  THESIS_T7_DATABASE_URL="postgresql://eba_app:${APP_PW}@127.0.0.1:${PORT}/eba" \
  THESIS_DATABASE_URL="postgresql://eba_app:${APP_PW}@127.0.0.1:${PORT}/eba_archive_t3" \
    make thesis-check 2>&1 | grep -E "passed|failed|error" | tail -2 || FAIL=1
fi
[ "$FAIL" = 0 ] && echo "migration verified" || { echo "VERIFICATION FAILED" >&2; exit 4; }

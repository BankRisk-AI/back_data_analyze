#!/usr/bin/env bash
# Create the test database, the three roles and the test URLs for CI (and for a local rehearsal against a throw-away PostgreSQL).
#
#   scripts/ci/setup_test_db.sh [env-file]
#
# Needs a superuser connection through the PG* variables (PGHOST, PGPORT, PGUSER, PGPASSWORD if the server asks for one) and psql.
# Passwords are generated here, masked in the GitHub log, handed to roles.sql as psql variables and written only to the job's
# environment file ($GITHUB_ENV, or the file named as the argument). Nothing is stored in the repository or printed.
# The database is created empty and owned by eba_owner (scripts/db/roles.sql + transfer_ownership.sql); the test session
# (tests/data_processing/conftest.py) recreates the schemas, runs the migrations as the owner and applies scripts/db/grants.sql.
set -euo pipefail

DB="${TEST_DB_NAME:-eba_test}"
OUT="${GITHUB_ENV:-${1:-}}"
[ -n "$OUT" ] || { echo "usage: $0 <env-file> (or run inside GitHub Actions)" >&2; exit 2; }
command -v psql > /dev/null || { echo "psql is not installed" >&2; exit 2; }
cd "$(dirname "$0")/../.."

gen() { python3 -c 'import secrets; print(secrets.token_urlsafe(24))'; }
OWNER_PW="$(gen)"; APP_PW="$(gen)"; BNM_RO_PW="$(gen)"
if [ -n "${GITHUB_ACTIONS:-}" ]; then
  for secret in "$OWNER_PW" "$APP_PW" "$BNM_RO_PW"; do echo "::add-mask::$secret"; done
fi

psql -X -v ON_ERROR_STOP=1 -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$DB'" | grep -q 1 \
  || psql -X -v ON_ERROR_STOP=1 -d postgres -c "CREATE DATABASE $DB" > /dev/null
psql -X -v ON_ERROR_STOP=1 -d "$DB" -v owner_password="$OWNER_PW" -v app_password="$APP_PW" -v bnm_ro_password="$BNM_RO_PW" \
     -f scripts/db/roles.sql > /dev/null
psql -X -v ON_ERROR_STOP=1 -d "$DB" -f scripts/db/transfer_ownership.sql > /dev/null

HOST="${PGHOST:-localhost}"; PORT="${PGPORT:-5432}"
{
  echo "TEST_DATABASE_URL=postgresql://eba_app:${APP_PW}@${HOST}:${PORT}/${DB}"
  echo "TEST_MIGRATION_DATABASE_URL=postgresql://eba_owner:${OWNER_PW}@${HOST}:${PORT}/${DB}"
  echo "TEST_BNM_RO_DATABASE_URL=postgresql://eba_bnm_ro:${BNM_RO_PW}@${HOST}:${PORT}/${DB}"
} >> "$OUT"
echo "test database '$DB' and roles eba_owner, eba_app, eba_bnm_ro are ready (urls written to the job environment)"

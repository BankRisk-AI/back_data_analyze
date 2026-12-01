#!/bin/bash
# First start of the postgres container only (the image runs /docker-entrypoint-initdb.d once, on an empty data volume).
# Creates the databases eba, eba_bnm, eba_archive_t3 and the three roles of scripts/db/roles.sql (passwords from the container
# environment, i.e. .env.docker), owned and granted as in docs/ops/db_roles.md. The scripts come from scripts/db (mounted read-only).
set -euo pipefail
DB_SCRIPTS=/opt/eba/db
: "${EBA_OWNER_PASSWORD:?}" "${EBA_APP_PASSWORD:?}" "${EBA_BNM_RO_PASSWORD:?}"

for db in eba eba_bnm eba_archive_t3; do
  psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$db'" | grep -q 1 \
    || psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE $db"
  # roles are cluster-wide, grants per database: roles.sql is idempotent and runs once per database
  psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$db" \
       -v owner_password="$EBA_OWNER_PASSWORD" -v app_password="$EBA_APP_PASSWORD" -v bnm_ro_password="$EBA_BNM_RO_PASSWORD" \
       -f "$DB_SCRIPTS/roles.sql" > /dev/null
  psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$db" -f "$DB_SCRIPTS/transfer_ownership.sql" > /dev/null
  echo "database $db ready (owner eba_owner)"
done

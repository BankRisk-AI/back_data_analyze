#!/bin/sh
# One-shot migration task of the compose stack (backend image, runs as the owner role, then exits).
# Migrates `eba` and `eba_bnm` (schema + grants). Idempotent: a database that is already at the latest migration is left as it is.
# The URLs come from the environment (compose): EBA_OWNER_URL, EBA_BNM_OWNER_URL. Nothing is printed except the target summary.
set -eu
: "${EBA_OWNER_URL:?EBA_OWNER_URL is not set}" "${EBA_BNM_OWNER_URL:?EBA_BNM_OWNER_URL is not set}"

migrate() {
  MIGRATION_DATABASE_URL="$1" DATABASE_URL="$1" python -m scripts.data.init_db --target prod
  python -m scripts.db.apply_grants "$1"
}
migrate "$EBA_OWNER_URL"
migrate "$EBA_BNM_OWNER_URL"
echo "migrations done"

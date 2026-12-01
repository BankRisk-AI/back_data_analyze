#!/usr/bin/env bash
# Write .env.docker (mode 600) with generated secrets and the documented defaults. Refuses to overwrite an existing file.
#
#   scripts/docker/make_env.sh [FRONTEND_DIR]      (default FRONTEND_DIR: the FRONTEND_DIR variable, else empty)
#
# Used for the first start and by CI. Nothing is printed except the file name.
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT="${ENV_DOCKER_FILE:-.env.docker}"
[ ! -e "$OUT" ] || { echo "$OUT exists: not overwritten" >&2; exit 1; }
gen() { python3 -c 'import secrets; print(secrets.token_urlsafe(24))'; }
umask 077
{
  echo "POSTGRES_PASSWORD=$(gen)"
  echo "EBA_OWNER_PASSWORD=$(gen)"
  echo "EBA_APP_PASSWORD=$(gen)"
  echo "EBA_BNM_RO_PASSWORD=$(gen)"
  echo "JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  echo "FILEBROWSER_ADMIN_PASSWORD=$(gen)"
  echo "FRONTEND_DIR=${1:-${FRONTEND_DIR:-}}"
  echo "ML_DIR=../data/ml"
  echo "BNM_RUN_DIR_HOST=../data/bnm"
  echo "BNM_DATA_DIR=../bnm_data"
  echo "EBA_ENV=production"
  echo "EBA_COOKIE_SECURE=false"
  echo "POSTGRES_HOST_PORT=5433"
  echo "FRONTEND_PORT=8080"
  echo "FILES_PORT=8081"
} > "$OUT"
echo "wrote $OUT"

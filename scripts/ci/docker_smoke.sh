#!/usr/bin/env bash
# Smoke test of the compose stack for CI (and for a local rehearsal): postgres + migrate + api from a generated .env.docker, no real data.
#   health is ok, an admin created inside the api container can log in, an authenticated GET works.
# The generated secrets live only in the job's workspace file and are masked in the GitHub log. Exits non-zero on the first failure.
set -euo pipefail
cd "$(dirname "$0")/../.."
export ENV_DOCKER_FILE="${ENV_DOCKER_FILE:-.env.docker.ci}"
# its own compose project, volumes and network: `down -v` below can only remove what this script created, never the real stack (eba)
export EBA_VOLUME_PREFIX=ebaci COMPOSE_PROJECT_NAME=ebaci
rm -f "$ENV_DOCKER_FILE"
scripts/docker/make_env.sh > /dev/null
echo "POSTGRES_HOST_PORT=55433" >> "$ENV_DOCKER_FILE"          # not the 5433 of a running real stack
set -a; . "./$ENV_DOCKER_FILE"; set +a
if [ -n "${GITHUB_ACTIONS:-}" ]; then
  for v in POSTGRES_PASSWORD EBA_OWNER_PASSWORD EBA_APP_PASSWORD EBA_BNM_RO_PASSWORD JWT_SECRET FILEBROWSER_ADMIN_PASSWORD; do echo "::add-mask::${!v}"; done
fi
# the empty data folders the read-only mounts need (CI has no data)
mkdir -p data/ml data/bnm bnm_data

DC=(docker compose -p ebaci --env-file "$ENV_DOCKER_FILE" -f deploy/docker-compose.yml)
cleanup() { "${DC[@]}" logs --no-color --tail 40 api migrate postgres 2>&1 | tail -80 || true; "${DC[@]}" down -v > /dev/null 2>&1 || true; rm -f "$ENV_DOCKER_FILE"; }
trap cleanup EXIT

"${DC[@]}" build migrate
"${DC[@]}" up -d --wait postgres api              # waits for postgres healthy, migrate completed, api healthy (image HEALTHCHECK)
"${DC[@]}" ps --format 'table {{.Service}}\t{{.Status}}'

API() { "${DC[@]}" exec -T api python - "$@"; }
status="$(API <<'PY'
import json, urllib.request
print(json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=10))["status"])
PY
)"
[ "$status" = "ok" ] || { echo "health is '$status', expected ok" >&2; exit 1; }
echo "health: ok"

ADMIN_PW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
[ -z "${GITHUB_ACTIONS:-}" ] || echo "::add-mask::$ADMIN_PW"
printf '%s\n%s\n' "$ADMIN_PW" "$ADMIN_PW" | "${DC[@]}" exec -T api python -m app create-admin --username ci-admin > /dev/null 2>&1
echo "admin created"

"${DC[@]}" exec -T -e ADMIN_PW="$ADMIN_PW" api python - <<'PY'
import json, os, urllib.request
base = "http://127.0.0.1:8000"
def call(path, body=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    data = json.dumps(body).encode() if body is not None else None
    if data:
        headers["Content-Type"] = "application/json"
    return json.load(urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers), timeout=15))
token = call("/api/auth/token", {"username": "ci-admin", "password": os.environ["ADMIN_PW"]})["access_token"]
me = call("/api/auth/me", token=token)
assert me["username"] == "ci-admin" and me["role"] == "admin", me
details = call("/api/health/details", token=token)
assert details["database"] is True, details
print("login ok; GET /api/auth/me and /api/health/details answered with the token")
PY
echo "docker smoke test passed"

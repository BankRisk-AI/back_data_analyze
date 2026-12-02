"""BE-DOCKER-COMPOSE: the shape of deploy/docker-compose.yml, its init and migration scripts and the Docker CI job (no Docker needed)."""
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = yaml.safe_load((ROOT / "deploy/docker-compose.yml").read_text(encoding="utf-8"))
SERVICES = COMPOSE["services"]


def test_four_long_running_services_one_shot_migrate_and_files_behind_the_tools_profile():
    always = {n for n, s in SERVICES.items() if not s.get("profiles") and s.get("restart") != "no"}
    assert always == {"postgres", "api", "worker", "frontend"} and COMPOSE["name"] == "eba"
    assert SERVICES["migrate"]["restart"] == "no" and SERVICES["files"]["profiles"] == ["tools"]
    for name in ("api", "worker"):
        depends = SERVICES[name]["depends_on"]
        assert depends["migrate"]["condition"] == "service_completed_successfully" and depends["postgres"]["condition"] == "service_healthy"
    assert SERVICES["frontend"]["depends_on"]["api"]["condition"] == "service_healthy"
    assert SERVICES["migrate"]["depends_on"]["postgres"]["condition"] == "service_healthy"


def test_images_are_pinned_and_only_loopback_ports_are_published():
    assert re.fullmatch(r"postgres:16\.\d+", SERVICES["postgres"]["image"])
    assert re.fullmatch(r"filebrowser/filebrowser:v\d+\.\d+\.\d+", SERVICES["files"]["image"])
    published = {n: s["ports"] for n, s in SERVICES.items() if s.get("ports")}
    assert set(published) == {"postgres", "frontend", "files"}                      # api and worker have no public port
    assert all(p.startswith("127.0.0.1:") for n, ports in published.items() if n != "frontend" for p in ports)
    assert SERVICES["frontend"]["ports"] == ["${FRONTEND_BIND:-127.0.0.1}:${FRONTEND_PORT:-8080}:8080"]   # default loopback, LAN opt-in
    assert SERVICES["postgres"]["ports"][0].endswith(":5432") and "5433" in SERVICES["postgres"]["ports"][0]
    assert SERVICES["frontend"]["ports"][0].endswith(":8080") and "8081" in SERVICES["files"]["ports"][0]


def test_no_secret_value_is_in_the_compose_file_or_the_env_example():
    text = (ROOT / "deploy/docker-compose.yml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if re.search(r"(PASSWORD|SECRET)\w*:", line):
            assert "${" in line, line                                              # always a variable, never a literal
    example = (ROOT / ".env.docker.example").read_text(encoding="utf-8")
    for line in example.splitlines():
        if line and not line.startswith("#"):
            name, _, value = line.partition("=")
            assert re.fullmatch(r"[A-Z_]+", name), line
            assert value == ("127.0.0.1" if name == "FRONTEND_BIND" else ""), line   # names only; the one non-secret default is loopback
    assert ".env.docker" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()


def test_data_folders_are_mounted_read_only_and_the_volume_is_shared_by_api_and_worker():
    for name in ("api", "worker"):
        mounts = {m["target"]: m for m in SERVICES[name]["volumes"]} if isinstance(SERVICES[name]["volumes"], list) else {}
        for target in ("/app/data/ml", "/app/data/bnm", "/app/bnm_data"):
            assert mounts[target]["read_only"] is True and mounts[target]["bind"]["create_host_path"] is False, (name, target)
        assert mounts["/data/storage"]["source"] == "eba_storage" and not mounts["/data/storage"].get("read_only")
    for m in SERVICES["files"]["volumes"]:
        assert m["read_only"] is True
    assert SERVICES["worker"]["healthcheck"] == {"test": ["NONE"]} and "healthcheck" not in SERVICES["api"]      # api: the image HEALTHCHECK


def test_api_and_worker_use_the_least_privilege_roles():
    env = SERVICES["api"]["environment"]
    assert "eba_app:" in env["DATABASE_URL"] and "eba_bnm_ro:" in env["BNM_DATABASE_URL"] and env["BNM_DATABASE_URL"].endswith("/eba_bnm")
    assert env["EBA_COOKIE_SECURE"].startswith("${EBA_COOKIE_SECURE:-false}") and env["EBA_STORAGE"] == "/data/storage"
    assert SERVICES["worker"]["environment"] == env and "eba_owner" not in str(env)
    migrate = SERVICES["migrate"]["environment"]
    assert "eba_owner:" in migrate["EBA_OWNER_URL"] and migrate["EBA_BNM_OWNER_URL"].endswith("/eba_bnm")


def test_the_init_script_creates_the_three_databases_and_uses_roles_sql():
    text = (ROOT / "deploy/postgres/initdb/10-databases-and-roles.sh").read_text(encoding="utf-8")
    assert "for db in eba eba_bnm eba_archive_t3" in text and "roles.sql" in text and "transfer_ownership.sql" in text
    assert re.search(r"(PASSWORD|_PW)=['\"][A-Za-z0-9]{6,}['\"]", text) is None
    mounts = SERVICES["postgres"]["volumes"]
    assert "./postgres/initdb:/docker-entrypoint-initdb.d:ro" in mounts and "../scripts/db:/opt/eba/db:ro" in mounts


def test_scripts_parse_and_the_migration_script_is_read_only_on_the_host():
    for script in ("scripts/docker/migrate_data.sh", "scripts/docker/migrate.sh", "scripts/docker/make_env.sh", "scripts/ci/docker_smoke.sh",
                   "deploy/postgres/initdb/10-databases-and-roles.sh"):
        assert subprocess.run(["bash", "-n", str(ROOT / script)], capture_output=True).returncode == 0, script
    text = (ROOT / "scripts/docker/migrate_data.sh").read_text(encoding="utf-8")
    assert "default_transaction_read_only=on" in text and "--replace" in text and "refusing" in text and ":/src:ro" in text
    assert "DROP DATABASE" not in text.upper() and "host_psql" in text
    # every statement that writes or drops goes to the container (SUPER / OWNER), never through host_psql or the host URL
    assert not re.search(r"host_psql[^\n]*(DROP|ALTER|INSERT|UPDATE|DELETE|TRUNCATE|CREATE)", text, re.I)


def test_the_backend_image_carries_the_migration_task_and_the_ci_runs_the_smoke_test():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY scripts/docker/migrate.sh" in dockerfile and "COPY scripts/db/" in dockerfile and "USER appuser" in dockerfile
    ignore = {line.strip() for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()}
    assert {"deploy/", "data/", "bnm_data/", ".env.*", "!scripts/docker/migrate.sh"} <= ignore
    main = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text(encoding="utf-8"))
    assert main["jobs"]["docker_compose"] == {"needs": "test", "uses": "./.github/workflows/docker.yaml"}
    job = yaml.safe_load((ROOT / ".github/workflows/docker.yaml").read_text(encoding="utf-8"))["jobs"]["compose-smoke"]
    assert any("docker_smoke.sh" in str(step.get("run", "")) for step in job["steps"])
    smoke = (ROOT / "scripts/ci/docker_smoke.sh").read_text(encoding="utf-8")
    assert "::add-mask::" in smoke and "up -d --wait postgres api" in smoke and "create-admin" in smoke and "/api/auth/token" in smoke

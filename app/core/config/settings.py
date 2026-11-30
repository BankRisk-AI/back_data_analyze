
"""Application configuration."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Project root: directory containing .env and requirements.txt
PROJECT_ROOT = Path(__file__).resolve().parents[3]

load_dotenv(PROJECT_ROOT / ".env")


def get_database_url() -> str:
    """Return the PostgreSQL connection URL from environment variables."""

    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Check the project .env file."
        )

    return database_url


def get_migration_database_url() -> str:
    """MIGRATION_DATABASE_URL: the owner role (eba_owner) that runs migrations, init_db and the maintenance scripts.

    Falls back to DATABASE_URL when it is not set (single-role development setup); in production the two differ: DATABASE_URL is the
    least-privilege application role (eba_app), see docs/ops/db_roles.md."""
    return os.getenv("MIGRATION_DATABASE_URL") or get_database_url()


def get_storage_dir() -> str:
    return os.getenv("EBA_STORAGE", "storage")


def get_schema() -> str:
    return os.getenv("EBA_SCHEMA", "public")


def get_max_upload_bytes() -> int:
    return int(float(os.getenv("EBA_MAX_MB", "200")) * 1024 * 1024)


def get_user_id() -> int | None:
    """User recorded as the author of imports until authentication exists."""
    value = os.getenv("EBA_USER_ID")
    return int(value) if value else None


def get_ui_dir() -> str | None:
    return os.getenv("EBA_UI_DIR") or None


def get_cors_origins() -> list[str]:
    """Comma-separated origins allowed to call the API from a browser (empty: same origin only)."""
    return [o.strip() for o in os.getenv("EBA_CORS_ORIGINS", "").split(",") if o.strip()]


def get_enable_docs() -> bool:
    """/docs, /redoc and /openapi.json are off unless EBA_ENABLE_DOCS=1; when on they require a logged-in user."""
    return os.getenv("EBA_ENABLE_DOCS", "").strip().lower() in ("1", "true", "yes", "on")


JURISDICTIONS = ("eu", "bnm")


def get_jurisdiction() -> str:
    """EBA_JURISDICTION: which data this database holds, `eu` (EBA, the default) or `bnm`. The importer refuses editions of the other one."""
    value = os.getenv("EBA_JURISDICTION", "eu").strip().lower() or "eu"
    if value not in JURISDICTIONS:
        raise RuntimeError(f"EBA_JURISDICTION must be one of {JURISDICTIONS}, got {value!r}")
    return value


def get_environment() -> str:
    """EBA_ENV: `development` or `production` (default: production, the safe one)."""
    return os.getenv("EBA_ENV", "production").strip().lower()


def docs_open() -> bool:
    """The docs pages need no login only when EBA_ENABLE_DOCS=1 *and* EBA_ENV=development; the API calls they make still need a token."""
    return get_enable_docs() and get_environment() == "development"

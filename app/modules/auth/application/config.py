"""Auth settings: config/auth.yaml (non-secret) and JWT_SECRET from the environment (secret)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from app.modules.auth.domain.exceptions import AuthConfigError

CONFIG_FILE = Path(__file__).resolve().parents[4] / "config" / "auth.yaml"
MIN_SECRET_BYTES = 32


@dataclass(frozen=True)
class AuthSettings:
    issuer: str = "eba-analyst"
    audience: str = "eba-analyst-api"
    access_ttl_minutes: int = 15
    refresh_ttl_hours: int = 8
    max_failed: int = 5
    lock_minutes: int = 15
    min_length: int = 12
    max_length: int = 128
    argon2_memory_kib: int = 65536
    argon2_time_cost: int = 3
    argon2_parallelism: int = 2
    cookie_access: str = "eba_access"
    cookie_refresh: str = "eba_refresh"
    cookie_csrf: str = "eba_csrf"
    refresh_path: str = "/api/auth"
    extra: dict = field(default_factory=dict)


_SETTINGS: AuthSettings | None = None


def load_settings() -> AuthSettings:
    data = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8")) if CONFIG_FILE.exists() else {}
    data = data or {}
    lock, pw, ar, ck = (data.get(k, {}) for k in ("lockout", "password", "argon2", "cookies"))
    return AuthSettings(
        issuer=data.get("issuer", "eba-analyst"), audience=data.get("audience", "eba-analyst-api"),
        access_ttl_minutes=int(data.get("access_ttl_minutes", 15)), refresh_ttl_hours=int(data.get("refresh_ttl_hours", 8)),
        max_failed=int(lock.get("max_failed", 5)), lock_minutes=int(lock.get("minutes", 15)),
        min_length=int(pw.get("min_length", 12)), max_length=int(pw.get("max_length", 128)),
        argon2_memory_kib=int(ar.get("memory_kib", 65536)), argon2_time_cost=int(ar.get("time_cost", 3)),
        argon2_parallelism=int(ar.get("parallelism", 2)),
        cookie_access=ck.get("access", "eba_access"), cookie_refresh=ck.get("refresh", "eba_refresh"),
        cookie_csrf=ck.get("csrf", "eba_csrf"), refresh_path=ck.get("refresh_path", "/api/auth"))


def get_settings() -> AuthSettings:
    global _SETTINGS
    if _SETTINGS is None:
        _SETTINGS = load_settings()
    return _SETTINGS


def override_settings(**changes) -> AuthSettings:
    """Tests only: cheaper argon2 parameters, shorter lifetimes."""
    global _SETTINGS
    _SETTINGS = replace(get_settings(), **changes)
    return _SETTINGS


def reset_settings() -> None:
    global _SETTINGS
    _SETTINGS = None


def jwt_secret() -> bytes:
    """JWT_SECRET (>= 32 bytes). Raises AuthConfigError when it is missing or short; the value is never logged."""
    value = os.environ.get("JWT_SECRET", "")
    if len(value.encode()) < MIN_SECRET_BYTES:
        raise AuthConfigError("JWT_SECRET is missing or shorter than 32 bytes; generate one with "
                              "python -c \"import secrets; print(secrets.token_urlsafe(48))\" and put it in .env")
    return value.encode()


def cookie_secure() -> bool:
    return os.environ.get("EBA_COOKIE_SECURE", "true").strip().lower() not in ("0", "false", "no", "off")

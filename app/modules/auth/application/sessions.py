"""Login, refresh (rotation with reuse detection), logout and the per-request authentication."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from app.core.database import connect
from app.modules.auth.application import passwords, tokens
from app.modules.auth.application.config import get_settings
from app.modules.auth.domain.exceptions import (
    InvalidCredentials,
    TokenExpired,
    TokenInvalid,
    TokenRevoked,
)
from app.modules.auth.domain.models import AuthUser
from app.modules.auth.domain.rules import after_failed_login, is_locked
from app.modules.auth.infrastructure import repository as repo


@dataclass(frozen=True)
class Session:
    user: dict
    access: tokens.Issued
    refresh: tokens.Issued
    session_id: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _public(user: dict) -> dict:
    return {"user_id": user["user_id"], "username": user["username"], "role": user["role"]}


def _start_session(cur, user: dict, family: str | None = None) -> Session:
    family = family or str(uuid.uuid4())
    access, refresh = tokens.issue_access(user, family), tokens.issue_refresh(user, family)
    repo.insert_refresh(cur, refresh.jti, user["user_id"], family, tokens.hash_token(refresh.token), refresh.expires_at)
    return Session(_public(user), access, refresh, family)


def login(schema: str, username: str, password: str, request_id: str | None = None) -> Session:
    """Generic InvalidCredentials for every failure (unknown, wrong password, disabled, locked); the audit row says why."""
    s = get_settings()
    now = _now()
    error: Exception | None = None
    result: Session | None = None
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            user = repo.get_user_by_username(cur, username, lock=True)
            if user is None:
                passwords.burn_time()
                repo.insert_audit(cur, None, request_id, "login", "app_user", None, {"reason": "unknown_user"}, "denied")
                error = InvalidCredentials()
            elif not user["is_active"] or is_locked(user["locked_until"], now):
                passwords.burn_time()
                repo.insert_audit(cur, user["user_id"], request_id, "login", "app_user", user["user_id"],
                                  {"reason": "disabled" if not user["is_active"] else "locked"}, "denied")
                error = InvalidCredentials()
            elif not passwords.verify_password(user["password_hash"], password):
                failed, locked_until = after_failed_login(user["failed_logins"], now, s.max_failed, s.lock_minutes)
                repo.record_login_failure(cur, user["user_id"], failed, locked_until)
                repo.insert_audit(cur, user["user_id"], request_id, "login", "app_user", user["user_id"],
                                  {"reason": "bad_password", "locked": locked_until is not None}, "denied")
                error = InvalidCredentials()
            else:
                repo.record_login_success(cur, user["user_id"], passwords.hash_password(password) if passwords.needs_rehash(user["password_hash"]) else None)
                result = _start_session(cur, user)
                repo.insert_audit(cur, user["user_id"], request_id, "login", "app_user", user["user_id"], None, "success")
    finally:
        conn.close()
    if error:
        raise error
    return result


def refresh(schema: str, refresh_token: str, request_id: str | None = None) -> Session:
    """Rotate: the presented token is revoked and replaced. A token that was already rotated or revoked is a reuse:
    the whole family is revoked and the user's token_version is bumped (live access tokens die at once)."""
    claims = tokens.decode(refresh_token, "refresh")
    now = _now()
    error: Exception | None = None
    result: Session | None = None
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            row = repo.get_refresh_by_hash(cur, tokens.hash_token(refresh_token))
            if row is None or str(row["user_id"]) != claims["sub"] or row["family_id"] != claims["sid"]:
                error = TokenInvalid()
            elif row["revoked_at"] is not None:
                repo.revoke_family(cur, row["family_id"])
                repo.bump_token_version(cur, row["user_id"])
                repo.insert_audit(cur, row["user_id"], request_id, "refresh_reuse", "refresh_token", row["jti"],
                                  {"family": row["family_id"]}, "denied")
                error = TokenRevoked()
            elif row["expires_at"] <= now:
                error = TokenExpired()
            else:
                user = repo.get_user(cur, row["user_id"], lock=True)
                if user is None or not user["is_active"] or user["token_version"] != claims["ver"]:
                    repo.revoke_family(cur, row["family_id"])
                    error = TokenRevoked()
                else:
                    result = _start_session(cur, user, row["family_id"])
                    repo.rotate_refresh(cur, row["jti"], result.refresh.jti)
                    repo.insert_audit(cur, user["user_id"], request_id, "refresh", "refresh_token", result.refresh.jti, None, "success")
    finally:
        conn.close()
    if error:
        raise error
    return result


def logout(schema: str, session_id: str | None, user_id: int | None = None, request_id: str | None = None) -> None:
    """Revokes the whole login session (its refresh-token family); the access token stops working at once."""
    if not session_id:
        return
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            revoked = repo.revoke_family(cur, session_id)
            if revoked:
                repo.insert_audit(cur, user_id, request_id, "logout", "app_user", user_id, {"revoked": revoked}, "success")
    finally:
        conn.close()


def authenticate(schema: str, claims: dict) -> AuthUser:
    """The user of a verified access token, from the database: active, same token_version, live session. Role from the database."""
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            user, alive = repo.get_user_with_session(cur, int(claims["sub"]), claims["sid"])
    finally:
        conn.close()
    if user is None or not user["is_active"] or user["token_version"] != claims["ver"] or not alive:
        raise TokenRevoked()
    return AuthUser(id=user["user_id"], username=user["username"], role=user["role"], jti=claims["jti"], session=claims["sid"])

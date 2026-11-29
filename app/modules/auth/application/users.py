"""User management (admin) and the bootstrap of the first admin. Every change that affects access bumps token_version."""
from __future__ import annotations

import re

from app.core.database import connect
from app.core.exceptions import NotFoundError
from app.modules.auth.application import passwords
from app.modules.auth.domain.exceptions import LastAdmin, UserExists
from app.modules.auth.domain.models import ROLE_ADMIN, ROLES, AuthUser
from app.modules.auth.infrastructure import repository as repo

USERNAME = re.compile(r"^[A-Za-z0-9_.@-]{3,64}$")


def _check_username(username: str) -> None:
    from app.core.exceptions import InvalidParameter
    if not USERNAME.match(username):
        raise InvalidParameter("username: 3-64 characters from A-Z a-z 0-9 _ . @ -")


def _check_role(role: str) -> None:
    from app.core.exceptions import InvalidParameter
    if role not in ROLES:
        raise InvalidParameter(f"role must be one of {', '.join(ROLES)}")


def public_view(u: dict) -> dict:
    return {k: u[k] for k in ("user_id", "username", "role", "is_active", "last_login_at", "created_at")} | {"locked": bool(u["locked_until"])}


def list_users(schema: str) -> list[dict]:
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            return [public_view(u) for u in repo.list_users(cur)]
    finally:
        conn.close()


def create_user(schema: str, actor: AuthUser | None, username: str, password: str, role: str, request_id: str | None = None,
                bootstrap: bool = False) -> dict:
    _check_username(username)
    _check_role(role)
    passwords.check_policy(password, username)
    hashed = passwords.hash_password(password)
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            if repo.get_user_by_username(cur, username) is not None:
                raise UserExists()
            user_id = repo.insert_user(cur, username, hashed, role)
            repo.insert_audit(cur, actor.id if actor else None, request_id, "user.create", "app_user", user_id,
                              {"role": role, **({"bootstrap": True} if bootstrap else {})}, "success")
            return public_view(repo.get_user(cur, user_id))
    finally:
        conn.close()


def update_user(schema: str, actor: AuthUser, user_id: int, role: str | None, is_active: bool | None, request_id: str | None = None) -> dict:
    if role is not None:
        _check_role(role)
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            admins = repo.lock_active_admins(cur)
            user = repo.get_user(cur, user_id, lock=True)
            if user is None:
                raise NotFoundError("user not found")
            new_role = role if role is not None else user["role"]
            new_active = is_active if is_active is not None else user["is_active"]
            was_admin = user["role"] == ROLE_ADMIN and user["is_active"]
            stays_admin = new_role == ROLE_ADMIN and new_active
            if was_admin and not stays_admin and admins == [user_id]:
                repo.insert_audit(cur, actor.id, request_id, "user.update", "app_user", user_id, {"refused": "last_admin"}, "denied")
                conn.commit()
                raise LastAdmin()
            repo.update_user(cur, user_id, role=new_role, is_active=new_active)
            repo.revoke_user_tokens(cur, user_id)
            repo.insert_audit(cur, actor.id, request_id, "user.update", "app_user", user_id,
                              {"role": [user["role"], new_role], "is_active": [user["is_active"], new_active]}, "success")
            return public_view(repo.get_user(cur, user_id))
    finally:
        conn.close()


def reset_password(schema: str, actor: AuthUser, user_id: int, new_password: str, request_id: str | None = None) -> dict:
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            user = repo.get_user(cur, user_id, lock=True)
            if user is None:
                raise NotFoundError("user not found")
            passwords.check_policy(new_password, user["username"])
            repo.update_user(cur, user_id, password_hash=passwords.hash_password(new_password))
            repo.revoke_user_tokens(cur, user_id)
            repo.insert_audit(cur, actor.id, request_id, "user.reset_password", "app_user", user_id, None, "success")
            return public_view(repo.get_user(cur, user_id))
    finally:
        conn.close()


def list_audit(schema: str, limit: int = 100, offset: int = 0) -> list[dict]:
    conn = connect(schema)
    try:
        with conn, conn.cursor() as cur:
            return repo.list_audit(cur, min(max(limit, 1), 500), max(offset, 0))
    finally:
        conn.close()

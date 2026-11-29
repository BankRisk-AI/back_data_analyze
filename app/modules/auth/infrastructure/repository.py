"""All SQL of the auth module (app_user, refresh_token, audit_log). Functions take an open cursor."""
from __future__ import annotations

import json

USER_COLS = ("user_id", "username", "password_hash", "role", "is_active", "token_version", "failed_logins", "locked_until",
             "last_login_at", "created_at")
_SELECT = f"SELECT {', '.join(USER_COLS)} FROM app_user"


def _user(row) -> dict | None:
    return dict(zip(USER_COLS, row)) if row else None


def get_user_by_username(cur, username: str, lock: bool = False) -> dict | None:
    cur.execute(f"{_SELECT} WHERE lower(username) = lower(%s){' FOR UPDATE' if lock else ''}", (username,))
    return _user(cur.fetchone())


def get_user(cur, user_id: int, lock: bool = False) -> dict | None:
    cur.execute(f"{_SELECT} WHERE user_id = %s{' FOR UPDATE' if lock else ''}", (user_id,))
    return _user(cur.fetchone())


def get_user_with_session(cur, user_id: int, session: str | None) -> tuple[dict | None, bool]:
    """The user and whether the login session (refresh-token family) is still alive: one query per request."""
    cur.execute(f"""{_SELECT} WHERE user_id = %s""", (user_id,))
    user = _user(cur.fetchone())
    alive = True
    if session is not None:
        cur.execute("SELECT EXISTS (SELECT 1 FROM refresh_token WHERE family_id = %s AND revoked_at IS NULL AND expires_at > now())", (session,))
        alive = cur.fetchone()[0]
    return user, alive


def list_users(cur) -> list[dict]:
    cur.execute(f"{_SELECT} ORDER BY user_id")
    return [_user(r) for r in cur.fetchall()]


def insert_user(cur, username: str, password_hash: str, role: str) -> int:
    cur.execute("INSERT INTO app_user(username, password_hash, role) VALUES (%s, %s, %s) RETURNING user_id", (username, password_hash, role))
    return cur.fetchone()[0]


def record_login_success(cur, user_id: int, new_hash: str | None = None) -> None:
    cur.execute("UPDATE app_user SET failed_logins = 0, locked_until = NULL, last_login_at = now(), "
                "password_hash = COALESCE(%s, password_hash) WHERE user_id = %s", (new_hash, user_id))


def record_login_failure(cur, user_id: int, failed: int, locked_until) -> None:
    cur.execute("UPDATE app_user SET failed_logins = %s, locked_until = %s WHERE user_id = %s", (failed, locked_until, user_id))


def update_user(cur, user_id: int, **fields) -> None:
    """Sets role / is_active / password_hash and bumps token_version (every such change ends the user's sessions)."""
    allowed = {"role", "is_active", "password_hash"}
    assert set(fields) <= allowed
    sets = [f"{k} = %s" for k in fields] + ["token_version = token_version + 1", "failed_logins = 0", "locked_until = NULL"]
    cur.execute(f"UPDATE app_user SET {', '.join(sets)} WHERE user_id = %s", (*fields.values(), user_id))


def bump_token_version(cur, user_id: int) -> None:
    cur.execute("UPDATE app_user SET token_version = token_version + 1 WHERE user_id = %s", (user_id,))


def lock_active_admins(cur) -> list[int]:
    """Ids of the active admins, rows locked until the end of the transaction (last-admin protection)."""
    cur.execute("SELECT user_id FROM app_user WHERE role = 'admin' AND is_active ORDER BY user_id FOR UPDATE")
    return [r[0] for r in cur.fetchall()]


def insert_refresh(cur, jti: str, user_id: int, family_id: str, token_hash: str, expires_at) -> None:
    cur.execute("INSERT INTO refresh_token(jti, user_id, family_id, token_hash, expires_at) VALUES (%s, %s, %s, %s, %s)",
                (jti, user_id, family_id, token_hash, expires_at))


def get_refresh_by_hash(cur, token_hash: str, lock: bool = True) -> dict | None:
    cur.execute("SELECT jti::text, user_id, family_id::text, revoked_at, replaced_by::text, expires_at FROM refresh_token "
                f"WHERE token_hash = %s{' FOR UPDATE' if lock else ''}", (token_hash,))
    row = cur.fetchone()
    return dict(zip(("jti", "user_id", "family_id", "revoked_at", "replaced_by", "expires_at"), row)) if row else None


def rotate_refresh(cur, old_jti: str, new_jti: str) -> None:
    cur.execute("UPDATE refresh_token SET revoked_at = now(), replaced_by = %s WHERE jti = %s", (new_jti, old_jti))


def revoke_family(cur, family_id: str) -> int:
    cur.execute("UPDATE refresh_token SET revoked_at = now() WHERE family_id = %s AND revoked_at IS NULL", (family_id,))
    return cur.rowcount


def revoke_user_tokens(cur, user_id: int) -> int:
    cur.execute("UPDATE refresh_token SET revoked_at = now() WHERE user_id = %s AND revoked_at IS NULL", (user_id,))
    return cur.rowcount


def insert_audit(cur, user_id: int | None, request_id: str | None, action: str, entity: str | None, entity_id, detail: dict | None,
                 outcome: str) -> None:
    cur.execute("INSERT INTO audit_log(user_id, request_id, action, entity, entity_id, detail, outcome) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (user_id, request_id, action, entity, None if entity_id is None else str(entity_id),
                 json.dumps(detail, default=str) if detail is not None else None, outcome))


def list_audit(cur, limit: int, offset: int) -> list[dict]:
    cur.execute("SELECT audit_id, user_id, request_id, action, entity, entity_id, detail, outcome, at FROM audit_log "
                "ORDER BY audit_id DESC LIMIT %s OFFSET %s", (limit, offset))
    cols = ("audit_id", "user_id", "request_id", "action", "entity", "entity_id", "detail", "outcome", "at")
    return [dict(zip(cols, r)) for r in cur.fetchall()]

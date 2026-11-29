"""Authorisation: `require_user` and `require_admin`. The middleware identifies, these authorise; every route declares one."""
from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace

from fastapi import Depends, Request

from app.core.exceptions import AppError
from app.modules.auth.application import audit
from app.modules.auth.domain.exceptions import Forbidden, Unauthorized
from app.modules.auth.domain.models import AuthUser


def _schema(request: Request) -> str:
    return getattr(request.app.state, "auth_schema", None) or "public"


def request_id_of(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def require_user(request: Request) -> AuthUser:
    user = getattr(request.state, "user", None)
    if user is None:
        raise Unauthorized()
    return user


def require_admin(request: Request, user: AuthUser = Depends(require_user)) -> AuthUser:
    if not user.is_admin:
        audit.record(_schema(request), user.id, request_id_of(request), "access", "route",
                     f"{request.method} {request.url.path}", {"required": "admin"}, "denied")
        raise Forbidden()
    return user


@contextmanager
def audited(request: Request, user: AuthUser, action: str, entity: str | None = None, entity_id=None, detail: dict | None = None):
    """Writes one audit_log row for an admin action: success, or error with the problem type. Set `box.entity_id` / `box.detail`
    inside the block when they are only known afterwards."""
    box = SimpleNamespace(entity_id=entity_id, detail=dict(detail or {}))
    schema, rid = _schema(request), request_id_of(request)
    try:
        yield box
    except AppError as exc:
        audit.record(schema, user.id, rid, action, entity, box.entity_id, {**box.detail, "error": exc.kind}, "error")
        raise
    except Exception:
        audit.record(schema, user.id, rid, action, entity, box.entity_id, {**box.detail, "error": "unexpected"}, "error")
        raise
    else:
        audit.record(schema, user.id, rid, action, entity, box.entity_id, box.detail or None, "success")

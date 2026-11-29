"""/api/auth (login, token, refresh, logout, me) and /api/admin (users, audit)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.core.api import problem_responses
from app.modules.auth.application import sessions, tokens, users
from app.modules.auth.application.config import cookie_secure, get_settings
from app.modules.auth.domain.exceptions import CsrfFailed, InvalidCredentials, TokenInvalid
from app.modules.auth.domain.models import AuthUser
from app.modules.auth.presentation.dependencies import request_id_of, require_admin, require_user
from app.modules.auth.presentation.middleware import origin_allowed
from app.modules.auth.presentation.schemas import (
    AuditRow, LoginRequest, LogoutBody, ManagedUser, Me, NewUser, PasswordReset, RefreshBody, SessionOut, TokenPair, UserChange,
)

TAG = "auth"
NO_STORE = {"Cache-Control": "no-store"}


def _schema(request: Request) -> str:
    return getattr(request.app.state, "auth_schema", None) or "public"


def _set_cookies(response: Response, session: sessions.Session) -> None:
    s, secure = get_settings(), cookie_secure()
    common = {"httponly": True, "secure": secure, "samesite": "lax"}
    response.set_cookie(s.cookie_access, session.access.token, max_age=s.access_ttl_minutes * 60, path="/", **common)
    response.set_cookie(s.cookie_refresh, session.refresh.token, max_age=s.refresh_ttl_hours * 3600, path=s.refresh_path, **common)
    response.set_cookie(s.cookie_csrf, tokens.csrf_token(session.session_id), max_age=s.refresh_ttl_hours * 3600, path="/",
                        httponly=False, secure=secure, samesite="lax")


def _clear_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.cookie_access, path="/")
    response.delete_cookie(s.cookie_refresh, path=s.refresh_path)
    response.delete_cookie(s.cookie_csrf, path="/")


def _expires_in() -> int:
    return get_settings().access_ttl_minutes * 60


def _cookie_csrf_check(request: Request, session_id: str) -> None:
    if not origin_allowed(request.headers) or not tokens.csrf_valid(session_id, request.headers.get("x-csrf-token")):
        raise CsrfFailed()


def build_auth_router() -> APIRouter:
    router = APIRouter(prefix="/api/auth", tags=[TAG])

    @router.post("/login", response_model=SessionOut, operation_id="auth_login", summary="Log in (browser): tokens in HttpOnly cookies",
                 responses=problem_responses(401, 403))
    def login(body: LoginRequest, request: Request, response: Response):
        if not origin_allowed(request.headers):
            raise CsrfFailed()
        session = sessions.login(_schema(request), body.username, body.password, request_id_of(request))
        _set_cookies(response, session)
        response.headers.update(NO_STORE)
        return SessionOut(user=session.user, csrf_token=tokens.csrf_token(session.session_id), access_expires_in=_expires_in())

    @router.post("/token", response_model=TokenPair, operation_id="auth_token", summary="Log in (API client): tokens in the body",
                 responses=problem_responses(401))
    def token(body: LoginRequest, request: Request, response: Response):
        session = sessions.login(_schema(request), body.username, body.password, request_id_of(request))
        response.headers.update(NO_STORE)
        return TokenPair(access_token=session.access.token, refresh_token=session.refresh.token, expires_in=_expires_in(), user=session.user)

    @router.post("/refresh", response_model=SessionOut, operation_id="auth_refresh", summary="Rotate the refresh cookie (browser)",
                 responses=problem_responses(401, 403))
    def refresh(request: Request, response: Response):
        raw = request.cookies.get(get_settings().cookie_refresh)
        if not raw:
            raise TokenInvalid()
        claims = tokens.decode(raw, "refresh")
        _cookie_csrf_check(request, claims["sid"])
        session = sessions.refresh(_schema(request), raw, request_id_of(request))
        _set_cookies(response, session)
        response.headers.update(NO_STORE)
        return SessionOut(user=session.user, csrf_token=tokens.csrf_token(session.session_id), access_expires_in=_expires_in())

    @router.post("/token/refresh", response_model=TokenPair, operation_id="auth_token_refresh", summary="Rotate a refresh token (API client)",
                 responses=problem_responses(401))
    def token_refresh(body: RefreshBody, request: Request, response: Response):
        session = sessions.refresh(_schema(request), body.refresh_token, request_id_of(request))
        response.headers.update(NO_STORE)
        return TokenPair(access_token=session.access.token, refresh_token=session.refresh.token, expires_in=_expires_in(), user=session.user)

    @router.post("/logout", response_model=dict, operation_id="auth_logout", summary="End the login session (revokes the refresh-token family)")
    def logout(request: Request, body: LogoutBody | None = None):
        s = get_settings()
        session_id, user_id, from_cookie = None, None, False
        candidates = []
        if body and body.refresh_token:
            candidates.append((body.refresh_token, "refresh", False))
        if request.cookies.get(s.cookie_refresh):
            candidates.append((request.cookies[s.cookie_refresh], "refresh", True))
        auth = request.headers.get("authorization", "")
        if auth[:7].lower() == "bearer ":
            candidates.append((auth[7:].strip(), "access", False))
        if request.cookies.get(s.cookie_access):
            candidates.append((request.cookies[s.cookie_access], "access", True))
        for raw, typ, cookie in candidates:
            try:
                claims = tokens.decode(raw, typ, verify_exp=False)
            except Exception:
                continue
            session_id, user_id, from_cookie = claims["sid"], int(claims["sub"]), cookie
            break
        if session_id and from_cookie:
            _cookie_csrf_check(request, session_id)
        sessions.logout(_schema(request), session_id, user_id, request_id_of(request))
        response = JSONResponse({"status": "logged_out"}, headers=NO_STORE)
        _clear_cookies(response)
        return response

    @router.get("/me", response_model=Me, operation_id="auth_me", summary="The current user and role",
                responses=problem_responses(401), dependencies=[Depends(require_user)])
    def me(user: AuthUser = Depends(require_user)):
        return Me(user_id=user.id, username=user.username, role=user.role, csrf_token=tokens.csrf_token(user.session) if user.session else None)

    return router


def _managed(u: dict) -> ManagedUser:
    return ManagedUser(**{**u, "last_login_at": u["last_login_at"].isoformat() if u["last_login_at"] else None,
                          "created_at": u["created_at"].isoformat() if u["created_at"] else None})


def build_admin_router() -> APIRouter:
    router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

    @router.get("/users", response_model=list[ManagedUser], operation_id="admin_list_users", summary="All users")
    def list_users(request: Request):
        return [_managed(u) for u in users.list_users(_schema(request))]

    @router.post("/users", status_code=201, response_model=ManagedUser, operation_id="admin_create_user", summary="Create a user",
                 responses=problem_responses(409, 422))
    def create_user(body: NewUser, request: Request, admin: AuthUser = Depends(require_admin)):
        return _managed(users.create_user(_schema(request), admin, body.username, body.password, body.role, request_id_of(request)))

    @router.patch("/users/{user_id}", response_model=ManagedUser, operation_id="admin_update_user", summary="Change role or disable/enable a user",
                  responses=problem_responses(404, 409, 422))
    def update_user(user_id: int, body: UserChange, request: Request, admin: AuthUser = Depends(require_admin)):
        out = users.update_user(_schema(request), admin, user_id, body.role, body.is_active, request_id_of(request))
        return _managed(out)

    @router.post("/users/{user_id}/password", response_model=ManagedUser, operation_id="admin_reset_password", summary="Set a new password for a user",
                 responses=problem_responses(404, 422))
    def reset_password(user_id: int, body: PasswordReset, request: Request, admin: AuthUser = Depends(require_admin)):
        return _managed(users.reset_password(_schema(request), admin, user_id, body.new_password, request_id_of(request)))

    @router.get("/audit", response_model=list[AuditRow], operation_id="admin_list_audit", summary="Audit log, newest first")
    def audit_rows(request: Request, limit: int = 100, offset: int = 0):
        rows = users.list_audit(_schema(request), limit, offset)
        return [AuditRow(**{**r, "entity_id": r["entity_id"], "at": r["at"].isoformat()}) for r in rows]

    return router

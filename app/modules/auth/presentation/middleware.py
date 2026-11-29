"""AuthMiddleware (pure ASGI): identifies the caller, deny by default. Authorisation is in the route dependencies."""
from __future__ import annotations

from urllib.parse import urlparse

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.requests import Request

from app.core.api.errors import problem
from app.core.config import docs_open, get_cors_origins
from app.core.exceptions import AppError
from app.core.logging import user_id_var
from app.modules.auth.application import sessions, tokens
from app.modules.auth.application.config import get_settings
from app.modules.auth.domain.exceptions import CsrfFailed, TokenInvalid, Unauthorized
from app.modules.auth.domain.models import AuthUser

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
PUBLIC = frozenset({
    ("POST", "/api/auth/login"), ("POST", "/api/auth/token"), ("POST", "/api/auth/refresh"),
    ("POST", "/api/auth/logout"), ("GET", "/api/health"), ("HEAD", "/api/health"),
})
DOC_PATHS = ("/docs", "/redoc", "/openapi.json")


def is_public(method: str, path: str) -> bool:
    """Login, refresh, logout, the minimal health check and everything outside /api (the built UI and its assets)."""
    if (method, path) in PUBLIC:
        return True
    if path == "/api" or path.startswith("/api/"):
        return False
    if path in DOC_PATHS or path.startswith("/docs/"):
        return docs_open()
    return True


def origin_allowed(headers: Headers) -> bool:
    """A browser sends Origin on cross-site and on state-changing requests: it must be this host or a configured origin."""
    origin = headers.get("origin")
    if origin is None:
        return True
    if origin in get_cors_origins():
        return True
    return urlparse(origin).netloc == headers.get("host")


def bearer_or_cookie(headers: Headers, cookies: dict) -> tuple[str | None, str]:
    auth = headers.get("authorization", "")
    if auth[:7].lower() == "bearer ":
        return auth[7:].strip() or None, "bearer"
    return cookies.get(get_settings().cookie_access), "cookie"


class AuthMiddleware:
    def __init__(self, app, schema: str | None = None):
        self.app = app
        self.schema = schema

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or is_public(scope["method"], scope["path"]):
            return await self.app(scope, receive, send)
        request = Request(scope)
        try:
            user = await self._identify(request)
        except AppError as exc:
            response = problem(exc.status, exc.kind, exc.title, exc.detail, getattr(request.state, "request_id", ""))
            if exc.status == 401:
                response.headers["WWW-Authenticate"] = "Bearer"
            return await response(scope, receive, send)
        scope.setdefault("state", {})["user"] = user
        user_id_var.set(str(user.id))                          # stays set for the outer request-completed log line
        await self.app(scope, receive, send)

    async def _identify(self, request: Request) -> AuthUser:
        raw, source = bearer_or_cookie(request.headers, request.cookies)
        if not raw:
            raise Unauthorized()
        claims = tokens.decode(raw, "access")
        if source == "cookie" and request.method not in SAFE_METHODS:
            if not origin_allowed(request.headers) or not tokens.csrf_valid(claims["sid"], request.headers.get("x-csrf-token")):
                raise CsrfFailed()
        return await run_in_threadpool(sessions.authenticate, self.schema or "public", claims)

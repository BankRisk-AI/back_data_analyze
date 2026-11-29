"""Wiring of authentication into an application: the middleware and the auth routers."""
from __future__ import annotations

from fastapi import FastAPI

from app.core.config import get_schema
from app.modules.auth.application.config import jwt_secret
from app.modules.auth.presentation.middleware import PUBLIC, AuthMiddleware
from app.modules.auth.presentation.router import (
    build_admin_router,
    build_auth_router,
)


def install_auth(app: FastAPI, schema: str | None = None) -> None:
    """Fails at once (AuthConfigError) when JWT_SECRET is missing or shorter than 32 bytes."""
    jwt_secret()
    app.state.auth_schema = schema or get_schema()
    app.add_middleware(AuthMiddleware, schema=app.state.auth_schema)
    app.include_router(build_auth_router())
    app.include_router(build_admin_router())
    _declare_bearer_scheme(app)


SCHEME = "HTTPBearer"
_METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}


def _declare_bearer_scheme(app: FastAPI) -> None:
    """OpenAPI: an HTTP Bearer scheme applied to every operation that is not public, so Swagger UI shows "Authorize"."""
    previous = app.openapi

    def openapi():
        fresh = app.openapi_schema is None
        schema = previous()
        if fresh:
            schema.setdefault("components", {}).setdefault("securitySchemes", {})[SCHEME] = {
                "type": "http", "scheme": "bearer", "bearerFormat": "JWT",
                "description": "Access token from POST /api/auth/token (paste the token only, without 'Bearer ')."}
            for path, methods in schema.get("paths", {}).items():
                for method, op in methods.items():
                    if method in _METHODS and (method.upper(), path) not in PUBLIC:
                        op["security"] = [{SCHEME: []}]
        return schema

    app.openapi = openapi

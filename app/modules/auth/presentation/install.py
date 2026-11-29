"""Wiring of authentication into an application: the middleware and the auth routers."""
from __future__ import annotations

from fastapi import FastAPI

from app.core.config import get_schema
from app.modules.auth.application.config import jwt_secret
from app.modules.auth.presentation.middleware import AuthMiddleware
from app.modules.auth.presentation.router import build_admin_router, build_auth_router


def install_auth(app: FastAPI, schema: str | None = None) -> None:
    """Fails at once (AuthConfigError) when JWT_SECRET is missing or shorter than 32 bytes."""
    jwt_secret()
    app.state.auth_schema = schema or get_schema()
    app.add_middleware(AuthMiddleware, schema=app.state.auth_schema)
    app.include_router(build_auth_router())
    app.include_router(build_admin_router())

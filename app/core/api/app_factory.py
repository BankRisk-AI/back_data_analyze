"""Shared construction of FastAPI applications: error handlers, request id, optional CORS, optional built interface."""
from __future__ import annotations

import os
import re
import time
import uuid
from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .errors import install_error_handlers
from app.core.config import get_enable_docs
from app.core.logging import configure_logging, get_logger, request_id_var


class SpaStaticFiles(StaticFiles):
    """Serves the built interface; unknown paths fall back to index.html so client-side routes survive a reload."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code == 404 and not path.startswith("api/"):
                return await super().get_response("index.html", scope)
            raise


SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
PROBLEM_REF = {"$ref": "#/components/schemas/Problem"}
logger = get_logger(__name__)


def describe_errors_as_problem_json(schema: dict) -> dict:
    """FastAPI documents its own 422 as application/json (HTTPValidationError) and our declared errors with both content types,
    but every error of this API is application/problem+json with the `Problem` schema: make the description say so."""
    from app.core.api.schemas import Problem

    components = schema.setdefault("components", {}).setdefault("schemas", {})
    components.setdefault("Problem", Problem.model_json_schema())
    for methods in schema.get("paths", {}).values():
        for op in methods.values():
            if not isinstance(op, dict):
                continue
            for status, response in op.get("responses", {}).items():
                if status.isdigit() and int(status) >= 400:
                    response["content"] = {"application/problem+json": {"schema": PROBLEM_REF}}
                    if status == "422" and "description" in response and response["description"] == "Validation Error":
                        response["description"] = "Invalid request or parameter"
    text = str(schema.get("paths", {}))
    for unused in ("HTTPValidationError", "ValidationError"):
        if f"#/components/schemas/{unused}" not in text:
            components.pop(unused, None)
    return schema


class RequestContextMiddleware:
    """Pure ASGI request id (same header, same log lines as before): `request.state.request_id`, `X-Request-ID`, and the
    request id in the logging context. Pure ASGI keeps the context variables visible to the layers below."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = dict(scope.get("headers") or []).get(b"x-request-id", b"").decode("latin-1")
        rid = incoming if SAFE_REQUEST_ID.match(incoming or "") else uuid.uuid4().hex[:12]
        scope.setdefault("state", {})["request_id"] = rid
        request_id_var.set(rid)
        method, path = scope["method"], scope["path"]
        started = time.perf_counter()
        logger.info("request started %s %s request_id=%s", method, path, rid)

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                headers = [h for h in (message.get("headers") or []) if h[0].lower() != b"x-request-id"]      # error responses already carry it
                headers.append((b"x-request-id", rid.encode("latin-1")))
                message = {**message, "headers": headers}
                logger.info("request completed %s %s status=%s duration_ms=%.2f request_id=%s",
                            method, path, message["status"], (time.perf_counter() - started) * 1000, rid)
            await send(message)

        await self.app(scope, receive, send_with_id)


def create_base_app(title: str, description: str, version: str = "0.1", cors_origins: list[str] | None = None,
                    auth_installer: Callable[[FastAPI], None] | None = None) -> FastAPI:
    """`auth_installer(app)` adds the authentication middleware and routes (core knows no module: the caller passes it).
    Middleware order, outermost first: CORS, request context, authentication."""
    configure_logging()
    docs = get_enable_docs()
    app = FastAPI(title=title, description=description, version=version,
                  docs_url="/docs" if docs else None, redoc_url="/redoc" if docs else None, openapi_url="/openapi.json" if docs else None)
    install_error_handlers(app)
    original_openapi = app.openapi

    def openapi():
        if app.openapi_schema is None:
            describe_errors_as_problem_json(original_openapi())
        return app.openapi_schema

    app.openapi = openapi
    if auth_installer:
        auth_installer(app)                                  # innermost
    app.add_middleware(RequestContextMiddleware)
    if cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_methods=["*"], allow_headers=["*"],
                           allow_credentials=True, expose_headers=["X-Request-ID"])
    return app


def mount_ui(app: FastAPI, ui_dir: str | None) -> None:
    """Must be called after every router is included (the static mount answers '/' and would hide later routes)."""
    if ui_dir and os.path.isdir(ui_dir):
        app.mount("/", SpaStaticFiles(directory=ui_dir, html=True), name="ui")

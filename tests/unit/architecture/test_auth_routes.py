"""Deny by default: every route that is not public declares require_user or require_admin; the admin routes of the role matrix
declare require_admin. Walks the real application routes (no database: the application is only built)."""

import pytest
from app.modules.auth.presentation.dependencies import (
    require_admin,
    require_user,
)
from app.modules.auth.presentation.middleware import is_public
from fastapi.routing import APIRoute

ADMIN_ONLY = {
    ("POST", "/api/ml/datasets"), ("POST", "/api/ml/experiments"), ("POST", "/api/ml/experiments/{experiment_id}/cancel"),
    ("POST", "/api/ml/models/{model_id}/champion"), ("POST", "/api/ml/models/{model_id}/archive"),
    ("DELETE", "/api/ml/models/{model_id}"), ("POST", "/api/imports"), ("POST", "/api/imports/{import_id}/load"),
    ("POST", "/api/imports/{import_id}/validation"), ("DELETE", "/api/imports/{import_id}/staging"),
    ("GET", "/api/admin/users"), ("POST", "/api/admin/users"), ("PATCH", "/api/admin/users/{user_id}"),
    ("POST", "/api/admin/users/{user_id}/password"), ("GET", "/api/admin/audit"),
}


def _iter_routes(routes):
    for r in routes:
        if hasattr(r, "original_router"):
            yield from _iter_routes(r.original_router.routes)
        elif isinstance(r, APIRoute):
            yield r


def _calls(dependant):
    for d in dependant.dependencies:
        yield d.call
        yield from _calls(d)


@pytest.fixture(scope="module")
def routes():
    from app.main import create_app
    return list(_iter_routes(create_app().routes))


def test_the_walk_sees_the_whole_api(routes):
    assert len({(m, r.path) for r in routes for m in r.methods if m != "HEAD"}) >= 55


def test_every_non_public_route_declares_require_user_or_require_admin(routes):
    missing = []
    for r in routes:
        for method in r.methods - {"HEAD"}:
            if is_public(method, r.path):
                continue
            calls = set(_calls(r.dependant))
            if require_user not in calls and require_admin not in calls:
                missing.append(f"{method} {r.path}")
    assert not missing, f"routes without authorisation: {missing}"


def test_the_role_matrix_routes_require_admin(routes):
    found = {}
    for r in routes:
        for method in r.methods - {"HEAD"}:
            found[(method, r.path)] = require_admin in set(_calls(r.dependant))
    assert set(ADMIN_ONLY) <= set(found), set(ADMIN_ONLY) - set(found)
    assert all(found[k] for k in ADMIN_ONLY), [k for k in ADMIN_ONLY if not found[k]]


def test_reads_and_compare_only_need_a_user(routes):
    for r in routes:
        for method in r.methods - {"HEAD"}:
            key = (method, r.path)
            if key in ADMIN_ONLY or is_public(method, r.path) or r.path.startswith("/api/auth"):
                continue
            assert require_admin not in set(_calls(r.dependant)), f"{key} should be open to any logged-in user"


def test_the_application_refuses_to_start_without_a_valid_secret(monkeypatch):
    from app.main import create_app
    from app.modules.auth.domain.exceptions import AuthConfigError
    monkeypatch.setenv("JWT_SECRET", "short")
    with pytest.raises(AuthConfigError):
        create_app()

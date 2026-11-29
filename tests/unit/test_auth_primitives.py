"""STAGE-6: password policy and lockout rules, JWT validation (no database)."""
import base64
import json
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from app.modules.auth.application import passwords, tokens
from app.modules.auth.application.config import (
    jwt_secret,
    override_settings,
    reset_settings,
)
from app.modules.auth.domain.exceptions import (
    AuthConfigError,
    TokenExpired,
    TokenInvalid,
    WeakPassword,
)
from app.modules.auth.domain.rules import (
    after_failed_login,
    is_locked,
    password_problems,
)
from app.modules.auth.presentation.middleware import is_public

USER = {"user_id": 7, "username": "alice", "role": "user", "token_version": 3}
SID = "5c1f1d0e-3b6a-4a8e-9a53-0f5f2d3c9a11"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def cheap_argon2():
    override_settings(argon2_memory_kib=8, argon2_time_cost=1, argon2_parallelism=1)
    yield
    reset_settings()


# ---- passwords ------------------------------------------------------------------------------------------------------
def test_password_policy_minimum_length_and_obvious_choices():
    assert password_problems("short", "alice")
    assert not password_problems("correct-horse-battery", "alice")
    assert "must differ from the username" in password_problems("alicealicealice", "AliceAliceAlice")
    assert "too common" in password_problems("password1234", "bob")
    with pytest.raises(WeakPassword):
        passwords.check_policy("tooshort", "alice")


def test_argon2id_hash_verify_and_wrong_password():
    h = passwords.hash_password("correct-horse-battery")
    assert h.startswith("$argon2id$") and "correct-horse" not in h
    assert passwords.verify_password(h, "correct-horse-battery") is True
    assert passwords.verify_password(h, "wrong-horse-battery") is False
    assert passwords.verify_password("not-a-hash", "x") is False


def test_lockout_after_five_failures_for_fifteen_minutes():
    failed, locked = 0, None
    for i in range(4):
        failed, locked = after_failed_login(failed, NOW, 5, 15)
        assert locked is None and failed == i + 1
    failed, locked = after_failed_login(failed, NOW, 5, 15)
    assert locked == NOW + timedelta(minutes=15) and failed == 0
    assert is_locked(locked, NOW + timedelta(minutes=14)) and not is_locked(locked, NOW + timedelta(minutes=15, seconds=1))


# ---- JWT ------------------------------------------------------------------------------------------------------------
def _claims(**over):
    base = {"sub": "7", "role": "user", "ver": 3, "jti": "j1", "iat": NOW, "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "iss": "eba-analyst", "aud": "eba-analyst-api", "typ": "access", "sid": SID}
    return {**base, **over}


def _sign(claims, algorithm="HS256", key=None):
    return jwt.encode(claims, key or jwt_secret(), algorithm=algorithm)


def test_a_valid_access_token_decodes_with_every_claim():
    issued = tokens.issue_access(USER, SID, datetime.now(timezone.utc))
    claims = tokens.decode(issued.token, "access")
    assert claims["sub"] == "7" and claims["ver"] == 3 and claims["sid"] == SID and claims["jti"] == issued.jti
    assert claims["iss"] == "eba-analyst" and claims["aud"] == "eba-analyst-api" and claims["typ"] == "access"


def test_expired_token_is_token_expired():
    issued = tokens.issue_access(USER, SID, datetime.now(timezone.utc) - timedelta(minutes=16))
    with pytest.raises(TokenExpired):
        tokens.decode(issued.token, "access")
    tokens.decode(issued.token, "access", verify_exp=False)             # logout may read the session of an expired token


def test_bad_signature_is_rejected():
    token = _sign(_claims(), key=b"another-secret-that-is-at-least-32-bytes-long!!")
    with pytest.raises(TokenInvalid):
        tokens.decode(token, "access")


def test_alg_none_and_other_algorithms_are_rejected():
    header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(json.dumps({**_claims(), "iat": 1, "exp": 4102444800}).encode()).rstrip(b"=").decode()
    with pytest.raises(TokenInvalid):
        tokens.decode(f"{header}.{payload}.", "access")
    for algorithm in ("HS384", "HS512"):
        with pytest.raises(TokenInvalid):
            tokens.decode(_sign(_claims(), algorithm=algorithm), "access")


@pytest.mark.parametrize("claim,value", [("iss", "someone-else"), ("aud", "another-api")])
def test_wrong_issuer_or_audience_is_rejected(claim, value):
    with pytest.raises(TokenInvalid):
        tokens.decode(_sign(_claims(**{claim: value})), "access")


@pytest.mark.parametrize("missing", ["sub", "ver", "jti", "iat", "exp", "iss", "aud", "sid", "typ"])
def test_every_claim_is_required(missing):
    claims = _claims()
    del claims[missing]
    with pytest.raises(TokenInvalid):
        tokens.decode(_sign(claims), "access")


def test_a_refresh_token_is_not_an_access_token():
    refresh = tokens.issue_refresh(USER, SID, datetime.now(timezone.utc))
    with pytest.raises(TokenInvalid):
        tokens.decode(refresh.token, "access")


def test_secret_must_be_32_bytes(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "too-short")
    with pytest.raises(AuthConfigError):
        jwt_secret()
    monkeypatch.delenv("JWT_SECRET")
    with pytest.raises(AuthConfigError):
        jwt_secret()


def test_csrf_token_is_bound_to_the_session():
    assert tokens.csrf_valid(SID, tokens.csrf_token(SID))
    assert not tokens.csrf_valid(SID, tokens.csrf_token("other-session")) and not tokens.csrf_valid(SID, None)


# ---- public paths ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("method,path,public", [
    ("POST", "/api/auth/login", True), ("POST", "/api/auth/token", True), ("POST", "/api/auth/refresh", True),
    ("POST", "/api/auth/token/refresh", False), ("POST", "/api/auth/logout", True), ("GET", "/api/health", True),
    ("GET", "/api/health/details", False), ("GET", "/api/meta", False), ("GET", "/api/auth/me", False),
    ("GET", "/api/public/banks", False), ("GET", "/api/does-not-exist", False), ("GET", "/api", False),
    ("GET", "/docs", False), ("GET", "/redoc", False), ("GET", "/openapi.json", False),
    ("GET", "/", True), ("GET", "/assets/app.js", True), ("GET", "/imports/3", True),
])
def test_public_paths(method, path, public, monkeypatch):
    monkeypatch.delenv("EBA_ENABLE_DOCS", raising=False)      # the docs pages are public only in development, whatever .env says
    monkeypatch.delenv("EBA_ENV", raising=False)
    assert is_public(method, path) is public

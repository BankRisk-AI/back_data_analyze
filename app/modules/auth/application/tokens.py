"""JWT (PyJWT, HS256 only), refresh-token hashing and the CSRF token."""
from __future__ import annotations

import base64
import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.modules.auth.application.config import (
    AuthSettings,
    get_settings,
    jwt_secret,
)
from app.modules.auth.domain.exceptions import TokenExpired, TokenInvalid

ALGORITHM = "HS256"
REQUIRED = ["sub", "role", "ver", "jti", "iat", "exp", "iss", "aud", "typ", "sid"]


@dataclass(frozen=True)
class Issued:
    token: str
    jti: str
    expires_at: datetime


def _encode(user: dict, typ: str, ttl: timedelta, session: str, now: datetime, s: AuthSettings) -> Issued:
    import jwt
    jti = str(uuid.uuid4())
    exp = now + ttl
    claims = {"sub": str(user["user_id"]), "role": user["role"], "ver": user["token_version"], "jti": jti, "iat": now, "exp": exp,
              "iss": s.issuer, "aud": s.audience, "typ": typ, "sid": session}
    return Issued(jwt.encode(claims, jwt_secret(), algorithm=ALGORITHM), jti, exp)


def issue_access(user: dict, session: str, now: datetime | None = None) -> Issued:
    s = get_settings()
    return _encode(user, "access", timedelta(minutes=s.access_ttl_minutes), session, now or datetime.now(timezone.utc), s)


def issue_refresh(user: dict, session: str, now: datetime | None = None) -> Issued:
    s = get_settings()
    return _encode(user, "refresh", timedelta(hours=s.refresh_ttl_hours), session, now or datetime.now(timezone.utc), s)


def decode(token: str, typ: str, verify_exp: bool = True) -> dict:
    """Verified claims. Only HS256 is accepted (algorithms whitelist, no algorithm is taken from the header), every claim is
    required, issuer and audience are checked. Raises TokenExpired or TokenInvalid."""
    import jwt
    s = get_settings()
    try:
        claims = jwt.decode(token, jwt_secret(), algorithms=[ALGORITHM], audience=s.audience, issuer=s.issuer,
                            options={"require": REQUIRED, "verify_signature": True, "verify_exp": verify_exp, "verify_aud": True, "verify_iss": True})
    except jwt.ExpiredSignatureError:
        raise TokenExpired() from None
    except jwt.PyJWTError:
        raise TokenInvalid() from None
    if claims.get("typ") != typ or not isinstance(claims.get("ver"), int):
        raise TokenInvalid()
    try:
        int(claims["sub"])
        uuid.UUID(claims["sid"])
    except (ValueError, TypeError):
        raise TokenInvalid() from None
    return claims


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(session: str) -> str:
    """Bound to the login session (the refresh-token family): HMAC-SHA256(JWT_SECRET, 'csrf:' + sid)."""
    digest = hmac.new(jwt_secret(), f"csrf:{session}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def csrf_valid(session: str, presented: str | None) -> bool:
    return bool(presented) and hmac.compare_digest(csrf_token(session), presented)

from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(max_length=128)
    password: str = Field(max_length=256)


class RefreshBody(BaseModel):
    refresh_token: str


class LogoutBody(BaseModel):
    refresh_token: str | None = None


class UserOut(BaseModel):
    user_id: int
    username: str
    role: str


class SessionOut(BaseModel):
    """Cookie login: the tokens are in HttpOnly cookies; `csrf_token` goes into the X-CSRF-Token header of every POST/PUT/PATCH/DELETE."""
    user: UserOut
    csrf_token: str
    access_expires_in: int = Field(description="seconds until the access token expires")


class TokenPair(BaseModel):
    token_type: str = "Bearer"
    access_token: str
    refresh_token: str
    expires_in: int
    user: UserOut


class Me(UserOut):
    csrf_token: str | None = Field(None, description="same value as the eba_csrf cookie (cookie sessions)")


class ManagedUser(BaseModel):
    user_id: int
    username: str
    role: str
    is_active: bool
    locked: bool
    last_login_at: str | None = None
    created_at: str | None = None


class NewUser(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    role: str = "user"


class UserChange(BaseModel):
    role: str | None = None
    is_active: bool | None = None


class PasswordReset(BaseModel):
    new_password: str = Field(max_length=256)


class AuditRow(BaseModel):
    audit_id: int
    user_id: int | None
    request_id: str | None
    action: str
    entity: str | None
    entity_id: str | None
    detail: dict | None
    outcome: str
    at: str

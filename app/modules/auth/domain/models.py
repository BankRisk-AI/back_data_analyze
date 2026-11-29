"""The authenticated user and the roles."""
from __future__ import annotations

from dataclasses import dataclass

ROLE_USER = "user"
ROLE_ADMIN = "admin"
ROLES = (ROLE_USER, ROLE_ADMIN)


@dataclass(frozen=True)
class AuthUser:
    """Set on `request.state.user` by the middleware. The role is the one in the database, never the one in the token."""
    id: int
    username: str
    role: str
    jti: str
    session: str | None = None      # id of the refresh-token family (the login session)

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

"""The only interface of the auth module for other modules and the composition roots."""
from __future__ import annotations

from app.modules.auth.application.authorship import mark_job_author
from app.modules.auth.application.config import (
    AuthSettings,
    get_settings,
    jwt_secret,
)
from app.modules.auth.application.users import create_user as _create_user
from app.modules.auth.domain.exceptions import (
    AuthConfigError,
    Forbidden,
    ProtectedResource,
    TrainingInProgress,
    Unauthorized,
)
from app.modules.auth.domain.models import ROLE_ADMIN, ROLE_USER, AuthUser
from app.modules.auth.presentation.dependencies import (
    audited,
    require_admin,
    require_user,
)
from app.modules.auth.presentation.install import install_auth


def bootstrap_admin(schema: str, username: str, password: str) -> dict:
    """First admin (python -m app create-admin). Audited with user_id NULL and detail {"bootstrap": true}."""
    return _create_user(schema, None, username, password, ROLE_ADMIN, bootstrap=True)


__all__ = ["AuthConfigError", "AuthSettings", "AuthUser", "Forbidden", "ProtectedResource", "ROLE_ADMIN", "ROLE_USER", "TrainingInProgress",
           "Unauthorized", "audited", "bootstrap_admin", "mark_job_author", "get_settings", "install_auth", "jwt_secret", "require_admin", "require_user"]

from app.core.module import ModuleSpec
from app.modules.auth.presentation.router import TAG

# The auth routers are installed with the middleware (install_auth) by every application, so the spec has no router_factory.
SPEC = ModuleSpec(
    name="auth",
    description="JWT authentication, two roles (user, admin), user management and the audit trail.",
    tags=[{"name": TAG, "description": "Login, refresh, logout and the current user."},
          {"name": "admin", "description": "User management and audit log (admin only)."}],
)

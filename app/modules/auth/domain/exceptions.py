"""Refusals of the auth module. `kind` is the problem type the UI maps (see docs/design/ui_auth_contract.md)."""
from app.core.exceptions import AppError


class Unauthorized(AppError):
    kind, status, title = "unauthorized", 401, "Authentication required"


class InvalidCredentials(AppError):
    kind, status, title = "invalid-credentials", 401, "Invalid username or password"


class TokenExpired(AppError):
    kind, status, title = "token-expired", 401, "Access token expired"


class TokenInvalid(AppError):
    kind, status, title = "token-invalid", 401, "Invalid token"


class TokenRevoked(AppError):
    kind, status, title = "token-revoked", 401, "Token revoked or user disabled"


class Forbidden(AppError):
    kind, status, title = "forbidden", 403, "Not allowed for this role"


class CsrfFailed(AppError):
    kind, status, title = "csrf-failed", 403, "CSRF check failed"


class WeakPassword(AppError):
    kind, status, title = "weak-password", 422, "Password does not meet the policy"


class UserExists(AppError):
    kind, status, title = "user-exists", 409, "Username already exists"


class LastAdmin(AppError):
    kind, status, title = "last-admin", 409, "The last active admin cannot be demoted or disabled"


class TrainingInProgress(AppError):
    kind, status, title = "training-in-progress", 409, "A training job is already queued or running"


class ProtectedResource(AppError):
    kind, status, title = "protected-resource", 403, "This resource is protected and cannot be deleted"


class AuthConfigError(RuntimeError):
    """JWT_SECRET missing or too short: the application refuses to start."""

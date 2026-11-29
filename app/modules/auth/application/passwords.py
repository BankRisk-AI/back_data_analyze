"""Password hashing with argon2id (argon2-cffi). The hash never leaves this module and is never logged."""
from __future__ import annotations

from functools import lru_cache

from app.modules.auth.application.config import AuthSettings, get_settings
from app.modules.auth.domain.exceptions import WeakPassword
from app.modules.auth.domain.rules import password_problems


@lru_cache(maxsize=4)
def _hasher(memory_kib: int, time_cost: int, parallelism: int):
    from argon2 import PasswordHasher, Type
    return PasswordHasher(time_cost=time_cost, memory_cost=memory_kib, parallelism=parallelism, type=Type.ID)


def _ph(settings: AuthSettings | None = None):
    s = settings or get_settings()
    return _hasher(s.argon2_memory_kib, s.argon2_time_cost, s.argon2_parallelism)


def check_policy(password: str, username: str) -> None:
    s = get_settings()
    problems = password_problems(password, username, s.min_length, s.max_length)
    if problems:
        raise WeakPassword("password: " + "; ".join(problems))


def hash_password(password: str) -> str:
    return _ph().hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    from argon2.exceptions import InvalidHashError, VerificationError
    try:
        return _ph().verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _ph().check_needs_rehash(stored_hash)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return _ph().hash("dummy-password-for-timing")


def burn_time() -> None:
    """Unknown or locked user: spend the same time as a real verification (no user enumeration by timing)."""
    verify_password(_dummy_hash(), "not-the-password")

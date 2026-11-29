"""Password policy and lockout arithmetic (pure functions)."""
from __future__ import annotations

from datetime import datetime, timedelta

COMMON_PASSWORDS = frozenset({
    "password1234", "123456789012", "qwertyuiop12", "administrator", "letmein12345", "welcome12345", "passwordpassword",
    "changeme1234", "iloveyou1234", "abcdefghijkl", "111111111111", "000000000000",
})


def password_problems(password: str, username: str, min_length: int = 12, max_length: int = 128) -> list[str]:
    problems = []
    if len(password) < min_length:
        problems.append(f"at least {min_length} characters")
    if len(password) > max_length:
        problems.append(f"at most {max_length} characters")
    if username and password.lower() == username.lower():
        problems.append("must differ from the username")
    if password.lower() in COMMON_PASSWORDS:
        problems.append("too common")
    return problems


def is_locked(locked_until: datetime | None, now: datetime) -> bool:
    return locked_until is not None and locked_until > now


def after_failed_login(failed: int, now: datetime, max_failed: int, minutes: int) -> tuple[int, datetime | None]:
    """New failure count and lock time: at `max_failed` failures the account is locked and the counter restarts."""
    failed += 1
    if failed >= max_failed:
        return 0, now + timedelta(minutes=minutes)
    return failed, None

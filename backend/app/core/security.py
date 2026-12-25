"""Password hashing and JWT helpers for Krikbuzz Live authentication."""

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.config import get_settings


class AuthConfigError(RuntimeError):
    """Raised when required authentication configuration (e.g. JWT_SECRET_KEY) is missing."""


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using bcrypt with a random salt."""
    password_bytes = plain_password.encode("utf-8")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def _get_signing_key() -> tuple[str, str]:
    settings = get_settings()
    if not settings.jwt_secret_key or len(settings.jwt_secret_key) < 16:
        raise AuthConfigError(
            "JWT_SECRET_KEY must be set in the environment and be at least 16 characters long."
        )
    return settings.jwt_secret_key, settings.jwt_algorithm


def create_access_token(user_id: int, role: str, email: str) -> str:
    """Create a signed JWT bearer token for an authenticated user."""
    secret_key, algorithm = _get_signing_key()
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed JWT bearer token."""
    secret_key, algorithm = _get_signing_key()
    return jwt.decode(token, secret_key, algorithms=[algorithm])

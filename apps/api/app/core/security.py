
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import get_settings
from app.core.exceptions import ValidationError


def create_access_token(user_id: uuid.UUID) -> str:
    """
    Create a short-lived JWT access token for an authenticated user.
    """
    settings = get_settings()

    if not settings.JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured")

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid.uuid4()),
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """
    Verify a JWT access token and return its claims.
    """
    settings = get_settings()

    if not settings.JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured")

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={
                "require": ["sub", "type", "iat", "exp", "jti"],
            },
        )

        if payload.get("type") != "access":
            raise InvalidTokenError("Invalid token type")

        # Ensure the subject contains a valid UUID.
        uuid.UUID(payload["sub"])

        return payload

    except (InvalidTokenError, ValueError, KeyError) as exc:
        raise ValidationError("Invalid or expired access token") from exc

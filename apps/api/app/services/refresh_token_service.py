
import hashlib
import secrets
import uuid

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.refresh_token import RefreshToken
from app.models.user import User


def generate_refresh_token() -> str:
    """Generate a cryptographically secure opaque refresh token."""
    return secrets.token_urlsafe(64)


def hash_refresh_token(token: str) -> str:
    """Hash a refresh token before storing it in the database."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_refresh_token(
    db: AsyncSession,
    user: User,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> str:
    """Create a refresh token and persist only its hash."""

    settings = get_settings()

    raw_token = generate_refresh_token()

    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    token_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_token),
        family_id=family_id or uuid.uuid4(),
        expires_at=expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    db.add(token_record)
    await db.flush()

    return raw_token


async def rotate_refresh_token(
    db: AsyncSession,
    raw_token: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[str, User]:
    """Validate and rotate a refresh token.

    Caller must commit the transaction after this function succeeds.
    """

    token_hash = hash_refresh_token(raw_token)

    result = await db.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )

    old_token = result.scalar_one_or_none()

    if old_token is None:
        raise ValueError("Invalid refresh token")

    now = datetime.now(timezone.utc)

    # Reuse detection: a revoked token that has already been replaced
    # indicates possible token theft.
    if old_token.revoked_at is not None:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == old_token.family_id)
            .values(revoked_at=now)
        )
        raise ValueError("Refresh token reuse detected")

    if old_token.expires_at <= now:
        raise ValueError("Refresh token expired")

    user_result = await db.execute(
        select(User).where(User.id == old_token.user_id)
    )
    user = user_result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise ValueError("User account is unavailable")

    new_raw_token = await create_refresh_token(
        db=db,
        user=user,
        family_id=old_token.family_id,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    new_hash = hash_refresh_token(new_raw_token)

    new_result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == new_hash
        )
    )
    new_record = new_result.scalar_one()

    old_token.revoked_at = now
    old_token.replaced_by_id = new_record.id

    await db.flush()

    return new_raw_token, user


async def revoke_refresh_token(
    db: AsyncSession,
    raw_token: str,
) -> bool:
    """Revoke a refresh token and invalidate its token family."""

    token_hash = hash_refresh_token(raw_token)

    result = await db.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )

    token_record = result.scalar_one_or_none()

    if token_record is None:
        return False

    now = datetime.now(timezone.utc)

    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == token_record.family_id)
        .where(RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )

    await db.flush()

    return True

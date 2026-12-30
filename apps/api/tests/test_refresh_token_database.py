
import pytest
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.user import User
from app.models.refresh_token import RefreshToken
from app.services.refresh_token_service import (
    create_refresh_token,
    hash_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)


@pytest.mark.asyncio
async def test_refresh_token_is_stored_as_hash(db_session):
    # Create a test user.
    user = User(
        email="refresh-test@example.com",
        full_name="Refresh Test User",
        is_active=True,
    )

    db_session.add(user)
    await db_session.flush()

    # Generate and store a refresh token.
    raw_token = await create_refresh_token(
        db=db_session,
        user=user,
        user_agent="pytest",
        ip_address="127.0.0.1",
    )

    await db_session.commit()

    # Retrieve the token record using its hash.
    result = await db_session.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(raw_token)
        )
    )

    stored_token = result.scalar_one()

    # Verify database security properties.
    assert stored_token.token_hash != raw_token
    assert stored_token.token_hash == hash_refresh_token(raw_token)
    assert stored_token.user_id == user.id
    assert stored_token.revoked_at is None
    assert stored_token.expires_at is not None
    assert stored_token.user_agent == "pytest"

@pytest.mark.asyncio
async def test_refresh_token_rotation(db_session):
    user = User(
        email="rotation-test@example.com",
        full_name="Rotation Test User",
        is_active=True,
    )

    db_session.add(user)
    await db_session.flush()

    # Create the original refresh token.
    original_token = await create_refresh_token(
        db=db_session,
        user=user,
    )

    await db_session.commit()

    original_hash = hash_refresh_token(original_token)

    # Rotate the original token.
    new_token, returned_user = await rotate_refresh_token(
        db=db_session,
        raw_token=original_token,
        user_agent="pytest",
    )

    await db_session.commit()

    # Retrieve both token records.
    result = await db_session.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == original_hash
        )
    )
    old_record = result.scalar_one()

    result = await db_session.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(new_token)
        )
    )
    new_record = result.scalar_one()

    # Verify rotation.
    assert returned_user.id == user.id
    assert old_record.revoked_at is not None
    assert old_record.replaced_by_id == new_record.id
    assert new_record.revoked_at is None
    assert new_record.family_id == old_record.family_id
    assert new_token != original_token


@pytest.mark.asyncio
async def test_expired_refresh_token_is_rejected(db_session):
    user = User(
        email="expired-test@example.com",
        full_name="Expired Test User",
        is_active=True,
    )

    db_session.add(user)
    await db_session.flush()

    raw_token = await create_refresh_token(
        db=db_session,
        user=user,
    )

    result = await db_session.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(raw_token)
        )
    )

    record = result.scalar_one()

    # Simulate an expired token.
    record.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db_session.commit()

    with pytest.raises(ValueError, match="expired"):
        await rotate_refresh_token(
            db=db_session,
            raw_token=raw_token,
        )


@pytest.mark.asyncio
async def test_refresh_token_reuse_revokes_family(db_session):
    user = User(
        email="reuse-test@example.com",
        full_name="Reuse Test User",
        is_active=True,
    )

    db_session.add(user)
    await db_session.flush()

    original_token = await create_refresh_token(
        db=db_session,
        user=user,
    )

    await db_session.commit()

    # First use: rotate successfully.
    replacement_token, _ = await rotate_refresh_token(
        db=db_session,
        raw_token=original_token,
    )

    await db_session.commit()

    # Second use of the original token: should trigger reuse detection.
    with pytest.raises(ValueError, match="reuse detected"):
        await rotate_refresh_token(
            db=db_session,
            raw_token=original_token,
        )

    # Commit the family revocation before checking it.
    await db_session.commit()

    result = await db_session.execute(
        select(RefreshToken).where(
            RefreshToken.family_id == (
                select(RefreshToken.family_id)
                .where(
                    RefreshToken.token_hash == hash_refresh_token(original_token)
                )
                .scalar_subquery()
            )
        )
    )

    family_records = result.scalars().all()

    assert len(family_records) == 2
    assert all(record.revoked_at is not None for record in family_records)


@pytest.mark.asyncio
async def test_logout_revokes_entire_token_family(db_session):
    user = User(
        email="logout-test@example.com",
        full_name="Logout Test User",
        is_active=True,
    )

    db_session.add(user)
    await db_session.flush()

    # Create the initial token.
    original_token = await create_refresh_token(
        db=db_session,
        user=user,
    )

    await db_session.commit()

    # Rotate it once.
    replacement_token, _ = await rotate_refresh_token(
        db=db_session,
        raw_token=original_token,
    )

    await db_session.commit()

    # Logout using the replacement token.
    revoked = await revoke_refresh_token(
        db=db_session,
        raw_token=replacement_token,
    )

    await db_session.commit()

    assert revoked is True

    # Check every token belonging to this family.
    result = await db_session.execute(
        select(RefreshToken).where(
            RefreshToken.family_id == (
                select(RefreshToken.family_id)
                .where(
                    RefreshToken.token_hash
                    == hash_refresh_token(original_token)
                )
                .scalar_subquery()
            )
        )
    )

    family_records = result.scalars().all()

    assert len(family_records) == 2
    assert all(record.revoked_at is not None for record in family_records)

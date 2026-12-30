from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.encryption import decrypt_value, encrypt_value
from app.models.oauth_credential import OAuthCredential


class YouTubeTokenError(Exception):
    pass


async def refresh_youtube_access_token(
    db: AsyncSession,
    credential: OAuthCredential,
) -> str:
    settings = get_settings()

    if not credential.refresh_token_encrypted:
        raise YouTubeTokenError(
            "No refresh token available. Reconnect the YouTube channel."
        )

    refresh_token = decrypt_value(
        credential.refresh_token_encrypted
    )

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )

    if response.status_code != 200:
        raise YouTubeTokenError(
            "Google could not refresh the YouTube access token."
        )

    token_data = response.json()
    new_access_token = token_data.get("access_token")

    if not new_access_token:
        raise YouTubeTokenError(
            "Google did not return a new access token."
        )

    credential.access_token_encrypted = encrypt_value(
        new_access_token
    )

    if token_data.get("refresh_token"):
        credential.refresh_token_encrypted = encrypt_value(
            token_data["refresh_token"]
        )

    expires_in = int(token_data.get("expires_in", 3600))

    credential.expires_at = (
        datetime.now(timezone.utc)
        + timedelta(seconds=expires_in)
    )

    await db.flush()

    return new_access_token


async def get_valid_youtube_access_token(
    db: AsyncSession,
    credential: OAuthCredential,
) -> str:
    now = datetime.now(timezone.utc)

    if (
        credential.expires_at
        and credential.expires_at > now + timedelta(minutes=5)
    ):
        return decrypt_value(
            credential.access_token_encrypted
        )

    return await refresh_youtube_access_token(db, credential)

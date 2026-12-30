import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.youtube.client import YouTubeClient
from app.models.channel import Channel
from app.models.oauth_credential import OAuthCredential


async def sync_youtube_channel(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    channel_id: uuid.UUID,
) -> Channel:
    result = await db.execute(
        select(Channel).where(
            Channel.id == channel_id,
            Channel.workspace_id == workspace_id,
        )
    )

    channel = result.scalar_one_or_none()

    if channel is None:
        raise ValueError("YouTube channel not found.")

    credential_result = await db.execute(
        select(OAuthCredential).where(
            OAuthCredential.workspace_id == workspace_id,
            OAuthCredential.channel_id == channel.id,
            OAuthCredential.provider == "youtube",
        )
    )

    credential = credential_result.scalar_one_or_none()

    if credential is None:
        raise ValueError("YouTube credentials not found.")

    client = YouTubeClient(db, credential)
    youtube_channel = await client.get_my_channel()

    snippet = youtube_channel["snippet"]

    thumbnails = snippet.get("thumbnails", {})
    thumbnail = (
        thumbnails.get("high")
        or thumbnails.get("medium")
        or thumbnails.get("default")
        or {}
    )

    if youtube_channel["id"] != channel.youtube_channel_id:
        raise ValueError(
            "The authenticated YouTube account does not match this channel."
        )

    channel.title = snippet["title"]
    channel.custom_url = snippet.get("customUrl")
    channel.thumbnail_url = thumbnail.get("url")
    channel.is_active = True

    await db.flush()

    return channel

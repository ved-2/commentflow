import re
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.youtube.client import YouTubeClient
from app.models.channel import Channel
from app.models.oauth_credential import OAuthCredential
from app.models.video import Video


def parse_youtube_datetime(value: str | None) -> datetime | None:
    """Convert YouTube ISO 8601 timestamps into Python datetimes."""

    if not value:
        return None

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_youtube_duration(value: str | None) -> int | None:
    """
    Convert YouTube ISO 8601 duration into seconds.

    Example: PT1H2M30S becomes 3750 seconds.
    """

    if not value:
        return None

    pattern = (
        r"P(?:(\d+)D)?"
        r"(?:T(?:(\d+)H)?(?:(\d+)M)?"
        r"(?:(\d+(?:\.\d+)?)S)?)?"
    )

    match = re.fullmatch(pattern, value)

    if not match:
        return None

    days, hours, minutes, seconds = match.groups()

    total_seconds = (
        int(days or 0) * 86400
        + int(hours or 0) * 3600
        + int(minutes or 0) * 60
        + int(float(seconds or 0))
    )

    return total_seconds


async def sync_channel_videos(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    channel_id: uuid.UUID,
    max_results: int = 50,
) -> dict:
    """
    Synchronize YouTube videos into the CommentFlow database.

    Existing videos are updated.
    New videos are inserted.
    The caller is responsible for committing the transaction.
    """

    if not 1 <= max_results <= 500:
        raise ValueError("max_results must be between 1 and 500.")

    channel_result = await db.execute(
        select(Channel).where(
            Channel.id == channel_id,
            Channel.workspace_id == workspace_id,
        )
    )

    channel = channel_result.scalar_one_or_none()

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

    youtube = YouTubeClient(db, credential)

    playlist_id = await youtube.get_uploads_playlist_id()

    playlist_videos = await youtube.get_playlist_videos(
        playlist_id=playlist_id,
        max_results=max_results,
    )

    video_ids = list(
        dict.fromkeys(
            item["video_id"]
            for item in playlist_videos
            if item.get("video_id")
        )
    )

    if not video_ids:
        return {
            "channel_id": str(channel.id),
            "total_fetched": 0,
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "message": "No videos found in the uploads playlist.",
        }

    youtube_videos = []

    for start in range(0, len(video_ids), 50):
        batch = video_ids[start:start + 50]
        batch_results = await youtube.get_videos(batch)
        youtube_videos.extend(batch_results)

    fetched_by_id = {
        item["id"]: item
        for item in youtube_videos
        if item.get("id")
    }

    existing_result = await db.execute(
        select(Video).where(
            Video.workspace_id == workspace_id,
            Video.channel_id == channel.id,
            Video.youtube_video_id.in_(video_ids),
        )
    )

    existing_videos = {
        video.youtube_video_id: video
        for video in existing_result.scalars().all()
    }

    created = 0
    updated = 0

    for video_id in video_ids:
        youtube_video = fetched_by_id.get(video_id)

        if youtube_video is None:
            continue

        snippet = youtube_video.get("snippet", {})
        content_details = youtube_video.get(
            "contentDetails", {}
        )

        thumbnails = snippet.get("thumbnails", {})

        thumbnail_url = (
            thumbnails.get("high", {}).get("url")
            or thumbnails.get("medium", {}).get("url")
            or thumbnails.get("default", {}).get("url")
        )

        published_at = parse_youtube_datetime(
            snippet.get("publishedAt")
        )

        duration_seconds = parse_youtube_duration(
            content_details.get("duration")
        )

        video = existing_videos.get(video_id)

        if video is None:
            video = Video(
                workspace_id=workspace_id,
                channel_id=channel.id,
                youtube_video_id=video_id,
                title=snippet.get("title") or "Untitled video",
                description=snippet.get("description"),
                thumbnail_url=thumbnail_url,
                published_at=published_at,
                duration_seconds=duration_seconds,
            )

            db.add(video)
            created += 1

        else:
            video.title = snippet.get("title") or "Untitled video"
            video.description = snippet.get("description")
            video.thumbnail_url = thumbnail_url
            video.published_at = published_at
            video.duration_seconds = duration_seconds

            updated += 1

    await db.flush()

    return {
        "channel_id": str(channel.id),
        "total_fetched": len(video_ids),
        "created": created,
        "updated": updated,
        "skipped": len(video_ids) - len(fetched_by_id),
        "message": "YouTube videos synchronized successfully.",
    }

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.youtube.client import YouTubeClient
from app.models.channel import Channel
from app.models.comment import Comment
from app.models.oauth_credential import OAuthCredential
from app.models.video import Video


def parse_youtube_comment_datetime(
    value: str | None,
) -> datetime | None:
    """Convert YouTube timestamps into Python datetimes."""
    if not value:
        return None

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError:
        return None


async def sync_video_comments(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    video_id: uuid.UUID,
    max_results: int = 100,
) -> dict:
    """
    Fetch top-level YouTube comments and store them in PostgreSQL.

    Uses PostgreSQL ON CONFLICT DO NOTHING to prevent duplicates,
    including when two sync operations overlap.

    The caller is responsible for committing the transaction.
    """

    if not 1 <= max_results <= 500:
        raise ValueError("max_results must be between 1 and 500.")

    video_result = await db.execute(
        select(Video).where(
            Video.id == video_id,
            Video.workspace_id == workspace_id,
        )
    )

    video = video_result.scalar_one_or_none()

    if video is None:
        raise ValueError("Video not found.")

    channel_result = await db.execute(
        select(Channel).where(
            Channel.id == video.channel_id,
            Channel.workspace_id == workspace_id,
        )
    )

    channel = channel_result.scalar_one_or_none()

    if channel is None:
        raise ValueError("YouTube channel not found.")

    if not channel.is_active:
        raise ValueError("YouTube channel is inactive.")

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

    youtube_comments = await youtube.get_video_comments(
        video_id=video.youtube_video_id,
        max_results=max_results,
    )

    if not youtube_comments:
        return {
            "video_id": str(video.id),
            "total_fetched": 0,
            "created": 0,
            "skipped": 0,
            "message": "No comments found for this video.",
        }

    rows = []
    invalid = 0

    for item in youtube_comments:
        thread_snippet = item.get("snippet") or {}
        top_comment = thread_snippet.get("topLevelComment") or {}

        youtube_comment_id = top_comment.get("id")
        comment_snippet = top_comment.get("snippet") or {}

        author_name = comment_snippet.get("authorDisplayName")
        comment_text = (
            comment_snippet.get("textDisplay")
            or comment_snippet.get("textOriginal")
        )

        if not youtube_comment_id or not comment_text:
            invalid += 1
            continue

        author_channel = comment_snippet.get("authorChannelId") or {}
        author_channel_id = (
            author_channel.get("value")
            if isinstance(author_channel, dict)
            else None
        )

        rows.append(
            {
                "workspace_id": workspace_id,
                "video_id": video.id,
                "youtube_comment_id": youtube_comment_id,
                "author_channel_id": author_channel_id,
                "author_name": author_name or "Unknown",
                "text": comment_text,
                "published_at": parse_youtube_comment_datetime(
                    comment_snippet.get("publishedAt")
                ),
                "processing_status": "received",
            }
        )

    if not rows:
        return {
            "video_id": str(video.id),
            "total_fetched": len(youtube_comments),
            "created": 0,
            "invalid": invalid,
            "duplicates": 0,
            "skipped": invalid,
            "message": "No valid comments to store.",
        }

    statement = (
        insert(Comment)
        .values(rows)
        .on_conflict_do_nothing(
            index_elements=[
                "workspace_id",
                "youtube_comment_id",
            ]
        )
        .returning(Comment.id)
    )

    result = await db.execute(statement)

    created_ids = list(result.scalars().all())
    created = len(created_ids)
    duplicates = len(rows) - created
    skipped = invalid + duplicates

    await db.flush()

    return {
        "video_id": str(video.id),
        "total_fetched": len(youtube_comments),
        "created": created,
        "created_ids": [str(comment_id) for comment_id in created_ids],
        "invalid": invalid,
        "duplicates": duplicates,
        "skipped": skipped,
        "message": "YouTube comments synchronized successfully.",
    }

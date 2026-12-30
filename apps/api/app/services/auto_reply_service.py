import asyncio
from datetime import datetime, timezone
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import AsyncSessionLocal
from app.integrations.youtube.client import YouTubeAPIError, YouTubeClient
from app.integrations.youtube.comment_service import sync_video_comments
from app.models.channel import Channel
from app.models.comment import Comment
from app.models.oauth_credential import OAuthCredential
from app.models.reply_log import ReplyLog
from app.models.video import Video
from app.models.workspace import Workspace
from app.services.comment_orchestrator_service import orchestrate_comment_reply
from app.services.workspace_settings_service import get_workspace_settings


logger = logging.getLogger(__name__)


def _has_publish_scope(credential: OAuthCredential) -> bool:
    scope = credential.scope or ""
    return "youtube.force-ssl" in scope or scope.rstrip().endswith("/youtube")


async def process_comment_for_auto_reply(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    video: Video,
    comment: Comment,
    credential: OAuthCredential,
    *,
    confidence_threshold: float,
) -> str:
    """Draft a reply for a new comment and auto-publish only if above threshold.

    Returns one of: 'skipped', 'published', 'draft', 'abstained', 'failed'.
    """
    existing = await db.scalar(
        select(ReplyLog).where(
            ReplyLog.workspace_id == workspace_id,
            ReplyLog.comment_id == comment.id,
        )
    )
    if existing is not None:
        return "skipped"

    orchestrated = await orchestrate_comment_reply(
        db=db,
        workspace_id=workspace_id,
        video=video,
        comment_text=comment.text,
    )
    answer = orchestrated.answer
    await db.refresh(comment)
    await db.refresh(video)

    generated_text = (answer.answer or "").strip()
    confidence = answer.evidence_assessment.confidence_score

    if orchestrated.route == "moderation" or answer.is_abstained or not generated_text:
        db.add(
            ReplyLog(
                workspace_id=workspace_id,
                comment_id=comment.id,
                video_id=video.id,
                idempotency_key=str(comment.id),
                reply_text="",
                generated_text="",
                status="abstained",
                error_message=answer.abstention_reason,
            )
        )
        await db.commit()
        return "abstained"

    should_auto_publish = (
        not orchestrated.requires_human_approval
        and confidence >= confidence_threshold
        and _has_publish_scope(credential)
    )
    if not should_auto_publish:
        if answer.generation_status == "partial" and answer.abstention_reason:
            reason = answer.abstention_reason
        elif orchestrated.requires_human_approval:
            extra = (
                f" guardrails={','.join(orchestrated.guardrail_flags)}"
                if orchestrated.guardrail_flags
                else ""
            )
            reason = (
                f"Held for human approval (intent={orchestrated.intent}, "
                f"sentiment={orchestrated.sentiment}{extra})."
            )
        elif confidence < confidence_threshold:
            reason = (
                f"Held for human approval (confidence {confidence:.2f} < "
                f"threshold {confidence_threshold:.2f}, intent={orchestrated.intent})."
            )
        else:
            reason = "Held for human approval (missing YouTube publish scope)."
        db.add(
            ReplyLog(
                workspace_id=workspace_id,
                comment_id=comment.id,
                video_id=video.id,
                idempotency_key=str(comment.id),
                reply_text=generated_text,
                generated_text=generated_text,
                status="draft",
                error_message=reason,
            )
        )
        await db.commit()
        return "draft"

    comment_id = comment.id
    youtube_comment_id = comment.youtube_comment_id
    video_id = video.id

    reply = ReplyLog(
        workspace_id=workspace_id,
        comment_id=comment_id,
        video_id=video_id,
        idempotency_key=str(comment_id),
        reply_text=generated_text,
        generated_text=generated_text,
        approved_text=generated_text,
        status="publishing",
    )
    db.add(reply)
    await db.commit()

    client = YouTubeClient(db, credential)
    try:
        response = await client.insert_reply(
            youtube_comment_id,
            generated_text,
        )
        reply.youtube_reply_id = response.get("id")
        reply.status = "published"
        reply.published_at = datetime.now(timezone.utc)
        reply.error_message = None
        await db.commit()
        return "published"
    except YouTubeAPIError as exc:
        logger.warning(
            "Auto-reply publish failed for comment %s: %s",
            comment_id,
            exc,
        )
        reply.status = "draft"
        reply.error_message = f"Auto-publish failed; held for review: {exc}"
        await db.commit()
        return "failed"
    except Exception:
        logger.exception("Unexpected auto-reply error for comment %s", comment_id)
        reply.status = "draft"
        reply.error_message = "Auto-publish failed unexpectedly; held for review."
        await db.commit()
        return "failed"


async def poll_workspace_comments(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    confidence_threshold: float | None = None,
    max_comments_per_video: int | None = None,
) -> dict:
    """Sync new comments for active channels in one workspace and process them."""
    ws_settings = await get_workspace_settings(workspace_id)
    threshold = (
        ws_settings.confidence_threshold
        if confidence_threshold is None
        else confidence_threshold
    )
    max_per_video = (
        ws_settings.max_comments_per_video
        if max_comments_per_video is None
        else max_comments_per_video
    )

    rows = (
        await db.execute(
            select(Video, Channel, OAuthCredential)
            .join(
                Channel,
                (Channel.id == Video.channel_id)
                & (Channel.workspace_id == Video.workspace_id),
            )
            .join(
                OAuthCredential,
                (OAuthCredential.channel_id == Channel.id)
                & (OAuthCredential.workspace_id == Channel.workspace_id)
                & (OAuthCredential.provider == "youtube"),
            )
            .where(
                Video.workspace_id == workspace_id,
                Channel.is_active.is_(True),
            )
        )
    ).all()

    summary = {
        "videos_synced": 0,
        "new_comments": 0,
        "auto_published": 0,
        "queued_for_approval": 0,
        "abstained": 0,
        "failed": 0,
        "confidence_threshold": threshold,
    }

    # Extract plain IDs up front so commit()/rollback() on one video never
    # expires ORM objects needed by later iterations in async SQLAlchemy.
    targets = [(video.id, credential.id) for video, _channel, credential in rows]

    for video_id, credential_id in targets:
        try:
            sync_result = await sync_video_comments(
                db=db,
                workspace_id=workspace_id,
                video_id=video_id,
                max_results=50,
            )
            await db.commit()
            summary["videos_synced"] += 1
        except YouTubeAPIError as exc:
            await db.rollback()
            if exc.reason == "commentsDisabled":
                logger.info("Skipping auto-sync for video %s (comments disabled)", video_id)
            else:
                logger.warning("Auto-sync YouTube API error for video %s: %s", video_id, exc)
            continue
        except Exception:
            await db.rollback()
            logger.exception("Auto-sync failed for video %s", video_id)
            continue

        created_ids = [
            uuid.UUID(cid) for cid in sync_result.get("created_ids", [])
        ][:max_per_video]
        if not created_ids:
            continue

        summary["new_comments"] += len(created_ids)
        for target_comment_id in created_ids:
            comment = await db.scalar(
                select(Comment).where(
                    Comment.id == target_comment_id,
                    Comment.workspace_id == workspace_id,
                )
            )
            video = await db.scalar(
                select(Video).where(
                    Video.id == video_id,
                    Video.workspace_id == workspace_id,
                )
            )
            credential = await db.scalar(
                select(OAuthCredential).where(
                    OAuthCredential.id == credential_id,
                    OAuthCredential.workspace_id == workspace_id,
                )
            )
            if comment is None or video is None or credential is None:
                continue
            outcome = await process_comment_for_auto_reply(
                db=db,
                workspace_id=workspace_id,
                video=video,
                comment=comment,
                credential=credential,
                confidence_threshold=threshold,
            )
            if outcome == "published":
                summary["auto_published"] += 1
            elif outcome == "draft":
                summary["queued_for_approval"] += 1
            elif outcome == "abstained":
                summary["abstained"] += 1
            elif outcome == "failed":
                summary["failed"] += 1

    return summary


async def auto_reply_poll_loop(stop_event: asyncio.Event) -> None:
    """Periodic background task polling all workspaces for new comments."""
    settings = get_settings()
    logger.info(
        "Auto-reply poll loop started (interval=%ss, threshold=%.2f)",
        settings.AUTO_REPLY_POLL_SECONDS,
        settings.AUTO_REPLY_CONFIDENCE_THRESHOLD,
    )
    while not stop_event.is_set():
        try:
            async with AsyncSessionLocal() as db:
                workspace_ids = list(
                    (await db.execute(select(Workspace.id))).scalars().all()
                )
                for workspace_id in workspace_ids:
                    if stop_event.is_set():
                        break
                    ws_settings = await get_workspace_settings(workspace_id)
                    if not ws_settings.auto_reply_enabled:
                        continue
                    result = await poll_workspace_comments(
                        db,
                        workspace_id,
                        confidence_threshold=ws_settings.confidence_threshold,
                        max_comments_per_video=ws_settings.max_comments_per_video,
                    )
                    if result["new_comments"] > 0:
                        logger.info(
                            "Auto-reply poll workspace=%s result=%s",
                            workspace_id,
                            result,
                        )
        except Exception:
            logger.exception("Auto-reply poll cycle failed")

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=settings.AUTO_REPLY_POLL_SECONDS,
            )
        except TimeoutError:
            continue

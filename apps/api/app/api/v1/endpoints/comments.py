import logging
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_current_workspace
from app.db.session import get_db
from app.integrations.youtube.client import YouTubeAPIError, YouTubeClient
from app.models.channel import Channel
from app.models.comment import Comment
from app.models.oauth_credential import OAuthCredential
from app.models.reply_log import ReplyLog
from app.models.video import Video
from app.schemas.youtube import (
    PublishReplyRequest,
    ReplyEditRequest,
    ThreadReplyDraftRequest,
    ThreadReplyPublishRequest,
)
from app.services.comment_orchestrator_service import orchestrate_comment_reply

router = APIRouter(prefix="/comments", tags=["Comment Replies"])
logger = logging.getLogger(__name__)


def _reply_data(reply: ReplyLog, comment: Comment | None = None) -> dict:
    data = {
        "id": str(reply.id), "comment_id": str(reply.comment_id),
        "video_id": str(reply.video_id), "generated_text": reply.generated_text,
        "approved_text": reply.approved_text, "status": reply.status,
        "youtube_reply_id": reply.youtube_reply_id,
        "error_message": reply.error_message,
        "created_at": reply.created_at.isoformat() if reply.created_at else None,
        "updated_at": reply.updated_at.isoformat() if reply.updated_at else None,
        "published_at": reply.published_at.isoformat() if reply.published_at else None,
    }
    if comment is not None:
        data["comment"] = {
            "id": str(comment.id), "youtube_comment_id": comment.youtube_comment_id,
            "author_name": comment.author_name, "text": comment.text,
        }
    return data


@router.post("/{comment_id}/draft")
async def generate_reply_draft(
    comment_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    workspace_id = workspace.workspace.id
    result = await db.execute(
        select(Comment, Video).join(
            Video, (Video.id == Comment.video_id) & (Video.workspace_id == Comment.workspace_id)
        ).where(Comment.id == comment_id, Comment.workspace_id == workspace_id)
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(404, "Comment not found.")
    comment, video = row

    existing = await db.scalar(select(ReplyLog).where(
        ReplyLog.workspace_id == workspace_id, ReplyLog.comment_id == comment_id,
    ))
    if existing and existing.status in {"published", "publishing"}:
        return {"success": True, "message": "Reply draft already exists.", "data": _reply_data(existing, comment)}

    try:
        orchestrated = await orchestrate_comment_reply(
            db, workspace_id, video, comment.text
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    answer = orchestrated.answer

    # Transcript preparation commits independently, which expires ORM state
    # in the request session. Refresh both objects before persisting/serializing
    # the reply so async SQLAlchemy never attempts implicit IO on attribute access.
    await db.refresh(comment)
    await db.refresh(video)

    status = "abstained" if answer.is_abstained else "draft"
    generated_text = answer.answer or ""
    error_message = (
        answer.abstention_reason
        if answer.is_abstained or answer.generation_status == "partial"
        else None
    )
    if existing is None:
        reply = ReplyLog(
            workspace_id=workspace_id, comment_id=comment.id, video_id=video.id,
            idempotency_key=str(comment.id), reply_text=generated_text,
            generated_text=generated_text, status=status,
            error_message=error_message,
        )
        db.add(reply)
    else:
        reply = existing
        reply.video_id = video.id
        reply.reply_text = generated_text
        reply.generated_text = generated_text
        reply.approved_text = None
        reply.error_message = error_message
        reply.status = status
    await db.commit()
    await db.refresh(reply)
    data = _reply_data(reply, comment)
    data["citations"] = [c.model_dump(mode="json") for c in answer.citations]
    data["evidence_assessment"] = answer.evidence_assessment.model_dump(mode="json")
    data["generation_status"] = answer.generation_status
    data["is_abstained"] = answer.is_abstained
    data["intent"] = orchestrated.intent
    data["sentiment"] = orchestrated.sentiment
    data["route"] = orchestrated.route
    data["guardrail_flags"] = orchestrated.guardrail_flags
    data["requires_human_approval"] = orchestrated.requires_human_approval
    return {"success": True, "message": "Grounded reply draft generated.", "data": data}


@router.get("/pending-replies")
async def list_pending_replies(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    base = select(ReplyLog, Comment).join(
        Comment, (Comment.id == ReplyLog.comment_id) & (Comment.workspace_id == ReplyLog.workspace_id)
    ).where(ReplyLog.workspace_id == workspace.workspace.id, ReplyLog.status.in_(["draft", "approved", "failed", "abstained"]))
    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    rows = (await db.execute(base.order_by(ReplyLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size))).all()
    return {"success": True, "message": "Pending replies retrieved successfully.", "data": {
        "items": [_reply_data(reply, comment) for reply, comment in rows], "page": page,
        "page_size": page_size, "total": total or 0,
        "total_pages": ((total or 0) + page_size - 1) // page_size,
    }}


@router.patch("/{comment_id}/reply")
async def edit_reply(
    comment_id: uuid.UUID, request: ReplyEditRequest,
    workspace: WorkspaceContext = Depends(get_current_workspace), db: AsyncSession = Depends(get_db),
):
    reply = await db.scalar(select(ReplyLog).where(ReplyLog.workspace_id == workspace.workspace.id, ReplyLog.comment_id == comment_id))
    if reply is None:
        raise HTTPException(404, "Reply draft not found.")
    if reply.status == "published":
        raise HTTPException(409, "Published replies cannot be edited.")
    if reply.status in {"abstained", "failed", "publishing"}:
        raise HTTPException(409, "This reply is not editable in its current state.")
    reply.approved_text = request.approved_text.strip()
    reply.reply_text = reply.approved_text
    reply.status = "approved"
    reply.error_message = None
    await db.commit()
    await db.refresh(reply)
    return {"success": True, "message": "Reply updated and approved.", "data": _reply_data(reply)}


@router.post("/{comment_id}/publish")
async def publish_reply(
    comment_id: uuid.UUID, request: PublishReplyRequest = PublishReplyRequest(),
    workspace: WorkspaceContext = Depends(get_current_workspace), db: AsyncSession = Depends(get_db),
):
    if not request.approved:
        raise HTTPException(400, "Explicit approval is required before publishing.")
    workspace_id = workspace.workspace.id
    reply = await db.scalar(select(ReplyLog).where(
        ReplyLog.workspace_id == workspace_id, ReplyLog.comment_id == comment_id
    ).with_for_update())
    if reply is None:
        raise HTTPException(404, "Reply draft not found.")
    if reply.status == "published":
        return {"success": True, "message": "Reply was already published.", "data": _reply_data(reply)}
    if reply.status != "approved" or not reply.approved_text:
        raise HTTPException(409, "Only an approved reply can be published.")

    row = (await db.execute(select(Comment, Video, Channel, OAuthCredential).join(
        Video, (Video.id == Comment.video_id) & (Video.workspace_id == Comment.workspace_id)
    ).join(Channel, (Channel.id == Video.channel_id) & (Channel.workspace_id == Video.workspace_id)).join(
        OAuthCredential, (OAuthCredential.channel_id == Channel.id) & (OAuthCredential.workspace_id == Channel.workspace_id) & (OAuthCredential.provider == "youtube")
    ).where(Comment.id == comment_id, Comment.workspace_id == workspace_id, Channel.is_active.is_(True)))).one_or_none()
    if row is None:
        raise HTTPException(403, "The comment has no authorized connected YouTube channel.")
    comment, video, channel, credential = row
    scope = credential.scope or ""
    if "youtube.force-ssl" not in scope and not scope.rstrip().endswith("/youtube"):
        raise HTTPException(403, "The connected channel must be re-authorized for YouTube publishing.")

    reply.status = "publishing"
    reply.error_message = None
    await db.commit()

    client = YouTubeClient(db, credential)
    text = reply.approved_text
    try:
        original = await client.get_comment(comment.youtube_comment_id)
        original_snippet = original.get("snippet", {})
        original_video_id = original_snippet.get("videoId")
        if original_video_id is None:
            top_level = original_snippet.get("topLevelComment", {})
            if isinstance(top_level, dict):
                original_video_id = (top_level.get("snippet") or {}).get("videoId")
        if original_video_id != video.youtube_video_id:
            raise YouTubeAPIError("The YouTube comment does not belong to the stored video.", status_code=403, reason="ownershipMismatch")
        response = await client.insert_reply(comment.youtube_comment_id, text)
    except (httpx.TimeoutException, httpx.NetworkError):
        try:
            existing = await client.find_reply(comment.youtube_comment_id, text)
        except Exception:
            existing = None
        if existing:
            reply.youtube_reply_id = existing.get("id")
            reply.status = "published"
            reply.published_at = datetime.now(timezone.utc)
            await db.commit()
            await db.refresh(reply)
            return {"success": True, "message": "Reply published successfully.", "data": _reply_data(reply)}
        reply.status, reply.error_message = "failed", "Publishing timed out; publication could not be verified."
        await db.commit()
        raise HTTPException(504, reply.error_message)
    except YouTubeAPIError as exc:
        reply.status, reply.error_message = "failed", str(exc)
        await db.commit()
        code = 403 if exc.status_code in {401, 403} else 429 if exc.reason == "quotaExceeded" else 502
        raise HTTPException(code, "Unable to publish the YouTube reply.") from exc
    except Exception:
        await db.rollback()
        reply = await db.scalar(select(ReplyLog).where(ReplyLog.workspace_id == workspace_id, ReplyLog.comment_id == comment_id))
        if reply and reply.status == "publishing":
            reply.status, reply.error_message = "failed", "Publishing failed unexpectedly."
            await db.commit()
        raise

    reply.youtube_reply_id = response.get("id")
    reply.status = "published"
    reply.published_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(reply)
    return {"success": True, "message": "Reply published successfully.", "data": _reply_data(reply)}


@router.get("/{comment_id}/thread-replies")
async def list_comment_thread_replies(
    comment_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    workspace_id = workspace.workspace.id
    row = (
        await db.execute(
            select(Comment, Video, Channel, OAuthCredential)
            .join(
                Video,
                (Video.id == Comment.video_id)
                & (Video.workspace_id == Comment.workspace_id),
            )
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
                Comment.id == comment_id,
                Comment.workspace_id == workspace_id,
                Channel.is_active.is_(True),
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            404,
            "Comment or connected YouTube channel not found.",
        )

    comment, _video, channel, credential = row
    client = YouTubeClient(db, credential)
    try:
        raw_replies = await client.get_comment_replies(
            comment.youtube_comment_id,
            max_results=100,
        )
    except YouTubeAPIError as exc:
        logger.warning(
            "Unable to fetch YouTube thread replies for comment %s: %s",
            comment_id,
            exc,
        )
        code = (
            403
            if exc.status_code in {401, 403}
            else 429
            if exc.reason == "quotaExceeded"
            else 502
        )
        raise HTTPException(code, "Unable to fetch YouTube replies.") from exc

    items = []
    for item in raw_replies:
        snippet = item.get("snippet") or {}
        author_channel = snippet.get("authorChannelId") or {}
        author_channel_id = (
            author_channel.get("value")
            if isinstance(author_channel, dict)
            else None
        )
        items.append(
            {
                "id": item.get("id", ""),
                "author_name": snippet.get("authorDisplayName") or "Unknown",
                "author_channel_id": author_channel_id,
                "text": (
                    snippet.get("textOriginal")
                    or snippet.get("textDisplay")
                    or ""
                ),
                "like_count": int(snippet.get("likeCount") or 0),
                "published_at": snippet.get("publishedAt"),
                "is_channel_owner": (
                    bool(author_channel_id)
                    and author_channel_id == channel.youtube_channel_id
                ),
            }
        )

    items.sort(key=lambda entry: entry.get("published_at") or "")
    return {
        "success": True,
        "message": "YouTube replies retrieved successfully.",
        "data": {"items": items, "total": len(items)},
    }


@router.post("/{comment_id}/thread-replies/draft")
async def generate_thread_reply_draft(
    comment_id: uuid.UUID,
    request: ThreadReplyDraftRequest,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    workspace_id = workspace.workspace.id
    row = (
        await db.execute(
            select(Comment, Video)
            .join(
                Video,
                (Video.id == Comment.video_id)
                & (Video.workspace_id == Comment.workspace_id),
            )
            .where(
                Comment.id == comment_id,
                Comment.workspace_id == workspace_id,
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Comment not found.")
    _comment, video = row

    orchestrated = await orchestrate_comment_reply(
        db,
        workspace_id,
        video,
        request.reply_text.strip(),
    )
    answer = orchestrated.answer
    generated_text = (answer.answer or "").strip()
    if not answer.is_abstained and generated_text and request.author_name.strip():
        mention = request.author_name.strip()
        if not mention.startswith("@"):
            mention = f"@{mention}"
        if not generated_text.lower().startswith(mention.lower()):
            generated_text = f"{mention} {generated_text}"

    return {
        "success": True,
        "message": "Grounded reply draft generated.",
        "data": {
            "generated_text": generated_text,
            "generation_status": answer.generation_status,
            "is_abstained": answer.is_abstained,
            "abstention_reason": answer.abstention_reason,
            "intent": orchestrated.intent,
            "sentiment": orchestrated.sentiment,
            "route": orchestrated.route,
            "guardrail_flags": orchestrated.guardrail_flags,
            "requires_human_approval": orchestrated.requires_human_approval,
            "citations": [c.model_dump(mode="json") for c in answer.citations],
            "evidence_assessment": answer.evidence_assessment.model_dump(mode="json"),
        },
    }


@router.post("/{comment_id}/thread-replies/publish")
async def publish_thread_reply(
    comment_id: uuid.UUID,
    request: ThreadReplyPublishRequest,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    if not request.approved:
        raise HTTPException(400, "Explicit approval is required before publishing.")
    workspace_id = workspace.workspace.id
    row = (
        await db.execute(
            select(Comment, Video, Channel, OAuthCredential)
            .join(
                Video,
                (Video.id == Comment.video_id)
                & (Video.workspace_id == Comment.workspace_id),
            )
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
                Comment.id == comment_id,
                Comment.workspace_id == workspace_id,
                Channel.is_active.is_(True),
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            403,
            "The comment has no authorized connected YouTube channel.",
        )

    comment, video, _channel, credential = row
    scope = credential.scope or ""
    if "youtube.force-ssl" not in scope and not scope.rstrip().endswith("/youtube"):
        raise HTTPException(
            403,
            "The connected channel must be re-authorized for YouTube publishing.",
        )

    client = YouTubeClient(db, credential)
    try:
        original = await client.get_comment(comment.youtube_comment_id)
        original_snippet = original.get("snippet", {})
        original_video_id = original_snippet.get("videoId")
        if original_video_id is None:
            top_level = original_snippet.get("topLevelComment", {})
            if isinstance(top_level, dict):
                original_video_id = (top_level.get("snippet") or {}).get("videoId")
        if original_video_id != video.youtube_video_id:
            raise YouTubeAPIError(
                "The YouTube comment does not belong to the stored video.",
                status_code=403,
                reason="ownershipMismatch",
            )
        response = await client.insert_reply(
            comment.youtube_comment_id,
            request.text.strip(),
        )
    except YouTubeAPIError as exc:
        code = (
            403
            if exc.status_code in {401, 403}
            else 429
            if exc.reason == "quotaExceeded"
            else 502
        )
        raise HTTPException(code, "Unable to publish the YouTube reply.") from exc

    return {
        "success": True,
        "message": "Reply published successfully.",
        "data": {
            "youtube_reply_id": response.get("id"),
            "text": request.text.strip(),
        },
    }


@router.get("/{comment_id}/reply/status")
async def reply_status(
    comment_id: uuid.UUID, workspace: WorkspaceContext = Depends(get_current_workspace), db: AsyncSession = Depends(get_db),
):
    reply = await db.scalar(select(ReplyLog).where(ReplyLog.workspace_id == workspace.workspace.id, ReplyLog.comment_id == comment_id))
    if reply is None:
        raise HTTPException(404, "Reply draft not found.")
    return {"success": True, "message": "Reply status retrieved.", "data": _reply_data(reply)}

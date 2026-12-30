import logging
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from authlib.integrations.base_client import OAuthError
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_current_user,
    get_current_workspace,
)
from app.core.config import get_settings
from app.core.encryption import encrypt_value
from app.db.session import get_db
from app.integrations.youtube.channel_service import sync_youtube_channel
from app.integrations.youtube.client import YouTubeAPIError
from app.integrations.youtube.comment_service import sync_video_comments
from app.integrations.youtube.video_service import sync_channel_videos
from app.integrations.youtube.token_service import YouTubeTokenError
from app.integrations.youtube.oauth import register_youtube_oauth
from app.models.channel import Channel
from app.models.comment import Comment
from app.models.oauth_credential import OAuthCredential
from app.models.reply_log import ReplyLog
from app.models.user import User
from app.models.video import Video
from app.models.workspace_member import WorkspaceMember
from app.schemas.common import APIResponse
from app.schemas.youtube import (
    CommentListData,
    CommentListItem,
    CommentReplySummary,
    VideoListData,
    VideoListItem,
)

router = APIRouter(
    prefix="/youtube/oauth",
    tags=["YouTube OAuth"],
)

logger = logging.getLogger(__name__)


def youtube_status_redirect(status: str) -> RedirectResponse:
    settings = get_settings()
    frontend_url = settings.FRONTEND_URL.rstrip("/")
    return RedirectResponse(
        url=f"{frontend_url}/channels?youtube={status}",
        status_code=303,
    )


@router.get("/connect")
async def connect_youtube(
    request: Request,
    current_user: User = Depends(get_current_user),
    workspace: WorkspaceContext = Depends(get_current_workspace),
) -> JSONResponse:
    settings = get_settings()

    request.session["youtube_oauth_workspace_id"] = str(
        workspace.workspace.id
    )
    request.session["youtube_oauth_user_id"] = str(current_user.id)

    youtube = register_youtube_oauth()

    try:
        redirect_response = await youtube.authorize_redirect(
            request,
            settings.YOUTUBE_REDIRECT_URI,
        )
    except Exception as exc:
        logger.warning("Unable to start YouTube OAuth flow: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="YouTube authorization is temporarily unavailable. Please try again.",
        ) from exc

    authorization_url = redirect_response.headers.get("location")

    if not authorization_url:
        raise HTTPException(
            status_code=500,
            detail="Could not generate YouTube authorization URL.",
        )

    return JSONResponse(
        content={
            "success": True,
            "authorization_url": authorization_url,
            "message": "Continue to Google to authorize YouTube access.",
        }
    )


@router.get("/callback")
async def youtube_oauth_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    youtube = register_youtube_oauth()

    try:
        token = await youtube.authorize_access_token(request)
    except OAuthError:
        request.session.pop("youtube_oauth_workspace_id", None)
        request.session.pop("youtube_oauth_user_id", None)
        return youtube_status_redirect("error")

    workspace_id = request.session.pop(
        "youtube_oauth_workspace_id", None
    )
    user_id = request.session.pop(
        "youtube_oauth_user_id", None
    )

    if not workspace_id or not user_id:
        return youtube_status_redirect("error")

    membership_result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == uuid.UUID(workspace_id),
            WorkspaceMember.user_id == uuid.UUID(user_id),
        )
    )
    membership = membership_result.scalar_one_or_none()

    if membership is None:
        return youtube_status_redirect("error")

    access_token = token.get("access_token")

    if not access_token:
        return youtube_status_redirect("error")

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                "https://www.googleapis.com/youtube/v3/channels",
                params={
                    "part": "snippet",
                    "mine": "true",
                },
                headers={
                    "Authorization": f"Bearer {access_token}",
                },
            )
            response.raise_for_status()
            channel_data = response.json()
    except httpx.HTTPError:
        return youtube_status_redirect("error")

    items = channel_data.get("items", [])

    if not items:
        return youtube_status_redirect("error")

    channel_info = items[0]
    snippet = channel_info["snippet"]
    youtube_channel_id = channel_info["id"]

    thumbnails = snippet.get("thumbnails", {})
    thumbnail_url = (
        thumbnails.get("high")
        or thumbnails.get("medium")
        or thumbnails.get("default")
        or {}
    ).get("url")

    workspace_uuid = uuid.UUID(workspace_id)

    expires_at = None
    if token.get("expires_at"):
        expires_at = datetime.fromtimestamp(
            token["expires_at"],
            tz=timezone.utc,
        )
    elif token.get("expires_in"):
        expires_at = datetime.now(timezone.utc) + timedelta(
            seconds=int(token["expires_in"])
        )

    channel_result = await db.execute(
        select(Channel).where(
            Channel.youtube_channel_id == youtube_channel_id
        )
    )
    channel = channel_result.scalar_one_or_none()

    if channel and channel.workspace_id != workspace_uuid:
        return youtube_status_redirect("error")

    if channel is None:
        channel = Channel(
            workspace_id=workspace_uuid,
            youtube_channel_id=youtube_channel_id,
            title=snippet["title"],
            custom_url=snippet.get("customUrl"),
            thumbnail_url=thumbnail_url,
            is_active=True,
        )
        db.add(channel)
        await db.flush()
    else:
        channel.title = snippet["title"]
        channel.custom_url = snippet.get("customUrl")
        channel.thumbnail_url = thumbnail_url
        channel.is_active = True

    credential_result = await db.execute(
        select(OAuthCredential).where(
            OAuthCredential.workspace_id == workspace_uuid,
            OAuthCredential.channel_id == channel.id,
            OAuthCredential.provider == "youtube",
        )
    )
    credential = credential_result.scalar_one_or_none()

    if credential is None:
        credential = OAuthCredential(
            workspace_id=workspace_uuid,
            channel_id=channel.id,
            provider="youtube",
            access_token_encrypted=encrypt_value(access_token),
            refresh_token_encrypted=(
                encrypt_value(token["refresh_token"])
                if token.get("refresh_token")
                else None
            ),
            token_type=token.get("token_type", "Bearer"),
            scope=token.get("scope", ""),
            expires_at=expires_at,
        )
        db.add(credential)
    else:
        credential.access_token_encrypted = encrypt_value(access_token)

        if token.get("refresh_token"):
            credential.refresh_token_encrypted = encrypt_value(
                token["refresh_token"]
            )

        credential.token_type = token.get("token_type", "Bearer")
        credential.scope = token.get("scope", credential.scope)
        credential.expires_at = expires_at

    await db.commit()

    return youtube_status_redirect("connected")


@router.get("/channels")
async def list_youtube_channels(
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Channel)
        .where(
            Channel.workspace_id == workspace.workspace.id,
            Channel.is_active.is_(True),
        )
        .order_by(Channel.connected_at.desc())
    )

    channels = result.scalars().all()

    return {
        "success": True,
        "message": "YouTube channels retrieved successfully.",
        "data": [
            {
                "id": str(channel.id),
                "youtube_channel_id": channel.youtube_channel_id,
                "title": channel.title,
                "custom_url": channel.custom_url,
                "thumbnail_url": channel.thumbnail_url,
                "connected_at": (
                    channel.connected_at.isoformat()
                    if channel.connected_at
                    else None
                ),
            }
            for channel in channels
        ],
    }


@router.get(
    "/videos",
    response_model=APIResponse[VideoListData],
)
async def list_youtube_videos(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    channel_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    workspace_id = workspace.workspace.id
    join_condition = and_(
        Video.channel_id == Channel.id,
        Video.workspace_id == Channel.workspace_id,
    )
    filters = [
        Video.workspace_id == workspace_id,
        Channel.workspace_id == workspace_id,
    ]

    if channel_id is not None:
        filters.append(Video.channel_id == channel_id)

    search_term = search.strip() if search else ""

    if search_term:
        escaped_search = (
            search_term.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        filters.append(
            Video.title.ilike(f"%{escaped_search}%", escape="\\")
        )

    count_statement = (
        select(func.count(Video.id))
        .select_from(Video)
        .join(Channel, join_condition)
        .where(*filters)
    )
    total_result = await db.execute(count_statement)
    total = total_result.scalar_one()

    comment_count = (
        select(func.count(Comment.id))
        .where(
            Comment.video_id == Video.id,
            Comment.workspace_id == Video.workspace_id,
        )
        .correlate(Video)
        .scalar_subquery()
    )
    videos_statement = (
        select(
            Video,
            Channel.title,
            Channel.youtube_channel_id,
            comment_count.label("comment_count"),
        )
        .join(Channel, join_condition)
        .where(*filters)
        .order_by(
            Video.published_at.desc().nullslast(),
            Video.created_at.desc(),
            Video.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    video_rows = (await db.execute(videos_statement)).all()

    items = [
        VideoListItem(
            id=video.id,
            channel_id=video.channel_id,
            youtube_video_id=video.youtube_video_id,
            title=video.title,
            description=video.description,
            thumbnail_url=video.thumbnail_url,
            published_at=video.published_at,
            duration_seconds=video.duration_seconds,
            created_at=video.created_at,
            updated_at=video.updated_at,
            channel_title=channel_title,
            channel_youtube_channel_id=channel_youtube_channel_id,
            comment_count=comment_count_value,
        )
        for (
            video,
            channel_title,
            channel_youtube_channel_id,
            comment_count_value,
        ) in video_rows
    ]

    return {
        "success": True,
        "message": "YouTube videos retrieved successfully.",
        "data": {
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        },
    }


@router.get(
    "/videos/{video_id}/comments",
    response_model=APIResponse[CommentListData],
)
async def list_video_comments(
    video_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    workspace_id = workspace.workspace.id

    video_result = await db.execute(
        select(Video).where(
            Video.id == video_id,
            Video.workspace_id == workspace_id,
        )
    )

    if video_result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=404,
            detail="Video not found.",
        )

    filters = [
        Comment.workspace_id == workspace_id,
        Comment.video_id == video_id,
    ]

    search_term = search.strip() if search else ""
    if search_term:
        escaped_search = (
            search_term.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        pattern = f"%{escaped_search}%"
        filters.append(
            or_(
                Comment.text.ilike(pattern, escape="\\"),
                Comment.author_name.ilike(pattern, escape="\\"),
            )
        )

    total_result = await db.execute(
        select(func.count(Comment.id)).where(*filters)
    )
    total = total_result.scalar_one()

    comments_result = await db.execute(
        select(Comment, ReplyLog)
        .outerjoin(
            ReplyLog,
            and_(
                ReplyLog.comment_id == Comment.id,
                ReplyLog.workspace_id == Comment.workspace_id,
            ),
        )
        .where(*filters)
        .order_by(
            Comment.published_at.desc().nullslast(),
            Comment.created_at.desc(),
            Comment.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    items = [
        CommentListItem(
            id=comment.id,
            video_id=comment.video_id,
            youtube_comment_id=comment.youtube_comment_id,
            author_channel_id=comment.author_channel_id,
            author_name=comment.author_name,
            text=comment.text,
            published_at=comment.published_at,
            processing_status=comment.processing_status,
            created_at=comment.created_at,
            reply=(
                CommentReplySummary.model_validate(reply)
                if reply is not None
                else None
            ),
        )
        for comment, reply in comments_result.all()
    ]

    return {
        "success": True,
        "message": "YouTube comments retrieved successfully.",
        "data": {
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        },
    }


@router.post("/channels/{channel_id}/sync")
async def sync_channel_endpoint(
    channel_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        channel = await sync_youtube_channel(
            db=db,
            workspace_id=workspace.workspace.id,
            channel_id=channel_id,
        )

        await db.commit()

        return {
            "success": True,
            "message": "YouTube channel synchronized successfully.",
            "data": {
                "id": str(channel.id),
                "youtube_channel_id": channel.youtube_channel_id,
                "title": channel.title,
                "custom_url": channel.custom_url,
                "thumbnail_url": channel.thumbnail_url,
                "is_active": channel.is_active,
            },
        }

    except ValueError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except (YouTubeAPIError, YouTubeTokenError, httpx.HTTPError) as exc:
        await db.rollback()
        raise HTTPException(
            status_code=502,
            detail="Unable to synchronize YouTube channel.",
        ) from exc


@router.post("/channels/{channel_id}/videos/sync")
async def sync_channel_videos_endpoint(
    channel_id: uuid.UUID,
    max_results: int = Query(default=50, ge=1, le=500),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        result = await sync_channel_videos(
            db=db,
            workspace_id=workspace.workspace.id,
            channel_id=channel_id,
            max_results=max_results,
        )

        await db.commit()

        return {
            "success": True,
            "message": "YouTube videos synchronized successfully.",
            "data": result,
        }

    except ValueError as exc:
        await db.rollback()

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except (YouTubeAPIError, YouTubeTokenError, httpx.HTTPError) as exc:
        await db.rollback()

        raise HTTPException(
            status_code=502,
            detail="Unable to synchronize YouTube videos.",
        ) from exc

    except Exception:
        await db.rollback()
        raise


@router.post("/videos/{video_id}/comments/sync")
async def sync_video_comments_endpoint(
    video_id: uuid.UUID,
    max_results: int = Query(default=100, ge=1, le=500),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        result = await sync_video_comments(
            db=db,
            workspace_id=workspace.workspace.id,
            video_id=video_id,
            max_results=max_results,
        )

        await db.commit()

        return {
            "success": True,
            "message": "YouTube comments synchronized successfully.",
            "data": result,
        }

    except ValueError as exc:
        await db.rollback()

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except (
        YouTubeAPIError,
        YouTubeTokenError,
        httpx.HTTPError,
    ) as exc:
        logger.exception("YouTube comment synchronization failed")
        await db.rollback()

        if isinstance(exc, YouTubeAPIError):
            if exc.reason == "commentsDisabled":
                raise HTTPException(
                    status_code=409,
                    detail="Comments are disabled for this YouTube video.",
                ) from exc

            if exc.reason in {"videoNotFound", "videoPrivate"}:
                raise HTTPException(
                    status_code=404,
                    detail="The YouTube video is unavailable.",
                ) from exc

        raise HTTPException(
            status_code=502,
            detail="Unable to synchronize YouTube comments.",
        ) from exc

    except Exception:
        await db.rollback()
        raise

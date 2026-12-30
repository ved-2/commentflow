from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_current_user, get_current_workspace
from app.db.session import get_db
from app.services.workspace_settings_service import get_workspace_settings
from app.models.channel import Channel
from app.models.comment import Comment
from app.models.knowledge_source import KnowledgeSource
from app.models.reply_log import ReplyLog
from app.models.user import User
from app.models.video import Video
from app.models.workspace import Workspace
from app.models.workspace_member import WorkspaceMember


router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    role: str


@router.get("", response_model=list[WorkspaceResponse])
async def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Return all workspaces accessible to the current user.
    """

    result = await db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(
            WorkspaceMember,
            WorkspaceMember.workspace_id == Workspace.id,
        )
        .where(WorkspaceMember.user_id == current_user.id)
        .order_by(Workspace.created_at.asc())
    )

    rows = result.all()

    return [
        WorkspaceResponse(
            id=workspace.id,
            name=workspace.name,
            slug=workspace.slug,
            role=role,
        )
        for workspace, role in rows
    ]


@router.get("/overview")
async def get_workspace_overview(
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    """Return live dashboard metrics and recent activity for the workspace."""
    workspace_id = workspace.workspace.id
    ws_settings = await get_workspace_settings(workspace_id)

    connected_channels = await db.scalar(
        select(func.count(Channel.id)).where(
            Channel.workspace_id == workspace_id,
            Channel.is_active.is_(True),
        )
    )
    total_videos = await db.scalar(
        select(func.count(Video.id)).where(Video.workspace_id == workspace_id)
    )
    total_comments = await db.scalar(
        select(func.count(Comment.id)).where(Comment.workspace_id == workspace_id)
    )
    published_replies = await db.scalar(
        select(func.count(ReplyLog.id)).where(
            ReplyLog.workspace_id == workspace_id,
            ReplyLog.status == "published",
        )
    )
    pending_approvals = await db.scalar(
        select(func.count(ReplyLog.id)).where(
            ReplyLog.workspace_id == workspace_id,
            ReplyLog.status.in_(["draft", "approved"]),
        )
    )
    abstained_replies = await db.scalar(
        select(func.count(ReplyLog.id)).where(
            ReplyLog.workspace_id == workspace_id,
            ReplyLog.status == "abstained",
        )
    )
    knowledge_sources = await db.scalar(
        select(func.count(KnowledgeSource.id)).where(
            KnowledgeSource.workspace_id == workspace_id,
            KnowledgeSource.status == "ready",
        )
    )

    recent_comment_rows = (
        await db.execute(
            select(Comment, Video.title, ReplyLog.status)
            .join(
                Video,
                and_(
                    Video.id == Comment.video_id,
                    Video.workspace_id == Comment.workspace_id,
                ),
            )
            .outerjoin(
                ReplyLog,
                and_(
                    ReplyLog.comment_id == Comment.id,
                    ReplyLog.workspace_id == Comment.workspace_id,
                ),
            )
            .where(Comment.workspace_id == workspace_id)
            .order_by(
                Comment.published_at.desc().nullslast(),
                Comment.created_at.desc(),
            )
            .limit(5)
        )
    ).all()

    recent_reply_rows = (
        await db.execute(
            select(ReplyLog, Video.title, Comment.author_name)
            .join(
                Video,
                and_(
                    Video.id == ReplyLog.video_id,
                    Video.workspace_id == ReplyLog.workspace_id,
                ),
            )
            .join(
                Comment,
                and_(
                    Comment.id == ReplyLog.comment_id,
                    Comment.workspace_id == ReplyLog.workspace_id,
                ),
            )
            .where(ReplyLog.workspace_id == workspace_id)
            .order_by(ReplyLog.updated_at.desc())
            .limit(5)
        )
    ).all()

    total_comments_int = int(total_comments or 0)
    published_int = int(published_replies or 0)

    return {
        "success": True,
        "message": "Workspace overview retrieved successfully.",
        "data": {
            "workspace_name": workspace.workspace.name,
            "stats": {
                "connected_channels": int(connected_channels or 0),
                "total_videos": int(total_videos or 0),
                "total_comments": total_comments_int,
                "unreplied_comments": max(0, total_comments_int - published_int),
                "published_replies": published_int,
                "pending_approvals": int(pending_approvals or 0),
                "abstained_replies": int(abstained_replies or 0),
                "knowledge_sources": int(knowledge_sources or 0),
            },
            "automation": {
                "enabled": ws_settings.auto_reply_enabled,
                "poll_seconds": ws_settings.poll_seconds,
                "confidence_threshold": ws_settings.confidence_threshold,
            },
            "recent_comments": [
                {
                    "id": str(comment.id),
                    "author_name": comment.author_name,
                    "text": comment.text,
                    "video_title": video_title,
                    "published_at": (
                        comment.published_at.isoformat()
                        if comment.published_at
                        else None
                    ),
                    "reply_status": reply_status,
                }
                for comment, video_title, reply_status in recent_comment_rows
            ],
            "recent_replies": [
                {
                    "id": str(reply.id),
                    "comment_id": str(reply.comment_id),
                    "author_name": author_name,
                    "video_title": video_title,
                    "text": reply.approved_text or reply.generated_text or "",
                    "status": reply.status,
                    "error_message": reply.error_message,
                    "published_at": (
                        reply.published_at.isoformat()
                        if reply.published_at
                        else None
                    ),
                    "updated_at": (
                        reply.updated_at.isoformat() if reply.updated_at else None
                    ),
                }
                for reply, video_title, author_name in recent_reply_rows
            ],
        },
    }

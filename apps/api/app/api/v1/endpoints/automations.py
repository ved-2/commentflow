from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_current_workspace
from app.db.session import get_db
from app.models.reply_log import ReplyLog
from app.services.auto_reply_service import poll_workspace_comments
from app.services.workspace_settings_service import (
    WorkspaceAISettingsUpdate,
    get_workspace_settings,
    update_workspace_settings,
)


router = APIRouter(prefix="/automations", tags=["Automations"])


@router.get("/settings")
async def read_workspace_ai_settings(
    workspace: WorkspaceContext = Depends(get_current_workspace),
):
    """Return editable AI & auto-reply settings for the current workspace."""
    ws_settings = await get_workspace_settings(workspace.workspace.id)
    return {
        "success": True,
        "message": "Workspace AI settings retrieved.",
        "data": ws_settings.model_dump(),
    }


@router.patch("/settings")
async def save_workspace_ai_settings(
    payload: WorkspaceAISettingsUpdate,
    workspace: WorkspaceContext = Depends(get_current_workspace),
):
    """Persist editable AI & auto-reply settings for the current workspace."""
    updated = await update_workspace_settings(workspace.workspace.id, payload)
    return {
        "success": True,
        "message": "Workspace AI settings saved.",
        "data": updated.model_dump(),
    }


@router.get("/status")
async def get_automation_status(
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    workspace_id = workspace.workspace.id
    ws_settings = await get_workspace_settings(workspace_id)

    pending_approvals = await db.scalar(
        select(func.count(ReplyLog.id)).where(
            ReplyLog.workspace_id == workspace_id,
            ReplyLog.status.in_(["draft", "approved"]),
        )
    )
    published_replies = await db.scalar(
        select(func.count(ReplyLog.id)).where(
            ReplyLog.workspace_id == workspace_id,
            ReplyLog.status == "published",
        )
    )
    abstained_replies = await db.scalar(
        select(func.count(ReplyLog.id)).where(
            ReplyLog.workspace_id == workspace_id,
            ReplyLog.status == "abstained",
        )
    )

    return {
        "success": True,
        "message": "Automation status retrieved.",
        "data": {
            "enabled": ws_settings.auto_reply_enabled,
            "poll_seconds": ws_settings.poll_seconds,
            "confidence_threshold": ws_settings.confidence_threshold,
            "max_comments_per_video": ws_settings.max_comments_per_video,
            "semantic_cache_enabled": ws_settings.semantic_cache_enabled,
            "semantic_cache_threshold": ws_settings.semantic_cache_threshold,
            "semantic_cache_ttl_seconds": ws_settings.semantic_cache_ttl_seconds,
            "reply_style": ws_settings.reply_style,
            "pending_approvals": int(pending_approvals or 0),
            "published_replies": int(published_replies or 0),
            "abstained_replies": int(abstained_replies or 0),
        },
    }


@router.post("/poll-now")
async def trigger_automation_poll(
    confidence_threshold: float | None = Query(default=None, ge=0.0, le=1.0),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    """Immediately sync new comments and auto-reply above the threshold."""
    result = await poll_workspace_comments(
        db=db,
        workspace_id=workspace.workspace.id,
        confidence_threshold=confidence_threshold,
    )
    return {
        "success": True,
        "message": "Auto-sync and auto-reply cycle completed.",
        "data": result,
    }

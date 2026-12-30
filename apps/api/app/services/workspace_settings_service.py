"""Persistent per-workspace AI & automation settings backed by Redis."""

from __future__ import annotations

import json
import logging
from typing import Any
import uuid

from pydantic import BaseModel, Field
import redis.asyncio as redis

from app.core.config import get_settings


logger = logging.getLogger(__name__)

VALID_REPLY_STYLES = ("friendly", "professional", "casual", "technical", "concise")


class WorkspaceAISettings(BaseModel):
    auto_reply_enabled: bool = False
    poll_seconds: int = Field(default=120, ge=30, le=3600)
    confidence_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    max_comments_per_video: int = Field(default=10, ge=1, le=50)
    semantic_cache_enabled: bool = True
    semantic_cache_threshold: float = Field(default=0.92, ge=0.5, le=1.0)
    semantic_cache_ttl_seconds: int = Field(default=86400, ge=60, le=604800)
    reply_style: str = "friendly"


class WorkspaceAISettingsUpdate(BaseModel):
    auto_reply_enabled: bool | None = None
    poll_seconds: int | None = Field(default=None, ge=30, le=3600)
    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    max_comments_per_video: int | None = Field(default=None, ge=1, le=50)
    semantic_cache_enabled: bool | None = None
    semantic_cache_threshold: float | None = Field(default=None, ge=0.5, le=1.0)
    semantic_cache_ttl_seconds: int | None = Field(default=None, ge=60, le=604800)
    reply_style: str | None = None


def _settings_key(workspace_id: uuid.UUID) -> str:
    return f"commentflow:workspace_settings:{workspace_id}"


def _default_settings() -> WorkspaceAISettings:
    env = get_settings()
    return WorkspaceAISettings(
        auto_reply_enabled=env.AUTO_REPLY_ENABLED,
        poll_seconds=env.AUTO_REPLY_POLL_SECONDS,
        confidence_threshold=env.AUTO_REPLY_CONFIDENCE_THRESHOLD,
        max_comments_per_video=env.AUTO_REPLY_MAX_COMMENTS_PER_VIDEO,
        semantic_cache_enabled=env.SEMANTIC_CACHE_ENABLED,
        semantic_cache_threshold=env.SEMANTIC_CACHE_THRESHOLD,
        semantic_cache_ttl_seconds=env.SEMANTIC_CACHE_TTL_SECONDS,
        reply_style="friendly",
    )


async def _get_redis(client: Any | None = None) -> tuple[Any, bool]:
    if client is not None:
        return client, False
    return redis.from_url(get_settings().REDIS_URL, decode_responses=True), True


async def get_workspace_settings(
    workspace_id: uuid.UUID,
    *,
    redis_client: Any | None = None,
) -> WorkspaceAISettings:
    defaults = _default_settings()
    client, should_close = await _get_redis(redis_client)
    try:
        raw = await client.get(_settings_key(workspace_id))
        if not raw:
            return defaults
        data = json.loads(raw)
        merged = {**defaults.model_dump(), **data}
        if merged.get("reply_style") not in VALID_REPLY_STYLES:
            merged["reply_style"] = "friendly"
        return WorkspaceAISettings.model_validate(merged)
    except Exception:
        logger.warning("Unable to load workspace settings; using defaults", exc_info=True)
        return defaults
    finally:
        if should_close:
            await client.aclose()


async def update_workspace_settings(
    workspace_id: uuid.UUID,
    patch: WorkspaceAISettingsUpdate,
    *,
    redis_client: Any | None = None,
) -> WorkspaceAISettings:
    current = await get_workspace_settings(workspace_id, redis_client=redis_client)
    updates = patch.model_dump(exclude_none=True)
    if "reply_style" in updates and updates["reply_style"] not in VALID_REPLY_STYLES:
        updates["reply_style"] = "friendly"
    updated = WorkspaceAISettings.model_validate({**current.model_dump(), **updates})

    client, should_close = await _get_redis(redis_client)
    try:
        await client.set(_settings_key(workspace_id), updated.model_dump_json())
    finally:
        if should_close:
            await client.aclose()
    return updated

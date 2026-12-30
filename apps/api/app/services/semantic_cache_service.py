"""Per-video Redis semantic cache for repeated factual RAG questions."""

from __future__ import annotations

import json
import logging
import math
from typing import Any
import uuid

import redis.asyncio as redis

from app.core.config import get_settings
from app.schemas.knowledge import GroundedAnswerData


logger = logging.getLogger(__name__)


def _cache_key(workspace_id: uuid.UUID, video_id: uuid.UUID) -> str:
    return f"commentflow:semantic_cache:{workspace_id}:{video_id}"


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for a, b in zip(vec_a, vec_b):
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


async def _get_redis(client: Any | None = None) -> tuple[Any, bool]:
    if client is not None:
        return client, False
    settings = get_settings()
    return redis.from_url(settings.REDIS_URL, decode_responses=True), True


async def lookup_cached_answer(
    workspace_id: uuid.UUID,
    video_id: uuid.UUID,
    query_embedding: list[float],
    *,
    threshold: float | None = None,
    redis_client: Any | None = None,
) -> tuple[GroundedAnswerData, float] | None:
    """Return (cached_answer, similarity) if a close match exists for this video."""
    settings = get_settings()
    if not settings.SEMANTIC_CACHE_ENABLED:
        return None
    min_similarity = (
        settings.SEMANTIC_CACHE_THRESHOLD if threshold is None else threshold
    )

    client, should_close = await _get_redis(redis_client)
    try:
        raw_entries = await client.lrange(_cache_key(workspace_id, video_id), 0, -1)
        best_score = 0.0
        best_payload: dict[str, Any] | None = None
        for raw in raw_entries:
            try:
                entry = json.loads(raw)
                cached_embedding = entry.get("embedding")
                if not isinstance(cached_embedding, list):
                    continue
                score = cosine_similarity(query_embedding, cached_embedding)
                if score > best_score:
                    best_score = score
                    best_payload = entry.get("answer")
            except Exception:
                continue

        if best_payload is not None and best_score >= min_similarity:
            return GroundedAnswerData.model_validate(best_payload), best_score
        return None
    except Exception:
        logger.warning("Semantic cache lookup failed; falling back to RAG", exc_info=True)
        return None
    finally:
        if should_close:
            await client.aclose()


async def store_cached_answer(
    workspace_id: uuid.UUID,
    video_id: uuid.UUID,
    query_text: str,
    query_embedding: list[float],
    answer: GroundedAnswerData,
    *,
    ttl_seconds: int | None = None,
    redis_client: Any | None = None,
) -> None:
    """Cache a safe, non-abstained RAG answer for this video."""
    settings = get_settings()
    if not settings.SEMANTIC_CACHE_ENABLED:
        return

    key = _cache_key(workspace_id, video_id)
    entry = json.dumps(
        {
            "query": query_text,
            "embedding": query_embedding,
            "answer": answer.model_dump(mode="json"),
        }
    )

    client, should_close = await _get_redis(redis_client)
    try:
        await client.lpush(key, entry)
        await client.ltrim(key, 0, settings.SEMANTIC_CACHE_MAX_ENTRIES - 1)
        await client.expire(
            key,
            settings.SEMANTIC_CACHE_TTL_SECONDS
            if ttl_seconds is None
            else ttl_seconds,
        )
    except Exception:
        logger.warning("Semantic cache store failed", exc_info=True)
    finally:
        if should_close:
            await client.aclose()


async def invalidate_video_cache(
    workspace_id: uuid.UUID,
    video_id: uuid.UUID,
    *,
    redis_client: Any | None = None,
) -> None:
    """Clear cached RAG answers whenever a video's knowledge sources change."""
    client, should_close = await _get_redis(redis_client)
    try:
        await client.delete(_cache_key(workspace_id, video_id))
    except Exception:
        logger.warning("Semantic cache invalidation failed", exc_info=True)
    finally:
        if should_close:
            await client.aclose()

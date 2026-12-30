from types import SimpleNamespace
import uuid

import pytest

from app.schemas.knowledge import EvidenceAssessmentData, GroundedAnswerData
from app.services import comment_orchestrator_service as orchestrator
from app.services.semantic_cache_service import (
    cosine_similarity,
    invalidate_video_cache,
    lookup_cached_answer,
    store_cached_answer,
)


class FakeRedis:
    def __init__(self):
        self.store: dict[str, list[str]] = {}
        self.ttl: dict[str, int] = {}

    async def lrange(self, key, start, stop):
        return self.store.get(key, [])

    async def lpush(self, key, value):
        self.store.setdefault(key, []).insert(0, value)

    async def ltrim(self, key, start, stop):
        self.store[key] = self.store.get(key, [])[start : stop + 1]

    async def expire(self, key, seconds):
        self.ttl[key] = seconds

    async def delete(self, key):
        self.store.pop(key, None)
        self.ttl.pop(key, None)

    async def aclose(self):
        return None


def _sample_answer(text="We use Next.js, FastAPI, and PostgreSQL."):
    return GroundedAnswerData(
        answer=text,
        generation_status="generated",
        is_abstained=False,
        abstention_reason=None,
        citations=[],
        evidence_chunk_ids=[],
        model="gemini-3.5-flash-lite",
        evidence_assessment=EvidenceAssessmentData(
            is_sufficient=True,
            confidence_score=0.92,
            reason="Supported by PDF.",
            evidence_chunk_ids=[],
            missing_information=[],
            contradictions=[],
            assessment_method="gemini_structured_json",
            assessment_status="completed",
        ),
    )


def test_cosine_similarity_matches_identical_and_orthogonal_vectors():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine_similarity([], []) == 0.0


@pytest.mark.asyncio
async def test_semantic_cache_hit_miss_and_invalidation():
    fake_redis = FakeRedis()
    ws_id = uuid.uuid4()
    video_a = uuid.uuid4()
    video_b = uuid.uuid4()

    await store_cached_answer(
        ws_id,
        video_a,
        "What tech stack are you using?",
        [1.0, 0.1, 0.0],
        _sample_answer(),
        redis_client=fake_redis,
    )

    # Very similar question on the same video -> HIT
    hit = await lookup_cached_answer(
        ws_id,
        video_a,
        [0.99, 0.11, 0.0],
        threshold=0.92,
        redis_client=fake_redis,
    )
    assert hit is not None
    assert hit[0].answer == "We use Next.js, FastAPI, and PostgreSQL."
    assert hit[1] >= 0.92

    # Different question on the same video -> MISS
    miss = await lookup_cached_answer(
        ws_id,
        video_a,
        [0.0, 0.0, 1.0],
        threshold=0.92,
        redis_client=fake_redis,
    )
    assert miss is None

    # Same question on a DIFFERENT video -> MISS (strict per-video isolation)
    other_video = await lookup_cached_answer(
        ws_id,
        video_b,
        [1.0, 0.1, 0.0],
        threshold=0.92,
        redis_client=fake_redis,
    )
    assert other_video is None

    # Invalidating video_a clears its cache
    await invalidate_video_cache(ws_id, video_a, redis_client=fake_redis)
    after_invalidate = await lookup_cached_answer(
        ws_id,
        video_a,
        [1.0, 0.1, 0.0],
        threshold=0.92,
        redis_client=fake_redis,
    )
    assert after_invalidate is None


@pytest.mark.asyncio
async def test_orchestrator_uses_semantic_cache_hit_without_calling_rag(monkeypatch):
    async def fake_classify(*args, **kwargs):
        return orchestrator.CommentClassification(
            intent="technical_question",
            sentiment="neutral",
            confidence=0.94,
            route="rag",
            requires_human_approval=False,
        )

    async def fake_embed(text):
        return [1.0, 0.0, 0.0]

    async def fake_lookup(*args, **kwargs):
        return _sample_answer("Cached grounded answer!"), 0.97

    async def fail_rag(*args, **kwargs):
        raise AssertionError("RAG must not run on a semantic cache hit")

    monkeypatch.setattr(orchestrator, "classify_comment_intent", fake_classify)
    monkeypatch.setattr(orchestrator, "generate_query_embedding", fake_embed)
    monkeypatch.setattr(orchestrator, "lookup_cached_answer", fake_lookup)
    monkeypatch.setattr(orchestrator, "generate_comment_reply", fail_rag)

    video = SimpleNamespace(id=uuid.uuid4(), title="Demo")
    result = await orchestrator.orchestrate_comment_reply(
        db=None,
        workspace_id=uuid.uuid4(),
        video=video,
        comment_text="Which tech stack did you use?",
    )
    assert result.route == "rag_cache"
    assert result.answer.answer == "Cached grounded answer!"
    assert result.answer.is_abstained is False

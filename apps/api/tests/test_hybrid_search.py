from types import SimpleNamespace
import uuid

import pytest

from app.schemas.knowledge import HybridSearchItem, HybridSearchRequest
from app.services import hybrid_search_service as search
from app.services.keyword_search_service import KeywordChunkSearchResult
from app.services.vector_search_service import ChunkSearchResult


class FakeDatabase:
    pass


def make_chunk(content, index=0):
    return SimpleNamespace(
        id=uuid.uuid4(),
        source_id=uuid.uuid4(),
        chunk_index=index,
        content=content,
        token_count=3,
        page_number=None,
        start_time_seconds=10,
        end_time_seconds=20,
        section_title=None,
        metadata_json={"language": "en"},
    )


@pytest.mark.asyncio
async def test_hybrid_search_deduplicates_and_combines_rrf_scores(monkeypatch):
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    shared = make_chunk("shared", 0)
    dense_only = make_chunk("dense", 1)
    sparse_only = make_chunk("sparse", 2)

    async def dense(*_args, **_kwargs):
        return [
            ChunkSearchResult(shared, document_id, 0.91),
            ChunkSearchResult(dense_only, document_id, 0.72),
        ]

    async def sparse(*_args, **_kwargs):
        return [
            KeywordChunkSearchResult(shared, document_id, 0.81),
            KeywordChunkSearchResult(sparse_only, document_id, 0.44),
        ]

    monkeypatch.setattr(search, "search_transcript_chunks", dense)
    monkeypatch.setattr(search, "search_keyword_chunks", sparse)

    results = await search.search_hybrid_chunks(
        FakeDatabase(), workspace_id, "transcript ingestion", rrf_k=60
    )

    assert [result.chunk.content for result in results] == [
        "shared",
        "dense",
        "sparse",
    ]
    assert len(results) == 3
    assert results[0].rrf_score == pytest.approx(1 / 61 + 1 / 61)
    assert results[0].dense_similarity == 0.91
    assert results[0].sparse_score == 0.81
    assert (results[0].dense_rank, results[0].sparse_rank) == (1, 1)
    assert results[1].rrf_score == pytest.approx(1 / 62)
    assert results[1].dense_rank == 2
    assert results[1].sparse_rank is None
    assert results[2].sparse_rank == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("dense_empty,sparse_empty", [(True, False), (False, True), (True, True)])
async def test_hybrid_search_handles_empty_retrieval_lists(
    monkeypatch, dense_empty, sparse_empty
):
    chunk = make_chunk("available")
    document_id = uuid.uuid4()

    async def dense(*_args, **_kwargs):
        return [] if dense_empty else [ChunkSearchResult(chunk, document_id, 0.5)]

    async def sparse(*_args, **_kwargs):
        return [] if sparse_empty else [KeywordChunkSearchResult(chunk, document_id, 0.5)]

    monkeypatch.setattr(search, "search_transcript_chunks", dense)
    monkeypatch.setattr(search, "search_keyword_chunks", sparse)

    results = await search.search_hybrid_chunks(
        FakeDatabase(), uuid.uuid4(), "query"
    )
    assert len(results) == (0 if dense_empty and sparse_empty else 1)


@pytest.mark.asyncio
async def test_hybrid_search_passes_candidate_and_scope_filters(monkeypatch):
    calls = []

    async def dense(*args, **kwargs):
        calls.append(("dense", args, kwargs))
        return []

    async def sparse(*args, **kwargs):
        calls.append(("sparse", args, kwargs))
        return []

    monkeypatch.setattr(search, "search_transcript_chunks", dense)
    monkeypatch.setattr(search, "search_keyword_chunks", sparse)
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    source_id = uuid.uuid4()

    await search.search_hybrid_chunks(
        FakeDatabase(),
        workspace_id,
        "query",
        top_k=3,
        candidate_limit=17,
        document_id=document_id,
        source_id=source_id,
    )

    assert [call[0] for call in calls] == ["dense", "sparse"]
    for _, args, kwargs in calls:
        assert args[1] == workspace_id
        assert kwargs == {
            "top_k": 17,
            "document_id": document_id,
            "source_id": source_id,
        }


@pytest.mark.asyncio
async def test_hybrid_search_validates_query_and_limits():
    with pytest.raises(search.HybridSearchValidationError):
        await search.search_hybrid_chunks(FakeDatabase(), uuid.uuid4(), " ")
    with pytest.raises(search.HybridSearchValidationError):
        await search.search_hybrid_chunks(
            FakeDatabase(), uuid.uuid4(), "query", top_k=0
        )
    with pytest.raises(search.HybridSearchValidationError):
        await search.search_hybrid_chunks(
            FakeDatabase(), uuid.uuid4(), "query", candidate_limit=51
        )


@pytest.mark.asyncio
async def test_hybrid_search_reranks_after_rrf_and_preserves_scores(monkeypatch):
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    first = make_chunk("first", 0)
    second = make_chunk("second", 1)

    async def dense(*_args, **_kwargs):
        return [
            ChunkSearchResult(first, document_id, 0.9),
            ChunkSearchResult(second, document_id, 0.8),
        ]

    async def sparse(*_args, **_kwargs):
        return [KeywordChunkSearchResult(first, document_id, 0.7)]

    async def rerank(_query, candidates):
        candidates[0].rerank_score = 0.2
        candidates[1].rerank_score = 0.95
        return [candidates[1], candidates[0]]

    monkeypatch.setattr(search, "search_transcript_chunks", dense)
    monkeypatch.setattr(search, "search_keyword_chunks", sparse)
    monkeypatch.setattr(search.settings, "RERANKING_ENABLED", True)
    monkeypatch.setattr(search, "rerank_candidates", rerank)

    results = await search.search_hybrid_chunks(
        FakeDatabase(), workspace_id, "query", top_k=2
    )

    assert [result.chunk.content for result in results] == ["second", "first"]
    assert results[0].rerank_score == 0.95
    assert results[0].dense_similarity == 0.8
    assert results[0].sparse_score is None
    assert results[0].rrf_score == pytest.approx(1 / 62)
    assert results[1].rerank_score == 0.2
    assert results[1].sparse_score == 0.7
    assert results[1].rrf_score == pytest.approx(1 / 61 + 1 / 61)


@pytest.mark.asyncio
async def test_hybrid_search_falls_back_to_rrf_when_reranker_fails(monkeypatch):
    document_id = uuid.uuid4()
    first = make_chunk("first", 0)
    second = make_chunk("second", 1)

    async def dense(*_args, **_kwargs):
        return [
            ChunkSearchResult(first, document_id, 0.9),
            ChunkSearchResult(second, document_id, 0.8),
        ]

    async def sparse(*_args, **_kwargs):
        return []

    async def rerank(*_args, **_kwargs):
        raise search.RerankingError("provider unavailable")

    monkeypatch.setattr(search, "search_transcript_chunks", dense)
    monkeypatch.setattr(search, "search_keyword_chunks", sparse)
    monkeypatch.setattr(search.settings, "RERANKING_ENABLED", True)
    monkeypatch.setattr(search, "rerank_candidates", rerank)

    results = await search.search_hybrid_chunks(
        FakeDatabase(), uuid.uuid4(), "query", top_k=1
    )
    assert [result.chunk.content for result in results] == ["first"]
    assert results[0].rerank_score is None


@pytest.mark.asyncio
async def test_hybrid_search_skips_reranker_when_disabled(monkeypatch):
    document_id = uuid.uuid4()
    chunk = make_chunk("candidate", 0)

    async def dense(*_args, **_kwargs):
        return [ChunkSearchResult(chunk, document_id, 0.9)]

    async def sparse(*_args, **_kwargs):
        return []

    async def unexpected_rerank(*_args, **_kwargs):
        raise AssertionError("reranker should be disabled")

    monkeypatch.setattr(search, "search_transcript_chunks", dense)
    monkeypatch.setattr(search, "search_keyword_chunks", sparse)
    monkeypatch.setattr(search.settings, "RERANKING_ENABLED", False)
    monkeypatch.setattr(search, "rerank_candidates", unexpected_rerank)

    results = await search.search_hybrid_chunks(
        FakeDatabase(), uuid.uuid4(), "query"
    )
    assert len(results) == 1
    assert results[0].rerank_score is None


def test_hybrid_request_and_response_fields():
    request = HybridSearchRequest(
        query="  transcript ingestion  ", candidate_limit=20
    )
    assert request.query == "transcript ingestion"
    assert request.rrf_k == 60
    assert {"rrf_score", "dense_similarity", "sparse_keyword_relevance"}.issubset(
        set(HybridSearchItem.model_fields)
    )

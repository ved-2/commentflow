from types import SimpleNamespace
import uuid

import pytest

from app.services import reranking_service as reranker
from app.services.hybrid_search_service import HybridChunkSearchResult


def make_candidate(content, rrf_score):
    chunk = SimpleNamespace(
        id=uuid.uuid4(),
        chunk_index=0,
        content=content,
    )
    return HybridChunkSearchResult(
        chunk=chunk,
        document_id=uuid.uuid4(),
        rrf_score=rrf_score,
        dense_similarity=0.5,
        sparse_score=0.4,
        dense_rank=1,
        sparse_rank=2,
    )


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self, response=None, error=None):
        self.models = FakeModels(response, error)


@pytest.mark.asyncio
async def test_reranker_orders_candidates_and_preserves_retrieval_fields():
    first = make_candidate("not as relevant", 0.02)
    second = make_candidate("direct answer", 0.03)
    client = FakeClient(FakeResponse('[{"score": 0.2}, {"score": 0.9}]'))

    results = await reranker.rerank_candidates(
        "how does ingestion work?", [first, second], client=client
    )

    assert results == [second, first]
    assert second.rerank_score == pytest.approx(0.9)
    assert first.rrf_score == 0.02
    assert first.dense_similarity == 0.5
    assert first.sparse_score == 0.4
    assert first.dense_rank == 1
    assert first.sparse_rank == 2
    assert "how does ingestion work?" in client.models.calls[0]["contents"]


@pytest.mark.asyncio
async def test_reranker_handles_empty_candidates_without_calling_model():
    client = FakeClient()
    assert await reranker.rerank_candidates("query", [], client=client) == []
    assert client.models.calls == []


@pytest.mark.asyncio
async def test_reranker_reports_provider_failures():
    client = FakeClient(error=RuntimeError("API unavailable"))
    with pytest.raises(reranker.RerankingError):
        await reranker.rerank_candidates(
            "query", [make_candidate("candidate", 0.1)], client=client
        )


@pytest.mark.asyncio
async def test_reranker_rejects_malformed_model_output():
    client = FakeClient(FakeResponse('{"scores": [{"score": 0.5}]}'))
    candidates = [
        make_candidate("one", 0.1),
        make_candidate("two", 0.2),
    ]
    with pytest.raises(reranker.RerankingError):
        await reranker.rerank_candidates("query", candidates, client=client)

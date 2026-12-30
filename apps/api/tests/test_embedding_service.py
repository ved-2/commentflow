from types import SimpleNamespace
import uuid

import pytest

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource
from app.services import embedding_service as embeddings


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        return self.value or []


class FakeDatabase:
    def __init__(self, workspace_id, document, source, chunks):
        self.workspace_id = workspace_id
        self.document = document
        self.source = source
        self.chunks = chunks
        self.jobs = []

    async def execute(self, statement):
        entity = statement.column_descriptions[0]["entity"]
        if entity is Document:
            value = (
                self.document
                if self.document.workspace_id == self.workspace_id
                else None
            )
        elif entity is KnowledgeSource:
            value = (
                self.source
                if self.source.workspace_id == self.workspace_id
                else None
            )
        elif entity is DocumentChunk:
            value = self.chunks
        else:
            raise AssertionError(f"Unexpected query entity: {entity}")
        return FakeResult(value)

    def add(self, instance):
        if isinstance(instance, KnowledgeJob):
            self.jobs.append(instance)

    async def flush(self):
        return None


def make_records(workspace_id, chunk_count=2):
    source = SimpleNamespace(id=uuid.uuid4(), workspace_id=workspace_id)
    document = SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
    )
    chunks = [
        SimpleNamespace(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            source_id=source.id,
            chunk_index=index,
            content=f"chunk {index}",
            embedding=None,
            metadata_json={"timestamp": index},
        )
        for index in range(chunk_count)
    ]
    return document, source, chunks


@pytest.mark.asyncio
async def test_generates_and_stores_768_dimensional_embeddings(monkeypatch):
    workspace_id = uuid.uuid4()
    document, source, chunks = make_records(workspace_id)
    db = FakeDatabase(workspace_id, document, source, chunks)
    requests = []

    async def generate_batch(_client, texts):
        requests.append(texts)
        return [[float(index)] * 768 for index in range(len(texts))]

    monkeypatch.setattr(embeddings, "_generate_batch", generate_batch)

    result = await embeddings.embed_document_chunks(
        db, workspace_id, document.id, client=object()
    )

    assert result.embedded_count == 2
    assert result.skipped_count == 0
    assert len(requests) == 1
    assert all(len(chunk.embedding) == 768 for chunk in chunks)
    assert chunks[0].metadata_json["embedding"] == {
        "model": "gemini-embedding-001",
        "dimensions": 768,
        "task_type": "RETRIEVAL_DOCUMENT",
        "generated_at": chunks[0].metadata_json["embedding"]["generated_at"],
    }
    assert db.jobs[0].status == "completed"
    assert db.jobs[0].result["dimensions"] == 768


@pytest.mark.asyncio
async def test_skips_valid_embeddings_and_reembeds_when_requested(monkeypatch):
    workspace_id = uuid.uuid4()
    document, source, chunks = make_records(workspace_id)
    chunks[0].embedding = [0.25] * 768
    db = FakeDatabase(workspace_id, document, source, chunks)
    requests = []

    async def generate_batch(_client, texts):
        requests.append(texts)
        return [[1.0] * 768 for _ in texts]

    monkeypatch.setattr(embeddings, "_generate_batch", generate_batch)

    skipped = await embeddings.embed_document_chunks(
        db, workspace_id, document.id, client=object()
    )
    reembedded = await embeddings.embed_document_chunks(
        db, workspace_id, document.id, reembed=True, client=object()
    )

    assert skipped.embedded_count == 1
    assert skipped.skipped_count == 1
    assert requests[0] == ["chunk 1"]
    assert reembedded.embedded_count == 2
    assert reembedded.skipped_count == 0
    assert requests[1] == ["chunk 0", "chunk 1"]


@pytest.mark.asyncio
async def test_retries_rate_limits_with_exponential_backoff(monkeypatch):
    calls = 0
    delays = []

    class RateLimitedError(Exception):
        status_code = 429

    async def generate_batch(_client, _texts):
        nonlocal calls
        calls += 1
        if calls < 3:
            raise RateLimitedError("rate limited")
        return [[1.0] * 768]

    async def sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(embeddings, "_generate_batch", generate_batch)

    result = await embeddings._generate_batch_with_retry(
        object(), ["text"], sleep=sleep
    )

    assert len(result[0]) == 768
    assert calls == 3
    assert delays == [1.0, 2.0]


@pytest.mark.asyncio
async def test_dimension_mismatch_marks_job_failed(monkeypatch):
    workspace_id = uuid.uuid4()
    document, source, chunks = make_records(workspace_id, chunk_count=1)
    db = FakeDatabase(workspace_id, document, source, chunks)

    async def generate_batch(_client, _texts):
        return [[1.0] * 767]

    monkeypatch.setattr(embeddings, "_generate_batch", generate_batch)

    with pytest.raises(embeddings.EmbeddingGenerationError):
        await embeddings.embed_document_chunks(
            db, workspace_id, document.id, client=object()
        )

    assert db.jobs[0].status == "failed"
    assert "dimension" in db.jobs[0].error_message


@pytest.mark.asyncio
async def test_workspace_isolation_prevents_embedding(monkeypatch):
    requested_workspace_id = uuid.uuid4()
    document, source, chunks = make_records(uuid.uuid4(), chunk_count=1)
    db = FakeDatabase(requested_workspace_id, document, source, chunks)

    async def generate_batch(_client, _texts):
        raise AssertionError("Gemini must not be called")

    monkeypatch.setattr(embeddings, "_generate_batch", generate_batch)

    with pytest.raises(embeddings.EmbeddingDocumentNotFoundError):
        await embeddings.embed_document_chunks(
            db, requested_workspace_id, document.id, client=object()
        )

    assert db.jobs == []


@pytest.mark.asyncio
async def test_empty_chunk_set_marks_job_failed():
    workspace_id = uuid.uuid4()
    document, source, chunks = make_records(workspace_id, chunk_count=0)
    db = FakeDatabase(workspace_id, document, source, chunks)

    with pytest.raises(embeddings.EmbeddingGenerationError):
        await embeddings.embed_document_chunks(
            db, workspace_id, document.id, client=object()
        )

    assert db.jobs[0].status == "failed"

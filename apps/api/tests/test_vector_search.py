from types import SimpleNamespace
import uuid

import pytest

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.channel import Channel
from app.models.user import User
from app.models.video import Video
from app.models.workspace import Workspace
from app.models.knowledge_source import KnowledgeSource
from app.services import embedding_service as embeddings
from app.services import vector_search_service as search


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeDatabase:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None

    async def execute(self, statement):
        self.statement = statement
        return FakeResult(self.rows)


def make_chunk(workspace_id, source_id, content, index=0):
    return SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source_id,
        chunk_index=index,
        content=content,
        token_count=3,
        start_time_seconds=10,
        end_time_seconds=20,
        section_title=None,
        metadata_json={"embedding": {"model": "gemini-embedding-001"}},
    )


@pytest.mark.asyncio
async def test_search_returns_ranked_chunk_fields_and_applies_top_k(monkeypatch):
    workspace_id = uuid.uuid4()
    source_id = uuid.uuid4()
    document_id = uuid.uuid4()
    first = make_chunk(workspace_id, source_id, "relevant answer", 0)
    second = make_chunk(workspace_id, source_id, "less relevant answer", 1)
    db = FakeDatabase([
        (first, document_id, 0.1),
        (second, document_id, 0.35),
    ])
    captured = {}

    async def query_embedding(query_text, *, client=None):
        captured["query"] = query_text
        return [0.25] * 768

    monkeypatch.setattr(search, "generate_query_embedding", query_embedding)

    results = await search.search_transcript_chunks(
        db,
        workspace_id,
        "  how does this work?  ",
        top_k=2,
        source_id=source_id,
    )

    assert captured["query"] == "how does this work?"
    assert [item.chunk.content for item in results] == [
        "relevant answer",
        "less relevant answer",
    ]
    assert results[0].similarity == pytest.approx(0.9)
    assert results[0].document_id == document_id
    assert results[0].chunk.start_time_seconds == 10
    assert results[0].chunk.end_time_seconds == 20
    assert "workspace_id" in str(db.statement)
    assert "source_id" in str(db.statement)


@pytest.mark.asyncio
async def test_search_returns_empty_list_when_no_chunks_match(monkeypatch):
    async def query_embedding(_query_text, *, client=None):
        return [0.0] * 768

    monkeypatch.setattr(search, "generate_query_embedding", query_embedding)

    results = await search.search_transcript_chunks(
        FakeDatabase([]), uuid.uuid4(), "nothing here"
    )

    assert results == []


@pytest.mark.asyncio
async def test_search_rejects_invalid_query_and_top_k():
    with pytest.raises(search.SearchValidationError):
        await search.search_transcript_chunks(
            FakeDatabase([]), uuid.uuid4(), "   "
        )

    with pytest.raises(search.SearchValidationError):
        await search.search_transcript_chunks(
            FakeDatabase([]), uuid.uuid4(), "question", top_k=51
        )


@pytest.mark.asyncio
async def test_query_embedding_uses_gemini_query_configuration(monkeypatch):
    captured = {}

    async def generate_batch_with_retry(
        _client, texts, *, task_type, **_kwargs
    ):
        captured["texts"] = texts
        captured["task_type"] = task_type
        return [[0.5] * 768]

    monkeypatch.setattr(
        embeddings,
        "_generate_batch_with_retry",
        generate_batch_with_retry,
    )

    vector = await embeddings.generate_query_embedding(
        "what is this?", client=object()
    )

    assert len(vector) == 768
    assert captured == {
        "texts": ["what is this?"],
        "task_type": "RETRIEVAL_QUERY",
    }


def test_search_statement_uses_cosine_distance(monkeypatch):
    workspace_id = uuid.uuid4()
    source_id = uuid.uuid4()
    document_id = uuid.uuid4()
    chunk = make_chunk(workspace_id, source_id, "content")
    db = FakeDatabase([(chunk, document_id, 0.0)])

    async def query_embedding(_query_text, *, client=None):
        return [0.1] * 768

    monkeypatch.setattr(search, "generate_query_embedding", query_embedding)

    import asyncio

    asyncio.run(
        search.search_transcript_chunks(
            db, workspace_id, "question", client=object()
        )
    )

    assert "cosine_distance" in str(db.statement)


@pytest.mark.asyncio
async def test_postgres_pgvector_search_returns_cosine_ranked_chunks(
    db_session,
    monkeypatch,
):
    workspace_id = uuid.uuid4()
    user = User(
        id=uuid.uuid4(),
        email=f"{uuid.uuid4()}@example.com",
        full_name="Vector Search Test",
        is_active=True,
    )
    workspace = Workspace(
        id=workspace_id,
        name="Vector Search Workspace",
        slug=f"vector-search-{uuid.uuid4()}",
        created_by=user.id,
    )
    channel = Channel(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        youtube_channel_id=f"channel-{uuid.uuid4()}",
        title="Test Channel",
        is_active=True,
    )
    video = Video(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        channel_id=channel.id,
        youtube_video_id=f"video-{uuid.uuid4()}",
        title="Test Video",
    )
    source = KnowledgeSource(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        video_id=video.id,
        name="Test Transcript",
        source_type="transcript",
        scope="video",
        status="ready",
    )
    document = Document(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        filename="test.txt",
        mime_type="text/plain",
        file_size_bytes=20,
        extraction_status="completed",
        extracted_text="relevant unrelated",
    )
    first = DocumentChunk(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        chunk_index=0,
        content="relevant",
        embedding=[1.0] + [0.0] * 767,
        token_count=1,
        start_time_seconds=4,
        end_time_seconds=8,
    )
    second = DocumentChunk(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        chunk_index=1,
        content="unrelated",
        embedding=[0.0, 1.0] + [0.0] * 766,
        token_count=1,
        start_time_seconds=9,
        end_time_seconds=12,
    )
    db_session.add_all([user, workspace])
    await db_session.flush()
    db_session.add(channel)
    await db_session.flush()
    db_session.add(video)
    await db_session.flush()
    db_session.add(source)
    await db_session.flush()
    db_session.add_all([document, first, second])
    await db_session.flush()

    async def query_embedding(_query_text, *, client=None):
        return [1.0] + [0.0] * 767

    monkeypatch.setattr(search, "generate_query_embedding", query_embedding)

    results = await search.search_transcript_chunks(
        db_session,
        workspace_id,
        "find the relevant passage",
        top_k=2,
    )

    assert [result.chunk.content for result in results] == [
        "relevant",
        "unrelated",
    ]
    assert results[0].similarity == pytest.approx(1.0)
    assert results[0].chunk.start_time_seconds == 4

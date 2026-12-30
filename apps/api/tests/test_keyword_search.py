import uuid
from types import SimpleNamespace

import pytest

from app.models.channel import Channel
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_source import KnowledgeSource
from app.models.user import User
from app.models.video import Video
from app.models.workspace import Workspace
from app.services import keyword_search_service as search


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
        page_number=None,
        start_time_seconds=10,
        end_time_seconds=20,
        section_title=None,
        metadata_json={"language": "en"},
    )


@pytest.mark.asyncio
async def test_keyword_search_uses_english_websearch_and_rank():
    workspace_id = uuid.uuid4()
    source_id = uuid.uuid4()
    document_id = uuid.uuid4()
    chunk = make_chunk(workspace_id, source_id, "transcript ingestion", 2)
    db = FakeDatabase([(chunk, document_id, 0.8125)])

    results = await search.search_keyword_chunks(
        db,
        workspace_id,
        "How does transcript ingestion work?",
        top_k=5,
        source_id=source_id,
    )

    sql = str(db.statement).lower()
    assert "to_tsvector" in sql
    assert "websearch_to_tsquery" in sql
    assert "ts_rank_cd" in sql
    assert "workspace_id" in sql
    assert "source_id" in sql
    assert results[0].chunk.content == "transcript ingestion"
    assert results[0].score == pytest.approx(0.8125)


@pytest.mark.asyncio
async def test_keyword_search_returns_empty_for_blank_or_stop_word_query():
    db = FakeDatabase([])

    assert await search.search_keyword_chunks(db, uuid.uuid4(), "   ") == []
    assert db.statement is None


@pytest.mark.asyncio
async def test_keyword_search_returns_empty_when_no_chunks_match():
    results = await search.search_keyword_chunks(
        FakeDatabase([]), uuid.uuid4(), "this keyword does not exist"
    )
    assert results == []


@pytest.mark.asyncio
async def test_keyword_search_validates_top_k():
    with pytest.raises(search.KeywordSearchValidationError):
        await search.search_keyword_chunks(
            FakeDatabase([]), uuid.uuid4(), "transcript", top_k=0
        )
    with pytest.raises(search.KeywordSearchValidationError):
        await search.search_keyword_chunks(
            FakeDatabase([]), uuid.uuid4(), "transcript", top_k=51
        )


def test_keyword_search_request_allows_empty_query_and_caps_top_k():
    from app.schemas.knowledge import KeywordSearchRequest

    assert KeywordSearchRequest().query == ""
    assert KeywordSearchRequest(top_k=50).top_k == 50

    with pytest.raises(ValueError):
        KeywordSearchRequest(top_k=51)


@pytest.mark.asyncio
async def test_postgres_keyword_search_matches_and_ranks_transcript_chunks(
    db_session,
):
    workspace_id = uuid.uuid4()
    user = User(
        id=uuid.uuid4(),
        email=f"{uuid.uuid4()}@example.com",
        full_name="Keyword Search Test",
        is_active=True,
    )
    workspace = Workspace(
        id=workspace_id,
        name="Keyword Search Workspace",
        slug=f"keyword-search-{uuid.uuid4()}",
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
        filename="transcript.txt",
        mime_type="text/plain",
        file_size_bytes=100,
        extraction_status="completed",
    )
    first = DocumentChunk(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        chunk_index=0,
        content="Transcript ingestion downloads and stores transcript segments.",
    )
    second = DocumentChunk(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        chunk_index=1,
        content="Transcript ingestion creates searchable transcript chunks.",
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

    results = await search.search_keyword_chunks(
        db_session,
        workspace_id,
        "transcript ingestion",
        top_k=2,
        document_id=document.id,
        source_id=source.id,
    )

    assert len(results) == 2
    assert {item.chunk.id for item in results} == {first.id, second.id}
    assert all(item.score > 0 for item in results)
    assert await search.search_keyword_chunks(
        db_session, workspace_id, "the and of"
    ) == []

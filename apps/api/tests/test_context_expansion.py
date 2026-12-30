from types import SimpleNamespace
import uuid

import pytest

from app.core.config import settings
from app.models.channel import Channel
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_source import KnowledgeSource
from app.models.user import User
from app.models.video import Video
from app.models.workspace import Workspace
from app.services.context_expansion_service import (
    ContextExpansionValidationError,
    expand_context,
)
from app.services.hybrid_search_service import HybridChunkSearchResult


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


def make_chunk(workspace_id, source_id, index, content=None):
    return SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source_id,
        chunk_index=index,
        content=content or f"chunk {index}",
        token_count=3,
        page_number=None,
        start_time_seconds=index * 10,
        end_time_seconds=index * 10 + 9,
        section_title=None,
        metadata_json={"index": index},
    )


def make_result(chunk, document_id, *, rrf=0.02):
    return HybridChunkSearchResult(
        chunk=chunk,
        document_id=document_id,
        rrf_score=rrf,
        rerank_score=0.8,
        dense_similarity=0.7,
        sparse_score=0.6,
        dense_rank=1,
        sparse_rank=2,
    )


@pytest.mark.asyncio
async def test_context_expansion_adds_neighbors_deduplicates_and_orders():
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    source_id = uuid.uuid4()
    chunks = [make_chunk(workspace_id, source_id, index) for index in range(5)]
    original = make_result(chunks[2], document_id)
    db = FakeDatabase([(chunk, document_id) for chunk in chunks])

    expanded = await expand_context(
        db,
        workspace_id,
        [original],
        previous_chunks=1,
        next_chunks=1,
        document_id=document_id,
        source_id=source_id,
    )

    assert [item.chunk.chunk_index for item in expanded] == [1, 2, 3]
    assert [item.is_original_retrieval for item in expanded] == [
        False,
        True,
        False,
    ]
    assert expanded[1].original_rank == 1
    assert expanded[1].rrf_score == original.rrf_score
    assert expanded[1].dense_similarity == original.dense_similarity
    assert expanded[0].rrf_score is None
    assert expanded[2].rerank_score is None
    assert [item.transcript_order for item in expanded] == [1, 2, 3]


@pytest.mark.asyncio
async def test_context_expansion_overlapping_ranges_have_no_duplicates():
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    source_id = uuid.uuid4()
    chunks = [make_chunk(workspace_id, source_id, index) for index in range(5)]
    results = [
        make_result(chunks[1], document_id, rrf=0.03),
        make_result(chunks[2], document_id, rrf=0.02),
    ]
    db = FakeDatabase([(chunk, document_id) for chunk in chunks])

    expanded = await expand_context(
        db,
        workspace_id,
        results,
        previous_chunks=1,
        next_chunks=1,
    )

    assert [item.chunk.chunk_index for item in expanded] == [0, 1, 2, 3]
    assert len({item.chunk.id for item in expanded}) == 4
    assert [item.original_rank for item in expanded if item.is_original_retrieval] == [
        1,
        2,
    ]


@pytest.mark.asyncio
async def test_context_expansion_handles_first_last_and_missing_neighbors():
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    source_id = uuid.uuid4()
    first = make_chunk(workspace_id, source_id, 0)
    last = make_chunk(workspace_id, source_id, 4)
    db = FakeDatabase([(first, document_id), (last, document_id)])

    expanded = await expand_context(
        db,
        workspace_id,
        [make_result(first, document_id), make_result(last, document_id)],
        previous_chunks=1,
        next_chunks=1,
    )

    assert [item.chunk.chunk_index for item in expanded] == [0, 4]


@pytest.mark.asyncio
async def test_context_expansion_separates_documents_and_filters_scope():
    workspace_id = uuid.uuid4()
    other_workspace_id = uuid.uuid4()
    first_document_id = uuid.uuid4()
    second_document_id = uuid.uuid4()
    source_id = uuid.uuid4()
    first = make_chunk(workspace_id, source_id, 4)
    first_neighbor = make_chunk(workspace_id, source_id, 3)
    other_workspace_chunk = make_chunk(other_workspace_id, source_id, 3)
    second_source_id = uuid.uuid4()
    second = make_chunk(workspace_id, second_source_id, 1)
    db = FakeDatabase([
        (first_neighbor, first_document_id),
        (first, first_document_id),
        (second, second_document_id),
        (other_workspace_chunk, first_document_id),
    ])

    expanded = await expand_context(
        db,
        workspace_id,
        [
            make_result(first, first_document_id),
            make_result(second, second_document_id),
        ],
        previous_chunks=1,
        next_chunks=1,
        document_id=first_document_id,
        source_id=source_id,
    )

    assert [item.document_id for item in expanded] == [
        first_document_id,
        first_document_id,
    ]
    assert all(item.chunk.workspace_id == workspace_id for item in expanded)
    assert [item.chunk.chunk_index for item in expanded] == [3, 4]
    assert "workspace_id" in str(db.statement)
    assert "document_id" in str(db.statement)
    assert "source_id" in str(db.statement)


@pytest.mark.asyncio
async def test_context_expansion_can_be_disabled_with_zero_ranges():
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    source_id = uuid.uuid4()
    original = make_result(make_chunk(workspace_id, source_id, 2), document_id)
    db = FakeDatabase([])

    expanded = await expand_context(
        db,
        workspace_id,
        [original],
        previous_chunks=0,
        next_chunks=0,
    )

    assert len(expanded) == 1
    assert expanded[0].is_original_retrieval is True
    assert expanded[0].rrf_score == original.rrf_score
    assert db.statement is None


@pytest.mark.asyncio
async def test_context_expansion_rejects_invalid_configuration():
    with pytest.raises(ContextExpansionValidationError):
        await expand_context(
            FakeDatabase([]),
            uuid.uuid4(),
            [],
            previous_chunks=-1,
        )


@pytest.mark.asyncio
async def test_postgres_context_expansion_is_document_scoped(db_session):
    workspace_id = uuid.uuid4()
    user = User(
        id=uuid.uuid4(),
        email=f"{uuid.uuid4()}@example.com",
        full_name="Context Expansion Test",
        is_active=True,
    )
    workspace = Workspace(
        id=workspace_id,
        name="Context Workspace",
        slug=f"context-{uuid.uuid4()}",
        created_by=user.id,
    )
    channel = Channel(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        youtube_channel_id=f"channel-{uuid.uuid4()}",
        title="Context Channel",
        is_active=True,
    )
    video = Video(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        channel_id=channel.id,
        youtube_video_id=f"video-{uuid.uuid4()}",
        title="Context Video",
    )
    source = KnowledgeSource(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        video_id=video.id,
        name="Context Transcript",
        source_type="transcript",
        scope="video",
        status="ready",
    )
    document = Document(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        filename="context.txt",
        mime_type="text/plain",
        file_size_bytes=50,
        extraction_status="completed",
    )
    chunks = [
        DocumentChunk(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            source_id=source.id,
            chunk_index=index,
            content=f"Transcript context {index}",
            start_time_seconds=index * 10,
            end_time_seconds=index * 10 + 9,
            metadata_json={"index": index},
        )
        for index in range(4)
    ]
    db_session.add_all([user, workspace])
    await db_session.flush()
    db_session.add(channel)
    await db_session.flush()
    db_session.add(video)
    await db_session.flush()
    db_session.add(source)
    await db_session.flush()
    db_session.add_all([document, *chunks])
    await db_session.flush()

    expanded = await expand_context(
        db_session,
        workspace_id,
        [make_result(chunks[1], document.id)],
        previous_chunks=1,
        next_chunks=1,
        document_id=document.id,
        source_id=source.id,
    )

    assert [item.chunk.chunk_index for item in expanded] == [0, 1, 2]
    assert expanded[1].chunk.start_time_seconds == 10
    assert expanded[0].rrf_score is None

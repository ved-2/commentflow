from types import SimpleNamespace
import uuid

import pytest

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource
from app.services import transcript_chunking_service as chunking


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
    def __init__(self, workspace_id, document, source, chunks=None):
        self.workspace_id = workspace_id
        self.document = document
        self.source = source
        self.chunks = chunks or []
        self.jobs = []
        self.added = []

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
        self.added.append(instance)
        if isinstance(instance, DocumentChunk):
            self.chunks.append(instance)
        elif isinstance(instance, KnowledgeJob):
            self.jobs.append(instance)

    async def flush(self):
        return None


def make_records(workspace_id, text, segments):
    source = SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        metadata_json={"segments": segments},
    )
    document = SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        extracted_text=text,
    )
    return document, source


def make_segments(token_count):
    words = [f"word{index}" for index in range(token_count)]
    return [
        {"text": " ".join(words[:500]), "start": 10.5, "duration": 20.2},
        {"text": " ".join(words[500:]), "start": 30.7, "duration": 20.1},
    ]


@pytest.mark.asyncio
async def test_creates_overlapping_chunks_with_timestamps():
    workspace_id = uuid.uuid4()
    segments = make_segments(600)
    document, source = make_records(workspace_id, " ".join(
        segment["text"] for segment in segments
    ), segments)
    db = FakeDatabase(workspace_id, document, source)

    result = await chunking.chunk_document_transcript(
        db, workspace_id, document.id
    )

    assert len(result.chunks) == 2
    assert result.chunks[0].token_count == 500
    assert result.chunks[1].token_count == 175
    assert result.chunks[0].content.split()[-75:] == result.chunks[1].content.split()[:75]
    assert result.chunks[0].start_time_seconds == 10
    assert result.chunks[0].end_time_seconds == 31
    assert result.chunks[1].start_time_seconds == 10
    assert result.chunks[1].end_time_seconds == 51
    assert result.job.status == "completed"


@pytest.mark.asyncio
async def test_reprocessing_reuses_existing_chunks():
    workspace_id = uuid.uuid4()
    segments = [{"text": "one two three", "start": 2, "duration": 3}]
    document, source = make_records(workspace_id, "one two three", segments)
    existing = DocumentChunk(
        id=uuid.uuid4(), workspace_id=workspace_id, source_id=source.id,
        chunk_index=0, content="one two three", token_count=3,
        start_time_seconds=2, end_time_seconds=5,
    )
    db = FakeDatabase(workspace_id, document, source, [existing])

    first = await chunking.chunk_document_transcript(db, workspace_id, document.id)
    second = await chunking.chunk_document_transcript(db, workspace_id, document.id)

    assert first.chunks == [existing]
    assert second.chunks == [existing]
    assert len([item for item in db.added if isinstance(item, DocumentChunk)]) == 0
    assert len(db.jobs) == 2


@pytest.mark.asyncio
async def test_rejects_document_from_another_workspace():
    requested_workspace_id = uuid.uuid4()
    document, source = make_records(uuid.uuid4(), "text", [
        {"text": "text", "start": 0, "duration": 1}
    ])
    db = FakeDatabase(requested_workspace_id, document, source)

    with pytest.raises(chunking.DocumentNotFoundError):
        await chunking.chunk_document_transcript(
            db, requested_workspace_id, document.id
        )

    assert db.jobs == []


@pytest.mark.asyncio
async def test_empty_document_marks_job_failed():
    workspace_id = uuid.uuid4()
    document, source = make_records(workspace_id, "", [])
    db = FakeDatabase(workspace_id, document, source)

    with pytest.raises(chunking.TranscriptChunkingError):
        await chunking.chunk_document_transcript(db, workspace_id, document.id)

    assert db.jobs[0].status == "failed"

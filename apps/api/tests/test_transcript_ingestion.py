from types import SimpleNamespace
import uuid

import pytest

from app.models.document import Document
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource
from app.models.video import Video
from app.services import transcript_ingestion_service as ingestion


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeDatabase:
    def __init__(self, workspace_id, video, source=None, document=None):
        self.workspace_id = workspace_id
        self.video = video
        self.source = source
        self.document = document
        self.jobs = []
        self.added = []
        self.deleted_chunk_queries = 0

    async def execute(self, statement):
        if not hasattr(statement, "column_descriptions"):
            self.deleted_chunk_queries += 1
            return FakeResult(None)
        entity = statement.column_descriptions[0]["entity"]

        if entity is Video:
            value = (
                self.video
                if self.video.workspace_id == self.workspace_id
                else None
            )
        elif entity is KnowledgeSource:
            value = self.source
        elif entity is Document:
            value = self.document
        else:
            raise AssertionError(f"Unexpected query entity: {entity}")

        return FakeResult(value)

    def add(self, instance):
        self.added.append(instance)
        if isinstance(instance, KnowledgeSource):
            self.source = instance
        elif isinstance(instance, Document):
            self.document = instance
        elif isinstance(instance, KnowledgeJob):
            self.jobs.append(instance)

    async def flush(self):
        return None


def fake_video(workspace_id):
    return SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        youtube_video_id="youtube-video-1",
        title="Product launch",
    )


@pytest.mark.asyncio
async def test_transcript_ingestion_rejects_video_from_another_workspace(
    monkeypatch,
):
    requested_workspace_id = uuid.uuid4()
    db = FakeDatabase(
        workspace_id=requested_workspace_id,
        video=fake_video(uuid.uuid4()),
    )

    async def fetch_transcript(_video_id):
        raise AssertionError("Transcript fetch must not run for another workspace")

    monkeypatch.setattr(
        ingestion,
        "fetch_video_transcript",
        fetch_transcript,
    )

    with pytest.raises(ingestion.VideoNotFoundError):
        await ingestion.ingest_video_transcript(
            db,
            requested_workspace_id,
            db.video.id,
        )

    assert db.added == []


@pytest.mark.asyncio
async def test_missing_transcript_marks_source_document_and_job_failed(
    monkeypatch,
):
    workspace_id = uuid.uuid4()
    db = FakeDatabase(workspace_id, fake_video(workspace_id))

    async def fetch_transcript(_video_id):
        raise ingestion.TranscriptUnavailableError("No transcript available.")

    monkeypatch.setattr(
        ingestion,
        "fetch_video_transcript",
        fetch_transcript,
    )

    with pytest.raises(ingestion.TranscriptUnavailableError):
        await ingestion.ingest_video_transcript(
            db,
            workspace_id,
            db.video.id,
        )

    assert db.source.source_type == "transcript"
    assert db.source.scope == "video"
    assert db.source.status == "failed"
    assert db.source.metadata_json["transcript_status"] == "unavailable"
    assert db.document.extraction_status == "unavailable"
    assert db.jobs[0].status == "failed"
    assert db.jobs[0].result == {"transcript_status": "unavailable"}


@pytest.mark.asyncio
async def test_disabled_transcript_marks_document_disabled(monkeypatch):
    workspace_id = uuid.uuid4()
    db = FakeDatabase(workspace_id, fake_video(workspace_id))

    async def fetch_transcript(_video_id):
        raise ingestion.TranscriptDisabledError(
            "Transcripts are disabled for this video."
        )

    monkeypatch.setattr(
        ingestion,
        "fetch_video_transcript",
        fetch_transcript,
    )

    with pytest.raises(ingestion.TranscriptDisabledError):
        await ingestion.ingest_video_transcript(
            db,
            workspace_id,
            db.video.id,
        )

    assert db.source.status == "failed"
    assert db.source.metadata_json["transcript_status"] == "disabled"
    assert db.document.extraction_status == "disabled"
    assert db.jobs[0].status == "failed"
    assert db.jobs[0].result == {"transcript_status": "disabled"}


@pytest.mark.asyncio
async def test_reprocessing_reuses_transcript_source_and_document(
    monkeypatch,
):
    workspace_id = uuid.uuid4()
    video = fake_video(workspace_id)
    db = FakeDatabase(workspace_id, video)
    fetched_video_ids = []

    async def fetch_transcript(video_id):
        fetched_video_ids.append(video_id)
        return ingestion.TranscriptData(
            language="en",
            segments=[
                {"text": "Hello", "start": 0.25, "duration": 1.5},
                {"text": "world", "start": 1.75, "duration": 0.8},
            ],
        )

    monkeypatch.setattr(
        ingestion,
        "fetch_video_transcript",
        fetch_transcript,
    )

    first = await ingestion.ingest_video_transcript(
        db,
        workspace_id,
        video.id,
    )
    second = await ingestion.ingest_video_transcript(
        db,
        workspace_id,
        video.id,
    )

    assert first.source is second.source
    assert first.document is second.document
    assert len([item for item in db.added if isinstance(item, KnowledgeSource)]) == 1
    assert len([item for item in db.added if isinstance(item, Document)]) == 1
    assert len(db.jobs) == 2
    assert db.deleted_chunk_queries == 2
    assert first.document.extracted_text == "Hello world"
    assert first.source.metadata_json["segments"] == [
        {"text": "Hello", "start": 0.25, "duration": 1.5},
        {"text": "world", "start": 1.75, "duration": 0.8},
    ]
    assert first.source.status == "ready"
    assert first.document.extraction_status == "completed"
    assert fetched_video_ids == [video.youtube_video_id] * 2


@pytest.mark.asyncio
async def test_transcript_fetch_error_marks_ingestion_failed(monkeypatch):
    workspace_id = uuid.uuid4()
    db = FakeDatabase(workspace_id, fake_video(workspace_id))

    async def fetch_transcript(_video_id):
        raise RuntimeError("YouTube API is unavailable")

    monkeypatch.setattr(ingestion, "fetch_video_transcript", fetch_transcript)

    with pytest.raises(ingestion.TranscriptFetchError):
        await ingestion.ingest_video_transcript(
            db,
            workspace_id,
            db.video.id,
        )

    assert db.source.status == "failed"
    assert db.source.metadata_json["transcript_status"] == "failed"
    assert db.document.extraction_status == "failed"
    assert db.jobs[0].status == "failed"


def test_fetch_transcript_uses_v1_instance_api_and_snippet_objects(monkeypatch):
    import youtube_transcript_api

    calls = []

    class FakeTranscript:
        language_code = "en"

        def fetch(self):
            return [
                SimpleNamespace(text="Hello", start=0.0, duration=1.2),
                SimpleNamespace(text="world", start=1.2, duration=0.8),
            ]

    class FakeTranscriptList:
        def find_transcript(self, languages):
            calls.append(("find_transcript", languages))
            return FakeTranscript()

        def __iter__(self):
            return iter([FakeTranscript()])

    class FakeApi:
        def list(self, video_id):
            calls.append(("list", video_id))
            return FakeTranscriptList()

    monkeypatch.setattr(youtube_transcript_api, "YouTubeTranscriptApi", FakeApi)

    result = ingestion._fetch_transcript("abc123")

    assert result.language == "en"
    assert result.segments == [
        {"text": "Hello", "start": 0.0, "duration": 1.2},
        {"text": "world", "start": 1.2, "duration": 0.8},
    ]
    assert calls == [("list", "abc123"), ("find_transcript", ["en", "hi"])]


def test_fetch_transcript_falls_back_to_other_available_language(monkeypatch):
    import youtube_transcript_api
    from youtube_transcript_api import NoTranscriptFound

    class FakeTranscript:
        language_code = "es"

        def fetch(self):
            return [SimpleNamespace(text="Hola", start=0.0, duration=1.0)]

    class FakeTranscriptList:
        def find_transcript(self, languages):
            raise NoTranscriptFound("abc123", languages, {})

        def __iter__(self):
            return iter([FakeTranscript()])

    class FakeApi:
        def list(self, video_id):
            return FakeTranscriptList()

    monkeypatch.setattr(youtube_transcript_api, "YouTubeTranscriptApi", FakeApi)

    result = ingestion._fetch_transcript("abc123")

    assert result.language == "es"
    assert result.segments == [{"text": "Hola", "start": 0.0, "duration": 1.0}]


def test_fetch_transcript_raises_disabled_error(monkeypatch):
    import youtube_transcript_api
    from youtube_transcript_api import TranscriptsDisabled

    class FakeApi:
        def list(self, video_id):
            raise TranscriptsDisabled(video_id)

    monkeypatch.setattr(youtube_transcript_api, "YouTubeTranscriptApi", FakeApi)

    with pytest.raises(ingestion.TranscriptDisabledError):
        ingestion._fetch_transcript("abc123")

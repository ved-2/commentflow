import json
from types import SimpleNamespace
import uuid

import httpx
import pytest

from sqlalchemy import func, select

from app.api.deps import WorkspaceContext, get_current_workspace, get_db
from app.core.config import settings
from app.main import app
from app.models.channel import Channel
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.models.workspace import Workspace
from app.services import answer_generation_service
from app.services import evidence_assessment_service
from app.services.embedding_service import embed_document_chunks
from app.services.transcript_chunking_service import chunk_document_transcript
from app.services.transcript_ingestion_service import (
    TranscriptData,
    ingest_video_transcript,
)
from app.services import transcript_ingestion_service as ingestion
from app.models.video import Video


class FakeEmbeddingModels:
    def embed_content(self, **kwargs):
        values = [1.0] + [0.0] * 767
        return SimpleNamespace(
            embeddings=[
                {"values": values}
                for _ in kwargs["contents"]
            ]
        )


class FakeEmbeddingClient:
    def __init__(self):
        self.models = FakeEmbeddingModels()


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeAssessmentClient:
    def __init__(self, response):
        self.models = SimpleNamespace(
            generate_content=lambda **_kwargs: response
        )


class FakeAnswerModels:
    def __init__(self, evidence_id_holder):
        self.evidence_id_holder = evidence_id_holder
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(
            json.dumps(
                {
                    "answer": "The updated transcript says ingestion stores the refreshed transcript evidence.",
                    "citations": [
                        {"chunk_id": str(self.evidence_id_holder["id"])}
                    ],
                }
            )
        )


@pytest.mark.asyncio
async def test_postgres_end_to_end_answer_pipeline_with_mocked_gemini(
    db_session,
    monkeypatch,
):
    workspace_id = uuid.uuid4()
    user = User(
        id=uuid.uuid4(),
        email=f"{uuid.uuid4()}@example.com",
        full_name="RAG E2E Test",
        is_active=True,
    )
    workspace = Workspace(
        id=workspace_id,
        name="RAG E2E Workspace",
        slug=f"rag-e2e-{uuid.uuid4()}",
        created_by=user.id,
    )
    channel = Channel(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        youtube_channel_id=f"channel-{uuid.uuid4()}",
        title="RAG E2E Channel",
        is_active=True,
    )
    video = Video(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        channel_id=channel.id,
        youtube_video_id=f"video-{uuid.uuid4()}",
        title="RAG E2E Video",
    )
    db_session.add_all([user, workspace])
    await db_session.flush()
    db_session.add(channel)
    await db_session.flush()
    db_session.add(video)
    await db_session.flush()

    first_text = "ingestion stores the original transcript context " + "filler " * 550
    updated_text = "updated transcript evidence says ingestion stores refreshed transcript context " + "filler " * 550
    fetch_count = {"value": 0}

    async def fake_fetch(_youtube_video_id):
        fetch_count["value"] += 1
        text = first_text if fetch_count["value"] == 1 else updated_text
        return TranscriptData(
            language="en",
            segments=[
                {
                    "text": text,
                    "start": 0.0,
                    "duration": 600.0,
                }
            ],
        )

    monkeypatch.setattr(ingestion, "fetch_video_transcript", fake_fetch)

    ingested = await ingest_video_transcript(db_session, workspace_id, video.id)
    await chunk_document_transcript(
        db_session,
        workspace_id,
        ingested.document.id,
    )
    await embed_document_chunks(
        db_session,
        workspace_id,
        ingested.document.id,
        client=FakeEmbeddingClient(),
    )

    old_count = await db_session.scalar(
        select(func.count())
        .select_from(DocumentChunk)
        .where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.source_id == ingested.source.id,
        )
    )
    assert old_count > 0

    refreshed = await ingest_video_transcript(db_session, workspace_id, video.id)
    assert refreshed.document.id == ingested.document.id
    refreshed_count = await db_session.scalar(
        select(func.count())
        .select_from(DocumentChunk)
        .where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.source_id == ingested.source.id,
        )
    )
    assert refreshed_count == 0

    await chunk_document_transcript(
        db_session,
        workspace_id,
        refreshed.document.id,
    )
    await embed_document_chunks(
        db_session,
        workspace_id,
        refreshed.document.id,
        client=FakeEmbeddingClient(),
    )

    evidence_id_holder = {}

    async def fake_assess(query, context):
        original = next(
            item for item in context if item.is_original_retrieval
        )
        evidence_id_holder["id"] = original.chunk.id
        response = FakeResponse(
            json.dumps(
                {
                    "is_sufficient": True,
                    "confidence_score": 0.95,
                    "reason": "The refreshed transcript explicitly supports the question.",
                    "evidence_chunk_ids": [str(original.chunk.id)],
                    "missing_information": [],
                    "contradictions": [],
                }
            )
        )
        return await evidence_assessment_service.assess_evidence(
            query,
            context,
            client=FakeAssessmentClient(response),
        )

    answer_models = FakeAnswerModels(evidence_id_holder)
    monkeypatch.setattr(knowledge_module := __import__(
        "app.api.v1.endpoints.knowledge",
        fromlist=["knowledge"],
    ), "assess_evidence", fake_assess)
    monkeypatch.setattr(
        answer_generation_service,
        "_create_answer_client",
        lambda: SimpleNamespace(models=answer_models),
    )
    monkeypatch.setattr(settings, "RERANKING_ENABLED", False)
    monkeypatch.setattr(settings, "CONTEXT_EXPANSION_ENABLED", True)
    monkeypatch.setattr(settings, "EVIDENCE_ASSESSMENT_ENABLED", True)
    async def fake_query_embedding(*_args, **_kwargs):
        return [1.0] + [0.0] * 767

    monkeypatch.setattr(
        "app.services.vector_search_service.generate_query_embedding",
        fake_query_embedding,
    )

    workspace_context = WorkspaceContext(
        workspace=workspace,
        membership=SimpleNamespace(),
    )

    async def override_workspace():
        return workspace_context

    async def override_db():
        yield db_session

    app.dependency_overrides[get_current_workspace] = override_workspace
    app.dependency_overrides[get_db] = override_db
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            response = await client.post(
                "/api/v1/knowledge/answer",
                json={
                    "query": "What does updated ingestion store?",
                    "top_k": 1,
                    "candidate_limit": 5,
                    "document_id": str(refreshed.document.id),
                    "source_id": str(refreshed.source.id),
                    "video_id": str(video.id),
                },
                headers={"X-Workspace-ID": str(workspace_id)},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["generation_status"] == "generated"
    assert payload["data"]["is_abstained"] is False
    assert payload["data"]["evidence_assessment"]["is_sufficient"] is True
    assert payload["data"]["citations"]
    citation = payload["data"]["citations"][0]
    assert citation["chunk_id"] == str(evidence_id_holder["id"])
    assert citation["video_id"] == str(video.id)
    assert citation["source_id"] == str(refreshed.source.id)
    assert citation["start_time_seconds"] is not None
    assert citation["end_time_seconds"] is not None
    assert citation["excerpt"]
    assert answer_models.calls

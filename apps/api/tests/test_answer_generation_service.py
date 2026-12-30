import json
from types import SimpleNamespace
import uuid

import pytest

from app.services import answer_generation_service as generation
from app.services.context_expansion_service import ExpandedContextChunk
from app.services.evidence_assessment_service import EvidenceAssessmentResult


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
        self.models = FakeModels(response=response, error=error)


def make_context(*, original=True):
    chunk = SimpleNamespace(
        id=uuid.uuid4(),
        source_id=uuid.uuid4(),
        chunk_index=2,
        content="The creator explains that ingestion stores transcript segments.",
        start_time_seconds=20,
        end_time_seconds=29,
    )
    return ExpandedContextChunk(
        chunk=chunk,
        document_id=uuid.uuid4(),
        is_original_retrieval=original,
        original_rank=1 if original else None,
        rrf_score=0.02 if original else None,
        rerank_score=0.9 if original else None,
    )


def make_assessment(context, *, status="completed", sufficient=True, confidence=0.9):
    return EvidenceAssessmentResult(
        is_sufficient=sufficient,
        confidence_score=confidence,
        reason="The transcript directly supports the question.",
        evidence_chunk_ids=[context[0].chunk.id],
        missing_information=[],
        contradictions=[],
        assessment_method="gemini_structured_json",
        assessment_status=status,
    )


def answer_response(chunk_id, **citation_fields):
    citation = {"chunk_id": str(chunk_id)}
    citation.update(citation_fields)
    return FakeResponse(
        json.dumps(
            {
                "answer": "It stores transcript segments during ingestion.",
                "citations": [citation],
            }
        )
    )


@pytest.mark.asyncio
async def test_generates_grounded_answer_and_server_built_citation():
    context = [make_context()]
    video_id = uuid.uuid4()
    client = FakeClient(answer_response(context[0].chunk.id))

    result = await generation.generate_grounded_answer(
        "What does ingestion store?",
        context,
        make_assessment(context),
        source_metadata_by_id={
            context[0].chunk.source_id: {
                "video_id": video_id,
                "video_title": "Transcript Video",
            }
        },
        client=client,
    )

    assert result.generation_status == "generated"
    assert result.is_abstained is False
    assert result.answer == "It stores transcript segments during ingestion."
    assert result.evidence_chunk_ids == [context[0].chunk.id]
    assert result.citations[0].chunk_id == context[0].chunk.id
    assert result.citations[0].video_id == video_id
    assert result.citations[0].source_id == context[0].chunk.source_id
    assert result.citations[0].start_time_seconds == 20
    assert result.citations[0].end_time_seconds == 29
    assert result.citations[0].excerpt.startswith("The creator explains")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "assessment_kwargs",
    [
        {"sufficient": False},
        {"status": "failed"},
        {"status": "disabled"},
        {"confidence": 0.2},
    ],
)
async def test_evidence_gate_abstains_without_calling_gemini(assessment_kwargs):
    context = [make_context()]
    client = FakeClient(error=AssertionError("Gemini must not be called"))

    result = await generation.generate_grounded_answer(
        "Question", context, make_assessment(context, **assessment_kwargs), client=client
    )

    assert result.generation_status == "abstained"
    assert result.is_abstained is True
    assert result.answer is None
    assert result.citations == []
    assert client.models.calls == []


@pytest.mark.asyncio
async def test_generation_fails_on_api_error_and_missing_credentials(monkeypatch):
    context = [make_context()]
    assessment = make_assessment(context)
    result = await generation.generate_grounded_answer(
        "Question",
        context,
        assessment,
        client=FakeClient(error=RuntimeError("Gemini unavailable")),
    )
    assert result.generation_status == "failed"
    assert result.is_abstained is True
    assert result.answer is None

    def missing_client():
        raise generation.AnswerGenerationConfigurationError("missing key")

    monkeypatch.setattr(generation, "_create_answer_client", missing_client)
    missing = await generation.generate_grounded_answer(
        "Question", context, assessment
    )
    assert missing.generation_status == "failed"
    assert missing.is_abstained is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response_text",
    [
        "not json",
        '{"answer": "", "citations": []}',
        '{"answer": "unsupported", "citations": []}',
    ],
)
async def test_generation_rejects_malformed_or_uncited_output(response_text):
    context = [make_context()]
    result = await generation.generate_grounded_answer(
        "Question",
        context,
        make_assessment(context),
        client=FakeClient(FakeResponse(response_text)),
    )
    assert result.generation_status == "failed"
    assert result.answer is None


@pytest.mark.asyncio
async def test_generation_rejects_unknown_chunk_citation():
    context = [make_context()]
    result = await generation.generate_grounded_answer(
        "Question",
        context,
        make_assessment(context),
        client=FakeClient(answer_response(uuid.uuid4())),
    )
    assert result.generation_status == "failed"
    assert "outside" in (result.abstention_reason or "")


@pytest.mark.asyncio
async def test_generation_rejects_fabricated_or_mismatched_timestamps():
    context = [make_context()]
    result = await generation.generate_grounded_answer(
        "Question",
        context,
        make_assessment(context),
        client=FakeClient(
            answer_response(
                context[0].chunk.id,
                start_time_seconds=999,
                end_time_seconds=1000,
            )
        ),
    )
    assert result.generation_status == "failed"
    assert "timestamp" in (result.abstention_reason or "")


@pytest.mark.asyncio
async def test_neighbor_context_is_available_but_citation_must_be_assessed():
    original = make_context(original=True)
    neighbor = make_context(original=False)
    assessment = make_assessment([original])
    client = FakeClient(answer_response(neighbor.chunk.id))

    result = await generation.generate_grounded_answer(
        "Question", [original, neighbor], assessment, client=client
    )
    assert result.generation_status == "failed"
    assert "approved by the assessment" in (result.abstention_reason or "")


@pytest.mark.asyncio
async def test_partial_answer_generated_when_allowed_and_evidence_exists():
    context = [make_context()]
    assessment = EvidenceAssessmentResult(
        is_sufficient=False,
        confidence_score=0.45,
        reason="Mentions Clerk and Supabase but not RBI Account Aggregator.",
        evidence_chunk_ids=[context[0].chunk.id],
        missing_information=["RBI Account Aggregator integration"],
        contradictions=[],
        assessment_method="gemini_structured_json",
        assessment_status="completed",
    )
    client = FakeClient(
        FakeResponse(
            json.dumps(
                {
                    "answer": (
                        "For auth and backend we use Clerk and Supabase. "
                        "I'll follow up manually on RBI Account Aggregator integration."
                    ),
                    "citations": [{"chunk_id": str(context[0].chunk.id)}],
                }
            )
        )
    )

    result = await generation.generate_grounded_answer(
        "What framework is used for account management and RBI AA integration?",
        context,
        assessment,
        client=client,
        allow_partial=True,
    )

    assert result.generation_status == "partial"
    assert result.is_abstained is False
    assert result.answer is not None and "Clerk and Supabase" in result.answer
    assert "RBI Account Aggregator integration" in (result.abstention_reason or "")
    assert "manually" in (result.abstention_reason or "").lower()
    assert len(result.citations) == 1
    assert "PARTIAL EVIDENCE MODE" in client.models.calls[0]["contents"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status,evidence_ids_fn",
    [
        ("failed", lambda c: [c[0].chunk.id]),
        ("disabled", lambda c: [c[0].chunk.id]),
        ("completed", lambda c: []),
    ],
)
async def test_partial_mode_still_abstains_without_valid_partial_evidence(
    status,
    evidence_ids_fn,
):
    context = [make_context()]
    assessment = EvidenceAssessmentResult(
        is_sufficient=False,
        confidence_score=0.4,
        reason="Insufficient evidence.",
        evidence_chunk_ids=evidence_ids_fn(context),
        missing_information=["Everything"],
        contradictions=[],
        assessment_method="gemini_structured_json",
        assessment_status=status,
    )
    client = FakeClient(error=AssertionError("LLM must not be called"))

    result = await generation.generate_grounded_answer(
        "Question",
        context,
        assessment,
        client=client,
        allow_partial=True,
    )

    assert result.generation_status == "abstained"
    assert result.is_abstained is True
    assert result.answer is None
    assert client.models.calls == []

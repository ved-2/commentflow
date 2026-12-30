from types import SimpleNamespace
import json
import uuid

import pytest

from app.services import evidence_assessment_service as assessment
from app.services.context_expansion_service import ExpandedContextChunk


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


def make_context(*, original=True, content="Transcript evidence"):
    chunk_id = uuid.uuid4()
    chunk = SimpleNamespace(
        id=chunk_id,
        content=content,
        chunk_index=2,
    )
    return ExpandedContextChunk(
        chunk=chunk,
        document_id=uuid.uuid4(),
        is_original_retrieval=original,
        original_rank=1 if original else None,
        rrf_score=0.02 if original else None,
        rerank_score=0.9 if original else None,
        dense_similarity=0.8 if original else None,
        sparse_score=0.7 if original else None,
        dense_rank=1 if original else None,
        sparse_rank=1 if original else None,
    )


def response_for(context, *, sufficient=True, confidence=0.9):
    return FakeResponse(
        json.dumps(
            {
                "is_sufficient": sufficient,
                "confidence_score": confidence,
                "reason": "The transcript explicitly supports the question.",
                "evidence_chunk_ids": [str(context[0].chunk.id)],
                "missing_information": [],
                "contradictions": [],
            }
        )
    )


@pytest.mark.asyncio
async def test_assessment_accepts_sufficient_grounded_evidence(monkeypatch):
    context = [make_context()]
    monkeypatch.setattr(assessment.settings, "EVIDENCE_CONFIDENCE_THRESHOLD", 0.65)

    result = await assessment.assess_evidence(
        "What does the transcript explain?",
        context,
        client=FakeClient(response_for(context)),
    )

    assert result.is_sufficient is True
    assert result.confidence_score == 0.9
    assert result.evidence_chunk_ids == [context[0].chunk.id]
    assert result.assessment_method == "gemini_structured_json"
    assert result.assessment_status == "completed"


@pytest.mark.asyncio
async def test_assessment_handles_insufficient_partial_and_contradictory_evidence():
    context = [make_context(content="Only a partial detail.")]
    response = FakeResponse(
        '{"is_sufficient": false, "confidence_score": 0.7, '
        '"reason": "The evidence omits the required mechanism.", '
        f'"evidence_chunk_ids": ["{context[0].chunk.id}"], '
        '"missing_information": ["The mechanism"], '
        '"contradictions": ["Two transcript sections disagree"]}'
    )

    result = await assessment.assess_evidence(
        "How does it work?", context, client=FakeClient(response)
    )

    assert result.is_sufficient is False
    assert result.missing_information == ["The mechanism"]
    assert result.contradictions == ["Two transcript sections disagree"]


@pytest.mark.asyncio
async def test_assessment_applies_confidence_threshold(monkeypatch):
    context = [make_context()]
    monkeypatch.setattr(assessment.settings, "EVIDENCE_CONFIDENCE_THRESHOLD", 0.8)

    result = await assessment.assess_evidence(
        "Question", context, client=FakeClient(response_for(context, confidence=0.7))
    )

    assert result.is_sufficient is False
    assert "threshold" in result.reason


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response_text",
    [
        "not json",
        '{"is_sufficient": true}',
        '{"is_sufficient": true, "confidence_score": 2, '
        '"reason": "bad", "evidence_chunk_ids": [], '
        '"missing_information": [], "contradictions": []}',
    ],
)
async def test_assessment_rejects_malformed_or_invalid_model_responses(response_text):
    result = await assessment.assess_evidence(
        "Question",
        [make_context()],
        client=FakeClient(FakeResponse(response_text)),
    )

    assert result.is_sufficient is False
    assert result.assessment_status == "failed"
    assert result.assessment_method == "gemini_failed"


@pytest.mark.asyncio
async def test_assessment_rejects_evidence_ids_outside_supplied_context():
    context = [make_context()]
    response = FakeResponse(
        json.dumps(
            {
                "is_sufficient": True,
                "confidence_score": 0.9,
                "reason": "supported",
                "evidence_chunk_ids": [str(uuid.uuid4())],
                "missing_information": [],
                "contradictions": [],
            }
        )
    )

    result = await assessment.assess_evidence(
        "Question", context, client=FakeClient(response)
    )
    assert result.is_sufficient is False
    assert "outside" in result.reason


@pytest.mark.asyncio
async def test_assessment_fails_closed_on_api_error_and_missing_credentials(monkeypatch):
    context = [make_context()]
    api_result = await assessment.assess_evidence(
        "Question",
        context,
        client=FakeClient(error=RuntimeError("Gemini unavailable")),
    )
    assert api_result.is_sufficient is False
    assert api_result.assessment_status == "failed"

    def missing_client():
        raise assessment.EvidenceAssessmentConfigurationError("missing key")

    monkeypatch.setattr(assessment, "_create_assessment_client", missing_client)
    missing_key_result = await assessment.assess_evidence("Question", context)
    assert missing_key_result.is_sufficient is False
    assert missing_key_result.assessment_status == "failed"


@pytest.mark.asyncio
async def test_assessment_disabled_and_empty_context_prevent_answer_generation():
    disabled = assessment.disabled_assessment()
    assert disabled.is_sufficient is False
    assert disabled.assessment_status == "disabled"

    empty = await assessment.assess_evidence("Question", [])
    assert empty.is_sufficient is False
    assert empty.assessment_method == "empty_context"
    assert empty.evidence_chunk_ids == []


@pytest.mark.asyncio
async def test_neighbor_context_is_labeled_and_original_scores_are_metadata():
    original = make_context(original=True)
    neighbor = make_context(original=False)
    client = FakeClient(
        FakeResponse(
            json.dumps(
                {
                    "is_sufficient": True,
                    "confidence_score": 0.9,
                    "reason": "Supported",
                    "evidence_chunk_ids": [str(original.chunk.id), str(neighbor.chunk.id)],
                    "missing_information": [],
                    "contradictions": [],
                }
            )
        )
    )

    result = await assessment.assess_evidence(
        "Question", [original, neighbor], client=client
    )

    prompt = client.models.calls[0]["contents"]
    assert "classification: ORIGINAL_RETRIEVAL" in prompt
    assert "classification: NEIGHBOR_CONTEXT" in prompt
    assert result.is_sufficient is True

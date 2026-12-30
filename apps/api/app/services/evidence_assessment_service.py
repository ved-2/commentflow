import asyncio
import json
import logging
import math
from dataclasses import dataclass
from typing import Any
import uuid

from app.core.config import settings


logger = logging.getLogger(__name__)


class EvidenceAssessmentError(Exception):
    pass


class EvidenceAssessmentConfigurationError(EvidenceAssessmentError):
    pass


@dataclass
class EvidenceAssessmentResult:
    is_sufficient: bool
    confidence_score: float
    reason: str
    evidence_chunk_ids: list[uuid.UUID]
    missing_information: list[str]
    contradictions: list[str]
    assessment_method: str
    assessment_status: str = "completed"


def _create_assessment_client():
    if not settings.GOOGLE_API_KEY:
        raise EvidenceAssessmentConfigurationError(
            "GOOGLE_API_KEY is not configured for evidence assessment."
        )

    from google import genai

    return genai.Client(api_key=settings.GOOGLE_API_KEY)


def _response_text(response: Any) -> str:
    text = getattr(response, "text", None)
    if text:
        return text
    if isinstance(response, dict) and response.get("text"):
        return response["text"]
    raise EvidenceAssessmentError("Evidence assessment returned an empty response.")


def _context_id(context_item: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(context_item.chunk.id))
    except (AttributeError, TypeError, ValueError) as exc:
        raise EvidenceAssessmentError(
            "Evidence context contains an invalid chunk ID."
        ) from exc


def _build_prompt(query: str, context: list[Any]) -> str:
    evidence_blocks = []
    for index, item in enumerate(context, start=1):
        chunk_id = _context_id(item)
        source_label = (
            "ORIGINAL_RETRIEVAL"
            if item.is_original_retrieval
            else "NEIGHBOR_CONTEXT"
        )
        evidence_blocks.append(
            "\n".join(
                (
                    f"Context {index}",
                    f"chunk_id: {chunk_id}",
                    f"classification: {source_label}",
                    f"transcript_order: {item.transcript_order}",
                    f"rrf_score: {item.rrf_score}",
                    f"rerank_score: {item.rerank_score}",
                    f"dense_similarity: {item.dense_similarity}",
                    f"sparse_score: {item.sparse_score}",
                    f"content: {item.chunk.content}",
                )
            )
        )
    return (
        "Assess whether the supplied transcript context is sufficient to answer "
        "the user's question. Use only the supplied transcript text. Do not use "
        "general knowledge or fill gaps with assumptions. Retrieval scores are "
        "metadata, not proof of factual correctness. Neighbor context may help "
        "explain an original result but must not be treated as independently "
        "retrieved evidence. Identify contradictions and unsupported inferences. "
        "Do not write an answer. Always include in evidence_chunk_ids any "
        "supplied chunk(s) that contain even partial information relevant to "
        "the question, even when is_sufficient is false. List every specific "
        "sub-question or detail not covered by the context in "
        "missing_information. Return only JSON with exactly these fields: "
        "is_sufficient (boolean), confidence_score (number from 0 to 1), "
        "reason (string), evidence_chunk_ids (array of supplied chunk_id strings), "
        "missing_information (array of strings), contradictions (array of strings).\n\n"
        f"User question:\n{query}\n\n"
        + "\n\n".join(evidence_blocks)
    )


def _parse_assessment(
    response: Any,
    supplied_ids: set[uuid.UUID],
) -> EvidenceAssessmentResult:
    try:
        payload = json.loads(_response_text(response))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise EvidenceAssessmentError(
            "Evidence assessment returned invalid JSON."
        ) from exc

    if not isinstance(payload, dict):
        raise EvidenceAssessmentError("Evidence assessment must be a JSON object.")

    required_fields = {
        "is_sufficient",
        "confidence_score",
        "reason",
        "evidence_chunk_ids",
        "missing_information",
        "contradictions",
    }
    if not required_fields.issubset(payload):
        raise EvidenceAssessmentError(
            "Evidence assessment omitted required fields."
        )

    if type(payload["is_sufficient"]) is not bool:
        raise EvidenceAssessmentError("is_sufficient must be a boolean.")
    if not isinstance(payload["reason"], str):
        raise EvidenceAssessmentError("reason must be a string.")
    if not isinstance(payload["evidence_chunk_ids"], list):
        raise EvidenceAssessmentError("evidence_chunk_ids must be an array.")

    try:
        confidence_score = float(payload["confidence_score"])
    except (TypeError, ValueError) as exc:
        raise EvidenceAssessmentError(
            "confidence_score must be a number."
        ) from exc
    if not math.isfinite(confidence_score) or not 0 <= confidence_score <= 1:
        raise EvidenceAssessmentError(
            "confidence_score must be finite and between 0 and 1."
        )

    evidence_ids: list[uuid.UUID] = []
    for value in payload["evidence_chunk_ids"]:
        try:
            chunk_id = uuid.UUID(str(value))
        except (TypeError, ValueError) as exc:
            raise EvidenceAssessmentError(
                "evidence_chunk_ids contains an invalid UUID."
            ) from exc
        if chunk_id not in supplied_ids:
            raise EvidenceAssessmentError(
                "Evidence assessment referenced a chunk outside the supplied context."
            )
        evidence_ids.append(chunk_id)

    parsed_lists = {}
    for field_name in ("missing_information", "contradictions"):
        value = payload[field_name]
        if not isinstance(value, list) or not all(
            isinstance(item, str) for item in value
        ):
            raise EvidenceAssessmentError(
                f"{field_name} must be an array of strings."
            )
        parsed_lists[field_name] = value

    return EvidenceAssessmentResult(
        is_sufficient=payload["is_sufficient"],
        confidence_score=confidence_score,
        reason=payload["reason"],
        evidence_chunk_ids=evidence_ids,
        missing_information=parsed_lists["missing_information"],
        contradictions=parsed_lists["contradictions"],
        assessment_method="gemini_structured_json",
    )


def unavailable_assessment(
    reason: str,
    *,
    method: str = "unavailable",
) -> EvidenceAssessmentResult:
    return EvidenceAssessmentResult(
        is_sufficient=False,
        confidence_score=0.0,
        reason=reason,
        evidence_chunk_ids=[],
        missing_information=["A valid evidence assessment is unavailable."],
        contradictions=[],
        assessment_method=method,
        assessment_status="failed",
    )


def disabled_assessment() -> EvidenceAssessmentResult:
    return EvidenceAssessmentResult(
        is_sufficient=False,
        confidence_score=0.0,
        reason="Evidence assessment is disabled by configuration.",
        evidence_chunk_ids=[],
        missing_information=["Evidence assessment must run before answer generation."],
        contradictions=[],
        assessment_method="disabled",
        assessment_status="disabled",
    )


async def assess_evidence(
    query: str,
    context: list[Any],
    *,
    client: Any | None = None,
) -> EvidenceAssessmentResult:
    """Assess supplied context and fail closed on every assessment failure."""
    if not context:
        return EvidenceAssessmentResult(
            is_sufficient=False,
            confidence_score=0.0,
            reason="No transcript evidence was retrieved.",
            evidence_chunk_ids=[],
            missing_information=["Relevant transcript evidence."],
            contradictions=[],
            assessment_method="empty_context",
        )

    try:
        supplied_ids = {_context_id(item) for item in context}
        prompt = _build_prompt(query, context)
        if client is not None:
            def call_api():
                from google.genai import types

                return client.models.generate_content(
                    model=settings.EVIDENCE_ASSESSMENT_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0,
                    ),
                )

            response = await asyncio.to_thread(call_api)
        else:
            from app.services.llm_gateway import generate_with_fallback

            response = await generate_with_fallback(
                prompt,
                gemini_model=settings.EVIDENCE_ASSESSMENT_MODEL,
                temperature=0.0,
                json_mode=True,
                gemini_client_factory=_create_assessment_client,
            )
        assessment = _parse_assessment(response, supplied_ids)
        if assessment.confidence_score < settings.EVIDENCE_CONFIDENCE_THRESHOLD:
            assessment.is_sufficient = False
            assessment.reason = (
                f"{assessment.reason} Confidence is below the configured "
                f"threshold of {settings.EVIDENCE_CONFIDENCE_THRESHOLD:.2f}."
            )
        return assessment
    except EvidenceAssessmentError as exc:
        logger.warning("Evidence assessment validation failed: %s", exc)
        return unavailable_assessment(str(exc), method="gemini_failed")
    except Exception:
        logger.exception("Evidence assessment API call failed")
        return unavailable_assessment(
            "Evidence assessment could not be completed.",
            method="gemini_failed",
        )

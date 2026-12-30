import asyncio
import json
import math
from typing import Any

from app.core.config import settings


class RerankingError(Exception):
    pass


class RerankingConfigurationError(RerankingError):
    pass


def _create_reranker_client():
    if not settings.GOOGLE_API_KEY:
        raise RerankingConfigurationError(
            "GOOGLE_API_KEY is not configured for reranking."
        )

    from google import genai

    return genai.Client(api_key=settings.GOOGLE_API_KEY)


def _response_text(response: Any) -> str:
    text = getattr(response, "text", None)
    if text:
        return text
    if isinstance(response, dict) and response.get("text"):
        return response["text"]
    raise RerankingError("Reranker returned an empty response.")


def _parse_scores(response: Any, candidate_count: int) -> list[float]:
    try:
        payload = json.loads(_response_text(response))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RerankingError(
            "Reranker returned invalid JSON."
        ) from exc

    if isinstance(payload, dict):
        payload = payload.get("scores")
    if not isinstance(payload, list) or len(payload) != candidate_count:
        raise RerankingError(
            "Reranker returned an unexpected number of scores."
        )

    scores: list[float] = []
    for item in payload:
        value = item.get("score") if isinstance(item, dict) else item
        try:
            score = float(value)
        except (TypeError, ValueError) as exc:
            raise RerankingError("Reranker returned an invalid score.") from exc
        if not math.isfinite(score):
            raise RerankingError("Reranker returned a non-finite score.")
        scores.append(max(0.0, min(1.0, score)))
    return scores


def _build_prompt(query: str, candidates: list[Any]) -> str:
    candidate_text = "\n\n".join(
        f"Candidate {index}:\n{candidate.chunk.content}"
        for index, candidate in enumerate(candidates, start=1)
    )
    return (
        "Score each transcript candidate for relevance to the user query. "
        "Use a score from 0.0 (not relevant) to 1.0 (directly relevant). "
        "Return only a JSON array of objects in candidate order, each with "
        'a numeric "score" field. Do not add explanations.\n\n'
        f"User query:\n{query}\n\n{candidate_text}"
    )


async def rerank_candidates(
    query: str,
    candidates: list[Any],
    *,
    client: Any | None = None,
) -> list[Any]:
    """Return candidates sorted by a Gemini relevance score.

    The candidate objects are mutated only by adding ``rerank_score``. All
    retrieval fields remain intact for the API response and later fusion work.
    """
    if not candidates:
        return []

    reranker_client = client or _create_reranker_client()

    def call_api():
        from google.genai import types

        return reranker_client.models.generate_content(
            model=settings.RERANKER_MODEL,
            contents=_build_prompt(query, candidates),
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0,
            ),
        )

    try:
        response = await asyncio.to_thread(call_api)
        scores = _parse_scores(response, len(candidates))
    except RerankingError:
        raise
    except Exception as exc:
        raise RerankingError("Unable to score hybrid search candidates.") from exc

    for candidate, score in zip(candidates, scores, strict=True):
        candidate.rerank_score = score

    return sorted(
        candidates,
        key=lambda candidate: (
            -candidate.rerank_score,
            -candidate.rrf_score,
            candidate.chunk.chunk_index,
            candidate.chunk.id,
        ),
    )

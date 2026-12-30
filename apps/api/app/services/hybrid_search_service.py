from dataclasses import dataclass
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.keyword_search_service import search_keyword_chunks
from app.services.reranking_service import RerankingError, rerank_candidates
from app.services.vector_search_service import search_transcript_chunks


logger = logging.getLogger(__name__)


DEFAULT_TOP_K = 5
DEFAULT_CANDIDATE_LIMIT = 20
DEFAULT_RRF_K = 60
MAX_TOP_K = 50
MAX_CANDIDATE_LIMIT = 50
MAX_QUERY_LENGTH = 2000


class HybridSearchValidationError(Exception):
    pass


@dataclass
class HybridChunkSearchResult:
    chunk: object
    document_id: uuid.UUID
    rrf_score: float
    dense_similarity: float | None = None
    sparse_score: float | None = None
    dense_rank: int | None = None
    sparse_rank: int | None = None
    rerank_score: float | None = None
    retrieval_rank: int | None = None


def validate_hybrid_search_parameters(
    query: str,
    top_k: int,
    candidate_limit: int,
    rrf_k: int,
) -> str:
    normalized_query = query.strip() if query else ""
    if not normalized_query:
        raise HybridSearchValidationError("Search query cannot be empty.")
    if len(normalized_query) > MAX_QUERY_LENGTH:
        raise HybridSearchValidationError(
            f"Search query must be {MAX_QUERY_LENGTH} characters or fewer."
        )
    if top_k < 1 or top_k > MAX_TOP_K:
        raise HybridSearchValidationError(
            f"top_k must be between 1 and {MAX_TOP_K}."
        )
    if candidate_limit < 1 or candidate_limit > MAX_CANDIDATE_LIMIT:
        raise HybridSearchValidationError(
            "candidate_limit must be between "
            f"1 and {MAX_CANDIDATE_LIMIT}."
        )
    if rrf_k < 1:
        raise HybridSearchValidationError("rrf_k must be at least 1.")
    return normalized_query


async def search_hybrid_chunks(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    candidate_limit: int = DEFAULT_CANDIDATE_LIMIT,
    document_id: uuid.UUID | None = None,
    source_id: uuid.UUID | None = None,
    source_ids: list[uuid.UUID] | None = None,
    rrf_k: int = DEFAULT_RRF_K,
) -> list[HybridChunkSearchResult]:
    normalized_query = validate_hybrid_search_parameters(
        query,
        top_k,
        candidate_limit,
        rrf_k,
    )

    # Both services enforce workspace_id, document_id, and source_id in their
    # SQL queries. Calls are sequential because AsyncSession is not safe for
    # concurrent database operations.
    search_kwargs: dict = {
        "top_k": candidate_limit,
        "document_id": document_id,
        "source_id": source_id,
    }
    if source_ids is not None:
        search_kwargs["source_ids"] = source_ids

    dense_results = await search_transcript_chunks(
        db,
        workspace_id,
        normalized_query,
        **search_kwargs,
    )
    sparse_results = await search_keyword_chunks(
        db,
        workspace_id,
        normalized_query,
        **search_kwargs,
    )

    merged: dict[uuid.UUID, HybridChunkSearchResult] = {}

    for rank, result in enumerate(dense_results, start=1):
        chunk_id = result.chunk.id
        item = merged.get(chunk_id)
        if item is None:
            item = HybridChunkSearchResult(
                chunk=result.chunk,
                document_id=result.document_id,
                rrf_score=0.0,
            )
            merged[chunk_id] = item
        item.rrf_score += 1.0 / (rrf_k + rank)
        item.dense_similarity = result.similarity
        item.dense_rank = rank

    for rank, result in enumerate(sparse_results, start=1):
        chunk_id = result.chunk.id
        item = merged.get(chunk_id)
        if item is None:
            item = HybridChunkSearchResult(
                chunk=result.chunk,
                document_id=result.document_id,
                rrf_score=0.0,
            )
            merged[chunk_id] = item
        item.rrf_score += 1.0 / (rrf_k + rank)
        item.sparse_score = result.score
        item.sparse_rank = rank

    rrf_ranked = sorted(
        merged.values(),
        key=lambda result: (
            -result.rrf_score,
            result.chunk.chunk_index,
            result.chunk.id,
        ),
    )

    if not settings.RERANKING_ENABLED:
        selected = rrf_ranked[:top_k]
        for rank, result in enumerate(selected, start=1):
            result.retrieval_rank = rank
        return selected

    rerank_limit = max(1, settings.RERANKER_MAX_CANDIDATES)
    rerank_candidates_pool = rrf_ranked[:rerank_limit]
    try:
        reranked = await rerank_candidates(
            normalized_query,
            rerank_candidates_pool,
        )
    except RerankingError:
        # Retrieval remains useful if the optional model is unavailable,
        # misconfigured, rate-limited, or returns malformed output.
        logger.warning(
            "Hybrid reranking failed; returning RRF ordering.",
            exc_info=True,
        )
        selected = rrf_ranked[:top_k]
        for rank, result in enumerate(selected, start=1):
            result.retrieval_rank = rank
        return selected

    selected = reranked[:top_k]
    for rank, result in enumerate(selected, start=1):
        result.retrieval_rank = rank
    return selected

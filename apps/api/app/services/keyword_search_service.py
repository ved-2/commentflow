from dataclasses import dataclass
import uuid

from sqlalchemy import and_, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_chunk import DocumentChunk


DEFAULT_TOP_K = 5
MAX_TOP_K = 50
TEXT_SEARCH_CONFIG = "english"


class KeywordSearchValidationError(Exception):
    pass


@dataclass
class KeywordChunkSearchResult:
    chunk: DocumentChunk
    document_id: uuid.UUID
    score: float


def validate_keyword_search_parameters(query: str, top_k: int) -> str:
    if top_k < 1 or top_k > MAX_TOP_K:
        raise KeywordSearchValidationError(
            f"top_k must be between 1 and {MAX_TOP_K}."
        )

    normalized_query = query.strip() if query else ""
    if len(normalized_query) > 2000:
        raise KeywordSearchValidationError(
            "Search query must be 2000 characters or fewer."
        )
    return normalized_query


async def search_keyword_chunks(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    document_id: uuid.UUID | None = None,
    source_id: uuid.UUID | None = None,
    source_ids: list[uuid.UUID] | None = None,
) -> list[KeywordChunkSearchResult]:
    normalized_query = validate_keyword_search_parameters(query, top_k)

    # Blank and punctuation/stop-word-only queries produce no searchable
    # terms. Returning early also avoids an unnecessary database round trip.
    if not normalized_query:
        return []

    search_vector = func.to_tsvector(
        literal_column(f"'{TEXT_SEARCH_CONFIG}'::regconfig"),
        DocumentChunk.content,
    )
    search_query = func.websearch_to_tsquery(
        literal_column(f"'{TEXT_SEARCH_CONFIG}'::regconfig"),
        normalized_query,
    )
    score = func.ts_rank_cd(search_vector, search_query).label(
        "keyword_relevance_score"
    )

    statement = (
        select(
            DocumentChunk,
            Document.id.label("document_id"),
            score,
        )
        .join(
            Document,
            and_(
                Document.workspace_id == DocumentChunk.workspace_id,
                Document.source_id == DocumentChunk.source_id,
            ),
        )
        .where(
            # Keep workspace isolation in the data query itself, even though
            # the API dependency has already verified membership.
            DocumentChunk.workspace_id == workspace_id,
            Document.workspace_id == workspace_id,
            func.length(func.btrim(DocumentChunk.content)) > 0,
            search_vector.op("@@")(search_query),
        )
        .order_by(score.desc(), DocumentChunk.chunk_index, DocumentChunk.id)
        .limit(top_k)
    )
    if document_id is not None:
        statement = statement.where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
    if source_id is not None:
        statement = statement.where(
            DocumentChunk.source_id == source_id,
            DocumentChunk.workspace_id == workspace_id,
        )
    elif source_ids is not None:
        if not source_ids:
            return []
        statement = statement.where(
            DocumentChunk.source_id.in_(source_ids),
            DocumentChunk.workspace_id == workspace_id,
        )

    result = await db.execute(statement)
    return [
        KeywordChunkSearchResult(
            chunk=row[0],
            document_id=row[1],
            score=float(row[2]),
        )
        for row in result.all()
    ]

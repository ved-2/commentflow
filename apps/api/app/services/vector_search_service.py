from dataclasses import dataclass
from typing import Any
import uuid

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.services.embedding_service import (
    EMBEDDING_DIMENSIONS,
    EmbeddingGenerationError,
    generate_query_embedding,
)


DEFAULT_TOP_K = 5
MAX_TOP_K = 50


class SearchValidationError(Exception):
    pass


@dataclass
class ChunkSearchResult:
    chunk: DocumentChunk
    document_id: uuid.UUID
    similarity: float


def validate_search_parameters(query: str, top_k: int) -> str:
    normalized_query = query.strip() if query else ""
    if not normalized_query:
        raise SearchValidationError("Search query cannot be empty.")
    if len(normalized_query) > 2000:
        raise SearchValidationError(
            "Search query must be 2000 characters or fewer."
        )
    if top_k < 1 or top_k > MAX_TOP_K:
        raise SearchValidationError(
            f"top_k must be between 1 and {MAX_TOP_K}."
        )
    return normalized_query


async def search_transcript_chunks(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    document_id: uuid.UUID | None = None,
    source_id: uuid.UUID | None = None,
    source_ids: list[uuid.UUID] | None = None,
    client: Any | None = None,
) -> list[ChunkSearchResult]:
    normalized_query = validate_search_parameters(query, top_k)

    try:
        query_vector = await generate_query_embedding(
            normalized_query,
            client=client,
        )
    except EmbeddingGenerationError:
        raise
    except Exception as exc:
        raise EmbeddingGenerationError(
            "Unable to generate the search query embedding."
        ) from exc

    if len(query_vector) != EMBEDDING_DIMENSIONS:
        raise EmbeddingGenerationError(
            "Search query embedding has an unexpected dimension."
        )

    distance = DocumentChunk.embedding.cosine_distance(query_vector).label(
        "cosine_distance"
    )
    statement = (
        select(
            DocumentChunk,
            Document.id.label("document_id"),
            distance,
        )
        .join(
            Document,
            and_(
                Document.workspace_id == DocumentChunk.workspace_id,
                Document.source_id == DocumentChunk.source_id,
            ),
        )
        .where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.embedding.is_not(None),
        )
        .order_by(distance)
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
        ChunkSearchResult(
            chunk=row[0],
            document_id=row[1],
            similarity=max(0.0, min(1.0, 1.0 - float(row[2]))),
        )
        for row in result.all()
    ]

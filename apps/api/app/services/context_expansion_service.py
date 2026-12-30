from dataclasses import dataclass
import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_chunk import DocumentChunk


DEFAULT_PREVIOUS_CHUNKS = 1
DEFAULT_NEXT_CHUNKS = 1
MAX_CONTEXT_CHUNKS = 10


class ContextExpansionValidationError(Exception):
    pass


@dataclass
class ExpandedContextChunk:
    chunk: DocumentChunk
    document_id: uuid.UUID
    is_original_retrieval: bool
    original_rank: int | None
    rrf_score: float | None = None
    rerank_score: float | None = None
    dense_similarity: float | None = None
    sparse_score: float | None = None
    dense_rank: int | None = None
    sparse_rank: int | None = None

    @property
    def transcript_order(self) -> int:
        return self.chunk.chunk_index


def validate_context_expansion_parameters(
    previous_chunks: int,
    next_chunks: int,
) -> None:
    if previous_chunks < 0 or previous_chunks > MAX_CONTEXT_CHUNKS:
        raise ContextExpansionValidationError(
            f"previous_chunks must be between 0 and {MAX_CONTEXT_CHUNKS}."
        )
    if next_chunks < 0 or next_chunks > MAX_CONTEXT_CHUNKS:
        raise ContextExpansionValidationError(
            f"next_chunks must be between 0 and {MAX_CONTEXT_CHUNKS}."
        )


def _original_context_result(
    result,
    original_rank: int,
) -> ExpandedContextChunk:
    return ExpandedContextChunk(
        chunk=result.chunk,
        document_id=result.document_id,
        is_original_retrieval=True,
        original_rank=original_rank,
        rrf_score=result.rrf_score,
        rerank_score=result.rerank_score,
        dense_similarity=result.dense_similarity,
        sparse_score=result.sparse_score,
        dense_rank=result.dense_rank,
        sparse_rank=result.sparse_rank,
    )


async def expand_context(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    ranked_results: list,
    *,
    previous_chunks: int = DEFAULT_PREVIOUS_CHUNKS,
    next_chunks: int = DEFAULT_NEXT_CHUNKS,
    document_id: uuid.UUID | None = None,
    source_id: uuid.UUID | None = None,
) -> list[ExpandedContextChunk]:
    """Expand final ranked chunks with adjacent chunks from their documents.

    The input list is assumed to be in final retrieval order. Neighbor chunks
    are fetched in one SQL query and never receive relevance scores.
    """
    validate_context_expansion_parameters(previous_chunks, next_chunks)
    filtered_results = [
        result
        for result in ranked_results
        if (
            (document_id is None or result.document_id == document_id)
            and (
                source_id is None
                or result.chunk.source_id == source_id
            )
            and (
                getattr(result.chunk, "workspace_id", workspace_id)
                == workspace_id
            )
        )
    ]
    if not filtered_results:
        return []

    original_by_id = {}
    original_rank_by_id = {}
    ranges_by_document: dict[tuple[uuid.UUID, uuid.UUID], set[int]] = {}

    for original_rank, result in enumerate(filtered_results, start=1):
        chunk_id = result.chunk.id
        original_by_id[chunk_id] = result
        original_rank_by_id[chunk_id] = original_rank

        # The source/document pair is part of the range key so expansion can
        # never accidentally cross a document or source boundary.
        key = (result.document_id, result.chunk.source_id)
        indices = ranges_by_document.setdefault(key, set())
        first_index = max(0, result.chunk.chunk_index - previous_chunks)
        last_index = result.chunk.chunk_index + next_chunks
        indices.update(range(first_index, last_index + 1))

    if previous_chunks == 0 and next_chunks == 0:
        return [
            _original_context_result(result, rank)
            for rank, result in enumerate(filtered_results, start=1)
        ]

    conditions = []
    for (result_document_id, result_source_id), indices in ranges_by_document.items():
        conditions.append(
            and_(
                Document.id == result_document_id,
                Document.source_id == result_source_id,
                DocumentChunk.source_id == result_source_id,
                DocumentChunk.chunk_index.in_(sorted(indices)),
            )
        )

    statement = (
        select(DocumentChunk, Document.id.label("document_id"))
        .join(
            Document,
            and_(
                Document.workspace_id == DocumentChunk.workspace_id,
                Document.source_id == DocumentChunk.source_id,
            ),
        )
        .where(
            DocumentChunk.workspace_id == workspace_id,
            Document.workspace_id == workspace_id,
            or_(*conditions),
        )
    )
    if document_id is not None:
        statement = statement.where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
    if source_id is not None:
        statement = statement.where(
            Document.source_id == source_id,
            DocumentChunk.source_id == source_id,
        )

    result = await db.execute(statement)
    fetched_chunks = {}
    for row in result.all():
        chunk, fetched_document_id = row[0], row[1]
        range_key = (fetched_document_id, chunk.source_id)
        if (
            getattr(chunk, "workspace_id", workspace_id) != workspace_id
            or range_key not in ranges_by_document
            or chunk.chunk_index not in ranges_by_document[range_key]
            or (document_id is not None and fetched_document_id != document_id)
            or (source_id is not None and chunk.source_id != source_id)
        ):
            continue
        fetched_chunks[chunk.id] = (chunk, fetched_document_id)

    # Group by document so each transcript remains ordered, while separate
    # documents retain the order of their first original retrieval result.
    grouped: dict[uuid.UUID, list[ExpandedContextChunk]] = {}
    group_first_rank: dict[uuid.UUID, int] = {}
    for chunk_id, (chunk, fetched_document_id) in fetched_chunks.items():
        original = original_by_id.get(chunk_id)
        if original is not None:
            expanded = _original_context_result(
                original,
                original_rank_by_id[chunk_id],
            )
        else:
            expanded = ExpandedContextChunk(
                chunk=chunk,
                document_id=fetched_document_id,
                is_original_retrieval=False,
                original_rank=None,
            )
        grouped.setdefault(fetched_document_id, []).append(expanded)
        if original is not None:
            group_first_rank[fetched_document_id] = min(
                group_first_rank.get(fetched_document_id, original_rank_by_id[chunk_id]),
                original_rank_by_id[chunk_id],
            )

    ordered: list[ExpandedContextChunk] = []
    for grouped_chunks in sorted(
        grouped.values(),
        key=lambda chunks: group_first_rank.get(chunks[0].document_id, 0),
    ):
        ordered.extend(
            sorted(grouped_chunks, key=lambda item: item.chunk.chunk_index)
        )

    # A database created concurrently or an unusual mocked result can omit an
    # original. Preserve every original rather than dropping it from the API.
    included_ids = {item.chunk.id for item in ordered}
    for original_rank, original in enumerate(filtered_results, start=1):
        if original.chunk.id not in included_ids:
            ordered.append(_original_context_result(original, original_rank))

    return ordered

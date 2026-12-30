import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource


DEFAULT_CHUNK_TOKENS = 500
DEFAULT_OVERLAP_TOKENS = 75


class DocumentNotFoundError(Exception):
    pass


class TranscriptChunkingError(Exception):
    pass


@dataclass
class TranscriptChunkingResult:
    document: Document
    chunks: list[DocumentChunk]
    job: KnowledgeJob


@dataclass
class _Token:
    text: str
    start: float
    end: float


def _segment_tokens(segments: list[dict[str, Any]]) -> list[_Token]:
    tokens: list[_Token] = []

    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue

        try:
            start = float(segment["start"])
            end = start + float(segment["duration"])
        except (KeyError, TypeError, ValueError) as exc:
            raise TranscriptChunkingError(
                "Transcript timestamp metadata is invalid."
            ) from exc

        if not math.isfinite(start) or not math.isfinite(end):
            raise TranscriptChunkingError(
                "Transcript timestamp metadata is invalid."
            )

        tokens.extend(
            _Token(token, start, end)
            for token in re.findall(r"\S+", text)
        )

    return tokens


def chunk_transcript(
    extracted_text: str | None,
    segments: list[dict[str, Any]] | None,
    *,
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[dict[str, Any]]:
    """Create deterministic text windows with timestamp bounds.

    Whitespace tokens are used as a dependency-free token approximation. The
    stored content is deliberately plain text; embeddings and chunk metadata
    beyond timestamps are handled by later pipeline stages.
    """
    if chunk_tokens <= 0 or overlap_tokens < 0 or overlap_tokens >= chunk_tokens:
        raise ValueError("Invalid chunk or overlap token configuration.")

    if not extracted_text or not extracted_text.strip():
        raise TranscriptChunkingError("The transcript document is empty.")

    tokens = _segment_tokens(segments or [])
    if not tokens:
        raise TranscriptChunkingError(
            "Transcript timestamp metadata is missing or empty."
        )

    stride = chunk_tokens - overlap_tokens
    chunks: list[dict[str, Any]] = []
    for chunk_index, start_index in enumerate(range(0, len(tokens), stride)):
        window = tokens[start_index : start_index + chunk_tokens]
        if not window:
            break

        chunks.append(
            {
                "chunk_index": chunk_index,
                "content": " ".join(token.text for token in window),
                "token_count": len(window),
                "start_time_seconds": math.floor(window[0].start),
                "end_time_seconds": math.ceil(window[-1].end),
            }
        )

        if start_index + chunk_tokens >= len(tokens):
            break

    return chunks


async def chunk_document_transcript(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
) -> TranscriptChunkingResult:
    document_result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
    )
    document = document_result.scalar_one_or_none()
    if document is None:
        raise DocumentNotFoundError("Document not found.")

    source_result = await db.execute(
        select(KnowledgeSource).where(
            KnowledgeSource.id == document.source_id,
            KnowledgeSource.workspace_id == workspace_id,
        )
    )
    source = source_result.scalar_one_or_none()
    if source is None:
        raise DocumentNotFoundError("Document source not found.")

    job = KnowledgeJob(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        job_type="chunk",
        status="running",
        attempts=1,
        max_attempts=3,
        payload={"document_id": str(document.id)},
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.flush()

    try:
        metadata = source.metadata_json or {}
        chunk_data = chunk_transcript(
            document.extracted_text,
            metadata.get("segments"),
        )

        existing_result = await db.execute(
            select(DocumentChunk)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.source_id == source.id,
            )
            .order_by(DocumentChunk.chunk_index)
        )
        existing_chunks = list(existing_result.scalars().all())

        if existing_chunks:
            chunks = existing_chunks
        else:
            chunks = []
            for values in chunk_data:
                chunk = DocumentChunk(
                    id=uuid.uuid4(),
                    workspace_id=workspace_id,
                    source_id=source.id,
                    **values,
                )
                db.add(chunk)
                chunks.append(chunk)

        job.status = "completed"
        job.result = {
            "document_id": str(document.id),
            "chunk_count": len(chunks),
            "chunk_tokens": DEFAULT_CHUNK_TOKENS,
            "overlap_tokens": DEFAULT_OVERLAP_TOKENS,
        }
        job.completed_at = datetime.now(timezone.utc)
        await db.flush()
        return TranscriptChunkingResult(document, chunks, job)
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        await db.flush()
        if isinstance(exc, TranscriptChunkingError):
            raise
        raise TranscriptChunkingError(
            "Unable to chunk the transcript document."
        ) from exc

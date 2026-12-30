import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Awaitable, Callable
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource


EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
EMBEDDING_BATCH_SIZE = 32
EMBEDDING_MAX_ATTEMPTS = 3
EMBEDDING_INITIAL_RETRY_DELAY_SECONDS = 1.0


class EmbeddingDocumentNotFoundError(Exception):
    pass


class EmbeddingConfigurationError(Exception):
    pass


class EmbeddingGenerationError(Exception):
    pass


@dataclass
class EmbeddingResult:
    document: Document
    chunks: list[DocumentChunk]
    embedded_count: int
    skipped_count: int
    job: KnowledgeJob


def _create_gemini_client():
    if not settings.GOOGLE_API_KEY:
        raise EmbeddingConfigurationError(
            "GOOGLE_API_KEY is not configured."
        )

    from google import genai

    return genai.Client(api_key=settings.GOOGLE_API_KEY)


def _is_retryable_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code is None:
        response = getattr(exc, "response", None)
        status_code = getattr(response, "status_code", None)

    if status_code is not None:
        try:
            return int(status_code) == 429 or int(status_code) >= 500
        except (TypeError, ValueError):
            pass

    error_text = str(exc).lower()
    return any(
        marker in error_text
        for marker in (
            "429",
            "rate limit",
            "resource exhausted",
            "too many requests",
            "temporarily unavailable",
            "timeout",
            "503",
            "502",
            "500",
        )
    )


def _vector_values(embedding: Any) -> list[float]:
    if isinstance(embedding, (list, tuple)):
        values = embedding
    elif isinstance(embedding, dict):
        values = embedding.get("values")
    else:
        values = getattr(embedding, "values", None)
    if values is None:
        raise EmbeddingGenerationError(
            "Gemini returned an embedding without values."
        )

    try:
        vector = [float(value) for value in values]
    except (TypeError, ValueError) as exc:
        raise EmbeddingGenerationError(
            "Gemini returned an invalid embedding vector."
        ) from exc

    if len(vector) != EMBEDDING_DIMENSIONS:
        raise EmbeddingGenerationError(
            "Gemini returned an embedding with an unexpected dimension."
        )
    if not all(math.isfinite(value) for value in vector):
        raise EmbeddingGenerationError(
            "Gemini returned an embedding containing a non-finite value."
        )
    return vector


async def _generate_batch(
    client: Any,
    texts: list[str],
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> list[list[float]]:
    def call_api():
        from google.genai import types

        return client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIMENSIONS,
            ),
        )

    response = await asyncio.to_thread(call_api)
    embeddings = getattr(response, "embeddings", None)
    if embeddings is None and isinstance(response, dict):
        embeddings = response.get("embeddings")
    if embeddings is None or len(embeddings) != len(texts):
        raise EmbeddingGenerationError(
            "Gemini returned an unexpected number of embeddings."
        )
    return [_vector_values(embedding) for embedding in embeddings]


async def _generate_batch_with_retry(
    client: Any,
    texts: list[str],
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    max_attempts: int = EMBEDDING_MAX_ATTEMPTS,
    initial_delay_seconds: float = EMBEDDING_INITIAL_RETRY_DELAY_SECONDS,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> list[list[float]]:
    for attempt in range(1, max_attempts + 1):
        try:
            if task_type == "RETRIEVAL_DOCUMENT":
                return await _generate_batch(client, texts)
            return await _generate_batch(client, texts, task_type)
        except EmbeddingGenerationError:
            raise
        except Exception as exc:
            if attempt == max_attempts or not _is_retryable_error(exc):
                raise EmbeddingGenerationError(
                    "Unable to generate Gemini embeddings."
                ) from exc
            await sleep(initial_delay_seconds * (2 ** (attempt - 1)))

    raise EmbeddingGenerationError("Unable to generate Gemini embeddings.")


async def generate_query_embedding(
    query_text: str,
    *,
    client: Any | None = None,
) -> list[float]:
    if not query_text or not query_text.strip():
        raise EmbeddingGenerationError("Search query cannot be empty.")

    embedding_client = client or _create_gemini_client()
    vectors = await _generate_batch_with_retry(
        embedding_client,
        [query_text.strip()],
        task_type="RETRIEVAL_QUERY",
    )
    return vectors[0]


def _has_valid_embedding(chunk: DocumentChunk) -> bool:
    if chunk.embedding is None:
        return False
    try:
        return len(chunk.embedding) == EMBEDDING_DIMENSIONS
    except TypeError:
        return False


def _embedding_metadata(existing: dict | None) -> dict:
    metadata = dict(existing or {})
    metadata["embedding"] = {
        "model": EMBEDDING_MODEL,
        "dimensions": EMBEDDING_DIMENSIONS,
        "task_type": "RETRIEVAL_DOCUMENT",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    return metadata


async def embed_document_chunks(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    *,
    reembed: bool = False,
    client: Any | None = None,
) -> EmbeddingResult:
    document_result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
    )
    document = document_result.scalar_one_or_none()
    if document is None:
        raise EmbeddingDocumentNotFoundError("Document not found.")

    source_result = await db.execute(
        select(KnowledgeSource).where(
            KnowledgeSource.id == document.source_id,
            KnowledgeSource.workspace_id == workspace_id,
        )
    )
    source = source_result.scalar_one_or_none()
    if source is None:
        raise EmbeddingDocumentNotFoundError("Document source not found.")

    chunks_result = await db.execute(
        select(DocumentChunk)
        .where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.source_id == source.id,
        )
        .order_by(DocumentChunk.chunk_index)
    )
    chunks = list(chunks_result.scalars().all())

    job = KnowledgeJob(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        job_type="embed",
        status="running",
        attempts=1,
        max_attempts=EMBEDDING_MAX_ATTEMPTS,
        payload={
            "document_id": str(document.id),
            "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS,
            "reembed": reembed,
        },
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.flush()

    try:
        if not chunks:
            raise EmbeddingGenerationError(
                "The document has no chunks to embed."
            )

        pending_chunks = [
            chunk
            for chunk in chunks
            if reembed or not _has_valid_embedding(chunk)
        ]
        skipped_count = len(chunks) - len(pending_chunks)

        if pending_chunks:
            embedding_client = client or _create_gemini_client()
            for batch_start in range(
                0, len(pending_chunks), EMBEDDING_BATCH_SIZE
            ):
                batch = pending_chunks[
                    batch_start : batch_start + EMBEDDING_BATCH_SIZE
                ]
                vectors = await _generate_batch_with_retry(
                    embedding_client,
                    [chunk.content for chunk in batch],
                )
                for chunk, vector in zip(batch, vectors, strict=True):
                    # Validate again at the persistence boundary so a custom
                    # provider or mocked client cannot write an invalid
                    # vector even if it bypasses the API response adapter.
                    chunk.embedding = _vector_values(vector)
                    chunk.metadata_json = _embedding_metadata(
                        chunk.metadata_json
                    )
                await db.flush()

        job.status = "completed"
        job.result = {
            "document_id": str(document.id),
            "embedded_count": len(pending_chunks),
            "skipped_count": skipped_count,
            "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS,
        }
        job.completed_at = datetime.now(timezone.utc)
        await db.flush()
        return EmbeddingResult(
            document=document,
            chunks=chunks,
            embedded_count=len(pending_chunks),
            skipped_count=skipped_count,
            job=job,
        )
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        await db.flush()
        if isinstance(exc, EmbeddingConfigurationError):
            raise
        if isinstance(exc, EmbeddingGenerationError):
            raise
        raise EmbeddingGenerationError(
            "Unable to generate Gemini embeddings."
        ) from exc

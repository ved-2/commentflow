from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import logging
from pathlib import Path
import re
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource
from app.models.video import Video
from app.services.embedding_service import embed_document_chunks
from app.services.transcript_chunking_service import (
    DEFAULT_CHUNK_TOKENS,
    DEFAULT_OVERLAP_TOKENS,
)


logger = logging.getLogger(__name__)

MAX_UPLOAD_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

ALLOWED_EXTENSIONS = {
    ".pdf": ("pdf", "application/pdf"),
    ".txt": ("txt", "text/plain"),
    ".md": ("txt", "text/markdown"),
}


class DocumentUploadError(Exception):
    pass


class DocumentVideoNotFoundError(Exception):
    pass


@dataclass
class DocumentIngestionResult:
    source: KnowledgeSource
    document: Document
    chunk_count: int
    embedded_count: int


def _extract_pdf_pages(file_bytes: bytes) -> list[tuple[int, str]]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(BytesIO(file_bytes))
    except Exception as exc:
        logger.warning("Failed to open uploaded PDF: %s", exc)
        raise DocumentUploadError("Unable to read the uploaded PDF file.") from exc

    pages: list[tuple[int, str]] = []
    for page_index, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception as exc:
            logger.warning("Failed to extract text from PDF page %s: %s", page_index, exc)
            continue
        if text:
            pages.append((page_index, text))

    if not pages:
        raise DocumentUploadError(
            "No extractable text was found in this PDF. Scanned image-only PDFs are not supported yet."
        )
    return pages


def _extract_text_pages(file_bytes: bytes) -> list[tuple[int | None, str]]:
    try:
        text = file_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        try:
            text = file_bytes.decode("latin-1").strip()
        except Exception as exc:
            raise DocumentUploadError("Unable to decode the uploaded text file.") from exc

    if not text:
        raise DocumentUploadError("The uploaded file is empty.")
    return [(None, text)]


def chunk_pages(
    pages: list[tuple[int | None, str]],
    *,
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[dict]:
    """Split extracted pages into overlapping whitespace-token chunks."""
    if chunk_tokens <= 0 or overlap_tokens < 0 or overlap_tokens >= chunk_tokens:
        raise ValueError("Invalid chunk or overlap token configuration.")

    tokens: list[tuple[str, int | None]] = []
    for page_number, page_text in pages:
        for token in re.findall(r"\S+", page_text):
            tokens.append((token, page_number))

    if not tokens:
        raise DocumentUploadError("The uploaded file contains no text to index.")

    stride = chunk_tokens - overlap_tokens
    chunks: list[dict] = []
    for chunk_index, start_index in enumerate(range(0, len(tokens), stride)):
        window = tokens[start_index : start_index + chunk_tokens]
        if not window:
            break
        chunks.append(
            {
                "chunk_index": chunk_index,
                "content": " ".join(token for token, _page in window),
                "token_count": len(window),
                "page_number": window[0][1],
            }
        )
        if start_index + chunk_tokens >= len(tokens):
            break

    return chunks


async def ingest_video_document(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    video_id: uuid.UUID,
    *,
    filename: str,
    file_bytes: bytes,
    content_type: str | None = None,
) -> DocumentIngestionResult:
    """Extract text from a PDF/TXT/MD file, chunk it, and embed it for a video."""
    video = (
        await db.execute(
            select(Video).where(
                Video.id == video_id,
                Video.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if video is None:
        raise DocumentVideoNotFoundError("Video not found.")

    clean_filename = Path(filename or "document.pdf").name.strip()
    if not clean_filename:
        raise DocumentUploadError("Filename is required.")

    extension = Path(clean_filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise DocumentUploadError(
            "Unsupported file type. Upload a PDF, TXT, or MD file."
        )

    if not file_bytes:
        raise DocumentUploadError("The uploaded file is empty.")
    if len(file_bytes) > MAX_UPLOAD_SIZE_BYTES:
        raise DocumentUploadError("File exceeds the 20 MB upload limit.")

    source_type, default_mime = ALLOWED_EXTENSIONS[extension]
    mime_type = content_type or default_mime

    if source_type == "pdf":
        pages = _extract_pdf_pages(file_bytes)
        page_count = len(pages)
    else:
        pages = _extract_text_pages(file_bytes)
        page_count = None

    extracted_text = "\n\n".join(text for _page, text in pages).strip()
    chunk_rows = chunk_pages(pages)
    checksum = hashlib.sha256(file_bytes).hexdigest()

    source = (
        await db.execute(
            select(KnowledgeSource).where(
                KnowledgeSource.workspace_id == workspace_id,
                KnowledgeSource.video_id == video.id,
                KnowledgeSource.source_type == source_type,
                KnowledgeSource.scope == "video",
            )
        )
    ).scalar_one_or_none()

    if source is None:
        source = KnowledgeSource(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            video_id=video.id,
            channel_id=None,
            name=clean_filename[:255],
            source_type=source_type,
            scope="video",
            original_filename=clean_filename[:500],
            status="processing",
        )
        db.add(source)
    else:
        source.name = clean_filename[:255]
        source.original_filename = clean_filename[:500]
        source.status = "processing"
        source.error_message = None

    document = (
        await db.execute(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.source_id == source.id,
            )
        )
    ).scalar_one_or_none()

    if document is None:
        document = Document(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            source_id=source.id,
            filename=clean_filename[:500],
            mime_type=mime_type[:150],
            file_size_bytes=len(file_bytes),
            checksum_sha256=checksum,
            page_count=page_count,
            extraction_status="completed",
            extracted_text=extracted_text,
        )
        db.add(document)
    else:
        document.filename = clean_filename[:500]
        document.mime_type = mime_type[:150]
        document.file_size_bytes = len(file_bytes)
        document.checksum_sha256 = checksum
        document.page_count = page_count
        document.extraction_status = "completed"
        document.extracted_text = extracted_text
        document.error_message = None

    job = KnowledgeJob(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        job_type="document_extract",
        status="running",
        attempts=1,
        max_attempts=3,
        payload={"video_id": str(video.id), "filename": clean_filename},
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.flush()

    await db.execute(
        delete(DocumentChunk).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.source_id == source.id,
        )
    )

    for values in chunk_rows:
        db.add(
            DocumentChunk(
                id=uuid.uuid4(),
                workspace_id=workspace_id,
                source_id=source.id,
                **values,
            )
        )
    await db.flush()

    embedding_result = await embed_document_chunks(
        db=db,
        workspace_id=workspace_id,
        document_id=document.id,
        reembed=True,
    )

    source.status = "ready"
    source.error_message = None
    source.metadata_json = {
        "filename": clean_filename,
        "page_count": page_count,
        "chunk_count": len(chunk_rows),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }

    job.status = "completed"
    job.result = {
        "document_id": str(document.id),
        "chunk_count": len(chunk_rows),
        "embedded_count": embedding_result.embedded_count,
    }
    job.completed_at = datetime.now(timezone.utc)
    await db.flush()

    return DocumentIngestionResult(
        source=source,
        document=document,
        chunk_count=len(chunk_rows),
        embedded_count=embedding_result.embedded_count,
    )

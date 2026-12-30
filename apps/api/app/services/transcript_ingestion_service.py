import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import logging
from typing import Any
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource
from app.models.video import Video


logger = logging.getLogger(__name__)

PREFERRED_TRANSCRIPT_LANGUAGES: tuple[str, ...] = ("en", "hi")


class VideoNotFoundError(Exception):
    pass


class TranscriptUnavailableError(Exception):
    pass


class TranscriptDisabledError(TranscriptUnavailableError):
    pass


class TranscriptFetchError(Exception):
    pass


@dataclass
class TranscriptData:
    language: str | None
    segments: list[dict[str, Any]]


@dataclass
class TranscriptIngestionResult:
    source: KnowledgeSource
    document: Document
    segment_count: int


def _fetch_transcript(
    video_id: str,
    preferred_languages: tuple[str, ...] = PREFERRED_TRANSCRIPT_LANGUAGES,
) -> TranscriptData:
    from youtube_transcript_api import (
        InvalidVideoId,
        IpBlocked,
        NoTranscriptFound,
        RequestBlocked,
        TranscriptsDisabled,
        VideoUnavailable,
        VideoUnplayable,
        YouTubeRequestFailed,
        YouTubeTranscriptApi,
    )

    api = YouTubeTranscriptApi()

    try:
        transcript_list = api.list(video_id)
        try:
            transcript = transcript_list.find_transcript(
                list(preferred_languages)
            )
        except NoTranscriptFound:
            transcript = next(iter(transcript_list), None)
            if transcript is None:
                raise TranscriptUnavailableError(
                    "No transcript is available for this video."
                )

        fetched_segments = transcript.fetch()
    except TranscriptsDisabled as exc:
        logger.info("Transcripts are disabled for video %s", video_id)
        raise TranscriptDisabledError(
            "Transcripts are disabled for this video."
        ) from exc
    except (
        NoTranscriptFound,
        VideoUnavailable,
        VideoUnplayable,
        InvalidVideoId,
    ) as exc:
        logger.info("No transcript available for video %s: %s", video_id, exc)
        raise TranscriptUnavailableError(
            "No transcript is available for this video."
        ) from exc
    except (IpBlocked, RequestBlocked, YouTubeRequestFailed) as exc:
        logger.warning(
            "YouTube transcript request failed for video %s: %s",
            video_id,
            exc,
        )
        raise

    segments = []
    for segment in fetched_segments:
        # youtube-transcript-api 1.x returns FetchedTranscriptSnippet objects,
        # while older releases and some test doubles return dictionaries.
        if isinstance(segment, dict):
            text = segment["text"]
            start = segment["start"]
            duration = segment["duration"]
        else:
            text = segment.text
            start = segment.start
            duration = segment.duration

        segments.append(
            {
                "text": str(text),
                "start": float(start),
                "duration": float(duration),
            }
        )

    if not segments or not any(segment["text"].strip() for segment in segments):
        raise TranscriptUnavailableError(
            "The available transcript is empty."
        )

    return TranscriptData(
        language=transcript.language_code,
        segments=segments,
    )


async def fetch_video_transcript(video_id: str) -> TranscriptData:
    return await asyncio.to_thread(_fetch_transcript, video_id)


async def ingest_video_transcript(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    video_id: uuid.UUID,
) -> TranscriptIngestionResult:
    video_result = await db.execute(
        select(Video)
        .where(
            Video.id == video_id,
            Video.workspace_id == workspace_id,
        )
        .with_for_update()
    )
    video = video_result.scalar_one_or_none()

    if video is None:
        raise VideoNotFoundError("Video not found.")

    source_result = await db.execute(
        select(KnowledgeSource).where(
            KnowledgeSource.workspace_id == workspace_id,
            KnowledgeSource.video_id == video.id,
            KnowledgeSource.source_type == "transcript",
            KnowledgeSource.scope == "video",
        )
    )
    source = source_result.scalar_one_or_none()

    if source is None:
        source = KnowledgeSource(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            video_id=video.id,
            channel_id=None,
            name=f"{video.title[:245]} transcript",
            source_type="transcript",
            scope="video",
            source_url=(
                f"https://www.youtube.com/watch?v={video.youtube_video_id}"
            ),
            status="processing",
        )
        db.add(source)
    else:
        source.name = f"{video.title[:245]} transcript"
        source.source_url = (
            f"https://www.youtube.com/watch?v={video.youtube_video_id}"
        )
        source.status = "processing"
        source.error_message = None
        source.language = None
        source.metadata_json = None

    document_result = await db.execute(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.source_id == source.id,
        )
    )
    document = document_result.scalar_one_or_none()

    if document is None:
        document = Document(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            source_id=source.id,
            filename=f"{video.title[:480]}.transcript.txt",
            mime_type="text/plain",
            file_size_bytes=0,
            extraction_status="processing",
        )
        db.add(document)
    else:
        document.filename = f"{video.title[:480]}.transcript.txt"
        document.mime_type = "text/plain"
        document.file_size_bytes = 0
        document.checksum_sha256 = None
        document.extraction_status = "processing"
        document.extracted_text = None
        document.error_message = None

    job = KnowledgeJob(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        source_id=source.id,
        job_type="transcript_fetch",
        status="running",
        attempts=1,
        max_attempts=3,
        payload={"video_id": str(video.id)},
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.flush()

    try:
        transcript = await fetch_video_transcript(video.youtube_video_id)
    except TranscriptDisabledError as exc:
        _mark_failed(
            source,
            document,
            job,
            str(exc),
            transcript_status="disabled",
        )
        await db.flush()
        raise
    except TranscriptUnavailableError as exc:
        _mark_failed(
            source,
            document,
            job,
            str(exc),
            transcript_status="unavailable",
        )
        await db.flush()
        raise
    except Exception as exc:
        logger.exception(
            "Unexpected transcript fetch error for video %s",
            video.youtube_video_id,
        )
        _mark_failed(
            source,
            document,
            job,
            str(exc),
            transcript_status="failed",
        )
        await db.flush()
        raise TranscriptFetchError(
            "Unable to fetch the YouTube transcript."
        ) from exc

    extracted_text = " ".join(
        segment["text"] for segment in transcript.segments
    ).strip()
    if not extracted_text:
        error = "The available transcript is empty."
        _mark_failed(
            source,
            document,
            job,
            error,
            transcript_status="unavailable",
        )
        await db.flush()
        raise TranscriptUnavailableError(error)

    # A successful re-ingestion replaces the transcript's source material.
    # Remove old chunks in the same transaction so stale text, timestamps, and
    # 768-dimensional embeddings cannot remain searchable after the document
    # is refreshed. The next chunking job will create a fresh set of chunks.
    await db.execute(
        delete(DocumentChunk).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.source_id == source.id,
        )
    )

    source.status = "ready"
    source.language = transcript.language
    source.error_message = None
    source.metadata_json = {
        "segments": transcript.segments,
        "language": transcript.language,
        "transcript_status": "completed",
        "transcript_fetched_at": datetime.now(timezone.utc).isoformat(),
    }

    document.extracted_text = extracted_text
    document.file_size_bytes = len(extracted_text.encode("utf-8"))
    document.checksum_sha256 = hashlib.sha256(
        extracted_text.encode("utf-8")
    ).hexdigest()
    document.extraction_status = "completed"
    document.error_message = None

    job.status = "completed"
    job.result = {
        "segment_count": len(transcript.segments),
        "language": transcript.language,
        "document_id": str(document.id),
    }
    job.completed_at = datetime.now(timezone.utc)

    await db.flush()

    return TranscriptIngestionResult(
        source=source,
        document=document,
        segment_count=len(transcript.segments),
    )


def _mark_failed(
    source: KnowledgeSource,
    document: Document,
    job: KnowledgeJob,
    error_message: str,
    *,
    transcript_status: str = "failed",
) -> None:
    # Keep knowledge_sources.status within its DB CheckConstraint
    # ('pending', 'processing', 'ready', 'failed', 'archived'), while
    # recording the granular transcript status on metadata and document.
    source.status = "failed"
    source.error_message = error_message
    source.metadata_json = {
        **(source.metadata_json or {}),
        "transcript_status": transcript_status,
    }
    document.extraction_status = transcript_status
    document.error_message = error_message
    job.status = "failed"
    job.error_message = error_message
    job.result = {"transcript_status": transcript_status}
    job.completed_at = datetime.now(timezone.utc)

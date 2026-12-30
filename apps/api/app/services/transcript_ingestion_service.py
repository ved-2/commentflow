import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import logging
import re
from typing import Any
import uuid

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.youtube.token_service import get_valid_youtube_access_token
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_job import KnowledgeJob
from app.models.knowledge_source import KnowledgeSource
from app.models.oauth_credential import OAuthCredential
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


_SRT_TIME_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


def _srt_timestamp_to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _parse_srt_segments(srt_text: str) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    blocks = re.split(r"\r?\n\r?\n", srt_text.strip())
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        match = None
        text_start = 0
        for idx, line in enumerate(lines):
            match = _SRT_TIME_RE.search(line)
            if match:
                text_start = idx + 1
                break
        if not match:
            continue
        start = _srt_timestamp_to_seconds(*match.groups()[:4])
        end = _srt_timestamp_to_seconds(*match.groups()[4:])
        text = " ".join(lines[text_start:]).strip()
        if not text:
            continue
        segments.append(
            {
                "text": text,
                "start": start,
                "duration": max(0.0, round(end - start, 3)),
            }
        )
    return segments


async def _fetch_transcript_via_youtube_api(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    channel_id: uuid.UUID | None,
    youtube_video_id: str,
    preferred_languages: tuple[str, ...] = PREFERRED_TRANSCRIPT_LANGUAGES,
) -> TranscriptData | None:
    """Fetch captions via the official YouTube Data API v3 using OAuth.

    Works from cloud/datacenter IPs (e.g. Render) where unofficial transcript
    scraping is frequently blocked by YouTube.
    """
    if channel_id is None:
        return None

    try:
        cred_result = await db.execute(
            select(OAuthCredential).where(
                OAuthCredential.workspace_id == workspace_id,
                OAuthCredential.channel_id == channel_id,
                OAuthCredential.provider == "youtube",
            )
        )
        credential = cred_result.scalar_one_or_none()
        if credential is None:
            return None

        access_token = await get_valid_youtube_access_token(db, credential)
        headers = {"Authorization": f"Bearer {access_token}"}

        async with httpx.AsyncClient(timeout=20.0) as client:
            list_resp = await client.get(
                "https://www.googleapis.com/youtube/v3/captions",
                params={"part": "snippet", "videoId": youtube_video_id},
                headers=headers,
            )
            if list_resp.status_code != 200:
                logger.info(
                    "YouTube Captions API list returned %s for %s",
                    list_resp.status_code,
                    youtube_video_id,
                )
                return None

            items = list_resp.json().get("items") or []
            if not items:
                return None

            selected = None
            for lang in preferred_languages:
                for item in items:
                    item_lang = (item.get("snippet") or {}).get("language", "")
                    if item_lang.lower().startswith(lang.lower()):
                        selected = item
                        break
                if selected is not None:
                    break
            if selected is None:
                selected = items[0]

            caption_id = selected.get("id")
            language = (selected.get("snippet") or {}).get("language")
            if not caption_id:
                return None

            dl_resp = await client.get(
                f"https://www.googleapis.com/youtube/v3/captions/{caption_id}",
                params={"tfmt": "srt"},
                headers=headers,
            )
            if dl_resp.status_code != 200:
                logger.info(
                    "YouTube Captions API download returned %s for %s",
                    dl_resp.status_code,
                    youtube_video_id,
                )
                return None

            segments = _parse_srt_segments(dl_resp.text)
            if not segments:
                return None

            logger.info(
                "Fetched %d transcript segments via official YouTube Captions API for %s (%s)",
                len(segments),
                youtube_video_id,
                language,
            )
            return TranscriptData(language=language, segments=segments)
    except Exception as exc:
        logger.info(
            "Official YouTube Captions API unavailable for %s, falling back: %s",
            youtube_video_id,
            exc,
        )
        return None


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
        transcript = await _fetch_transcript_via_youtube_api(
            db,
            workspace_id,
            getattr(video, "channel_id", None),
            video.youtube_video_id,
        )
        if transcript is None:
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

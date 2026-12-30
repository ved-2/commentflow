import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.knowledge_source import KnowledgeSource
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.video import Video
from app.schemas.knowledge import GroundedAnswerData, GroundedCitationData, EvidenceAssessmentData
from app.services.answer_generation_service import generate_grounded_answer
from app.services.context_expansion_service import ExpandedContextChunk, expand_context
from app.services.evidence_assessment_service import assess_evidence, disabled_assessment
from app.services.hybrid_search_service import search_hybrid_chunks
from app.services.transcript_ingestion_service import (
    TranscriptFetchError,
    TranscriptUnavailableError,
    ingest_video_transcript,
)
from app.services.transcript_chunking_service import (
    TranscriptChunkingError,
    chunk_document_transcript,
)
from app.services.embedding_service import (
    EmbeddingConfigurationError,
    EmbeddingGenerationError,
    embed_document_chunks,
)


logger = logging.getLogger(__name__)


class TranscriptPreparationError(Exception):
    pass


def _is_greeting(query: str) -> bool:
    normalized = " ".join(query.lower().strip(" !?. ,\t\n").split())
    return normalized in {
        "hi", "hello", "hey", "hi there", "hello there", "hey there",
        "good morning", "good afternoon", "good evening",
    }


async def prepare_video_transcript(
    db: AsyncSession, workspace_id: uuid.UUID, video: Video,
) -> KnowledgeSource:
    """Fetch, store, chunk, and embed one video's transcript."""
    source = (await db.execute(select(KnowledgeSource).where(
        KnowledgeSource.workspace_id == workspace_id,
        KnowledgeSource.video_id == video.id,
        KnowledgeSource.source_type == "transcript",
    ))).scalars().first()

    try:
        if source is None:
            ingestion = await ingest_video_transcript(db, workspace_id, video.id)
            source_id = ingestion.source.id
            await db.commit()
            document_id = ingestion.document.id
            source = await db.scalar(select(KnowledgeSource).where(
                KnowledgeSource.id == source_id,
                KnowledgeSource.workspace_id == workspace_id,
            ))
            if source is None:
                raise TranscriptPreparationError("The transcript source could not be loaded after saving.")
        else:
            document = (await db.execute(select(Document).where(
                Document.workspace_id == workspace_id,
                Document.source_id == source.id,
            ))).scalar_one_or_none()
            if (
                document is None
                or source.status != "ready"
                or document.extraction_status != "completed"
            ):
                ingestion = await ingest_video_transcript(db, workspace_id, video.id)
                source_id = ingestion.source.id
                document_id = ingestion.document.id
                await db.commit()
                source = await db.scalar(select(KnowledgeSource).where(
                    KnowledgeSource.id == source_id,
                    KnowledgeSource.workspace_id == workspace_id,
                ))
                if source is None:
                    raise TranscriptPreparationError("The transcript source could not be loaded after retrying.")
            else:
                document_id = document.id

        chunks = list((await db.execute(select(DocumentChunk).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.source_id == source.id,
        ))).scalars().all())
        if not chunks:
            await chunk_document_transcript(db, workspace_id, document_id)
            await db.commit()
            chunks = list((await db.execute(select(DocumentChunk).where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.source_id == source.id,
            ))).scalars().all())
        if not chunks or any(chunk.embedding is None for chunk in chunks):
            await embed_document_chunks(db, workspace_id, document_id)
            await db.commit()
        await db.refresh(source)
        return source
    except (TranscriptUnavailableError, TranscriptFetchError) as exc:
        await db.rollback()
        raise TranscriptPreparationError(str(exc)) from exc
    except (TranscriptChunkingError, EmbeddingConfigurationError, EmbeddingGenerationError) as exc:
        await db.rollback()
        raise TranscriptPreparationError(str(exc)) from exc
    except Exception as exc:
        logger.exception(
            "Unexpected error preparing transcript for video %s",
            video.id,
        )
        await db.rollback()
        raise TranscriptPreparationError(
            "Transcript preparation failed. Check that captions and embedding configuration are available."
        ) from exc


async def prepare_commented_videos(
    db: AsyncSession, workspace_id: uuid.UUID, videos: list[Video],
) -> list[dict]:
    """Prepare every video that has comments, returning per-video outcomes."""
    outcomes = []
    for video in videos:
        video_id_str = str(video.id)
        try:
            source = await prepare_video_transcript(db, workspace_id, video)
            outcomes.append({"video_id": video_id_str, "source_id": str(source.id), "status": "ready"})
        except TranscriptPreparationError as exc:
            outcomes.append({"video_id": video_id_str, "status": "failed", "error": str(exc)})
    return outcomes


async def generate_comment_reply(
    db: AsyncSession, workspace_id: uuid.UUID, video: Video, query: str,
) -> GroundedAnswerData:
    """Run the same grounded RAG pipeline used by /knowledge/answer."""
    settings = get_settings()
    video_id = video.id
    video_title = video.title

    # Greetings are social, non-factual interactions and do not require a
    # transcript lookup. Keep this deterministic so a missing transcript does
    # not block a harmless welcome reply; factual questions still use the full
    # fail-closed RAG pipeline below.
    if _is_greeting(query):
        return GroundedAnswerData(
            answer="Hi! Welcome to the channel!",
            generation_status="generated",
            is_abstained=False,
            abstention_reason=None,
            citations=[],
            evidence_chunk_ids=[],
            model="deterministic-greeting",
            evidence_assessment=EvidenceAssessmentData(
                is_sufficient=True,
                confidence_score=1.0,
                reason="Non-factual greeting response.",
                evidence_chunk_ids=[],
                missing_information=[],
                contradictions=[],
                assessment_method="deterministic-greeting",
                assessment_status="completed",
            ),
        )

    transcript_error: str | None = None
    try:
        await prepare_video_transcript(db, workspace_id, video)
    except TranscriptPreparationError as exc:
        transcript_error = str(exc)
        logger.info(
            "Transcript unavailable for video %s; checking other video knowledge sources: %s",
            video_id,
            transcript_error,
        )

    sources = list(
        (
            await db.execute(
                select(KnowledgeSource).where(
                    KnowledgeSource.workspace_id == workspace_id,
                    KnowledgeSource.video_id == video_id,
                    KnowledgeSource.scope == "video",
                    KnowledgeSource.status == "ready",
                )
            )
        )
        .scalars()
        .all()
    )
    if not sources:
        return _abstained_reply(
            transcript_error
            or "No ready transcript or uploaded document is available for this video.",
            settings.ANSWER_GENERATION_MODEL,
        )

    source_ids = [item.id for item in sources]
    results = await search_hybrid_chunks(
        db=db,
        workspace_id=workspace_id,
        query=query,
        top_k=5,
        candidate_limit=20,
        source_ids=source_ids,
        rrf_k=60,
    )
    if settings.CONTEXT_EXPANSION_ENABLED:
        expanded = await expand_context(
            db=db,
            workspace_id=workspace_id,
            ranked_results=results,
            previous_chunks=settings.CONTEXT_PREVIOUS_CHUNKS,
            next_chunks=settings.CONTEXT_NEXT_CHUNKS,
            source_id=source_ids[0] if len(source_ids) == 1 else None,
        )
    else:
        expanded = [ExpandedContextChunk(
            chunk=result.chunk, document_id=result.document_id,
            is_original_retrieval=True, original_rank=result.retrieval_rank or rank,
            rrf_score=result.rrf_score, rerank_score=result.rerank_score,
            dense_similarity=result.dense_similarity, sparse_score=result.sparse_score,
            dense_rank=result.dense_rank, sparse_rank=result.sparse_rank,
        ) for rank, result in enumerate(results, 1)]

    assessment = (
        await assess_evidence(query, expanded)
        if settings.EVIDENCE_ASSESSMENT_ENABLED else disabled_assessment()
    )
    metadata = {
        item.id: {
            "source_name": item.name,
            "source_type": item.source_type,
            "language": item.language,
            "source_url": item.source_url,
            "video_id": video_id,
            "video_title": video_title,
        }
        for item in sources
    }
    answer = await generate_grounded_answer(
        query,
        expanded,
        assessment,
        source_metadata_by_id=metadata,
        allow_partial=True,
    )
    return GroundedAnswerData(
        answer=answer.answer, generation_status=answer.generation_status,
        is_abstained=answer.is_abstained, abstention_reason=answer.abstention_reason,
        citations=[GroundedCitationData(
            chunk_id=c.chunk_id, video_id=c.video_id, source_id=c.source_id,
            start_time_seconds=c.start_time_seconds, end_time_seconds=c.end_time_seconds,
            excerpt=c.excerpt,
        ) for c in answer.citations], evidence_chunk_ids=answer.evidence_chunk_ids,
        model=answer.model,
        evidence_assessment=EvidenceAssessmentData(
            is_sufficient=assessment.is_sufficient,
            confidence_score=assessment.confidence_score, reason=assessment.reason,
            evidence_chunk_ids=assessment.evidence_chunk_ids,
            missing_information=assessment.missing_information,
            contradictions=assessment.contradictions,
            assessment_method=assessment.assessment_method,
            assessment_status=assessment.assessment_status,
        ),
    )


def _abstained_reply(reason: str, model: str) -> GroundedAnswerData:
    return GroundedAnswerData(
        answer=None,
        generation_status="abstained",
        is_abstained=True,
        abstention_reason=reason,
        citations=[],
        evidence_chunk_ids=[],
        model=model,
        evidence_assessment=EvidenceAssessmentData(
            is_sufficient=False,
            confidence_score=0.0,
            reason=reason,
            evidence_chunk_ids=[],
            missing_information=["usable transcript evidence"],
            contradictions=[],
            assessment_method="transcript-preparation",
            assessment_status="completed",
        ),
    )

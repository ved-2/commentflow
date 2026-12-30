import logging
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_current_workspace
from app.core.config import settings
from app.db.session import get_db
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.comment import Comment
from app.models.knowledge_source import KnowledgeSource
from app.models.video import Video
from app.services.document_ingestion_service import (
    DocumentUploadError,
    DocumentVideoNotFoundError,
    ingest_video_document,
)
from app.services.semantic_cache_service import invalidate_video_cache
from app.services.transcript_ingestion_service import (
    TranscriptFetchError,
    TranscriptUnavailableError,
    VideoNotFoundError,
    ingest_video_transcript,
)
from app.services.transcript_chunking_service import (
    DocumentNotFoundError,
    TranscriptChunkingError,
    chunk_document_transcript,
)
from app.services.embedding_service import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EmbeddingConfigurationError,
    EmbeddingDocumentNotFoundError,
    EmbeddingGenerationError,
    embed_document_chunks,
)
from app.schemas.knowledge import (
    ChunkSearchData,
    ChunkSearchItem,
    ChunkSearchRequest,
    EvidenceAssessmentData,
    GroundedAnswerData,
    GroundedAnswerRequest,
    GroundedCitationData,
    KeywordSearchData,
    KeywordSearchItem,
    KeywordSearchRequest,
    HybridSearchData,
    HybridSearchItem,
    HybridSearchRequest,
)
from app.services.hybrid_search_service import (
    HybridSearchValidationError,
    search_hybrid_chunks,
)
from app.services.context_expansion_service import (
    ContextExpansionValidationError,
    ExpandedContextChunk,
    expand_context,
)
from app.services.evidence_assessment_service import (
    assess_evidence,
    disabled_assessment,
)
from app.services.answer_generation_service import generate_grounded_answer
from app.services.comment_reply_service import (
    prepare_commented_videos,
)
from app.services.keyword_search_service import (
    KeywordSearchValidationError,
    search_keyword_chunks,
)
from app.services.vector_search_service import (
    SearchValidationError,
    search_transcript_chunks,
)


router = APIRouter(prefix="/knowledge", tags=["Knowledge"])
logger = logging.getLogger(__name__)


@router.post("/videos/commented-transcripts/prepare")
async def prepare_commented_video_transcripts(
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    """Prepare transcript/vector knowledge for every video with comments."""
    videos_result = await db.execute(
        select(Video)
        .join(Comment, and_(
            Comment.video_id == Video.id,
            Comment.workspace_id == Video.workspace_id,
        ))
        .where(Video.workspace_id == workspace.workspace.id)
        .group_by(Video.id)
        .order_by(Video.created_at.asc())
    )
    videos = list(videos_result.scalars().all())
    outcomes = await prepare_commented_videos(
        db, workspace.workspace.id, videos,
    )
    return {
        "success": True,
        "message": "Commented videos transcript preparation completed.",
        "data": {
            "total_videos": len(videos),
            "ready": sum(item["status"] == "ready" for item in outcomes),
            "failed": sum(item["status"] == "failed" for item in outcomes),
            "videos": outcomes,
        },
    }


async def _resolve_answer_scope(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    request: GroundedAnswerRequest,
) -> uuid.UUID | None:
    """Validate requested ownership and return the narrowest source filter."""
    video = None
    source = None
    document = None

    if request.video_id is not None:
        video_result = await db.execute(
            select(Video).where(
                Video.id == request.video_id,
                Video.workspace_id == workspace_id,
            )
        )
        video = video_result.scalar_one_or_none()
        if video is None:
            raise HTTPException(status_code=404, detail="Video not found.")

    if request.source_id is not None:
        source_result = await db.execute(
            select(KnowledgeSource).where(
                KnowledgeSource.id == request.source_id,
                KnowledgeSource.workspace_id == workspace_id,
            )
        )
        source = source_result.scalar_one_or_none()
        if source is None:
            raise HTTPException(status_code=404, detail="Knowledge source not found.")

    if request.document_id is not None:
        document_result = await db.execute(
            select(Document).where(
                Document.id == request.document_id,
                Document.workspace_id == workspace_id,
            )
        )
        document = document_result.scalar_one_or_none()
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found.")

    if document is not None and source is not None and document.source_id != source.id:
        raise HTTPException(
            status_code=422,
            detail="document_id and source_id do not refer to the same source.",
        )
    if document is not None and video is not None:
        document_source_result = await db.execute(
            select(KnowledgeSource).where(
                KnowledgeSource.id == document.source_id,
                KnowledgeSource.workspace_id == workspace_id,
            )
        )
        document_source = document_source_result.scalar_one_or_none()
        if document_source is None or document_source.video_id != video.id:
            raise HTTPException(
                status_code=422,
                detail="video_id and document_id do not refer to the same source.",
            )
    if source is not None and video is not None and source.video_id != video.id:
        raise HTTPException(
            status_code=422,
            detail="video_id and source_id do not refer to the same source.",
        )

    if document is not None:
        return document.source_id
    if source is not None:
        return source.id
    if video is not None:
        source_result = await db.execute(
            select(KnowledgeSource).where(
                KnowledgeSource.workspace_id == workspace_id,
                KnowledgeSource.video_id == video.id,
                KnowledgeSource.source_type == "transcript",
            )
        )
        video_source = source_result.scalars().first()
        if video_source is None:
            raise HTTPException(
                status_code=404,
                detail="No transcript knowledge source found for video.",
            )
        return video_source.id
    return None


async def _load_source_metadata(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    source_ids: set[uuid.UUID],
) -> dict[uuid.UUID, dict]:
    if not source_ids:
        return {}
    rows = await db.execute(
        select(KnowledgeSource, Video)
        .outerjoin(
            Video,
            and_(
                Video.workspace_id == KnowledgeSource.workspace_id,
                Video.id == KnowledgeSource.video_id,
            ),
        )
        .where(
            KnowledgeSource.workspace_id == workspace_id,
            KnowledgeSource.id.in_(source_ids),
        )
    )
    metadata = {}
    for source, video in rows.all():
        metadata[source.id] = {
            "source_name": source.name,
            "source_type": source.source_type,
            "language": source.language,
            "source_url": source.source_url,
            "video_id": video.id if video is not None else None,
            "video_title": video.title if video is not None else None,
        }
    return metadata


@router.post("/videos/{video_id}/documents")
async def upload_video_document(
    video_id: uuid.UUID,
    file: UploadFile = File(...),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    """Upload a PDF, TXT, or MD knowledge file for a specific video."""
    file_bytes = await file.read()
    try:
        result = await ingest_video_document(
            db=db,
            workspace_id=workspace.workspace.id,
            video_id=video_id,
            filename=file.filename or "document.pdf",
            file_bytes=file_bytes,
            content_type=file.content_type,
        )
        await db.commit()
        await invalidate_video_cache(workspace.workspace.id, video_id)
    except DocumentVideoNotFoundError as exc:
        await db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DocumentUploadError as exc:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmbeddingConfigurationError as exc:
        await db.rollback()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmbeddingGenerationError as exc:
        logger.exception("Document embedding generation failed")
        await db.rollback()
        raise HTTPException(
            status_code=502,
            detail="Unable to generate embeddings for the uploaded document.",
        ) from exc
    except Exception:
        await db.rollback()
        raise

    return {
        "success": True,
        "message": "Document uploaded and indexed successfully.",
        "data": {
            "source_id": str(result.source.id),
            "document_id": str(result.document.id),
            "video_id": str(video_id),
            "source_type": result.source.source_type,
            "name": result.source.name,
            "status": result.source.status,
            "chunk_count": result.chunk_count,
            "embedded_count": result.embedded_count,
        },
    }


@router.get("/videos/{video_id}/sources")
async def list_video_knowledge_sources(
    video_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    """List all knowledge sources (transcript + uploaded docs) for a video."""
    video = (
        await db.execute(
            select(Video).where(
                Video.id == video_id,
                Video.workspace_id == workspace.workspace.id,
            )
        )
    ).scalar_one_or_none()
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found.")

    chunk_count = (
        select(func.count(DocumentChunk.id))
        .where(
            DocumentChunk.source_id == KnowledgeSource.id,
            DocumentChunk.workspace_id == KnowledgeSource.workspace_id,
        )
        .correlate(KnowledgeSource)
        .scalar_subquery()
    )
    rows = (
        await db.execute(
            select(KnowledgeSource, chunk_count.label("chunk_count"))
            .where(
                KnowledgeSource.workspace_id == workspace.workspace.id,
                KnowledgeSource.video_id == video_id,
                KnowledgeSource.scope == "video",
            )
            .order_by(KnowledgeSource.created_at.asc())
        )
    ).all()

    return {
        "success": True,
        "message": "Video knowledge sources retrieved successfully.",
        "data": {
            "items": [
                {
                    "id": str(source.id),
                    "video_id": str(source.video_id) if source.video_id else None,
                    "name": source.name,
                    "source_type": source.source_type,
                    "original_filename": source.original_filename,
                    "status": source.status,
                    "error_message": source.error_message,
                    "chunk_count": int(count or 0),
                    "created_at": source.created_at.isoformat() if source.created_at else None,
                    "updated_at": source.updated_at.isoformat() if source.updated_at else None,
                }
                for source, count in rows
            ]
        },
    }


@router.delete("/videos/{video_id}/sources/{source_id}")
async def delete_video_knowledge_source(
    video_id: uuid.UUID,
    source_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    """Delete an uploaded knowledge source (e.g. PDF/TXT) for a video."""
    source = (
        await db.execute(
            select(KnowledgeSource).where(
                KnowledgeSource.id == source_id,
                KnowledgeSource.video_id == video_id,
                KnowledgeSource.workspace_id == workspace.workspace.id,
            )
        )
    ).scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=404, detail="Knowledge source not found.")

    await db.delete(source)
    await db.commit()
    await invalidate_video_cache(workspace.workspace.id, video_id)
    return {
        "success": True,
        "message": "Knowledge source deleted successfully.",
        "data": {"id": str(source_id)},
    }


@router.post("/videos/{video_id}/transcript")
async def ingest_youtube_transcript(
    video_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        result = await ingest_video_transcript(
            db=db,
            workspace_id=workspace.workspace.id,
            video_id=video_id,
        )
        await db.commit()
    except VideoNotFoundError as exc:
        await db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TranscriptUnavailableError as exc:
        await db.commit()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TranscriptFetchError as exc:
        logger.exception("YouTube transcript ingestion failed")
        await db.commit()
        raise HTTPException(
            status_code=502,
            detail="Unable to fetch the YouTube transcript.",
        ) from exc
    except Exception:
        await db.rollback()
        raise

    return {
        "success": True,
        "message": "YouTube transcript ingested successfully.",
        "data": {
            "video_id": str(video_id),
            "source_id": str(result.source.id),
            "document_id": str(result.document.id),
            "language": result.source.language,
            "segment_count": result.segment_count,
            "extraction_status": result.document.extraction_status,
        },
    }


@router.post("/documents/{document_id}/chunks")
async def chunk_transcript_document(
    document_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        result = await chunk_document_transcript(
            db=db,
            workspace_id=workspace.workspace.id,
            document_id=document_id,
        )
        await db.commit()
    except DocumentNotFoundError as exc:
        await db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TranscriptChunkingError as exc:
        await db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        await db.rollback()
        raise

    return {
        "success": True,
        "message": "Transcript chunks created successfully.",
        "data": {
            "document_id": str(result.document.id),
            "source_id": str(result.chunks[0].source_id),
            "chunk_count": len(result.chunks),
            "job_id": str(result.job.id),
            "job_status": result.job.status,
        },
    }


@router.post("/documents/{document_id}/embeddings")
async def embed_transcript_chunks(
    document_id: uuid.UUID,
    reembed: bool = Query(False),
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        result = await embed_document_chunks(
            db=db,
            workspace_id=workspace.workspace.id,
            document_id=document_id,
            reembed=reembed,
        )
        await db.commit()
    except EmbeddingDocumentNotFoundError as exc:
        await db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except EmbeddingConfigurationError as exc:
        await db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except EmbeddingGenerationError as exc:
        logger.exception("Gemini embedding generation failed")
        await db.commit()
        raise HTTPException(
            status_code=502,
            detail="Unable to generate Gemini embeddings.",
        ) from exc
    except Exception:
        await db.rollback()
        raise

    return {
        "success": True,
        "message": "Document chunk embeddings generated successfully.",
        "data": {
            "document_id": str(result.document.id),
            "embedded_count": result.embedded_count,
            "skipped_count": result.skipped_count,
            "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS,
            "job_id": str(result.job.id),
            "job_status": result.job.status,
        },
    }


@router.post("/search", response_model=dict)
async def search_knowledge_chunks(
    request: ChunkSearchRequest,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        results = await search_transcript_chunks(
            db=db,
            workspace_id=workspace.workspace.id,
            query=request.query,
            top_k=request.top_k,
            document_id=request.document_id,
            source_id=request.source_id,
        )
    except SearchValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except EmbeddingGenerationError as exc:
        logger.exception("Knowledge search embedding generation failed")
        raise HTTPException(
            status_code=502,
            detail="Unable to generate the search query embedding.",
        ) from exc

    response_data = ChunkSearchData(
        query=request.query,
        top_k=request.top_k,
        results=[
            ChunkSearchItem(
                chunk_id=result.chunk.id,
                document_id=result.document_id,
                source_id=result.chunk.source_id,
                content=result.chunk.content,
                similarity=result.similarity,
                chunk_index=result.chunk.chunk_index,
                token_count=result.chunk.token_count,
                start_time_seconds=result.chunk.start_time_seconds,
                end_time_seconds=result.chunk.end_time_seconds,
                section_title=result.chunk.section_title,
                metadata=result.chunk.metadata_json,
            )
            for result in results
        ],
    )
    return {
        "success": True,
        "message": "Knowledge search completed successfully.",
        "data": response_data.model_dump(mode="json"),
    }


@router.post("/search/keyword", response_model=dict)
async def search_keyword_knowledge_chunks(
    request: KeywordSearchRequest,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        results = await search_keyword_chunks(
            db=db,
            workspace_id=workspace.workspace.id,
            query=request.query,
            top_k=request.top_k,
            document_id=request.document_id,
            source_id=request.source_id,
        )
    except KeywordSearchValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response_data = KeywordSearchData(
        query=request.query,
        top_k=request.top_k,
        results=[
            KeywordSearchItem(
                chunk_id=result.chunk.id,
                document_id=result.document_id,
                source_id=result.chunk.source_id,
                content=result.chunk.content,
                keyword_relevance_score=result.score,
                chunk_index=result.chunk.chunk_index,
                token_count=result.chunk.token_count,
                page_number=result.chunk.page_number,
                start_time_seconds=result.chunk.start_time_seconds,
                end_time_seconds=result.chunk.end_time_seconds,
                section_title=result.chunk.section_title,
                metadata=result.chunk.metadata_json,
            )
            for result in results
        ],
    )
    return {
        "success": True,
        "message": "Keyword knowledge search completed successfully.",
        "data": response_data.model_dump(mode="json"),
    }


@router.post("/search/hybrid", response_model=dict)
async def search_hybrid_knowledge_chunks(
    request: HybridSearchRequest,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    try:
        results = await search_hybrid_chunks(
            db=db,
            workspace_id=workspace.workspace.id,
            query=request.query,
            top_k=request.top_k,
            candidate_limit=request.candidate_limit,
            document_id=request.document_id,
            source_id=request.source_id,
            rrf_k=request.rrf_k,
        )
    except HybridSearchValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except EmbeddingGenerationError as exc:
        logger.exception("Hybrid search embedding generation failed")
        raise HTTPException(
            status_code=502,
            detail="Unable to generate the search query embedding.",
        ) from exc

    if settings.CONTEXT_EXPANSION_ENABLED:
        try:
            expanded_results = await expand_context(
                db=db,
                workspace_id=workspace.workspace.id,
                ranked_results=results,
                previous_chunks=settings.CONTEXT_PREVIOUS_CHUNKS,
                next_chunks=settings.CONTEXT_NEXT_CHUNKS,
                document_id=request.document_id,
                source_id=request.source_id,
            )
        except ContextExpansionValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        expanded_results = [
            ExpandedContextChunk(
                chunk=result.chunk,
                document_id=result.document_id,
                is_original_retrieval=True,
                original_rank=result.retrieval_rank or rank,
                rrf_score=result.rrf_score,
                rerank_score=result.rerank_score,
                dense_similarity=result.dense_similarity,
                sparse_score=result.sparse_score,
                dense_rank=result.dense_rank,
                sparse_rank=result.sparse_rank,
            )
            for rank, result in enumerate(results, start=1)
        ]

    if settings.EVIDENCE_ASSESSMENT_ENABLED:
        evidence_assessment = await assess_evidence(
            request.query,
            expanded_results,
        )
    else:
        evidence_assessment = disabled_assessment()

    response_data = HybridSearchData(
        query=request.query,
        top_k=request.top_k,
        candidate_limit=request.candidate_limit,
        evidence_assessment=EvidenceAssessmentData(
            is_sufficient=evidence_assessment.is_sufficient,
            confidence_score=evidence_assessment.confidence_score,
            reason=evidence_assessment.reason,
            evidence_chunk_ids=evidence_assessment.evidence_chunk_ids,
            missing_information=evidence_assessment.missing_information,
            contradictions=evidence_assessment.contradictions,
            assessment_method=evidence_assessment.assessment_method,
            assessment_status=evidence_assessment.assessment_status,
        ),
        results=[
            HybridSearchItem(
                chunk_id=result.chunk.id,
                document_id=result.document_id,
                source_id=result.chunk.source_id,
                content=result.chunk.content,
                rrf_score=result.rrf_score,
                rerank_score=result.rerank_score,
                dense_similarity=result.dense_similarity,
                sparse_keyword_relevance=result.sparse_score,
                dense_rank=result.dense_rank,
                sparse_rank=result.sparse_rank,
                retrieval_rank=result.original_rank,
                is_original_retrieval=result.is_original_retrieval,
                transcript_order=result.transcript_order,
                chunk_index=result.chunk.chunk_index,
                token_count=result.chunk.token_count,
                page_number=result.chunk.page_number,
                start_time_seconds=result.chunk.start_time_seconds,
                end_time_seconds=result.chunk.end_time_seconds,
                section_title=result.chunk.section_title,
                metadata=result.chunk.metadata_json,
            )
            for result in expanded_results
        ],
    )
    return {
        "success": True,
        "message": "Hybrid knowledge search completed successfully.",
        "data": response_data.model_dump(mode="json"),
    }


@router.post("/answer", response_model=dict)
async def generate_grounded_knowledge_answer(
    request: GroundedAnswerRequest,
    workspace: WorkspaceContext = Depends(get_current_workspace),
    db: AsyncSession = Depends(get_db),
):
    effective_source_id = await _resolve_answer_scope(
        db,
        workspace.workspace.id,
        request,
    )

    try:
        results = await search_hybrid_chunks(
            db=db,
            workspace_id=workspace.workspace.id,
            query=request.query,
            top_k=request.top_k,
            candidate_limit=request.candidate_limit,
            document_id=request.document_id,
            source_id=effective_source_id,
            rrf_k=request.rrf_k,
        )
    except HybridSearchValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except EmbeddingGenerationError as exc:
        logger.exception("Grounded answer search embedding generation failed")
        raise HTTPException(
            status_code=502,
            detail="Unable to generate the search query embedding.",
        ) from exc

    if settings.CONTEXT_EXPANSION_ENABLED:
        try:
            expanded_results = await expand_context(
                db=db,
                workspace_id=workspace.workspace.id,
                ranked_results=results,
                previous_chunks=settings.CONTEXT_PREVIOUS_CHUNKS,
                next_chunks=settings.CONTEXT_NEXT_CHUNKS,
                document_id=request.document_id,
                source_id=effective_source_id,
            )
        except ContextExpansionValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        expanded_results = [
            ExpandedContextChunk(
                chunk=result.chunk,
                document_id=result.document_id,
                is_original_retrieval=True,
                original_rank=result.retrieval_rank or rank,
                rrf_score=result.rrf_score,
                rerank_score=result.rerank_score,
                dense_similarity=result.dense_similarity,
                sparse_score=result.sparse_score,
                dense_rank=result.dense_rank,
                sparse_rank=result.sparse_rank,
            )
            for rank, result in enumerate(results, start=1)
        ]

    if settings.EVIDENCE_ASSESSMENT_ENABLED:
        evidence_assessment = await assess_evidence(
            request.query,
            expanded_results,
        )
    else:
        evidence_assessment = disabled_assessment()

    source_metadata = await _load_source_metadata(
        db,
        workspace.workspace.id,
        {item.chunk.source_id for item in expanded_results},
    )
    answer_result = await generate_grounded_answer(
        request.query,
        expanded_results,
        evidence_assessment,
        source_metadata_by_id=source_metadata,
    )

    response_data = GroundedAnswerData(
        answer=answer_result.answer,
        generation_status=answer_result.generation_status,
        is_abstained=answer_result.is_abstained,
        abstention_reason=answer_result.abstention_reason,
        citations=[
            GroundedCitationData(
                chunk_id=citation.chunk_id,
                video_id=citation.video_id,
                source_id=citation.source_id,
                start_time_seconds=citation.start_time_seconds,
                end_time_seconds=citation.end_time_seconds,
                excerpt=citation.excerpt,
            )
            for citation in answer_result.citations
        ],
        evidence_chunk_ids=answer_result.evidence_chunk_ids,
        model=answer_result.model,
        evidence_assessment=EvidenceAssessmentData(
            is_sufficient=evidence_assessment.is_sufficient,
            confidence_score=evidence_assessment.confidence_score,
            reason=evidence_assessment.reason,
            evidence_chunk_ids=evidence_assessment.evidence_chunk_ids,
            missing_information=evidence_assessment.missing_information,
            contradictions=evidence_assessment.contradictions,
            assessment_method=evidence_assessment.assessment_method,
            assessment_status=evidence_assessment.assessment_status,
        ),
    )
    return {
        "success": True,
        "message": "Grounded knowledge answer generated.",
        "data": response_data.model_dump(mode="json"),
    }

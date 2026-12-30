from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ChunkSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    document_id: UUID | None = None
    source_id: UUID | None = None

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("query must not be blank")
        return normalized


class ChunkSearchItem(BaseModel):
    chunk_id: UUID
    document_id: UUID
    source_id: UUID
    content: str
    similarity: float
    chunk_index: int
    token_count: int | None
    start_time_seconds: int | None
    end_time_seconds: int | None
    section_title: str | None
    metadata: dict | None


class ChunkSearchData(BaseModel):
    query: str
    top_k: int
    results: list[ChunkSearchItem]


class KeywordSearchRequest(BaseModel):
    query: str = Field(default="", max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    document_id: UUID | None = None
    source_id: UUID | None = None

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        return value.strip()


class KeywordSearchItem(BaseModel):
    chunk_id: UUID
    document_id: UUID
    source_id: UUID
    content: str
    keyword_relevance_score: float
    chunk_index: int
    token_count: int | None
    page_number: int | None
    start_time_seconds: int | None
    end_time_seconds: int | None
    section_title: str | None
    metadata: dict | None


class KeywordSearchData(BaseModel):
    query: str
    top_k: int
    results: list[KeywordSearchItem]


class HybridSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    candidate_limit: int = Field(default=20, ge=1, le=50)
    rrf_k: int = Field(default=60, ge=1)
    document_id: UUID | None = None
    source_id: UUID | None = None

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("query must not be blank")
        return normalized


class HybridSearchItem(BaseModel):
    chunk_id: UUID
    document_id: UUID
    source_id: UUID
    content: str
    rrf_score: float
    rerank_score: float | None
    dense_similarity: float | None
    sparse_keyword_relevance: float | None
    dense_rank: int | None
    sparse_rank: int | None
    retrieval_rank: int | None
    is_original_retrieval: bool
    transcript_order: int
    chunk_index: int
    token_count: int | None
    page_number: int | None
    start_time_seconds: int | None
    end_time_seconds: int | None
    section_title: str | None
    metadata: dict | None


class EvidenceAssessmentData(BaseModel):
    is_sufficient: bool
    confidence_score: float
    reason: str
    evidence_chunk_ids: list[UUID]
    missing_information: list[str]
    contradictions: list[str]
    assessment_method: str
    assessment_status: str


class GroundedAnswerRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    candidate_limit: int = Field(default=20, ge=1, le=50)
    rrf_k: int = Field(default=60, ge=1)
    document_id: UUID | None = None
    source_id: UUID | None = None
    video_id: UUID | None = None

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("query must not be blank")
        return normalized


class GroundedCitationData(BaseModel):
    chunk_id: UUID
    video_id: UUID | None
    source_id: UUID
    start_time_seconds: int | None
    end_time_seconds: int | None
    excerpt: str


class GroundedAnswerData(BaseModel):
    answer: str | None
    generation_status: str
    is_abstained: bool
    abstention_reason: str | None
    citations: list[GroundedCitationData]
    evidence_chunk_ids: list[UUID]
    model: str
    evidence_assessment: EvidenceAssessmentData


class HybridSearchData(BaseModel):
    query: str
    top_k: int
    candidate_limit: int
    results: list[HybridSearchItem]
    evidence_assessment: EvidenceAssessmentData | None = None

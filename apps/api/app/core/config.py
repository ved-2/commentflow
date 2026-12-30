from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "CommentFlow API"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://localhost:3000"
    DATABASE_SYNC_URL: str
    DATABASE_URL: str
    TEST_DATABASE_URL: str = ""
    REDIS_URL: str
    # Authentication
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Encryption
    FERNET_KEY: str = ""

    SESSION_SECRET_KEY: str = ""
    
    # Google OAuth
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = (
        "http://localhost:8000/api/v1/auth/google/callback"
    )
    YOUTUBE_REDIRECT_URI: str = (
        "http://localhost:8000/api/v1/youtube/oauth/callback"
    )
    YOUTUBE_SCOPES: str = (
        "https://www.googleapis.com/auth/youtube.force-ssl"
    )
    GOOGLE_API_KEY: str = ""
    GOOGLE_API_KEY_2: str = ""
    GROQ_API_KEY: str = ""
    GROQ_API_KEY_2: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_FALLBACK_MODEL: str = "llama-3.1-8b-instant"

    # Hybrid search reranking. Disabled by default because reranking makes a
    # paid Gemini request for each search.
    RERANKING_ENABLED: bool = False
    RERANKER_MODEL: str = "gemini-3.5-flash-lite"
    RERANKER_MAX_CANDIDATES: int = 50

    # Transcript context expansion around final hybrid results.
    CONTEXT_EXPANSION_ENABLED: bool = True
    CONTEXT_PREVIOUS_CHUNKS: int = Field(default=1, ge=0, le=10)
    CONTEXT_NEXT_CHUNKS: int = Field(default=1, ge=0, le=10)

    # Evidence assessment is fail-closed so answer generation can require a
    # completed assessment before using retrieved context.
    EVIDENCE_ASSESSMENT_ENABLED: bool = True
    EVIDENCE_ASSESSMENT_MODEL: str = "gemini-3.5-flash-lite"
    EVIDENCE_CONFIDENCE_THRESHOLD: float = Field(default=0.65, ge=0, le=1)

    ANSWER_GENERATION_MODEL: str = "gemini-3.5-flash-lite"

    # Automated comment polling and confidence-gated auto-reply.
    # Disabled by default so replies are never posted automatically unless opted in.
    AUTO_REPLY_ENABLED: bool = False
    AUTO_REPLY_POLL_SECONDS: int = Field(default=120, ge=30, le=3600)
    AUTO_REPLY_CONFIDENCE_THRESHOLD: float = Field(default=0.85, ge=0.0, le=1.0)
    AUTO_REPLY_MAX_COMMENTS_PER_VIDEO: int = Field(default=10, ge=1, le=50)

    # Per-video Redis semantic cache for repeated factual RAG questions.
    SEMANTIC_CACHE_ENABLED: bool = True
    SEMANTIC_CACHE_THRESHOLD: float = Field(default=0.92, ge=0.5, le=1.0)
    SEMANTIC_CACHE_TTL_SECONDS: int = Field(default=86400, ge=60, le=604800)
    SEMANTIC_CACHE_MAX_ENTRIES: int = Field(default=100, ge=10, le=500)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

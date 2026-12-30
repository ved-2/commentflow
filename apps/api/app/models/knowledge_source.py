
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base


class KnowledgeSource(Base):
    __tablename__ = "knowledge_sources"

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "video_id",
            "source_type",
            "scope",
            name="uq_video_transcript_source",
        ),
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_knowledge_source_workspace_id",
        ),
        CheckConstraint(
            "scope IN ('video', 'channel')",
            name="ck_knowledge_source_scope",
        ),
        CheckConstraint(
            """
            (scope = 'video' AND video_id IS NOT NULL AND channel_id IS NULL)
            OR
            (scope = 'channel' AND channel_id IS NOT NULL AND video_id IS NULL)
            """,
            name="ck_knowledge_source_scope_target",
        ),
        CheckConstraint(
            "source_type IN ('transcript', 'pdf', 'docx', 'txt', 'faq', 'manual')",
            name="ck_knowledge_source_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed', 'archived')",
            name="ck_knowledge_source_status",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "video_id"],
            ["videos.workspace_id", "videos.id"],
            ondelete="CASCADE",
            name="fk_knowledge_source_workspace_video",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "channel_id"],
            ["channels.workspace_id", "channels.id"],
            ondelete="CASCADE",
            name="fk_knowledge_source_workspace_channel",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    video_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    channel_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    source_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    scope: Mapped[str] = mapped_column(
        String(20),
        default="video",
        nullable=False,
    )

    original_filename: Mapped[str | None] = mapped_column(
        String(500),
    )

    storage_key: Mapped[str | None] = mapped_column(
        String(1000),
    )

    source_url: Mapped[str | None] = mapped_column(
        String(1000),
    )

    language: Mapped[str | None] = mapped_column(
        String(20),
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
    )

    metadata_json: Mapped[dict | None] = mapped_column(
        "metadata",
        JSONB,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

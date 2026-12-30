import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ReplyLog(Base):
    __tablename__ = "reply_logs"

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_reply_workspace_idempotency",
        ),
        UniqueConstraint(
            "workspace_id",
            "comment_id",
            name="uq_reply_workspace_comment",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "comment_id"],
            ["comments.workspace_id", "comments.id"],
            ondelete="CASCADE",
            name="fk_reply_workspace_comment",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "video_id"],
            ["videos.workspace_id", "videos.id"],
            ondelete="CASCADE",
            name="fk_reply_workspace_video",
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

    comment_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    video_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)

    youtube_reply_id: Mapped[str | None] = mapped_column(
        String(150),
        unique=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    reply_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    generated_text: Mapped[str] = mapped_column(Text, nullable=False)
    approved_text: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    error_message: Mapped[str | None] = mapped_column(Text)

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

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Comment(Base):
    __tablename__ = "comments"

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "youtube_comment_id",
            name="uq_workspace_youtube_comment",
        ),
        UniqueConstraint(
            "workspace_id",
            "id",
            name="uq_comment_workspace_id",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "video_id"],
            ["videos.workspace_id", "videos.id"],
            ondelete="CASCADE",
            name="fk_comment_workspace_video",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    video_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    youtube_comment_id: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    author_channel_id: Mapped[str | None] = mapped_column(
        String(150),
    )

    author_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    processing_status: Mapped[str] = mapped_column(
        String(30),
        default="received",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

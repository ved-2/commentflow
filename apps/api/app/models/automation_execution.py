import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AutomationExecution(Base):
    __tablename__ = "automation_executions"

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "comment_id"],
            ["comments.workspace_id", "comments.id"],
            ondelete="CASCADE",
            name="fk_execution_workspace_comment",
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

    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("automation_rules.id", ondelete="SET NULL"),
    )

    intent: Mapped[str | None] = mapped_column(String(50))

    confidence_score: Mapped[float | None] = mapped_column(Float)

    decision: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    generated_reply: Mapped[str | None] = mapped_column(Text)

    decision_trace: Mapped[dict | None] = mapped_column(JSONB)

    error_message: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

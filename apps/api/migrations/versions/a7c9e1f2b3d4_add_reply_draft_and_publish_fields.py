"""add durable reply draft and publishing state fields

Revision ID: a7c9e1f2b3d4
Revises: 56e5e80d4cae
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a7c9e1f2b3d4"
down_revision: Union[str, Sequence[str], None] = "56e5e80d4cae"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reply_logs", sa.Column("video_id", sa.Uuid(), nullable=True))
    op.add_column("reply_logs", sa.Column("generated_text", sa.Text(), nullable=True))
    op.add_column("reply_logs", sa.Column("approved_text", sa.Text(), nullable=True))
    op.add_column("reply_logs", sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True))
    op.execute(sa.text("UPDATE reply_logs r SET video_id = c.video_id, generated_text = r.reply_text FROM comments c WHERE c.id = r.comment_id AND c.workspace_id = r.workspace_id"))
    op.execute(sa.text("UPDATE reply_logs SET generated_text = COALESCE(generated_text, reply_text), updated_at = COALESCE(updated_at, created_at)"))
    op.alter_column("reply_logs", "video_id", nullable=False)
    op.alter_column("reply_logs", "generated_text", nullable=False)
    op.alter_column("reply_logs", "updated_at", nullable=False)
    op.create_index("ix_reply_logs_video_id", "reply_logs", ["video_id"])
    op.create_foreign_key("fk_reply_workspace_video", "reply_logs", "videos", ["workspace_id", "video_id"], ["workspace_id", "id"], ondelete="CASCADE")
    op.create_unique_constraint("uq_reply_workspace_comment", "reply_logs", ["workspace_id", "comment_id"])


def downgrade() -> None:
    op.drop_constraint("uq_reply_workspace_comment", "reply_logs", type_="unique")
    op.drop_constraint("fk_reply_workspace_video", "reply_logs", type_="foreignkey")
    op.drop_index("ix_reply_logs_video_id", table_name="reply_logs")
    op.drop_column("reply_logs", "updated_at")
    op.drop_column("reply_logs", "approved_text")
    op.drop_column("reply_logs", "generated_text")
    op.drop_column("reply_logs", "video_id")

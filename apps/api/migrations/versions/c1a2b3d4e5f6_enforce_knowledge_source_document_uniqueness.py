"""enforce one transcript source and document per video source

Revision ID: c1a2b3d4e5f6
Revises: b59268920666
"""

from typing import Sequence, Union

from alembic import op


revision: str = "c1a2b3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "b59268920666"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_video_transcript_source",
        "knowledge_sources",
        ["workspace_id", "video_id", "source_type", "scope"],
    )
    op.create_unique_constraint(
        "uq_source_document",
        "documents",
        ["workspace_id", "source_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_source_document", "documents", type_="unique")
    op.drop_constraint(
        "uq_video_transcript_source",
        "knowledge_sources",
        type_="unique",
    )

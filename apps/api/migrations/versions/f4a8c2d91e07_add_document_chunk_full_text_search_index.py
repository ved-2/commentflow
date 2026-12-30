"""add document chunk full-text search index

Revision ID: f4a8c2d91e07
Revises: e7f8a9b0c1d2, dda4a8b03d1a
"""

from typing import Sequence, Union

from alembic import op


revision: str = "f4a8c2d91e07"
down_revision: Union[str, Sequence[str], None] = (
    "e7f8a9b0c1d2",
    "dda4a8b03d1a",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX ix_document_chunks_content_fts
        ON document_chunks
        USING gin (to_tsvector('english', content))
        WHERE length(btrim(content)) > 0;
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_chunks_content_fts",
        table_name="document_chunks",
    )

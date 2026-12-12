"""Add source file ingestion metadata columns.

Revision ID: 0002_source_ingestion_meta
Revises: 0001_initial_schema
Create Date: 2026-12-03 00:35:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_source_ingestion_meta"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("source_files", sa.Column("is_probable_main", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("source_files", sa.Column("source_format", sa.String(length=16), nullable=False, server_default="FIXED"))
    op.add_column("source_files", sa.Column("code_lines", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("source_files", sa.Column("comment_lines", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("source_files", sa.Column("blank_lines", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("source_files", sa.Column("is_duplicate_content", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("source_files", sa.Column("duplicate_of_path", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("source_files", "duplicate_of_path")
    op.drop_column("source_files", "is_duplicate_content")
    op.drop_column("source_files", "blank_lines")
    op.drop_column("source_files", "comment_lines")
    op.drop_column("source_files", "code_lines")
    op.drop_column("source_files", "source_format")
    op.drop_column("source_files", "is_probable_main")

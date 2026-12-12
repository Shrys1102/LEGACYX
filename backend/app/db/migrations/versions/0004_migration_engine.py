"""Add migration_runs, migration_traceability tables and link generated_artifacts.

Revision ID: 0004_migration_engine
Revises: 0003_business_rule_engine
Create Date: 2026-12-03 01:10:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_migration_engine"
down_revision: Union[str, None] = "0003_business_rule_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "migration_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_result_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("version_tag", sa.String(length=32), nullable=False, server_default="v1"),
        sa.Column("output_dir", sa.String(length=500), nullable=False),
        sa.Column("lifecycle_state", sa.String(length=32), nullable=False, server_default="GENERATED"),
        sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("compilation_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("verification_status", sa.String(length=40), nullable=False, server_default="NOT_VERIFIED_M5_PENDING"),
        sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
        sa.Column("reviewer", sa.String(length=200), nullable=True),
        sa.Column("review_comment", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("migration_ir_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("plan_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("validation_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("compilation_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("report_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_migration_runs_project_id", "migration_runs", ["project_id"])
    op.create_index("ix_migration_runs_project_version", "migration_runs", ["project_id", "version_number"], unique=True)

    op.create_table(
        "migration_traceability",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("program_id", sa.String(length=64), nullable=False),
        sa.Column("generated_file", sa.String(length=500), nullable=False),
        sa.Column("target_class", sa.String(length=200), nullable=False),
        sa.Column("target_method", sa.String(length=200), nullable=False),
        sa.Column("target_start_line", sa.Integer(), nullable=False),
        sa.Column("target_end_line", sa.Integer(), nullable=False),
        sa.Column("original_file", sa.String(length=500), nullable=False),
        sa.Column("original_start_line", sa.Integer(), nullable=False),
        sa.Column("original_end_line", sa.Integer(), nullable=False),
        sa.Column("ir_node_id", sa.String(length=64), nullable=False),
        sa.Column("business_rule_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("transformation_method", sa.String(length=32), nullable=False),
        sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="GENERATED"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_migration_traceability_migration_run_id", "migration_traceability", ["migration_run_id"])
    op.create_index("ix_migration_trace_run_prog", "migration_traceability", ["migration_run_id", "program_id"])

    op.add_column(
        "generated_artifacts",
        sa.Column("migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=True),
    )
    op.add_column("generated_artifacts", sa.Column("line_count", sa.Integer(), nullable=False, server_default="0"))
    op.create_index("ix_generated_artifacts_migration_run_id", "generated_artifacts", ["migration_run_id"])


def downgrade() -> None:
    op.drop_index("ix_generated_artifacts_migration_run_id", table_name="generated_artifacts")
    op.drop_column("generated_artifacts", "line_count")
    op.drop_column("generated_artifacts", "migration_run_id")
    op.drop_table("migration_traceability")
    op.drop_table("migration_runs")

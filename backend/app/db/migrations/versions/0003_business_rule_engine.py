"""Add BusinessRule provenance columns and rule extraction/evidence/dependency/validation tables.

Revision ID: 0003_business_rule_engine
Revises: 0002_source_ingestion_meta
Create Date: 2026-12-03 00:55:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_business_rule_engine"
down_revision: Union[str, None] = "0002_source_ingestion_meta"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rule_extraction_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_result_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="COMPLETED"),
        sa.Column("extraction_method", sa.String(length=32), nullable=False, server_default="DETERMINISTIC_IR"),
        sa.Column("llm_provider", sa.String(length=64), nullable=True),
        sa.Column("llm_model", sa.String(length=128), nullable=True),
        sa.Column("total_rules_extracted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("validated_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ambiguous_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unsupported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("diagnostics_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rule_extraction_runs_project_id", "rule_extraction_runs", ["project_id"])
    op.create_index("ix_rule_extraction_runs_project_created", "rule_extraction_runs", ["project_id", "created_at"])

    op.add_column("business_rules", sa.Column("extraction_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("rule_extraction_runs.id", ondelete="SET NULL"), nullable=True))
    op.add_column("business_rules", sa.Column("program_id", sa.String(length=64), nullable=False, server_default="UNKNOWN"))
    op.add_column("business_rules", sa.Column("rule_fingerprint", sa.String(length=64), nullable=False, server_default=""))
    op.add_column("business_rules", sa.Column("extraction_method", sa.String(length=32), nullable=False, server_default="DETERMINISTIC_IR"))
    op.add_column("business_rules", sa.Column("confidence_rationale", sa.Text(), nullable=False, server_default=""))
    op.add_column("business_rules", sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="EXTRACTED"))
    op.add_column("business_rules", sa.Column("ambiguity_notes", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.add_column("business_rules", sa.Column("rule_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.add_column("business_rules", sa.Column("ai_interpretation", postgresql.JSONB(astext_type=sa.Text()), nullable=True))

    op.create_index("ix_business_rules_extraction_run_id", "business_rules", ["extraction_run_id"])
    op.create_index("ix_business_rules_program_id", "business_rules", ["program_id"])
    op.create_index("ix_business_rules_category", "business_rules", ["category"])
    op.create_index("ix_business_rules_validation_status", "business_rules", ["validation_status"])
    op.create_index("ix_business_rules_rule_fingerprint", "business_rules", ["rule_fingerprint"])
    op.create_index("ix_business_rules_project_fingerprint", "business_rules", ["project_id", "rule_fingerprint"], unique=True)

    op.create_table(
        "rule_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("business_rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ir_node_id", sa.String(length=64), nullable=False),
        sa.Column("paragraph_name", sa.String(length=128), nullable=True),
        sa.Column("verb", sa.String(length=32), nullable=False),
        sa.Column("source_file", sa.String(length=500), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("original_statement", sa.Text(), nullable=False),
        sa.Column("source_file_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rule_evidence_rule_id", "rule_evidence", ["rule_id"])
    op.create_index("ix_rule_evidence_rule_ir", "rule_evidence", ["rule_id", "ir_node_id"])

    op.create_table(
        "rule_dependencies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("extraction_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("rule_extraction_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_node", sa.String(length=255), nullable=False),
        sa.Column("target_node", sa.String(length=255), nullable=False),
        sa.Column("relationship_type", sa.String(length=64), nullable=False),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("business_rules.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_references", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rule_dependencies_project_id", "rule_dependencies", ["project_id"])
    op.create_index("ix_rule_dependencies_rule_id", "rule_dependencies", ["rule_id"])
    op.create_index("ix_rule_dependencies_project_rel", "rule_dependencies", ["project_id", "relationship_type"])

    op.create_table(
        "rule_validations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("business_rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer", sa.String(length=200), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=False),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rule_validations_rule_id", "rule_validations", ["rule_id"])


def downgrade() -> None:
    op.drop_table("rule_validations")
    op.drop_table("rule_dependencies")
    op.drop_table("rule_evidence")
    op.drop_index("ix_business_rules_project_fingerprint", table_name="business_rules")
    op.drop_index("ix_business_rules_rule_fingerprint", table_name="business_rules")
    op.drop_index("ix_business_rules_validation_status", table_name="business_rules")
    op.drop_index("ix_business_rules_category", table_name="business_rules")
    op.drop_index("ix_business_rules_program_id", table_name="business_rules")
    op.drop_index("ix_business_rules_extraction_run_id", table_name="business_rules")
    for col in (
        "ai_interpretation", "rule_payload", "ambiguity_notes", "validation_status",
        "confidence_rationale", "extraction_method", "rule_fingerprint", "program_id", "extraction_run_id",
    ):
        op.drop_column("business_rules", col)
    op.drop_table("rule_extraction_runs")

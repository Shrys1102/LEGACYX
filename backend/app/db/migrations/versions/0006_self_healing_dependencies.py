"""Add M6 Self-Healing Repair and Dependency Modernization tables.

Revision ID: 0006_self_healing_dependencies
Revises: 0005_equivalence_verification
Create Date: 2026-12-03 02:20:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_self_healing_dependencies"
down_revision: Union[str, None] = "0005_equivalence_verification"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("failure_diagnoses", sa.Column("failure_category", sa.String(length=64), nullable=False, server_default="INSUFFICIENT_EVIDENCE"))
    op.add_column("failure_diagnoses", sa.Column("diagnosis_status", sa.String(length=32), nullable=False, server_default="DIAGNOSIS_COMPLETE"))
    op.add_column("failure_diagnoses", sa.Column("ir_node_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.add_column("failure_diagnoses", sa.Column("original_output", sa.Text(), nullable=False, server_default=""))
    op.add_column("failure_diagnoses", sa.Column("generated_output", sa.Text(), nullable=False, server_default=""))
    op.add_column("failure_diagnoses", sa.Column("analysis_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.add_column("failure_diagnoses", sa.Column("rca_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))

    op.create_table(
        "repair_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("verification_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("diagnosis_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("failure_diagnoses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PATCH_PROPOSED"),
        sa.Column("target_relative_path", sa.String(length=500), nullable=False),
        sa.Column("risk_level", sa.String(length=24), nullable=False, server_default="MEDIUM"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("applied_migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "repair_patches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patch_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("target_relative_path", sa.String(length=500), nullable=False),
        sa.Column("original_sha256", sa.String(length=64), nullable=False),
        sa.Column("patched_sha256", sa.String(length=64), nullable=False),
        sa.Column("unified_diff", sa.Text(), nullable=False),
        sa.Column("patched_content", sa.Text(), nullable=False),
        sa.Column("patch_applicable", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("static_validation_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "repair_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("reviewer", sa.String(length=200), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "repair_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("new_migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("execution_status", sa.String(length=32), nullable=False),
        sa.Column("compilation_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "repair_regression_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_verification_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("new_verification_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("correction_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("final_status", sa.String(length=32), nullable=False),
        sa.Column("delta_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "dependency_modernization_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_result_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("output_dir", sa.String(length=500), nullable=True),
        sa.Column("total_dependencies", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("plan_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "dependency_inventories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("modernization_plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("dependency_modernization_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dependency_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("related_program", sa.String(length=64), nullable=False),
        sa.Column("migration_feasibility", sa.String(length=32), nullable=False),
        sa.Column("modernization_group", sa.String(length=40), nullable=False),
        sa.Column("risk_level", sa.String(length=24), nullable=False),
        sa.Column("human_review_status", sa.String(length=32), nullable=False, server_default="PENDING_REVIEW"),
        sa.Column("review_comment", sa.Text(), nullable=True),
        sa.Column("inventory_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "dependency_adapter_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("modernization_plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("dependency_modernization_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("adapter_name", sa.String(length=80), nullable=False),
        sa.Column("dependency_code", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("compatible", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("feasibility", sa.String(length=32), nullable=False),
        sa.Column("requires_human_review", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("run_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("dependency_adapter_runs")
    op.drop_table("dependency_inventories")
    op.drop_table("dependency_modernization_plans")
    op.drop_table("repair_regression_runs")
    op.drop_table("repair_executions")
    op.drop_table("repair_approvals")
    op.drop_table("repair_patches")
    op.drop_table("repair_proposals")
    for col in ("rca_payload", "analysis_payload", "generated_output", "original_output", "ir_node_ids", "diagnosis_status", "failure_category"):
        op.drop_column("failure_diagnoses", col)

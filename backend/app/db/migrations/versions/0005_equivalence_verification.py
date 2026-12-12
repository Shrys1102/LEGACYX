"""Add M5 verification tables and extend test_suites and test_executions.

Revision ID: 0005_equivalence_verification
Revises: 0004_migration_engine
Create Date: 2026-12-03 01:55:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_equivalence_verification"
down_revision: Union[str, None] = "0004_migration_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("test_suites", sa.Column("migration_run_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("test_suites", sa.Column("suite_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("test_suites", sa.Column("generation_mode", sa.String(length=32), nullable=False, server_default="DETERMINISTIC"))
    op.create_foreign_key(
        "fk_test_suites_migration_run",
        "test_suites",
        "migration_runs",
        ["migration_run_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "test_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("test_suite_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("test_suites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_code", sa.String(length=64), nullable=False),
        sa.Column("program_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("generation_method", sa.String(length=40), nullable=False),
        sa.Column("is_intentionally_invalid", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expected_error_or_overflow", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expected_behavior", sa.Text(), nullable=True),
        sa.Column("input_values", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("stdin_lines", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("file_inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("related_rule_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("source_references", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("execution_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_test_cases_suite_code", "test_cases", ["test_suite_id", "test_code"], unique=True)

    op.create_table(
        "verification_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_suite_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("run_status", sa.String(length=40), nullable=False, server_default="TOOLING_UNAVAILABLE"),
        sa.Column("verdict", sa.String(length=40), nullable=False, server_default="TOOLING_UNAVAILABLE"),
        sa.Column("claim_scope", sa.String(length=48), nullable=False, server_default="TOOLING_UNAVAILABLE"),
        sa.Column("total_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cases_executed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passed_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("inconclusive_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("match_percentage", sa.Float(), nullable=True),
        sa.Column("business_rule_coverage_pct", sa.Float(), nullable=False, server_default="0"),
        sa.Column("preflight_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("normalization_policy", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("report_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_verification_runs_migration_ver", "verification_runs", ["migration_run_id", "version_number"], unique=True)

    op.add_column("test_executions", sa.Column("verification_run_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("test_executions", sa.Column("test_case_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("test_executions", sa.Column("test_code", sa.String(length=64), nullable=True))
    op.add_column("test_executions", sa.Column("compiler_version", sa.String(length=128), nullable=True))
    op.add_column("test_executions", sa.Column("runtime_version", sa.String(length=128), nullable=True))
    op.add_column("test_executions", sa.Column("exit_code", sa.Integer(), nullable=True))
    op.add_column("test_executions", sa.Column("raw_stdout", sa.Text(), nullable=False, server_default=""))
    op.add_column("test_executions", sa.Column("raw_stderr", sa.Text(), nullable=False, server_default=""))
    op.add_column("test_executions", sa.Column("input_representation", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.create_foreign_key(
        "fk_test_executions_verification_run",
        "test_executions",
        "verification_runs",
        ["verification_run_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.create_table(
        "execution_artifacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("verification_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_execution_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("test_executions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("runtime_target", sa.String(length=32), nullable=False),
        sa.Column("artifact_name", sa.String(length=255), nullable=False),
        sa.Column("artifact_type", sa.String(length=48), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("content_preview", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "comparison_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("verification_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_case_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("test_cases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("test_code", sa.String(length=64), nullable=False),
        sa.Column("program_id", sa.String(length=64), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("inconclusive_reason", sa.String(length=64), nullable=True),
        sa.Column("mismatch_categories", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("comparisons_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("cobol_captured", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("java_captured", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_comparison_results_run_outcome", "comparison_results", ["verification_run_id", "outcome"])

    op.create_table(
        "verification_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("verification_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("verdict", sa.String(length=40), nullable=False),
        sa.Column("claim_scope", sa.String(length=48), nullable=False),
        sa.Column("match_percentage", sa.Float(), nullable=True),
        sa.Column("report_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "failure_diagnoses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("verification_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_code", sa.String(length=64), nullable=False),
        sa.Column("program_id", sa.String(length=64), nullable=False),
        sa.Column("likely_category", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.75"),
        sa.Column("root_cause_hypothesis", sa.Text(), nullable=False),
        sa.Column("evidence_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_hypothesis", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("auto_applied", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("generation_mode", sa.String(length=40), nullable=False),
        sa.Column("cobol_source_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("java_traceability_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("related_rule_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("suggested_review_action", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "regression_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("verification_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("migration_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_verification_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("verification_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trigger_reason", sa.String(length=80), nullable=False, server_default="INITIAL"),
        sa.Column("plan_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("regression_runs")
    op.drop_table("failure_diagnoses")
    op.drop_table("verification_reports")
    op.drop_index("ix_comparison_results_run_outcome", table_name="comparison_results")
    op.drop_table("comparison_results")
    op.drop_table("execution_artifacts")
    op.drop_constraint("fk_test_executions_verification_run", "test_executions", type_="foreignkey")
    for col in ("input_representation", "raw_stderr", "raw_stdout", "exit_code", "runtime_version", "compiler_version", "test_code", "test_case_id", "verification_run_id"):
        op.drop_column("test_executions", col)
    op.drop_index("ix_verification_runs_migration_ver", table_name="verification_runs")
    op.drop_table("verification_runs")
    op.drop_index("ix_test_cases_suite_code", table_name="test_cases")
    op.drop_table("test_cases")
    op.drop_constraint("fk_test_suites_migration_run", "test_suites", type_="foreignkey")
    for col in ("generation_mode", "suite_version", "migration_run_id"):
        op.drop_column("test_suites", col)

"""Core PostgreSQL relational and JSONB domain entities."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UUIDTimestampMixin

JSONB_VARIANT = JSON().with_variant(JSONB(), "postgresql")


class User(Base, UUIDTimestampMixin):
    """Platform operator, engineer, reviewer, auditor, or administrator."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False, default="ENGINEER")
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    projects: Mapped[list[Project]] = relationship(back_populates="owner")
    audit_events: Mapped[list[AuditEvent]] = relationship(back_populates="actor")
    auth_tokens: Mapped[list[AuthTokenRecord]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class AuthTokenRecord(Base, UUIDTimestampMixin):
    """Tracked access/refresh token JTIs supporting explicit revocation and rotation."""

    __tablename__ = "auth_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    token_type: Mapped[str] = mapped_column(String(16), nullable=False)  # access | refresh
    token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)

    user: Mapped[User] = relationship(back_populates="auth_tokens")


class Project(Base, UUIDTimestampMixin):
    """Legacy modernization workspace and source manifest."""

    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_status_created", "status", "created_at"),
    )

    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="upload")
    git_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cobol_format: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="CREATED")
    manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    owner: Mapped[User | None] = relationship(back_populates="projects")
    source_files: Mapped[list[SourceFile]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    migration_jobs: Mapped[list[MigrationJob]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    analysis_results: Mapped[list[AnalysisResult]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    business_rules: Mapped[list[BusinessRule]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    rule_extraction_runs: Mapped[list[RuleExtractionRun]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    generated_artifacts: Mapped[list[GeneratedArtifact]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    migration_runs: Mapped[list[MigrationRun]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    test_suites: Mapped[list[TestSuite]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    equivalence_reports: Mapped[list[EquivalenceReport]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    verification_runs: Mapped[list[VerificationRun]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    audit_events: Mapped[list[AuditEvent]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class SourceFile(Base, UUIDTimestampMixin):
    """Ingested legacy file metadata and immutable SHA-256 fingerprint."""

    __tablename__ = "source_files"
    __table_args__ = (
        Index("ix_source_files_project_path", "project_id", "relative_path", unique=True),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    is_probable_main: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_format: Mapped[str] = mapped_column(String(16), nullable=False, default="FIXED")
    encoding: Mapped[str] = mapped_column(String(32), nullable=False, default="utf-8")
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    code_lines: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    comment_lines: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blank_lines: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    is_duplicate_content: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duplicate_of_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    storage_relpath: Mapped[str] = mapped_column(String(500), nullable=False)

    project: Mapped[Project] = relationship(back_populates="source_files")


class MigrationJob(Base, UUIDTimestampMixin):
    """Tracked asynchronous or synchronous pipeline execution unit."""

    __tablename__ = "migration_jobs"
    __table_args__ = (
        Index("ix_migration_jobs_project_status", "project_id", "status"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="QUEUED")
    current_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="migration_jobs")
    test_executions: Mapped[list[TestExecution]] = relationship(back_populates="job")


class AnalysisResult(Base, UUIDTimestampMixin):
    """Deterministic AST, Canonical IR snapshot, and supportability analysis."""

    __tablename__ = "analysis_results"
    __table_args__ = (
        Index("ix_analysis_results_project_version", "project_id", "ir_version"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_file_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("source_files.id", ondelete="SET NULL"), nullable=True, index=True
    )
    ir_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    supportability_tier: Mapped[str] = mapped_column(String(40), nullable=False)
    cyclomatic_complexity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ir_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    unsupported_constructs: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB_VARIANT, nullable=False, default=list
    )

    project: Mapped[Project] = relationship(back_populates="analysis_results")


class RuleExtractionRun(Base, UUIDTimestampMixin):
    """Versioned execution record for hybrid business rule extraction."""

    __tablename__ = "rule_extraction_runs"
    __table_args__ = (
        Index("ix_rule_extraction_runs_project_created", "project_id", "created_at"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="COMPLETED")
    extraction_method: Mapped[str] = mapped_column(String(32), nullable=False, default="DETERMINISTIC_IR")
    llm_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    total_rules_extracted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ambiguous_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unsupported_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    diagnostics_payload: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB_VARIANT, nullable=False, default=list
    )

    project: Mapped[Project] = relationship(back_populates="rule_extraction_runs")
    rules: Mapped[list[BusinessRule]] = relationship(back_populates="extraction_run")


class BusinessRule(Base, UUIDTimestampMixin):
    """Extracted business rule anchored to COBOL source spans and IR evidence."""

    __tablename__ = "business_rules"
    __table_args__ = (
        Index("ix_business_rules_project_code", "project_id", "rule_code", unique=True),
        Index("ix_business_rules_project_fingerprint", "project_id", "rule_fingerprint", unique=True),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True
    )
    extraction_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("rule_extraction_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    program_id: Mapped[str] = mapped_column(String(64), nullable=False, default="UNKNOWN", index=True)
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    condition_expr: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_spans: Mapped[list[dict[str, Any]]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    extraction_method: Mapped[str] = mapped_column(String(32), nullable=False, default="DETERMINISTIC_IR")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="EXTRACTED", index=True)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="EXTRACTED")
    ambiguity_notes: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    rule_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    ai_interpretation: Mapped[dict[str, Any] | None] = mapped_column(JSONB_VARIANT, nullable=True)

    project: Mapped[Project] = relationship(back_populates="business_rules")
    extraction_run: Mapped[RuleExtractionRun | None] = relationship(back_populates="rules")
    evidence_records: Mapped[list[RuleEvidenceRecord]] = relationship(
        back_populates="rule", cascade="all, delete-orphan"
    )
    validation_records: Mapped[list[RuleValidationRecord]] = relationship(
        back_populates="rule", cascade="all, delete-orphan"
    )


class RuleEvidenceRecord(Base, UUIDTimestampMixin):
    """Immutable deterministic COBOL source & IR evidence linked to a BusinessRule."""

    __tablename__ = "rule_evidence"
    __table_args__ = (
        Index("ix_rule_evidence_rule_ir", "rule_id", "ir_node_id"),
    )

    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("business_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ir_node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    paragraph_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verb: Mapped[str] = mapped_column(String(32), nullable=False)
    source_file: Mapped[str] = mapped_column(String(500), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    original_statement: Mapped[str] = mapped_column(Text, nullable=False)
    source_file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    rule: Mapped[BusinessRule] = relationship(back_populates="evidence_records")


class RuleDependencyRecord(Base, UUIDTimestampMixin):
    """Persisted directed dependency edge in the project Business Rule Dependency Graph."""

    __tablename__ = "rule_dependencies"
    __table_args__ = (
        Index("ix_rule_dependencies_project_rel", "project_id", "relationship_type"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    extraction_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("rule_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    source_node: Mapped[str] = mapped_column(String(255), nullable=False)
    target_node: Mapped[str] = mapped_column(String(255), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("business_rules.id", ondelete="CASCADE"), nullable=True, index=True
    )
    source_references: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB_VARIANT, nullable=False, default=list
    )


class RuleValidationRecord(Base, UUIDTimestampMixin):
    """Human review or automated validation audit entry for a BusinessRule."""

    __tablename__ = "rule_validations"

    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("business_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer: Mapped[str] = mapped_column(String(200), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    rule: Mapped[BusinessRule] = relationship(back_populates="validation_records")


class MigrationRun(Base, UUIDTimestampMixin):
    """Versioned COBOL-to-Java migration run storing plan, validation, compilation, and approval state."""

    __tablename__ = "migration_runs"
    __table_args__ = (
        Index("ix_migration_runs_project_version", "project_id", "version_number", unique=True),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    version_tag: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    output_dir: Mapped[str] = mapped_column(String(500), nullable=False)
    lifecycle_state: Mapped[str] = mapped_column(String(32), nullable=False, default="GENERATED")
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    compilation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="NOT_VERIFIED_M5_PENDING")
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_APPROVAL")
    reviewer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    migration_ir_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    plan_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    validation_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    compilation_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    report_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    project: Mapped[Project] = relationship(back_populates="migration_runs")
    artifacts: Mapped[list[GeneratedArtifact]] = relationship(back_populates="migration_run")
    traceability_records: Mapped[list[MigrationTraceabilityRecord]] = relationship(
        back_populates="migration_run", cascade="all, delete-orphan"
    )
    verification_runs: Mapped[list[VerificationRun]] = relationship(
        back_populates="migration_run", cascade="all, delete-orphan"
    )


class MigrationTraceabilityRecord(Base, UUIDTimestampMixin):
    """Bidirectional COBOL <-> BusinessRule <-> Java line traceability record."""

    __tablename__ = "migration_traceability"
    __table_args__ = (
        Index("ix_migration_trace_run_prog", "migration_run_id", "program_id"),
    )

    migration_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    program_id: Mapped[str] = mapped_column(String(64), nullable=False)
    generated_file: Mapped[str] = mapped_column(String(500), nullable=False)
    target_class: Mapped[str] = mapped_column(String(200), nullable=False)
    target_method: Mapped[str] = mapped_column(String(200), nullable=False)
    target_start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    target_end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    original_file: Mapped[str] = mapped_column(String(500), nullable=False)
    original_start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    original_end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    ir_node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    business_rule_ids: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    transformation_method: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="GENERATED")

    migration_run: Mapped[MigrationRun] = relationship(back_populates="traceability_records")


class GeneratedArtifact(Base, UUIDTimestampMixin):
    """Modernized Java 21 / Maven artifact with explicit approval state."""

    __tablename__ = "generated_artifacts"
    __table_args__ = (
        Index("ix_generated_artifacts_project_path", "project_id", "relative_path"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    migration_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=True, index=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_jobs.id", ondelete="SET NULL"), nullable=True
    )
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    artifact_type: Mapped[str] = mapped_column(String(40), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    compile_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_APPROVAL")
    provenance_map: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    project: Mapped[Project] = relationship(back_populates="generated_artifacts")
    migration_run: Mapped[MigrationRun | None] = relationship(back_populates="artifacts")


class TestSuite(Base, UUIDTimestampMixin):
    """Generated boundary and business-rule test vectors."""

    __tablename__ = "test_suites"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    migration_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    suite_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    generation_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="DETERMINISTIC")
    case_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vectors_payload: Mapped[list[dict[str, Any]]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)

    project: Mapped[Project] = relationship(back_populates="test_suites")
    executions: Mapped[list[TestExecution]] = relationship(
        back_populates="test_suite", cascade="all, delete-orphan"
    )
    test_cases: Mapped[list[TestCaseRecord]] = relationship(
        back_populates="test_suite", cascade="all, delete-orphan"
    )


class TestCaseRecord(Base, UUIDTimestampMixin):
    """Individual generated or fixture test vector linked to COBOL rules & sources."""

    __tablename__ = "test_cases"
    __table_args__ = (
        Index("ix_test_cases_suite_code", "test_suite_id", "test_code", unique=True),
    )

    test_suite_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_suites.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_code: Mapped[str] = mapped_column(String(64), nullable=False)
    program_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    generation_method: Mapped[str] = mapped_column(String(40), nullable=False)
    is_intentionally_invalid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expected_error_or_overflow: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expected_behavior: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_values: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    stdin_lines: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    file_inputs: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    related_rule_ids: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    source_references: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    execution_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")

    test_suite: Mapped[TestSuite] = relationship(back_populates="test_cases")


class VerificationRun(Base, UUIDTimestampMixin):
    """Versioned M5 differential equivalence verification run."""

    __tablename__ = "verification_runs"
    __table_args__ = (
        Index("ix_verification_runs_migration_ver", "migration_run_id", "version_number", unique=True),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    migration_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_suite_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    run_status: Mapped[str] = mapped_column(String(40), nullable=False, default="TOOLING_UNAVAILABLE")
    verdict: Mapped[str] = mapped_column(String(40), nullable=False, default="TOOLING_UNAVAILABLE")
    claim_scope: Mapped[str] = mapped_column(String(48), nullable=False, default="TOOLING_UNAVAILABLE")
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cases_executed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inconclusive_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    business_rule_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    preflight_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    normalization_policy: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    report_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    project: Mapped[Project] = relationship(back_populates="verification_runs")
    migration_run: Mapped[MigrationRun] = relationship(back_populates="verification_runs")
    comparisons: Mapped[list[ComparisonResult]] = relationship(
        back_populates="verification_run", cascade="all, delete-orphan"
    )
    diagnoses: Mapped[list[FailureDiagnosis]] = relationship(
        back_populates="verification_run", cascade="all, delete-orphan"
    )


class TestExecution(Base, UUIDTimestampMixin):
    """Individual sandboxed run of COBOL baseline vs Java 21 target."""

    __tablename__ = "test_executions"
    __table_args__ = (
        Index("ix_test_executions_suite_status", "test_suite_id", "status"),
    )

    test_suite_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_suites.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verification_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=True, index=True
    )
    test_case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_cases.id", ondelete="SET NULL"), nullable=True
    )
    test_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_jobs.id", ondelete="SET NULL"), nullable=True
    )
    runtime_target: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    compiler_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    runtime_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_stdout: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_stderr: Mapped[str] = mapped_column(Text, nullable=False, default="")
    input_representation: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    results_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    test_suite: Mapped[TestSuite] = relationship(back_populates="executions")
    job: Mapped[MigrationJob | None] = relationship(back_populates="test_executions")


class ExecutionArtifact(Base, UUIDTimestampMixin):
    """Preserved raw log or output file captured during sandboxed COBOL/Java verification."""

    __tablename__ = "execution_artifacts"

    verification_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_execution_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_executions.id", ondelete="SET NULL"), nullable=True
    )
    runtime_target: Mapped[str] = mapped_column(String(32), nullable=False)
    artifact_name: Mapped[str] = mapped_column(String(255), nullable=False)
    artifact_type: Mapped[str] = mapped_column(String(48), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content_preview: Mapped[str] = mapped_column(Text, nullable=False, default="")


class ComparisonResult(Base, UUIDTimestampMixin):
    """Per-test differential comparison verdict across stdout, exit code, Decimal scale, and files."""

    __tablename__ = "comparison_results"
    __table_args__ = (
        Index("ix_comparison_results_run_outcome", "verification_run_id", "outcome"),
    )

    verification_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_cases.id", ondelete="SET NULL"), nullable=True
    )
    test_code: Mapped[str] = mapped_column(String(64), nullable=False)
    program_id: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    inconclusive_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mismatch_categories: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    comparisons_payload: Mapped[list[dict[str, Any]]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    cobol_captured: Mapped[dict[str, Any] | None] = mapped_column(JSONB_VARIANT, nullable=True)
    java_captured: Mapped[dict[str, Any] | None] = mapped_column(JSONB_VARIANT, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")

    verification_run: Mapped[VerificationRun] = relationship(back_populates="comparisons")


class VerificationReport(Base, UUIDTimestampMixin):
    """Persisted formal equivalence verification report snapshot."""

    __tablename__ = "verification_reports"

    verification_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    migration_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    verdict: Mapped[str] = mapped_column(String(40), nullable=False)
    claim_scope: Mapped[str] = mapped_column(String(48), nullable=False)
    match_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    report_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)


class FailureDiagnosis(Base, UUIDTimestampMixin):
    """Deterministic or structured-AI root-cause hypothesis linked to failing verification tests."""

    __tablename__ = "failure_diagnoses"

    verification_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_code: Mapped[str] = mapped_column(String(64), nullable=False)
    program_id: Mapped[str] = mapped_column(String(64), nullable=False)
    likely_category: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.75)
    root_cause_hypothesis: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_hypothesis: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generation_mode: Mapped[str] = mapped_column(String(40), nullable=False)
    cobol_source_refs: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    java_traceability_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    related_rule_ids: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    suggested_review_action: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # M6 Extended Failure Analysis & Structured RCA Payload
    failure_category: Mapped[str] = mapped_column(String(64), nullable=False, default="INSUFFICIENT_EVIDENCE")
    diagnosis_status: Mapped[str] = mapped_column(String(32), nullable=False, default="DIAGNOSIS_COMPLETE")
    ir_node_ids: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    original_output: Mapped[str] = mapped_column(Text, nullable=False, default="")
    generated_output: Mapped[str] = mapped_column(Text, nullable=False, default="")
    analysis_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    rca_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    verification_run: Mapped[VerificationRun] = relationship(back_populates="diagnoses")
    proposals: Mapped[list[RepairProposal]] = relationship(
        back_populates="diagnosis", cascade="all, delete-orphan"
    )


class RepairProposal(Base, UUIDTimestampMixin):
    """Human-gated self-healing proposal linked to FailureDiagnosis and source MigrationRun."""

    __tablename__ = "repair_proposals"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    migration_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verification_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    diagnosis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("failure_diagnoses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PATCH_PROPOSED", index=True)
    target_relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False, default="MEDIUM")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    applied_migration_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="SET NULL"), nullable=True
    )
    proposed_by_actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    diagnosis: Mapped[FailureDiagnosis] = relationship(back_populates="proposals")
    patches: Mapped[list[RepairPatch]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )
    approvals: Mapped[list[RepairApproval]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )
    executions: Mapped[list[RepairExecution]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )
    regression_runs: Mapped[list[RepairRegressionRun]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )


class RepairPatch(Base, UUIDTimestampMixin):
    """Immutable versioned unified diff & hash record for a RepairProposal."""

    __tablename__ = "repair_patches"

    repair_proposal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patch_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    target_relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    original_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    patched_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    unified_diff: Mapped[str] = mapped_column(Text, nullable=False)
    patched_content: Mapped[str] = mapped_column(Text, nullable=False)
    patch_applicable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    static_validation_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    proposal: Mapped[RepairProposal] = relationship(back_populates="patches")


class RepairApproval(Base, UUIDTimestampMixin):
    """Explicit human approval/rejection/rollback audit entry on a RepairProposal."""

    __tablename__ = "repair_approvals"

    repair_proposal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # APPROVED | REJECTED | ROLLED_BACK
    reviewer: Mapped[str] = mapped_column(String(200), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    proposal: Mapped[RepairProposal] = relationship(back_populates="approvals")


class RepairExecution(Base, UUIDTimestampMixin):
    """Execution record of applying a validated patch to create a new MigrationRun version."""

    __tablename__ = "repair_executions"

    repair_proposal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_migration_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False
    )
    new_migration_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="SET NULL"), nullable=True
    )
    execution_status: Mapped[str] = mapped_column(String(32), nullable=False)
    compilation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")

    proposal: Mapped[RepairProposal] = relationship(back_populates="executions")


class RepairRegressionRun(Base, UUIDTimestampMixin):
    """Links an M5 post-patch regression verification delta directly to a RepairProposal."""

    __tablename__ = "repair_regression_runs"

    repair_proposal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repair_proposals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_verification_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False
    )
    new_verification_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False
    )
    correction_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    final_status: Mapped[str] = mapped_column(String(32), nullable=False)
    delta_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    proposal: Mapped[RepairProposal] = relationship(back_populates="regression_runs")


class DependencyInventory(Base, UUIDTimestampMixin):
    """Discovered legacy dependency record (copybook, file, VSAM, SQL, CICS, CALL, JCL)."""

    __tablename__ = "dependency_inventories"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    modernization_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dependency_modernization_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dependency_code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    related_program: Mapped[str] = mapped_column(String(64), nullable=False)
    migration_feasibility: Mapped[str] = mapped_column(String(32), nullable=False)
    modernization_group: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False)
    human_review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_REVIEW")
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    inventory_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    plan: Mapped[DependencyModernizationPlan] = relationship(back_populates="inventories")


class DependencyModernizationPlan(Base, UUIDTimestampMixin):
    """Versioned project-wide Dependency Modernization Plan & grouped report."""

    __tablename__ = "dependency_modernization_plans"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_result_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    output_dir: Mapped[str | None] = mapped_column(String(500), nullable=True)
    total_dependencies: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    plan_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    inventories: Mapped[list[DependencyInventory]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )
    adapter_runs: Mapped[list[DependencyAdapterRun]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )


class DependencyAdapterRun(Base, UUIDTimestampMixin):
    """Recorded execution of a reusable Dependency Modernization Adapter."""

    __tablename__ = "dependency_adapter_runs"

    modernization_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dependency_modernization_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    adapter_name: Mapped[str] = mapped_column(String(80), nullable=False)
    dependency_code: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    compatible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    feasibility: Mapped[str] = mapped_column(String(32), nullable=False)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    run_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)

    plan: Mapped[DependencyModernizationPlan] = relationship(back_populates="adapter_runs")


class RegressionRun(Base, UUIDTimestampMixin):
    """Regression history tracking targeted re-verification after migration edits."""

    __tablename__ = "regression_runs"

    verification_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    migration_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("migration_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_verification_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("verification_runs.id", ondelete="SET NULL"), nullable=True
    )
    trigger_reason: Mapped[str] = mapped_column(String(80), nullable=False, default="INITIAL")
    plan_payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)


class EquivalenceReport(Base, UUIDTimestampMixin):
    """Differential equivalence verdict and coverage metrics."""

    __tablename__ = "equivalence_reports"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_suite_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True
    )
    verdict: Mapped[str] = mapped_column(String(40), nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    java_line_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    cobol_paragraph_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    business_rule_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    discrepancies: Mapped[list[dict[str, Any]]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)

    project: Mapped[Project] = relationship(back_populates="equivalence_reports")


class AuditEvent(Base):
    """Append-only hash-chained immutable audit ledger event."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_project_created", "project_id", "created_at"),
        Index("ix_audit_events_sequence", "sequence_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sequence_number: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_role: Mapped[str | None] = mapped_column(String(50), nullable=True)
    migration_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    version_tag: Mapped[str | None] = mapped_column(String(32), nullable=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False, default="SUCCESS")
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    artifact_hashes: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    previous_event_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="0" * 64)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    project: Mapped[Project | None] = relationship(back_populates="audit_events")
    actor: Mapped[User | None] = relationship(back_populates="audit_events")


@event.listens_for(AuditEvent, "before_update")
def _forbid_audit_update(mapper: Any, connection: Any, target: Any) -> None:
    raise PermissionError("AuditEvent is append-only; updating recorded audit events is forbidden.")


@event.listens_for(AuditEvent, "before_delete")
def _forbid_audit_delete(mapper: Any, connection: Any, target: Any) -> None:
    raise PermissionError("AuditEvent is append-only; deleting recorded audit events is forbidden.")

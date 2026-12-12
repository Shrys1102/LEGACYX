"""Pydantic schemas for Migration API endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.agents.migration_planner import MigrationPlan
from app.migration.compiler import CompilationResult
from app.migration.java_generator import MigrationTraceabilityEntry
from app.migration.orchestrator import MigrationReport
from app.migration.validator import CodeValidationResult


class MigrationTriggerRequest(BaseModel):
    enable_ai_planner: bool = True
    base_package: str = Field(default="com.legacyx.migrated", pattern=r"^[a-z][a-z0-9_.]*$")


class MigrationDecisionRequest(BaseModel):
    reviewer: str = Field(default="architect", min_length=1, max_length=200)
    comment: str | None = Field(default=None, max_length=2000)


class GeneratedArtifactSummary(BaseModel):
    id: uuid.UUID
    relative_path: str
    artifact_type: str
    sha256: str
    line_count: int
    compile_status: str
    approval_status: str
    created_at: datetime


class GeneratedArtifactDetail(GeneratedArtifactSummary):
    content: str


class MigrationSummaryResponse(BaseModel):
    migration_id: uuid.UUID
    project_id: uuid.UUID
    version_number: int
    version_tag: str
    lifecycle_state: str
    validation_status: str
    compilation_status: str
    verification_status: str
    approval_status: str
    reviewer: str | None = None
    review_comment: str | None = None
    reviewed_at: datetime | None = None
    artifacts_count: int = 0
    created_at: datetime
    updated_at: datetime


class MigrationDetailResponse(MigrationSummaryResponse):
    output_dir: str
    validation: CodeValidationResult
    compilation: CompilationResult
    report: MigrationReport


class MigrationArtifactsListResponse(BaseModel):
    migration_id: uuid.UUID
    total: int
    limit: int
    offset: int
    items: list[GeneratedArtifactSummary] = Field(default_factory=list)


class MigrationTraceabilityResponse(BaseModel):
    migration_id: uuid.UUID
    total: int
    items: list[MigrationTraceabilityEntry] = Field(default_factory=list)


class MigrationValidationResponse(BaseModel):
    migration_id: uuid.UUID
    lifecycle_state: str
    validation: CodeValidationResult
    compilation: CompilationResult

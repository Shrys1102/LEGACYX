"""Pydantic API Schemas for M6 Self-Healing Diagnosis, Patches, Approval, Apply, Validation, and Rollback."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.repair.failure_analyzer import StructuredFailureAnalysis
from app.repair.orchestrator import RegressionDeltaComparison
from app.repair.rca_agent import RootCauseAnalysisOutput


class DiagnoseRequest(BaseModel):
    enable_ai_rca: bool = True


class DiagnosisDetailResponse(BaseModel):
    diagnosis_id: uuid.UUID
    verification_run_id: uuid.UUID
    test_code: str
    program_id: str
    failure_category: str
    diagnosis_status: str
    confidence: float
    root_cause_hypothesis: str
    evidence_summary: str
    is_hypothesis: bool
    generation_mode: str
    cobol_source_refs: list[str] = Field(default_factory=list)
    java_traceability_refs: list[dict[str, Any]] = Field(default_factory=list)
    related_rule_ids: list[str] = Field(default_factory=list)
    ir_node_ids: list[str] = Field(default_factory=list)
    original_output: str = ""
    generated_output: str = ""
    analysis: StructuredFailureAnalysis | None = None
    rca: RootCauseAnalysisOutput | None = None
    created_at: datetime


class ProposeFixRequest(BaseModel):
    target_relative_path: str | None = None
    search_snippet: str | None = None
    replace_snippet: str | None = None
    explicit_patched_content: str | None = None
    max_attempts: int = Field(default=3, ge=1, le=10)


class RepairDecisionRequest(BaseModel):
    reviewer: str = Field(min_length=1, max_length=200)
    comment: str | None = None


class RepairPatchResponse(BaseModel):
    patch_id: uuid.UUID
    patch_version: int
    target_relative_path: str
    original_sha256: str
    patched_sha256: str
    unified_diff: str
    patch_applicable: bool
    static_validation_passed: bool
    static_validation_errors: list[str] = Field(default_factory=list)
    created_at: datetime


class RepairApprovalResponse(BaseModel):
    id: uuid.UUID
    decision: str
    reviewer: str
    comment: str | None = None
    created_at: datetime


class RepairExecutionResponse(BaseModel):
    id: uuid.UUID
    source_migration_run_id: uuid.UUID
    new_migration_run_id: uuid.UUID | None = None
    execution_status: str
    compilation_status: str
    detail: str
    created_at: datetime


class RepairRegressionResponse(BaseModel):
    id: uuid.UUID
    previous_verification_id: uuid.UUID
    new_verification_id: uuid.UUID
    correction_verified: bool
    final_status: str
    delta: RegressionDeltaComparison
    created_at: datetime


class RepairProposalDetailResponse(BaseModel):
    repair_id: uuid.UUID
    project_id: uuid.UUID
    migration_run_id: uuid.UUID
    verification_run_id: uuid.UUID
    diagnosis_id: uuid.UUID
    attempt_number: int
    max_attempts: int
    status: str
    target_relative_path: str
    risk_level: str
    summary: str
    applied_migration_run_id: uuid.UUID | None = None
    rolled_back_at: datetime | None = None
    patches: list[RepairPatchResponse] = Field(default_factory=list)
    approvals: list[RepairApprovalResponse] = Field(default_factory=list)
    executions: list[RepairExecutionResponse] = Field(default_factory=list)
    regressions: list[RepairRegressionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

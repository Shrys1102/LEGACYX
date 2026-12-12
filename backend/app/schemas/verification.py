"""Pydantic API Schemas for M5 Functional Equivalence Verification."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.equivalence.comparator import ComparisonItem
from app.equivalence.output_normalizer import NormalizationPolicy
from app.equivalence.preflight import EnvironmentCapabilityReport
from app.equivalence.regression import RegressionPlanSummary
from app.equivalence.report import EquivalenceReportDocument


class VerificationTriggerRequest(BaseModel):
    """Configuration options for running equivalence verification on a migration."""

    normalization_policy: NormalizationPolicy = Field(default_factory=NormalizationPolicy)
    enable_ai_tests: bool = False
    enable_ai_diagnosis: bool = True


class VerificationRerunRequest(BaseModel):
    """Configuration options for regression re-verification runs."""

    only_failed_and_boundary: bool = False
    trigger_reason: str = Field(default="MANUAL_REGRESSION_RERUN", min_length=2, max_length=80)
    normalization_policy: NormalizationPolicy | None = None
    enable_ai_diagnosis: bool = True


class VerificationSummaryResponse(BaseModel):
    """High-level status and counts for a versioned verification run."""

    verification_id: uuid.UUID
    project_id: uuid.UUID
    migration_id: uuid.UUID
    test_suite_id: uuid.UUID | None = None
    version_number: int
    run_status: str
    verdict: str
    claim_scope: str
    total_cases: int
    cases_executed: int
    passed_cases: int
    failed_cases: int
    inconclusive_cases: int
    match_percentage: float | None = None
    business_rule_coverage_pct: float
    created_at: datetime
    updated_at: datetime


class VerificationDetailResponse(VerificationSummaryResponse):
    """Detailed verification run response including preflight and report summary."""

    preflight: EnvironmentCapabilityReport
    normalization_policy: NormalizationPolicy
    report: EquivalenceReportDocument
    regression_plan: RegressionPlanSummary | None = None


class VerificationTestItemResponse(BaseModel):
    """Single test case in paginated GET /verifications/{id}/tests."""

    id: uuid.UUID
    test_code: str
    program_id: str
    title: str
    category: str
    generation_method: str
    is_intentionally_invalid: bool
    expected_error_or_overflow: bool
    expected_behavior: str | None = None
    input_values: dict[str, Any] = Field(default_factory=dict)
    stdin_lines: list[str] = Field(default_factory=list)
    file_inputs: dict[str, Any] = Field(default_factory=dict)
    related_rule_ids: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)
    execution_status: str


class VerificationTestsPageResponse(BaseModel):
    """Paginated test explorer response."""

    verification_id: uuid.UUID
    total: int
    offset: int
    limit: int
    items: list[VerificationTestItemResponse] = Field(default_factory=list)


class VerificationComparisonResponse(BaseModel):
    """Side-by-side COBOL vs Java execution comparison item."""

    id: uuid.UUID
    test_code: str
    program_id: str
    outcome: str
    inconclusive_reason: str | None = None
    mismatch_categories: list[str] = Field(default_factory=list)
    comparisons: list[ComparisonItem] = Field(default_factory=list)
    cobol_captured: dict[str, Any] | None = None
    java_captured: dict[str, Any] | None = None
    summary: str


class VerificationComparisonsPageResponse(BaseModel):
    """Paginated differential output comparisons."""

    verification_id: uuid.UUID
    total: int
    offset: int
    limit: int
    items: list[VerificationComparisonResponse] = Field(default_factory=list)


class VerificationFailureItemResponse(BaseModel):
    """Structured failure diagnosis record returned by GET /verifications/{id}/failures."""

    id: uuid.UUID
    test_code: str
    program_id: str
    likely_category: str
    confidence: float
    root_cause_hypothesis: str
    evidence_summary: str
    is_hypothesis: bool
    auto_applied: bool
    generation_mode: str
    cobol_source_refs: list[str] = Field(default_factory=list)
    java_traceability_refs: list[dict[str, Any]] = Field(default_factory=list)
    related_rule_ids: list[str] = Field(default_factory=list)
    suggested_review_action: str


class VerificationFailuresPageResponse(BaseModel):
    """Paginated AI/deterministic failure diagnosis response."""

    verification_id: uuid.UUID
    total: int
    offset: int
    limit: int
    items: list[VerificationFailureItemResponse] = Field(default_factory=list)


class MigrationVerificationListResponse(BaseModel):
    """Versioned verification runs attached to a migration."""

    migration_id: uuid.UUID
    runs: list[VerificationSummaryResponse] = Field(default_factory=list)
    latest_report: EquivalenceReportDocument | None = None

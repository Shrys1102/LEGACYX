"""Pydantic API Schemas for M6 Dependency Discovery & Modernization Plans."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.dependencies.adapters_framework import AdapterExecutionOutput, GeneratedAdapterArtifact
from app.dependencies.modernizer import DependencyModernizationReport


class DependencyModernizeRequest(BaseModel):
    base_package: str = Field(default="com.legacyx.migrated", min_length=3, max_length=200)


class DependencyInventoryItemResponse(BaseModel):
    id: uuid.UUID
    dependency_code: str
    name: str
    category: str
    related_program: str
    migration_feasibility: str
    modernization_group: str
    risk_level: str
    human_review_status: str
    review_comment: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class DependencyReviewRequest(BaseModel):
    decision: str = Field(pattern="^(ACCEPTED|BLOCKED|NEEDS_CHANGES)$")
    reviewer: str = Field(min_length=1, max_length=200)
    comment: str | None = None


class DependencyModernizationResponse(BaseModel):
    plan_id: uuid.UUID
    project_id: uuid.UUID
    version_number: int
    output_dir: str | None = None
    total_dependencies: int
    inventories: list[DependencyInventoryItemResponse] = Field(default_factory=list)
    adapter_runs: list[AdapterExecutionOutput] = Field(default_factory=list)
    generated_artifacts: list[GeneratedAdapterArtifact] = Field(default_factory=list)
    report: DependencyModernizationReport
    created_at: datetime

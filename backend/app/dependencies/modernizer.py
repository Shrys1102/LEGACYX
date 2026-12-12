"""End-to-End Dependency Modernization Plan & Grouped Report Builder (M6 Phase 8)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.core.security import resolve_within_root
from app.dependencies.adapters_framework import (
    AdapterExecutionOutput,
    GeneratedAdapterArtifact,
    get_registered_adapters,
)
from app.dependencies.discovery import (
    DiscoveredDependencyItem,
    discover_project_dependencies,
)
from app.migration.ir import MigrationIR


class DependencyModernizationEntry(BaseModel):
    """Single dependency modernization plan item grouped into explicit readiness bucket."""

    dependency_id: str
    original_technology: str
    dependency_name: str
    related_program: str
    original_source_references: list[str] = Field(default_factory=list)
    current_behavior: str
    target_technology: str
    proposed_architecture: str
    generated_artifacts: list[str] = Field(default_factory=list)
    validation_requirements: list[str] = Field(default_factory=list)
    migration_blockers: list[str] = Field(default_factory=list)
    human_review_status: str = "PENDING_REVIEW"
    modernization_group: str


class DependencyModernizationReport(BaseModel):
    """Complete project-wide dependency discovery & modernization plan report."""

    plan_id: str
    project_id: str
    generated_at: datetime
    output_dir: str | None = None
    total_dependencies: int
    automatically_migrated: list[DependencyModernizationEntry] = Field(default_factory=list)
    partially_migrated: list[DependencyModernizationEntry] = Field(default_factory=list)
    requires_human_review: list[DependencyModernizationEntry] = Field(default_factory=list)
    unsupported: list[DependencyModernizationEntry] = Field(default_factory=list)
    not_applicable: list[DependencyModernizationEntry] = Field(default_factory=list)
    adapter_runs: list[AdapterExecutionOutput] = Field(default_factory=list)
    generated_artifacts: list[GeneratedAdapterArtifact] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    claim_note: str = (
        "Dependency discovery & adapter stub generation are documented per subsystem; "
        "do not treat discovery or interface generation alone as complete end-to-end runtime migration."
    )


def run_dependency_modernization(
    *,
    plan_id: uuid.UUID,
    project_id: uuid.UUID,
    analysis_bundle: ProjectAnalysisBundle,
    migration_ir: MigrationIR | None = None,
    source_texts_by_file: dict[str, str] | None = None,
    output_dir: Path | None = None,
    base_package: str = "com.legacyx.migrated",
) -> tuple[list[DiscoveredDependencyItem], DependencyModernizationReport]:
    """Execute dependency discovery, run all 5 adapters, persist adapter artifacts, and group report."""
    discovered = discover_project_dependencies(
        analysis_bundle=analysis_bundle,
        source_texts_by_file=source_texts_by_file,
    )
    adapters = get_registered_adapters()
    adapter_runs: list[AdapterExecutionOutput] = []
    all_artifacts: list[GeneratedAdapterArtifact] = []
    blockers: list[str] = []
    warnings: list[str] = []

    runs_by_dep_id: dict[str, AdapterExecutionOutput] = {}
    for adapter in adapters:
        matched = adapter.identify(discovered)
        for dep in matched:
            out = adapter.execute_for_dependency(
                dep=dep,
                analysis_bundle=analysis_bundle,
                migration_ir=migration_ir,
                base_package=base_package,
            )
            adapter_runs.append(out)
            runs_by_dep_id[dep.dependency_id] = out
            all_artifacts.extend(out.generated_artifacts)
            warnings.extend(out.warnings)

    if output_dir is not None and all_artifacts:
        output_dir.mkdir(parents=True, exist_ok=True)
        for art in all_artifacts:
            target = resolve_within_root(output_dir, art.relative_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(art.content, encoding="utf-8")

    auto_list: list[DependencyModernizationEntry] = []
    partial_list: list[DependencyModernizationEntry] = []
    review_list: list[DependencyModernizationEntry] = []
    unsupported_list: list[DependencyModernizationEntry] = []
    na_list: list[DependencyModernizationEntry] = []

    for dep in discovered:
        arun = runs_by_dep_id.get(dep.dependency_id)
        src_ref = (
            [f"{dep.original_location.file}:{dep.original_location.start_line}"]
            if dep.original_location
            else []
        )
        dep_blockers: list[str] = []
        if dep.modernization_group == "UNSUPPORTED" and dep.unsupported_behavior:
            dep_blockers.append(dep.unsupported_behavior)
            blockers.append(f"[{dep.related_program}] {dep.name}: {dep.unsupported_behavior}")

        entry = DependencyModernizationEntry(
            dependency_id=dep.dependency_id,
            original_technology=dep.category,
            dependency_name=dep.name,
            related_program=dep.related_program,
            original_source_references=src_ref,
            current_behavior=dep.usage_pattern,
            target_technology=dep.recommended_modernization_target,
            proposed_architecture="; ".join(arun.migration_plan_steps) if arun else dep.recommended_modernization_target,
            generated_artifacts=[a.relative_path for a in arun.generated_artifacts] if arun else [],
            validation_requirements=arun.validation_requirements if arun else [],
            migration_blockers=dep_blockers,
            human_review_status="AUTO_ACCEPTED" if dep.modernization_group == "AUTOMATICALLY_MIGRATED" else "PENDING_REVIEW",
            modernization_group=dep.modernization_group,
        )

        if dep.modernization_group == "AUTOMATICALLY_MIGRATED":
            auto_list.append(entry)
        elif dep.modernization_group == "PARTIALLY_MIGRATED":
            partial_list.append(entry)
        elif dep.modernization_group == "REQUIRES_HUMAN_REVIEW":
            review_list.append(entry)
        elif dep.modernization_group == "UNSUPPORTED":
            unsupported_list.append(entry)
        else:
            na_list.append(entry)

    report = DependencyModernizationReport(
        plan_id=str(plan_id),
        project_id=str(project_id),
        generated_at=datetime.now(timezone.utc),
        output_dir=str(output_dir) if output_dir else None,
        total_dependencies=len(discovered),
        automatically_migrated=auto_list,
        partially_migrated=partial_list,
        requires_human_review=review_list,
        unsupported=unsupported_list,
        not_applicable=na_list,
        adapter_runs=adapter_runs,
        generated_artifacts=all_artifacts,
        blockers=list(dict.fromkeys(blockers)),
        warnings=list(dict.fromkeys(warnings)),
    )
    return discovered, report

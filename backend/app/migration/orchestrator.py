"""Migration Report Generator & End-to-End Migration Orchestrator."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from app.agents.llm_provider import LLMProvider, NoOpLLMProvider
from app.agents.migration_planner import MigrationPlan, MigrationPlanner
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.business_rules.schemas import BusinessRuleSchema
from app.migration.compiler import CompilationResult, CompilationService
from app.migration.ir import MigrationIR
from app.migration.ir_builder import build_migration_ir
from app.migration.java_generator import (
    JavaCodeGenerator,
    JavaGenerationBundle,
    MigrationTraceabilityEntry,
)
from app.migration.validator import CodeValidationResult, GeneratedCodeValidator


class MigrationReport(BaseModel):
    """Structured audit-grade summary of a migration run."""

    report_version: str = "1.0.0"
    migration_id: str
    project_id: str
    version_tag: str
    generated_at: datetime
    lifecycle_state: str  # GENERATED | VALIDATED | COMPILED | COMPILE_FAILED | APPROVED | REJECTED
    validation_status: str  # PASSED | FAILED
    compilation_status: str  # COMPILED | COMPILE_FAILED | TOOLING_UNAVAILABLE | TIMEOUT
    verification_status: str = "NOT_VERIFIED_M5_PENDING"
    approval_status: str = "PENDING_APPROVAL"
    requires_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    planning_mode: str
    units_count: int
    generated_files_count: int
    traceability_entries_count: int
    unsupported_constructs_count: int
    unsupported_constructs: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    dependency_blockers: list[str] = Field(default_factory=list)


class MigrationExecutionResult(BaseModel):
    """Complete output from running the M4 migration pipeline."""

    migration_ir: MigrationIR
    plan: MigrationPlan
    generation: JavaGenerationBundle
    validation: CodeValidationResult
    compilation: CompilationResult
    report: MigrationReport


def run_migration_pipeline(
    *,
    migration_id: uuid.UUID,
    project_id: uuid.UUID,
    analysis_bundle: ProjectAnalysisBundle,
    rules: list[BusinessRuleSchema],
    output_root: Path,
    version_tag: str,
    llm_provider: LLMProvider | None = None,
    enable_ai_planner: bool = True,
    compilation_service: CompilationService | None = None,
    base_package: str = "com.legacyx.migrated",
) -> MigrationExecutionResult:
    """Execute Migration IR -> Plan -> Java 21 Codegen -> Static Validation -> Isolated Compile -> Report."""
    migration_ir = build_migration_ir(
        project_id=str(project_id),
        analysis_bundle=analysis_bundle,
        rules=rules,
    )

    planner = MigrationPlanner()
    plan = planner.build_plan(
        migration_ir=migration_ir,
        base_package=base_package,
        llm_provider=llm_provider or NoOpLLMProvider(),
        enable_ai=enable_ai_planner,
    )

    generator = JavaCodeGenerator()
    generation = generator.generate_project(
        migration_ir=migration_ir,
        plan=plan,
        output_root=output_root,
        version_tag=version_tag,
    )

    validator = GeneratedCodeValidator()
    validation = validator.validate(generation.files)

    compiler = compilation_service or CompilationService()
    if validation.is_valid:
        compilation = compiler.compile_project(
            project_dir=Path(generation.output_dir),
            traceability=generation.traceability,
        )
    else:
        compilation = CompilationResult(
            status="COMPILE_FAILED",
            executed_in_sandbox=False,
            docker_image=compiler.docker_image,
            detail="Static code validation failed prior to container compilation.",
        )

    if compilation.status == "COMPILED":
        lifecycle = "COMPILED"
    elif compilation.status == "COMPILE_FAILED":
        lifecycle = "COMPILE_FAILED"
    elif validation.is_valid:
        lifecycle = "VALIDATED"
    else:
        lifecycle = "GENERATED"

    all_unsupported = [*plan.unsupported_constructs, *generation.unsupported_constructs]
    unsupported_total = max(len(all_unsupported), generation.unsupported_count)
    review_reasons: list[str] = list(generation.warnings) + list(plan.dependency_plan.blockers)
    requires_review = bool(unsupported_total > 0 or generation.requires_review or plan.dependency_plan.blockers)

    report = MigrationReport(
        migration_id=str(migration_id),
        project_id=str(project_id),
        version_tag=version_tag,
        generated_at=datetime.now(timezone.utc),
        lifecycle_state=lifecycle,
        validation_status="PASSED" if validation.is_valid else "FAILED",
        compilation_status=compilation.status,
        verification_status="NOT_VERIFIED_M5_PENDING",
        approval_status="REQUIRES_REVIEW" if requires_review else "PENDING_APPROVAL",
        requires_review=requires_review,
        review_reasons=list(dict.fromkeys(review_reasons)),
        planning_mode=plan.planning_mode,
        units_count=len(migration_ir.units),
        generated_files_count=len(generation.files),
        traceability_entries_count=len(generation.traceability),
        unsupported_constructs_count=unsupported_total,
        unsupported_constructs=all_unsupported,
        warnings=generation.warnings,
        dependency_blockers=plan.dependency_plan.blockers,
    )

    # Persist metadata files inside generated/<project_id>/v<N>/legacyx/
    meta_dir = Path(generation.output_dir) / "legacyx"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / "migration-plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (meta_dir / "traceability.json").write_text(
        json.dumps([t.model_dump(mode="json") for t in generation.traceability], indent=2),
        encoding="utf-8",
    )
    (meta_dir / "migration-report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")

    return MigrationExecutionResult(
        migration_ir=migration_ir,
        plan=plan,
        generation=generation,
        validation=validation,
        compilation=compilation,
        report=report,
    )

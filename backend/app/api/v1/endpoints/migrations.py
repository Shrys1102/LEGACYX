"""FastAPI endpoints for COBOL-to-Java Migration Planning, Codegen, Validation, and Approval."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.llm_provider import build_llm_provider
from app.agents.migration_planner import MigrationPlan
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.audit.ledger import record_audit_event
from app.auth.rbac import AuthenticatedActor, check_project_access, require_permission
from app.business_rules.schemas import BusinessRuleSchema
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.core.security import resolve_within_root
from app.db.session import get_db
from app.migration.compiler import CompilationResult, CompilationService
from app.migration.java_generator import GeneratedFileRecord, MigrationTraceabilityEntry
from app.migration.orchestrator import MigrationReport, run_migration_pipeline
from app.migration.validator import CodeValidationResult, GeneratedCodeValidator
from app.models.entities import (
    AnalysisResult,
    AuditEvent,
    BusinessRule,
    GeneratedArtifact,
    MigrationRun,
    MigrationTraceabilityRecord,
    Project,
)
from app.schemas.migration import (
    GeneratedArtifactDetail,
    GeneratedArtifactSummary,
    MigrationArtifactsListResponse,
    MigrationDecisionRequest,
    MigrationDetailResponse,
    MigrationSummaryResponse,
    MigrationTraceabilityResponse,
    MigrationTriggerRequest,
    MigrationValidationResponse,
)

router = APIRouter(tags=["migrations"])


def _require_migration(migration_id: uuid.UUID, db: Session) -> MigrationRun:
    run = db.get(MigrationRun, migration_id)
    if run is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MIGRATION_NOT_FOUND",
            title="Migration Not Found",
            detail=f"Migration '{migration_id}' does not exist.",
        )
    return run


def _to_summary(run: MigrationRun, artifacts_count: int) -> MigrationSummaryResponse:
    return MigrationSummaryResponse(
        migration_id=run.id,
        project_id=run.project_id,
        version_number=run.version_number,
        version_tag=run.version_tag,
        lifecycle_state=run.lifecycle_state,
        validation_status=run.validation_status,
        compilation_status=run.compilation_status,
        verification_status=run.verification_status,
        approval_status=run.approval_status,
        reviewer=run.reviewer,
        review_comment=run.review_comment,
        reviewed_at=run.reviewed_at,
        artifacts_count=artifacts_count,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


@router.post(
    "/projects/{project_id}/migrations",
    response_model=MigrationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate Versioned Java 21 Migration Project from COBOL IR & Rules",
)
def trigger_migration(
    project_id: uuid.UUID,
    request: Request,
    payload: MigrationTriggerRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("migration:generate")),
    db: Session = Depends(get_db),
) -> MigrationDetailResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    check_project_access(project=project, actor=actor, permission="migration:generate", db=db)

    analysis_row = db.scalar(
        select(AnalysisResult)
        .where(AnalysisResult.project_id == project_id)
        .order_by(AnalysisResult.created_at.desc())
    )
    if analysis_row is None:
        raise LegacyXError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ANALYSIS_REQUIRED",
            title="COBOL Analysis Required",
            detail="Run COBOL static analysis (POST /analysis) before generating a migration.",
        )

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    req_cfg = payload or MigrationTriggerRequest()

    max_ver = db.scalar(
        select(func.max(MigrationRun.version_number)).where(MigrationRun.project_id == project_id)
    )
    next_ver = (max_ver or 0) + 1
    version_tag = f"v{next_ver}"

    analysis_bundle = ProjectAnalysisBundle.model_validate(analysis_row.ir_payload)
    rule_rows = list(db.scalars(select(BusinessRule).where(BusinessRule.project_id == project_id)).all())
    rules: list[BusinessRuleSchema] = []
    for r in rule_rows:
        if r.rule_payload:
            rules.append(BusinessRuleSchema.model_validate(r.rule_payload))

    migration_id = uuid.uuid4()
    llm_provider = getattr(request.app.state, "llm_provider_override", None) or build_llm_provider(settings)
    compiler_override = getattr(request.app.state, "compilation_service_override", None)
    compiler = compiler_override or CompilationService(
        docker_image=settings.docker_java_image,
        timeout_seconds=settings.sandbox_timeout_seconds,
    )

    result = run_migration_pipeline(
        migration_id=migration_id,
        project_id=project.id,
        analysis_bundle=analysis_bundle,
        rules=rules,
        output_root=settings.generated_storage_dir,
        version_tag=version_tag,
        llm_provider=llm_provider,
        enable_ai_planner=req_cfg.enable_ai_planner,
        compilation_service=compiler,
        base_package=req_cfg.base_package,
    )

    run_row = MigrationRun(
        id=migration_id,
        project_id=project.id,
        analysis_result_id=analysis_row.id,
        version_number=next_ver,
        version_tag=version_tag,
        output_dir=result.generation.output_dir,
        lifecycle_state=result.report.lifecycle_state,
        validation_status=result.report.validation_status,
        compilation_status=result.report.compilation_status,
        verification_status=result.report.verification_status,
        approval_status=result.report.approval_status,
        migration_ir_payload=result.migration_ir.model_dump(mode="json"),
        plan_payload=result.plan.model_dump(mode="json"),
        validation_payload=result.validation.model_dump(mode="json"),
        compilation_payload=result.compilation.model_dump(mode="json"),
        report_payload=result.report.model_dump(mode="json"),
    )
    db.add(run_row)
    db.flush()

    for f in result.generation.files:
        db.add(
            GeneratedArtifact(
                project_id=project.id,
                migration_run_id=run_row.id,
                relative_path=f.relative_path,
                artifact_type=f.artifact_type,
                sha256=f.sha256,
                line_count=f.line_count,
                compile_status=result.compilation.status,
                approval_status=result.report.approval_status,
                provenance_map={"version_tag": version_tag},
            )
        )

    for tr in result.generation.traceability:
        db.add(
            MigrationTraceabilityRecord(
                migration_run_id=run_row.id,
                program_id=tr.program_id,
                generated_file=tr.generated_file,
                target_class=tr.target_class,
                target_method=tr.target_method,
                target_start_line=tr.target_start_line,
                target_end_line=tr.target_end_line,
                original_file=tr.original_file,
                original_start_line=tr.original_start_line,
                original_end_line=tr.original_end_line,
                ir_node_id=tr.ir_node_id,
                business_rule_ids=tr.business_rule_ids,
                transformation_method=tr.transformation_method,
                validation_status=tr.validation_status,
            )
        )

    project.status = "MIGRATED_REQUIRES_REVIEW" if result.report.requires_review else "MIGRATED_PENDING_APPROVAL"
    record_audit_event(
        db,
        event_type="MIGRATION_GENERATED",
        entity_type="migration_run",
        entity_id=str(run_row.id),
        project_id=project.id,
        migration_id=run_row.id,
        version_tag=version_tag,
        actor_id=actor.user_id,
        actor_role=actor.role,
        artifact_hashes={f.relative_path: f.sha256 for f in result.generation.files},
        payload={
            "version_tag": version_tag,
            "lifecycle_state": run_row.lifecycle_state,
            "compilation_status": run_row.compilation_status,
            "approval_status": run_row.approval_status,
            "requires_review": result.report.requires_review,
            "files_count": len(result.generation.files),
            "unsupported_count": result.report.unsupported_constructs_count,
        },
    )
    db.commit()
    db.refresh(run_row)

    return MigrationDetailResponse(
        **_to_summary(run_row, len(result.generation.files)).model_dump(),
        output_dir=run_row.output_dir,
        validation=result.validation,
        compilation=result.compilation,
        report=result.report,
    )


@router.get(
    "/projects/{project_id}/migrations",
    response_model=list[MigrationSummaryResponse],
    summary="List Project Migration Runs",
)
def list_project_migrations(
    project_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permission("migration:read")),
    db: Session = Depends(get_db),
) -> list[MigrationSummaryResponse]:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    runs = list(
        db.scalars(
            select(MigrationRun)
            .where(MigrationRun.project_id == project_id)
            .order_by(MigrationRun.version_number.desc())
        ).all()
    )[offset : offset + limit]

    summaries: list[MigrationSummaryResponse] = []
    for r in runs:
        cnt = db.scalar(select(func.count(GeneratedArtifact.id)).where(GeneratedArtifact.migration_run_id == r.id)) or 0
        summaries.append(_to_summary(r, int(cnt)))
    return summaries


@router.get(
    "/migrations/{migration_id}",
    response_model=MigrationDetailResponse,
    summary="Get Migration Run Details",
)
def get_migration_detail(
    migration_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("migration:read")),
    db: Session = Depends(get_db),
) -> MigrationDetailResponse:
    run = _require_migration(migration_id, db)
    cnt = db.scalar(select(func.count(GeneratedArtifact.id)).where(GeneratedArtifact.migration_run_id == run.id)) or 0
    return MigrationDetailResponse(
        **_to_summary(run, int(cnt)).model_dump(),
        output_dir=run.output_dir,
        validation=CodeValidationResult.model_validate(run.validation_payload),
        compilation=CompilationResult.model_validate(run.compilation_payload),
        report=MigrationReport.model_validate(run.report_payload),
    )


@router.get(
    "/migrations/{migration_id}/plan",
    response_model=MigrationPlan,
    summary="Get Migration Plan",
)
def get_migration_plan(
    migration_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("migration:read")),
    db: Session = Depends(get_db),
) -> MigrationPlan:
    run = _require_migration(migration_id, db)
    return MigrationPlan.model_validate(run.plan_payload)


@router.get(
    "/migrations/{migration_id}/artifacts",
    response_model=MigrationArtifactsListResponse,
    summary="List Generated Artifacts for a Migration Run",
)
def list_migration_artifacts(
    migration_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permission("migration:read")),
    db: Session = Depends(get_db),
) -> MigrationArtifactsListResponse:
    run = _require_migration(migration_id, db)
    rows = list(
        db.scalars(
            select(GeneratedArtifact)
            .where(GeneratedArtifact.migration_run_id == run.id)
            .order_by(GeneratedArtifact.relative_path.asc())
        ).all()
    )
    sliced = rows[offset : offset + limit]
    return MigrationArtifactsListResponse(
        migration_id=run.id,
        total=len(rows),
        limit=limit,
        offset=offset,
        items=[
            GeneratedArtifactSummary(
                id=a.id,
                relative_path=a.relative_path,
                artifact_type=a.artifact_type,
                sha256=a.sha256,
                line_count=a.line_count,
                compile_status=a.compile_status,
                approval_status=a.approval_status,
                created_at=a.created_at,
            )
            for a in sliced
        ],
    )


@router.get(
    "/migrations/{migration_id}/artifacts/{artifact_id}",
    response_model=GeneratedArtifactDetail,
    summary="Inspect Generated Java / Maven Artifact Source Content",
)
def get_migration_artifact_content(
    migration_id: uuid.UUID,
    artifact_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("migration:read")),
    db: Session = Depends(get_db),
) -> GeneratedArtifactDetail:
    run = _require_migration(migration_id, db)
    art = db.scalar(
        select(GeneratedArtifact).where(
            GeneratedArtifact.id == artifact_id,
            GeneratedArtifact.migration_run_id == run.id,
        )
    )
    if art is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ARTIFACT_NOT_FOUND",
            title="Generated Artifact Not Found",
            detail=f"Artifact '{artifact_id}' was not found in migration '{migration_id}'.",
        )
    resolved = resolve_within_root(Path(run.output_dir), art.relative_path)
    if not resolved.is_file():
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ARTIFACT_MISSING_ON_DISK",
            title="Generated Artifact Missing on Disk",
            detail=f"File '{art.relative_path}' is missing from migration output directory.",
        )
    return GeneratedArtifactDetail(
        id=art.id,
        relative_path=art.relative_path,
        artifact_type=art.artifact_type,
        sha256=art.sha256,
        line_count=art.line_count,
        compile_status=art.compile_status,
        approval_status=art.approval_status,
        created_at=art.created_at,
        content=resolved.read_text(encoding="utf-8"),
    )


@router.get(
    "/migrations/{migration_id}/traceability",
    response_model=MigrationTraceabilityResponse,
    summary="Get Bidirectional COBOL <-> Java Traceability Matrix",
)
def get_migration_traceability(
    migration_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("traceability:read")),
    db: Session = Depends(get_db),
) -> MigrationTraceabilityResponse:
    run = _require_migration(migration_id, db)
    rows = list(
        db.scalars(
            select(MigrationTraceabilityRecord)
            .where(MigrationTraceabilityRecord.migration_run_id == run.id)
            .order_by(MigrationTraceabilityRecord.target_start_line.asc())
        ).all()
    )
    items = [
        MigrationTraceabilityEntry(
            trace_id=str(r.id),
            program_id=r.program_id,
            generated_file=r.generated_file,
            target_class=r.target_class,
            target_method=r.target_method,
            target_start_line=r.target_start_line,
            target_end_line=r.target_end_line,
            original_file=r.original_file,
            original_start_line=r.original_start_line,
            original_end_line=r.original_end_line,
            ir_node_id=r.ir_node_id,
            business_rule_ids=list(r.business_rule_ids or []),
            transformation_method=r.transformation_method,
            validation_status=r.validation_status,
        )
        for r in rows
    ]
    return MigrationTraceabilityResponse(migration_id=run.id, total=len(items), items=items)


@router.get(
    "/migrations/{migration_id}/report",
    response_model=MigrationReport,
    summary="Get Structured Migration Report",
)
def get_migration_report(
    migration_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("migration:read")),
    db: Session = Depends(get_db),
) -> MigrationReport:
    run = _require_migration(migration_id, db)
    return MigrationReport.model_validate(run.report_payload)


@router.post(
    "/migrations/{migration_id}/validate",
    response_model=MigrationValidationResponse,
    summary="Re-Run Static Validation & Isolated Docker Maven Compilation",
)
def validate_migration(
    migration_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("migration:generate")),
    db: Session = Depends(get_db),
) -> MigrationValidationResponse:
    run = _require_migration(migration_id, db)
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    artifacts = list(
        db.scalars(select(GeneratedArtifact).where(GeneratedArtifact.migration_run_id == run.id)).all()
    )

    file_records: list[GeneratedFileRecord] = []
    for art in artifacts:
        resolved = resolve_within_root(Path(run.output_dir), art.relative_path)
        if resolved.is_file():
            txt = resolved.read_text(encoding="utf-8")
            file_records.append(
                GeneratedFileRecord(
                    relative_path=art.relative_path,
                    artifact_type=art.artifact_type,
                    sha256=art.sha256,
                    line_count=art.line_count,
                    content=txt,
                )
            )

    val_res = GeneratedCodeValidator().validate(file_records)
    compiler_override = getattr(request.app.state, "compilation_service_override", None)
    compiler = compiler_override or CompilationService(
        docker_image=settings.docker_java_image,
        timeout_seconds=settings.sandbox_timeout_seconds,
    )
    trace_resp = get_migration_traceability(migration_id=migration_id, actor=actor, db=db)
    if val_res.is_valid:
        comp_res = compiler.compile_project(
            project_dir=Path(run.output_dir),
            traceability=trace_resp.items,
        )
    else:
        comp_res = CompilationResult(
            status="COMPILE_FAILED",
            executed_in_sandbox=False,
            docker_image=compiler.docker_image,
            detail="Static code validation failed.",
        )

    run.validation_status = "PASSED" if val_res.is_valid else "FAILED"
    run.compilation_status = comp_res.status
    run.validation_payload = val_res.model_dump(mode="json")
    run.compilation_payload = comp_res.model_dump(mode="json")
    if comp_res.status == "COMPILED":
        run.lifecycle_state = "COMPILED"
    elif comp_res.status == "COMPILE_FAILED":
        run.lifecycle_state = "COMPILE_FAILED"
    elif val_res.is_valid:
        run.lifecycle_state = "VALIDATED"

    for art in artifacts:
        art.compile_status = comp_res.status

    record_audit_event(
        db,
        event_type="MIGRATION_VALIDATED",
        entity_type="migration_run",
        entity_id=str(run.id),
        project_id=run.project_id,
        migration_id=run.id,
        version_tag=run.version_tag,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"validation": run.validation_status, "compilation": run.compilation_status},
    )
    db.commit()
    return MigrationValidationResponse(
        migration_id=run.id,
        lifecycle_state=run.lifecycle_state,
        validation=val_res,
        compilation=comp_res,
    )


@router.post(
    "/migrations/{migration_id}/approve",
    response_model=MigrationSummaryResponse,
    summary="Explicit Human Approval for Generated Migration",
)
def approve_migration(
    migration_id: uuid.UUID,
    payload: MigrationDecisionRequest,
    actor: AuthenticatedActor = Depends(require_permission("migration:approve")),
    db: Session = Depends(get_db),
) -> MigrationSummaryResponse:
    run = _require_migration(migration_id, db)
    if run.validation_status != "PASSED":
        raise LegacyXError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="VALIDATION_FAILED",
            title="Cannot Approve Unvalidated Migration",
            detail="Static code validation must pass before human approval.",
        )

    now = datetime.now(timezone.utc)
    run.approval_status = "APPROVED"
    run.lifecycle_state = "APPROVED"
    run.reviewer = payload.reviewer.strip()
    run.review_comment = payload.comment
    run.reviewed_at = now

    report_dict = dict(run.report_payload or {})
    report_dict["approval_status"] = "APPROVED"
    report_dict["lifecycle_state"] = "APPROVED"
    run.report_payload = report_dict

    artifacts = list(
        db.scalars(select(GeneratedArtifact).where(GeneratedArtifact.migration_run_id == run.id)).all()
    )
    for art in artifacts:
        art.approval_status = "APPROVED"

    record_audit_event(
        db,
        event_type="MIGRATION_APPROVED",
        entity_type="migration_run",
        entity_id=str(run.id),
        project_id=run.project_id,
        migration_id=run.id,
        version_tag=run.version_tag,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"reviewer": run.reviewer, "comment": run.review_comment},
    )
    db.commit()
    db.refresh(run)
    return _to_summary(run, len(artifacts))


@router.post(
    "/migrations/{migration_id}/reject",
    response_model=MigrationSummaryResponse,
    summary="Reject Generated Migration",
)
def reject_migration(
    migration_id: uuid.UUID,
    payload: MigrationDecisionRequest,
    actor: AuthenticatedActor = Depends(require_permission("migration:approve")),
    db: Session = Depends(get_db),
) -> MigrationSummaryResponse:
    run = _require_migration(migration_id, db)
    now = datetime.now(timezone.utc)
    run.approval_status = "REJECTED"
    run.lifecycle_state = "REJECTED"
    run.reviewer = payload.reviewer.strip()
    run.review_comment = payload.comment
    run.reviewed_at = now

    report_dict = dict(run.report_payload or {})
    report_dict["approval_status"] = "REJECTED"
    report_dict["lifecycle_state"] = "REJECTED"
    run.report_payload = report_dict

    artifacts = list(
        db.scalars(select(GeneratedArtifact).where(GeneratedArtifact.migration_run_id == run.id)).all()
    )
    for art in artifacts:
        art.approval_status = "REJECTED"

    record_audit_event(
        db,
        event_type="MIGRATION_REJECTED",
        entity_type="migration_run",
        entity_id=str(run.id),
        project_id=run.project_id,
        migration_id=run.id,
        version_tag=run.version_tag,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"reviewer": run.reviewer, "comment": run.review_comment},
    )
    db.commit()
    db.refresh(run)
    return _to_summary(run, len(artifacts))

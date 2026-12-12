"""COBOL static analysis, IR, dependency graph, and diagnostics endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzer.orchestrator import ProjectAnalysisBundle, ProjectSourceInput, analyze_cobol_project
from app.audit.ledger import record_audit_event
from app.auth.rbac import AuthenticatedActor, check_project_access, require_permission
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.core.security import resolve_within_root
from app.db.session import get_db
from app.ingestion.format_detector import SourceFormat, decode_source_bytes
from app.models.entities import AnalysisResult, MigrationJob, Project, SourceFile
from app.schemas.analysis import (
    AnalysisDependenciesResponse,
    AnalysisDiagnosticsResponse,
    AnalysisOverviewResponse,
    AnalysisStructureResponse,
    AnalysisTriggerRequest,
    AnalysisVariablesResponse,
    ProgramVariablesGroup,
)

router = APIRouter(prefix="/projects/{project_id}/analysis", tags=["analysis"])


def _load_latest_bundle(
    project_id: uuid.UUID,
    db: Session,
) -> tuple[AnalysisResult, MigrationJob | None, ProjectAnalysisBundle]:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )

    result = db.scalar(
        select(AnalysisResult)
        .where(AnalysisResult.project_id == project_id)
        .order_by(AnalysisResult.created_at.desc())
    )
    if result is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ANALYSIS_NOT_FOUND",
            title="Analysis Not Run",
            detail=f"No COBOL analysis has been executed for project '{project_id}' yet.",
        )

    job = db.scalar(
        select(MigrationJob)
        .where(
            MigrationJob.project_id == project_id,
            MigrationJob.job_type == "COBOL_STATIC_ANALYSIS",
        )
        .order_by(MigrationJob.created_at.desc())
    )
    bundle = ProjectAnalysisBundle.model_validate(result.ir_payload)
    return result, job, bundle


@router.post(
    "",
    response_model=AnalysisOverviewResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Execute Deterministic COBOL Parsing & Semantic Analysis",
)
def trigger_project_analysis(
    project_id: uuid.UUID,
    request: Request,
    payload: AnalysisTriggerRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("analysis:run")),
    db: Session = Depends(get_db),
) -> AnalysisOverviewResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    check_project_access(project=project, actor=actor, permission="analysis:run", db=db)

    source_rows = list(
        db.scalars(
            select(SourceFile)
            .where(SourceFile.project_id == project_id)
            .order_by(SourceFile.relative_path.asc())
        ).all()
    )
    if not source_rows:
        raise LegacyXError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="NO_SOURCES_UPLOADED",
            title="No Source Files Available",
            detail="Upload COBOL source files or a ZIP archive before running analysis.",
        )

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    req_cfg = payload or AnalysisTriggerRequest()

    job = MigrationJob(
        project_id=project.id,
        job_type="COBOL_STATIC_ANALYSIS",
        status="RUNNING",
        current_stage="PARSING_AND_IR",
        progress_percent=10,
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()

    source_inputs: list[ProjectSourceInput] = []
    for row in source_rows:
        resolved = resolve_within_root(settings.upload_storage_dir, row.storage_relpath)
        text, _ = decode_source_bytes(resolved.read_bytes())
        source_inputs.append(
            ProjectSourceInput(
                relative_path=row.relative_path,
                classification=row.classification,
                is_probable_main_program=row.is_probable_main,
                source_format=SourceFormat(row.source_format),
                sha256=row.sha256,
                content=text,
            )
        )

    try:
        bundle = analyze_cobol_project(
            sources=source_inputs,
            copybook_dirs=req_cfg.copybook_dirs,
            parse_timeout_seconds=req_cfg.parse_timeout_seconds,
        )
    except Exception as exc:
        job.status = "FAILED"
        job.current_stage = "FAILED"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise

    unsupported_dump = [
        finding.model_dump()
        for sem in bundle.semantic_analyses
        for finding in sem.construct_findings
    ]
    max_complexity = max(
        (sem.cyclomatic_complexity for sem in bundle.semantic_analyses),
        default=1,
    )

    analysis_row = AnalysisResult(
        project_id=project.id,
        ir_version=bundle.report.ir_version,
        supportability_tier=bundle.report.compatibility.overall_tier,
        cyclomatic_complexity=max_complexity,
        ir_payload=bundle.model_dump(mode="json"),
        unsupported_constructs=unsupported_dump,
    )
    db.add(analysis_row)

    job.status = "COMPLETED"
    job.current_stage = "COMPLETED"
    job.progress_percent = 100
    job.completed_at = datetime.now(timezone.utc)
    job.metadata_json = {
        "parser_name": bundle.parser_name,
        "parser_version": bundle.parser_version,
        "programs_parsed": len(bundle.program_irs),
        "diagnostics_count": len(bundle.diagnostics),
    }

    project.status = "ANALYZED"
    db.flush()
    record_audit_event(
        db,
        event_type="ANALYSIS_COMPLETED",
        entity_type="analysis_result",
        entity_id=str(analysis_row.id),
        project_id=project.id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={
            "parser_name": bundle.parser_name,
            "parser_version": bundle.parser_version,
            "supportability_tier": bundle.report.compatibility.overall_tier,
            "errors": bundle.report.overview.error_count,
            "warnings": bundle.report.overview.warning_count,
        },
    )
    db.commit()
    db.refresh(analysis_row)

    return AnalysisOverviewResponse(
        project_id=project.id,
        analysis_id=analysis_row.id,
        job_id=job.id,
        status=job.status,
        parser_name=bundle.parser_name,
        parser_version=bundle.parser_version,
        ir_version=bundle.report.ir_version,
        supportability_tier=analysis_row.supportability_tier,
        created_at=analysis_row.created_at,
        report=bundle.report,
    )


@router.get(
    "",
    response_model=AnalysisOverviewResponse,
    summary="Get Latest Static Analysis Overview & Report",
)
def get_analysis_overview(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> AnalysisOverviewResponse:
    result, job, bundle = _load_latest_bundle(project_id, db)
    return AnalysisOverviewResponse(
        project_id=project_id,
        analysis_id=result.id,
        job_id=job.id if job else result.id,
        status=job.status if job else "COMPLETED",
        parser_name=bundle.parser_name,
        parser_version=bundle.parser_version,
        ir_version=result.ir_version,
        supportability_tier=result.supportability_tier,
        created_at=result.created_at,
        report=bundle.report,
    )


@router.get(
    "/structure",
    response_model=AnalysisStructureResponse,
    summary="Get Canonical IR Program Divisions, Paragraphs, and Statements",
)
def get_analysis_structure(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> AnalysisStructureResponse:
    result, _job, bundle = _load_latest_bundle(project_id, db)
    return AnalysisStructureResponse(
        project_id=project_id,
        ir_version=result.ir_version,
        programs=bundle.program_irs,
    )


@router.get(
    "/variables",
    response_model=AnalysisVariablesResponse,
    summary="Get Extracted Variables, Precision, and Usage Findings",
)
def get_analysis_variables(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> AnalysisVariablesResponse:
    _result, _job, bundle = _load_latest_bundle(project_id, db)
    groups = [
        ProgramVariablesGroup(
            program_id=sem.program_id,
            source_filename=sem.source_filename,
            supportability_tier=sem.supportability_tier,
            variables=sem.variables,
            undefined_identifiers=sem.undefined_identifiers,
            unused_variables=sem.unused_variables,
        )
        for sem in bundle.semantic_analyses
    ]
    return AnalysisVariablesResponse(project_id=project_id, programs=groups)


@router.get(
    "/dependencies",
    response_model=AnalysisDependenciesResponse,
    summary="Get Project Dependency Graph & Copybook Resolution Report",
)
def get_analysis_dependencies(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> AnalysisDependenciesResponse:
    _result, _job, bundle = _load_latest_bundle(project_id, db)
    return AnalysisDependenciesResponse(
        project_id=project_id,
        dependency_graph=bundle.dependency_graph,
        copybook_reports=bundle.copybook_reports,
    )


@router.get(
    "/diagnostics",
    response_model=AnalysisDiagnosticsResponse,
    summary="Get Parser Diagnostics & Unsupported Construct Findings",
)
def get_analysis_diagnostics(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> AnalysisDiagnosticsResponse:
    _result, _job, bundle = _load_latest_bundle(project_id, db)
    construct_findings = [
        finding
        for sem in bundle.semantic_analyses
        for finding in sem.construct_findings
    ]
    return AnalysisDiagnosticsResponse(
        project_id=project_id,
        diagnostics=bundle.diagnostics,
        construct_findings=construct_findings,
        semantic_analyses=bundle.semantic_analyses,
    )

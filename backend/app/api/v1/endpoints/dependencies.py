"""FastAPI endpoints for M6 Dependency Discovery, Adapter Execution, and Modernization Plans."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.audit.ledger import record_audit_event
from app.auth.rbac import AuthenticatedActor, check_project_access, require_permission
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.db.session import get_db
from app.dependencies.adapters_framework import AdapterExecutionOutput, GeneratedAdapterArtifact
from app.dependencies.modernizer import (
    DependencyModernizationReport,
    run_dependency_modernization,
)
from app.migration.ir import MigrationIR
from app.models.entities import (
    AnalysisResult,
    DependencyAdapterRun,
    DependencyInventory,
    DependencyModernizationPlan,
    MigrationRun,
    Project,
    SourceFile,
)
from app.schemas.dependency import (
    DependencyInventoryItemResponse,
    DependencyModernizationResponse,
    DependencyModernizeRequest,
    DependencyReviewRequest,
)

router = APIRouter(tags=["dependencies"])


def _to_plan_response(plan: DependencyModernizationPlan, db: Session) -> DependencyModernizationResponse:
    inv_rows = list(
        db.scalars(
            select(DependencyInventory)
            .where(DependencyInventory.modernization_plan_id == plan.id)
            .order_by(DependencyInventory.dependency_code)
        ).all()
    )
    adapter_rows = list(
        db.scalars(
            select(DependencyAdapterRun).where(DependencyAdapterRun.modernization_plan_id == plan.id)
        ).all()
    )
    report = DependencyModernizationReport.model_validate(plan.plan_payload)
    return DependencyModernizationResponse(
        plan_id=plan.id,
        project_id=plan.project_id,
        version_number=plan.version_number,
        output_dir=plan.output_dir,
        total_dependencies=plan.total_dependencies,
        inventories=[
            DependencyInventoryItemResponse(
                id=i.id,
                dependency_code=i.dependency_code,
                name=i.name,
                category=i.category,
                related_program=i.related_program,
                migration_feasibility=i.migration_feasibility,
                modernization_group=i.modernization_group,
                risk_level=i.risk_level,
                human_review_status=i.human_review_status,
                review_comment=i.review_comment,
                details=i.inventory_payload,
            )
            for i in inv_rows
        ],
        adapter_runs=[AdapterExecutionOutput.model_validate(a.run_payload) for a in adapter_rows],
        generated_artifacts=[GeneratedAdapterArtifact.model_validate(a) for a in report.generated_artifacts],
        report=report,
        created_at=plan.created_at,
    )


@router.post(
    "/projects/{project_id}/dependencies/modernize",
    response_model=DependencyModernizationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Discover Dependencies & Run Modernization Adapters (Copybook, File, DB2/SQL, VSAM, CICS)",
)
def run_project_dependency_modernization(
    project_id: uuid.UUID,
    request: Request,
    payload: DependencyModernizeRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("dependency:modernize")),
    db: Session = Depends(get_db),
) -> DependencyModernizationResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    check_project_access(project=project, actor=actor, permission="dependency:modernize", db=db)

    analysis_row = db.scalar(
        select(AnalysisResult)
        .where(AnalysisResult.project_id == project_id)
        .order_by(AnalysisResult.created_at.desc())
    )
    if analysis_row is None:
        raise LegacyXError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ANALYSIS_REQUIRED",
            title="Analysis Required",
            detail="Run COBOL static analysis before running dependency modernization.",
        )

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    analysis_bundle = ProjectAnalysisBundle.model_validate(analysis_row.ir_payload)
    mig_row = db.scalar(
        select(MigrationRun)
        .where(MigrationRun.project_id == project_id)
        .order_by(MigrationRun.version_number.desc())
    )
    migration_ir = MigrationIR.model_validate(mig_row.migration_ir_payload) if mig_row else None

    src_rows = list(db.scalars(select(SourceFile).where(SourceFile.project_id == project_id)).all())
    source_texts: dict[str, str] = {}
    for sf in src_rows:
        p = settings.upload_storage_dir / sf.storage_relpath
        if p.is_file():
            source_texts[sf.relative_path] = p.read_text(encoding="utf-8", errors="replace")

    next_ver = (
        db.scalar(
            select(func.max(DependencyModernizationPlan.version_number)).where(
                DependencyModernizationPlan.project_id == project_id
            )
        )
        or 0
    ) + 1
    plan_id = uuid.uuid4()
    out_dir = settings.generated_storage_dir / str(project_id) / f"dependencies-v{next_ver}"

    discovered, report = run_dependency_modernization(
        plan_id=plan_id,
        project_id=project_id,
        analysis_bundle=analysis_bundle,
        migration_ir=migration_ir,
        source_texts_by_file=source_texts,
        output_dir=out_dir,
        base_package=payload.base_package if payload else "com.legacyx.migrated",
    )

    plan_row = DependencyModernizationPlan(
        id=plan_id,
        project_id=project_id,
        analysis_result_id=analysis_row.id,
        version_number=next_ver,
        output_dir=str(out_dir),
        total_dependencies=report.total_dependencies,
        plan_payload=report.model_dump(mode="json"),
    )
    db.add(plan_row)
    db.flush()

    for dep in discovered:
        db.add(
            DependencyInventory(
                project_id=project_id,
                modernization_plan_id=plan_row.id,
                dependency_code=dep.dependency_id,
                name=dep.name,
                category=dep.category,
                related_program=dep.related_program,
                migration_feasibility=dep.migration_feasibility,
                modernization_group=dep.modernization_group,
                risk_level=dep.risk_level,
                human_review_status=(
                    "AUTO_ACCEPTED" if dep.modernization_group == "AUTOMATICALLY_MIGRATED" else "PENDING_REVIEW"
                ),
                inventory_payload=dep.model_dump(mode="json"),
            )
        )

    for arun in report.adapter_runs:
        db.add(
            DependencyAdapterRun(
                modernization_plan_id=plan_row.id,
                adapter_name=arun.adapter_name,
                dependency_code=arun.dependency_id,
                category=arun.category,
                compatible=arun.compatible,
                feasibility=arun.feasibility,
                requires_human_review=arun.requires_human_review,
                run_payload=arun.model_dump(mode="json"),
            )
        )

    record_audit_event(
        db,
        event_type="DEPENDENCY_MODERNIZATION_PLANNED",
        entity_type="dependency_modernization_plan",
        entity_id=str(plan_row.id),
        project_id=project_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={
            "version_number": next_ver,
            "total_dependencies": report.total_dependencies,
            "artifacts_count": len(report.generated_artifacts),
        },
    )
    db.commit()
    db.refresh(plan_row)
    return _to_plan_response(plan_row, db)


@router.get(
    "/projects/{project_id}/dependencies/modernization",
    response_model=list[DependencyModernizationResponse],
    summary="List Versioned Dependency Modernization Plans for a Project",
)
def list_project_dependency_modernizations(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> list[DependencyModernizationResponse]:
    rows = list(
        db.scalars(
            select(DependencyModernizationPlan)
            .where(DependencyModernizationPlan.project_id == project_id)
            .order_by(DependencyModernizationPlan.version_number.desc())
        ).all()
    )
    return [_to_plan_response(r, db) for r in rows]


@router.post(
    "/dependencies/{inventory_id}/review",
    response_model=DependencyInventoryItemResponse,
    summary="Record Human Architectural Review Decision on a Discovered Dependency",
)
def review_dependency_item(
    inventory_id: uuid.UUID,
    payload: DependencyReviewRequest,
    actor: AuthenticatedActor = Depends(require_permission("dependency:review")),
    db: Session = Depends(get_db),
) -> DependencyInventoryItemResponse:
    inv = db.get(DependencyInventory, inventory_id)
    if inv is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="DEPENDENCY_NOT_FOUND",
            title="Dependency Not Found",
            detail=f"Dependency inventory item '{inventory_id}' does not exist.",
        )

    inv.human_review_status = payload.decision
    inv.review_comment = payload.comment
    record_audit_event(
        db,
        event_type="DEPENDENCY_REVIEWED",
        entity_type="dependency_inventory",
        entity_id=str(inv.id),
        project_id=inv.project_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"reviewer": payload.reviewer, "decision": payload.decision},
    )
    db.commit()
    db.refresh(inv)
    return DependencyInventoryItemResponse(
        id=inv.id,
        dependency_code=inv.dependency_code,
        name=inv.name,
        category=inv.category,
        related_program=inv.related_program,
        migration_feasibility=inv.migration_feasibility,
        modernization_group=inv.modernization_group,
        risk_level=inv.risk_level,
        human_review_status=inv.human_review_status,
        review_comment=inv.review_comment,
        details=inv.inventory_payload,
    )

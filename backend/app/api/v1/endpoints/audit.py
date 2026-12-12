"""Enterprise Audit Timeline, Chain Verification, 15-Link Traceability & Evidence Export APIs."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.export_service import (
    build_evidence_json,
    build_evidence_zip_bundle,
    render_evidence_html,
)
from app.audit.ledger import AuditChainVerificationResult, record_audit_event, verify_audit_chain
from app.audit.traceability_service import ProjectTraceabilityReport, build_project_traceability
from app.auth.rbac import AuthenticatedActor, check_project_access, require_permission
from app.core.exceptions import LegacyXError
from app.db.session import get_db
from app.models.entities import AuditEvent, Project
from app.schemas.audit import AuditEventResponse, AuditTimelineResponse

router = APIRouter(tags=["audit"])


def _require_project(project_id: uuid.UUID, db: Session) -> Project:
    proj = db.get(Project, project_id)
    if proj is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' was not found.",
        )
    return proj


@router.get("/audit/events", response_model=AuditTimelineResponse, summary="Query Hash-Chained Audit Ledger")
def list_audit_events(
    project_id: uuid.UUID | None = Query(default=None),
    migration_id: uuid.UUID | None = Query(default=None),
    event_type: str | None = Query(default=None),
    actor_role: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    actor: AuthenticatedActor = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> AuditTimelineResponse:
    if project_id is not None:
        proj = _require_project(project_id, db)
        check_project_access(project=proj, actor=actor, permission="audit:read", db=db)

    stmt = select(AuditEvent).order_by(AuditEvent.sequence_number.desc(), AuditEvent.created_at.desc())
    if project_id is not None:
        stmt = stmt.where(AuditEvent.project_id == project_id)
    if migration_id is not None:
        stmt = stmt.where(AuditEvent.migration_id == migration_id)
    if event_type:
        stmt = stmt.where(AuditEvent.event_type == event_type.strip())
    if actor_role:
        stmt = stmt.where(AuditEvent.actor_role == actor_role.strip().upper())

    rows = list(db.scalars(stmt.limit(limit)).all())
    return AuditTimelineResponse(
        total=len(rows),
        items=[
            AuditEventResponse(
                event_id=r.id,
                sequence_number=r.sequence_number,
                project_id=r.project_id,
                actor_id=r.actor_id,
                actor_role=r.actor_role,
                migration_id=r.migration_id,
                version_tag=r.version_tag,
                event_type=r.event_type,
                entity_type=r.entity_type,
                entity_id=r.entity_id,
                outcome=r.outcome,
                correlation_id=r.correlation_id,
                artifact_hashes=r.artifact_hashes,
                payload=r.payload,
                previous_event_hash=r.previous_event_hash,
                event_hash=r.event_hash,
                created_at=r.created_at,
            )
            for r in rows
        ],
    )


@router.get("/audit/verify", response_model=AuditChainVerificationResult, summary="Verify SHA-256 Hash Chain Integrity")
def verify_ledger_integrity(
    project_id: uuid.UUID | None = Query(default=None),
    actor: AuthenticatedActor = Depends(require_permission("audit:verify")),
    db: Session = Depends(get_db),
) -> AuditChainVerificationResult:
    if project_id is not None:
        proj = _require_project(project_id, db)
        check_project_access(project=proj, actor=actor, permission="audit:verify", db=db)
    result = verify_audit_chain(db, project_id=project_id)
    record_audit_event(
        db,
        event_type="AUDIT_CHAIN_VERIFIED",
        entity_type="audit_ledger",
        entity_id=str(project_id) if project_id else "global",
        outcome="SUCCESS" if result.valid else "FAILURE",
        project_id=project_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"status": result.status, "verified_events": result.verified_events, "total_events": result.total_events},
    )
    db.commit()
    return result


@router.get(
    "/projects/{project_id}/traceability",
    response_model=ProjectTraceabilityReport,
    summary="Get End-to-End 15-Link Traceability & Completeness Report",
)
def get_project_traceability(
    project_id: uuid.UUID,
    migration_id: uuid.UUID | None = Query(default=None),
    actor: AuthenticatedActor = Depends(require_permission("traceability:read")),
    db: Session = Depends(get_db),
) -> ProjectTraceabilityReport:
    proj = _require_project(project_id, db)
    check_project_access(project=proj, actor=actor, permission="traceability:read", db=db)
    return build_project_traceability(db, project=proj, migration_id=migration_id)


@router.get(
    "/projects/{project_id}/evidence/export",
    summary="Download Audit & Verification Evidence Bundle (zip | json | html)",
)
def export_project_evidence(
    project_id: uuid.UUID,
    format: Literal["zip", "json", "html"] = Query(default="zip"),
    migration_id: uuid.UUID | None = Query(default=None),
    actor: AuthenticatedActor = Depends(require_permission("evidence:export")),
    db: Session = Depends(get_db),
):
    proj = _require_project(project_id, db)
    check_project_access(project=proj, actor=actor, permission="evidence:export", db=db)

    if format == "zip":
        zip_bytes, checksums, evidence = build_evidence_zip_bundle(db, project=proj, migration_id=migration_id)
        record_audit_event(
            db,
            event_type="ARTIFACT_EXPORTED",
            entity_type="evidence_package",
            entity_id=str(proj.id),
            project_id=proj.id,
            migration_id=migration_id,
            actor_id=actor.user_id,
            actor_role=actor.role,
            artifact_hashes=checksums,
            payload={"format": "zip", "version_tag": evidence["migration_summary"].get("version_tag")},
        )
        db.commit()
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="legacyx-evidence-{proj.id}.zip"'},
        )

    evidence = build_evidence_json(db, project=proj, migration_id=migration_id)
    record_audit_event(
        db,
        event_type="ARTIFACT_EXPORTED",
        entity_type="evidence_package",
        entity_id=str(proj.id),
        project_id=proj.id,
        migration_id=migration_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"format": format, "version_tag": evidence["migration_summary"].get("version_tag")},
    )
    db.commit()
    if format == "html":
        return Response(content=render_evidence_html(evidence), media_type="text/html; charset=utf-8")
    return evidence

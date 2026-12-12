"""Project management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.ledger import record_audit_event
from app.auth.rbac import AuthenticatedActor, check_project_access, require_permission
from app.core.exceptions import LegacyXError
from app.db.session import get_db
from app.models.entities import Project, SourceFile
from app.schemas.project import ProjectCreateRequest, ProjectResponse

router = APIRouter(prefix="/projects", tags=["projects"])


def _to_project_response(project: Project, files: list[SourceFile]) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        source_type=project.source_type,
        cobol_format=project.cobol_format,
        status=project.status,
        manifest_sha256=project.manifest_sha256,
        files_count=len(files),
        programs_count=sum(1 for f in files if f.classification == "PROGRAM"),
        copybooks_count=sum(1 for f in files if f.classification == "COPYBOOK"),
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Modernization Project",
)
def create_project(
    payload: ProjectCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("project:write")),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = Project(
        owner_id=actor.user_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        source_type="upload",
        cobol_format=payload.cobol_format,
        status="CREATED",
    )
    db.add(project)
    db.flush()

    record_audit_event(
        db,
        event_type="PROJECT_CREATED",
        entity_type="project",
        entity_id=str(project.id),
        project_id=project.id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"name": project.name, "cobol_format": project.cobol_format},
    )
    db.commit()
    db.refresh(project)
    return _to_project_response(project, [])


@router.get(
    "",
    response_model=list[ProjectResponse],
    summary="List Modernization Projects",
)
def list_projects(
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> list[ProjectResponse]:
    projects = db.scalars(select(Project).order_by(Project.created_at.desc())).all()
    results: list[ProjectResponse] = []
    for project in projects:
        if not actor.is_anonymous_fallback and actor.role == "ENGINEER" and project.owner_id is not None and project.owner_id != actor.user_id:
            continue
        files = db.scalars(select(SourceFile).where(SourceFile.project_id == project.id)).all()
        results.append(_to_project_response(project, list(files)))
    return results


@router.get(
    "/{project_id}",
    response_model=ProjectResponse,
    summary="Get Project Details",
)
def get_project(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    check_project_access(project=project, actor=actor, permission="project:read", db=db)
    files = db.scalars(select(SourceFile).where(SourceFile.project_id == project.id)).all()
    return _to_project_response(project, list(files))

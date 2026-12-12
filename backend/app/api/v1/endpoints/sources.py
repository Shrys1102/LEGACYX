"""COBOL source upload and inspection endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.ledger import record_audit_event
from app.auth.rbac import AuthenticatedActor, check_project_access, require_permission
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.core.security import resolve_within_root
from app.db.session import get_db
from app.ingestion.format_detector import decode_source_bytes
from app.ingestion.service import IncomingUploadFile, IngestionService
from app.models.entities import Project, SourceFile
from app.schemas.project import (
    SourceFileContentResponse,
    SourceFileResponse,
    SourceUploadResponse,
)

router = APIRouter(prefix="/projects/{project_id}/source", tags=["source"])


def _to_source_response(sf: SourceFile) -> SourceFileResponse:
    return SourceFileResponse(
        id=sf.id,
        project_id=sf.project_id,
        relative_path=sf.relative_path,
        classification=sf.classification,
        is_probable_main=sf.is_probable_main,
        source_format=sf.source_format,
        encoding=sf.encoding,
        size_bytes=sf.size_bytes,
        line_count=sf.line_count,
        code_lines=sf.code_lines,
        comment_lines=sf.comment_lines,
        blank_lines=sf.blank_lines,
        sha256=sf.sha256,
        is_duplicate_content=sf.is_duplicate_content,
        duplicate_of_path=sf.duplicate_of_path,
        created_at=sf.created_at,
    )


@router.post(
    "/upload",
    response_model=SourceUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload COBOL Sources or ZIP Archive",
)
async def upload_project_sources(
    project_id: uuid.UUID,
    request: Request,
    files: list[UploadFile] = File(...),
    cobol_format: str | None = Form(default=None),
    actor: AuthenticatedActor = Depends(require_permission("source:upload")),
    db: Session = Depends(get_db),
) -> SourceUploadResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    check_project_access(project=project, actor=actor, permission="source:upload", db=db)

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()

    existing_rows = db.scalars(select(SourceFile).where(SourceFile.project_id == project.id)).all()
    existing_hashes = {row.sha256: row.relative_path for row in existing_rows}
    existing_paths = {row.relative_path for row in existing_rows}

    incoming: list[IncomingUploadFile] = []
    for upload in files:
        content = await upload.read()
        incoming.append(
            IncomingUploadFile(
                filename=upload.filename or "",
                content=content,
            )
        )

    batch = IngestionService.ingest_uploads(
        project_id=project.id,
        uploads=incoming,
        upload_root=settings.upload_storage_dir,
        allowed_extensions=settings.allowed_cobol_extensions,
        max_upload_bytes=settings.max_upload_size_bytes,
        max_archive_files=settings.max_archive_files,
        requested_format=cobol_format or project.cobol_format,
        existing_hashes=existing_hashes,
        existing_paths=existing_paths,
    )

    created_rows: list[SourceFile] = []
    for item in batch.files:
        row = SourceFile(
            project_id=project.id,
            relative_path=item.relative_path,
            classification=item.classification,
            is_probable_main=item.is_probable_main_program,
            source_format=item.source_format.value,
            encoding=item.encoding,
            size_bytes=item.size_bytes,
            line_count=item.line_metrics.total_lines,
            code_lines=item.line_metrics.code_lines,
            comment_lines=item.line_metrics.comment_lines,
            blank_lines=item.line_metrics.blank_lines,
            sha256=item.sha256,
            is_duplicate_content=item.is_duplicate_content,
            duplicate_of_path=item.duplicate_of_path,
            storage_relpath=item.storage_relpath,
        )
        db.add(row)
        created_rows.append(row)

    project.manifest_sha256 = batch.manifest_sha256
    project.status = "INGESTED"
    if any(f.filename.lower().endswith(".zip") for f in incoming):
        project.source_type = "zip"

    db.flush()
    record_audit_event(
        db,
        event_type="SOURCES_INGESTED",
        entity_type="project",
        entity_id=str(project.id),
        project_id=project.id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        artifact_hashes={"manifest_sha256": batch.manifest_sha256, **{r.relative_path: r.sha256 for r in created_rows}},
        payload={
            "files_uploaded": len(created_rows),
            "programs_count": batch.programs_count,
            "copybooks_count": batch.copybooks_count,
            "manifest_sha256": batch.manifest_sha256,
        },
    )
    db.commit()
    for row in created_rows:
        db.refresh(row)

    return SourceUploadResponse(
        project_id=project.id,
        manifest_sha256=batch.manifest_sha256,
        files_uploaded=len(created_rows),
        programs_count=batch.programs_count,
        copybooks_count=batch.copybooks_count,
        duplicate_files_detected=batch.duplicate_files_detected,
        files=[_to_source_response(r) for r in created_rows],
    )


@router.get(
    "",
    response_model=list[SourceFileResponse],
    summary="List Project Source Files",
)
def list_project_sources(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> list[SourceFileResponse]:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    check_project_access(project=project, actor=actor, permission="project:read", db=db)
    rows = db.scalars(
        select(SourceFile)
        .where(SourceFile.project_id == project_id)
        .order_by(SourceFile.relative_path.asc())
    ).all()
    return [_to_source_response(r) for r in rows]


@router.get(
    "/{file_id}",
    response_model=SourceFileContentResponse,
    summary="Inspect Original Immutable COBOL Source File",
)
def get_source_file_content(
    project_id: uuid.UUID,
    file_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> SourceFileContentResponse:
    project = db.get(Project, project_id)
    if project is not None:
        check_project_access(project=project, actor=actor, permission="project:read", db=db)
    row = db.scalar(
        select(SourceFile).where(
            SourceFile.id == file_id,
            SourceFile.project_id == project_id,
        )
    )
    if row is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SOURCE_FILE_NOT_FOUND",
            title="Source File Not Found",
            detail=f"Source file '{file_id}' was not found in project '{project_id}'.",
        )

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    resolved = resolve_within_root(settings.upload_storage_dir, row.storage_relpath)
    if not resolved.is_file():
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SOURCE_FILE_MISSING_ON_DISK",
            title="Stored Source File Missing",
            detail="Source file record exists, but immutable file content is missing from storage.",
        )

    raw_bytes = resolved.read_bytes()
    text, _ = decode_source_bytes(raw_bytes)
    return SourceFileContentResponse(
        id=row.id,
        project_id=row.project_id,
        relative_path=row.relative_path,
        classification=row.classification,
        source_format=row.source_format,
        encoding=row.encoding,
        sha256=row.sha256,
        line_count=row.line_count,
        content=text,
    )

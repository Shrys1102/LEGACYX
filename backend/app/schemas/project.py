"""Pydantic schemas for project management and source file ingestion."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    cobol_format: Literal["auto", "fixed", "free"] = "auto"


class ProjectResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None = None
    source_type: str
    cobol_format: str
    status: str
    manifest_sha256: str | None = None
    files_count: int = 0
    programs_count: int = 0
    copybooks_count: int = 0
    created_at: datetime
    updated_at: datetime


class SourceFileResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    relative_path: str
    classification: str
    is_probable_main: bool
    source_format: str
    encoding: str
    size_bytes: int
    line_count: int
    code_lines: int
    comment_lines: int
    blank_lines: int
    sha256: str
    is_duplicate_content: bool
    duplicate_of_path: str | None = None
    created_at: datetime


class SourceUploadResponse(BaseModel):
    project_id: uuid.UUID
    manifest_sha256: str
    files_uploaded: int
    programs_count: int
    copybooks_count: int
    duplicate_files_detected: int
    files: list[SourceFileResponse] = Field(default_factory=list)


class SourceFileContentResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    relative_path: str
    classification: str
    source_format: str
    encoding: str
    sha256: str
    line_count: int
    content: str

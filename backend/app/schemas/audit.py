"""Pydantic schemas for M8 Audit Timeline & Chain Verification."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuditEventResponse(BaseModel):
    event_id: uuid.UUID
    sequence_number: int
    project_id: uuid.UUID | None = None
    actor_id: uuid.UUID | None = None
    actor_role: str | None = None
    migration_id: uuid.UUID | None = None
    version_tag: str | None = None
    event_type: str
    entity_type: str
    entity_id: str
    outcome: str
    correlation_id: str | None = None
    artifact_hashes: dict[str, Any] = Field(default_factory=dict)
    payload: dict[str, Any] = Field(default_factory=dict)
    previous_event_hash: str
    event_hash: str
    created_at: datetime


class AuditTimelineResponse(BaseModel):
    total: int
    items: list[AuditEventResponse] = Field(default_factory=list)

"""Shared API error and pagination schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ProblemDetail(BaseModel):
    """RFC 7807 Problem Details response model."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    error_code: str
    trace_id: str
    extensions: dict[str, Any] = Field(default_factory=dict)

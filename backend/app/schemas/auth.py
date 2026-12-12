"""Pydantic schemas for M8 Authentication, RBAC & User Management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

RoleLiteral = Literal["ADMIN", "ENGINEER", "REVIEWER", "AUDITOR"]


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=512)


class UserSummary(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserSummary
    permissions: list[str] = Field(default_factory=list)


class UserCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=256)
    role: RoleLiteral = "ENGINEER"


class UserRoleUpdateRequest(BaseModel):
    role: RoleLiteral
    is_active: bool = True


class DevBootstrapRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=256)


class AuthMeResponse(BaseModel):
    authenticated: bool
    auth_enforced: bool
    user_id: uuid.UUID | None = None
    email: str
    full_name: str
    role: str
    permissions: list[str] = Field(default_factory=list)

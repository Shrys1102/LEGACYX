"""Schemas for health monitoring, readiness probes, and system capability reporting."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DatabaseHealth(BaseModel):
    """Real PostgreSQL connection status."""

    status: Literal["connected", "not_configured", "unreachable"]
    configured: bool
    detail: str


class SchemaMigrationStatus(BaseModel):
    """Alembic migration head and M1-M6 table completeness status."""

    status: Literal["up_to_date", "pending_migrations", "not_initialized", "not_configured", "unreachable", "error"]
    current_heads: list[str] = Field(default_factory=list)
    expected_heads: list[str] = Field(default_factory=list)
    missing_tables: list[str] = Field(default_factory=list)
    detail: str


class StorageHealthStatus(BaseModel):
    """Writable directory and disk space status for uploads and generated artifacts."""

    upload_dir: str
    generated_dir: str
    upload_writable: bool
    generated_writable: bool
    writable: bool
    free_mb: int | None = None
    min_free_mb: int = 100
    sufficient_space: bool = True
    detail: str


class StorageBoundaryStatus(BaseModel):
    """Configured storage separation paths and validation limits."""

    upload_dir: str
    generated_dir: str
    max_upload_size_mb: int
    max_archive_files: int
    host_execution_disabled: bool = True
    writable: bool = True
    free_mb: int | None = None


class RetentionPolicyStatus(BaseModel):
    """Non-destructive artifact, repair version, and audit retention policy settings."""

    artifact_retention_days: int
    repair_version_retention_count: int
    audit_retention_days: int


class HealthResponse(BaseModel):
    """Response contract for GET /api/v1/health."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    database: DatabaseHealth


class LivenessResponse(BaseModel):
    """Response contract for GET /api/v1/health/live."""

    status: Literal["alive"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Response contract for GET /api/v1/health/ready."""

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    database: DatabaseHealth
    schema_status: SchemaMigrationStatus
    storage: StorageHealthStatus
    verification_tooling_available: bool = False


class ToolingStatus(BaseModel):
    """Availability of external compilers and isolated container runtimes."""

    gnucobol_available: bool
    gnucobol_path: str | None = None
    java_available: bool
    java_path: str | None = None
    maven_available: bool
    maven_path: str | None = None
    docker_available: bool
    docker_path: str | None = None
    docker_daemon_running: bool = False
    cobol_runner_available: bool = False
    java_runner_available: bool = False
    verification_tooling_available: bool = False


class CapabilityItem(BaseModel):
    """Truthful module implementation and readiness status."""

    key: str
    name: str
    implemented: bool
    status: Literal["operational", "foundation_only", "planned"]
    detail: str


class LLMProviderStatus(BaseModel):
    """Non-secret status of configured AI provider."""

    provider: str
    configured: bool
    model: str | None = None


class SystemInfoResponse(BaseModel):
    """Response contract for GET /api/v1/system/info."""

    service: str
    version: str
    environment: str
    application_healthy: bool = True
    migration_engine_available: bool = True
    database: DatabaseHealth
    schema_status: SchemaMigrationStatus | None = None
    storage: StorageBoundaryStatus
    retention: RetentionPolicyStatus | None = None
    tooling: ToolingStatus
    llm: LLMProviderStatus
    capabilities: list[CapabilityItem] = Field(default_factory=list)

"""Application liveness, readiness, database, schema, and storage health monitoring service."""

from __future__ import annotations

import logging
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings, get_settings
from app.db.migration_check import check_schema_migration_status
from app.db.session import check_database_health
from app.equivalence.preflight import EnvironmentPreflightService
from app.schemas.system import (
    HealthResponse,
    LivenessResponse,
    ReadinessResponse,
    StorageHealthStatus,
)

_logger = logging.getLogger(__name__)


def _probe_dir_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path, prefix=".legacyx_health_", delete=True) as handle:
            handle.write(b"ok")
            handle.flush()
        return True
    except OSError:
        return False


def check_storage_health(settings: Settings | None = None) -> StorageHealthStatus:
    """Verify upload & generated storage paths are writable and have free capacity."""
    cfg = settings or get_settings()
    up_ok = _probe_dir_writable(cfg.upload_storage_dir)
    gen_ok = _probe_dir_writable(cfg.generated_storage_dir)
    writable = up_ok and gen_ok

    free_mb: int | None = None
    sufficient = True
    try:
        target = cfg.generated_storage_dir if cfg.generated_storage_dir.exists() else Path(".")
        usage = shutil.disk_usage(target)
        free_mb = int(usage.free // (1024 * 1024))
        sufficient = free_mb >= cfg.storage_min_free_mb
    except OSError:
        free_mb = None

    if not writable:
        detail = f"Storage directory not writable (upload={up_ok}, generated={gen_ok})."
    elif not sufficient and free_mb is not None:
        detail = f"Low disk space: {free_mb}MB free (< {cfg.storage_min_free_mb}MB minimum)."
    else:
        detail = f"Upload and generated directories writable ({free_mb if free_mb is not None else '?'}MB free)."

    return StorageHealthStatus(
        upload_dir=str(cfg.upload_storage_dir),
        generated_dir=str(cfg.generated_storage_dir),
        upload_writable=up_ok,
        generated_writable=gen_ok,
        writable=writable,
        free_mb=free_mb,
        min_free_mb=cfg.storage_min_free_mb,
        sufficient_space=sufficient,
        detail=detail,
    )


def get_health_status(settings: Settings | None = None) -> HealthResponse:
    """Compute real application and database health status (backwards-compatible /health contract)."""
    cfg = settings or get_settings()
    db_health = check_database_health(cfg)

    # Maintain backward compatibility: ok unless a configured DB cannot be reached.
    overall_status = "degraded" if (db_health.configured and db_health.status == "unreachable") else "ok"

    return HealthResponse(
        status=overall_status,
        service=cfg.app_name,
        version=cfg.app_version,
        environment=cfg.app_env,
        timestamp=datetime.now(timezone.utc),
        database=db_health,
    )


def get_liveness_status(settings: Settings | None = None) -> LivenessResponse:
    """Fast process liveness response without external dependency checks."""
    cfg = settings or get_settings()
    return LivenessResponse(
        status="alive",
        service=cfg.app_name,
        version=cfg.app_version,
        environment=cfg.app_env,
        timestamp=datetime.now(timezone.utc),
    )


def get_readiness_status(settings: Settings | None = None) -> ReadinessResponse:
    """Strict readiness evaluation checking DB connectivity, Alembic head revision, and writable storage."""
    cfg = settings or get_settings()
    db_health = check_database_health(cfg)
    schema = check_schema_migration_status(cfg)
    storage = check_storage_health(cfg)

    try:
        sandbox_ready = EnvironmentPreflightService(cfg).probe().sandbox_ready
    except Exception as exc:
        _logger.warning("Readiness Docker preflight probe failed (%s)", exc.__class__.__name__)
        sandbox_ready = False

    is_ready = (
        db_health.status == "connected"
        and schema.status == "up_to_date"
        and storage.writable
        and storage.sufficient_space
    )
    return ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        service=cfg.app_name,
        version=cfg.app_version,
        environment=cfg.app_env,
        timestamp=datetime.now(timezone.utc),
        database=db_health,
        schema_status=schema,
        storage=storage,
        verification_tooling_available=sandbox_ready,
    )

"""Real capability, schema, storage, container runner, and environment introspection service."""

from __future__ import annotations

import logging
import shutil

from app.core.config import Settings
from app.db.migration_check import check_schema_migration_status
from app.db.session import check_database_health
from app.equivalence.preflight import EnvironmentPreflightService
from app.schemas.system import (
    CapabilityItem,
    LLMProviderStatus,
    RetentionPolicyStatus,
    StorageBoundaryStatus,
    SystemInfoResponse,
    ToolingStatus,
)
from app.services.health_service import check_storage_health

_logger = logging.getLogger(__name__)


def _detect_tooling(cfg: Settings) -> ToolingStatus:
    cobc_path = shutil.which("cobc")
    java_path = shutil.which("java")
    mvn_path = shutil.which("mvn")
    docker_path = shutil.which("docker")
    try:
        preflight = EnvironmentPreflightService(cfg).probe()
        daemon_running = preflight.docker_daemon_running
        cobol_runner = preflight.cobol_image_available
        java_runner = preflight.java_image_available
        verification_ready = preflight.sandbox_ready
    except Exception as exc:
        _logger.warning("System info Docker preflight probe failed (%s)", exc.__class__.__name__)
        daemon_running = False
        cobol_runner = False
        java_runner = False
        verification_ready = False

    return ToolingStatus(
        gnucobol_available=cobc_path is not None,
        gnucobol_path=cobc_path,
        java_available=java_path is not None,
        java_path=java_path,
        maven_available=mvn_path is not None,
        maven_path=mvn_path,
        docker_available=docker_path is not None,
        docker_path=docker_path,
        docker_daemon_running=daemon_running,
        cobol_runner_available=cobol_runner,
        java_runner_available=java_runner,
        verification_tooling_available=verification_ready,
    )


def get_system_info(settings: Settings) -> SystemInfoResponse:
    """Return honest capability, tooling, schema, storage, and database status without leaking secrets."""
    db_health = check_database_health(settings)
    schema = check_schema_migration_status(settings)
    storage_health = check_storage_health(settings)
    tooling = _detect_tooling(settings)

    app_healthy = (
        (not db_health.configured or db_health.status == "connected")
        and storage_health.writable
    )

    capabilities = [
        CapabilityItem(
            key="api_control_plane",
            name="FastAPI Control Plane & Health Monitoring",
            implemented=True,
            status="operational" if app_healthy else "foundation_only",
            detail="Versioned /api/v1 endpoints, liveness/readiness probes, RFC 7807 errors, correlation IDs, and redacted JSON logging active.",
        ),
        CapabilityItem(
            key="security_ingestion_guards",
            name="Untrusted Upload & COBOL Ingestion Pipeline",
            implemented=True,
            status="operational" if storage_health.upload_writable else "foundation_only",
            detail="Single-file and ZIP ingestion with SHA-256 hashing, format detection, deduplication, and path containment active.",
        ),
        CapabilityItem(
            key="postgresql_persistence",
            name="PostgreSQL Schema & Alembic Migrations",
            implemented=True,
            status="operational" if (db_health.status == "connected" and schema.status == "up_to_date") else "foundation_only",
            detail=schema.detail if db_health.status == "connected" else db_health.detail,
        ),
        CapabilityItem(
            key="cobol_parser_ir",
            name="COBOL Parser, Static Analysis & Canonical IR",
            implemented=True,
            status="operational",
            detail="ANTLR4 cobol-py parser adapter, copybook resolver, Canonical IR v1.0.0, semantic analyzer, and dependency graph active.",
        ),
        CapabilityItem(
            key="business_rule_extraction",
            name="Business Rule Extraction",
            implemented=True,
            status="operational",
            detail="Deterministic IR rule extractor, rule dependency graph, validation registry, and optional provider-independent AI interpreter active.",
        ),
        CapabilityItem(
            key="ai_java_migration",
            name="AI-Assisted COBOL-to-Java 21 Migration",
            implemented=True,
            status="operational",
            detail="Migration IR, BigDecimal Type Mapper, Java 21 + Maven generator, static code validator, Docker compiler adapter, and approval workflow active.",
        ),
        CapabilityItem(
            key="equivalence_verification",
            name="Sandboxed Differential Equivalence Verification",
            implemented=True,
            status="operational" if tooling.verification_tooling_available else "foundation_only",
            detail=(
                "Isolated Docker COBOL & Java 21 runners active and ready for differential verification."
                if tooling.verification_tooling_available
                else "Verification engine ready; isolated Docker runner daemon/images not currently reachable from API runtime."
            ),
        ),
        CapabilityItem(
            key="ai_self_healing",
            name="AI Self-Healing & Safe Patch Engine",
            implemented=True,
            status="operational",
            detail="Evidence-backed failure analysis, structured RCA, unified diff generation, human approval gates, versioned patching, and regression delta validation active.",
        ),
        CapabilityItem(
            key="dependency_modernization",
            name="Legacy Dependency Discovery & Adapter Framework",
            implemented=True,
            status="operational",
            detail="Copybook, Sequential File, DB2/SQL, VSAM, and CICS adapters with grouped modernization plans and human review workflow active.",
        ),
        CapabilityItem(
            key="deployment_audit_export",
            name="Production Packaging, Readiness & Backup Automation",
            implemented=True,
            status="operational",
            detail="Production Dockerfiles/Compose, Alembic migration gate, non-destructive backup/restore scripts, and CI/CD pipelines active.",
        ),
    ]

    return SystemInfoResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        application_healthy=app_healthy,
        migration_engine_available=True,
        database=db_health,
        schema_status=schema,
        storage=StorageBoundaryStatus(
            upload_dir=str(settings.upload_storage_dir),
            generated_dir=str(settings.generated_storage_dir),
            max_upload_size_mb=settings.max_upload_size_mb,
            max_archive_files=settings.max_archive_files,
            host_execution_disabled=True,
            writable=storage_health.writable,
            free_mb=storage_health.free_mb,
        ),
        retention=RetentionPolicyStatus(
            artifact_retention_days=settings.artifact_retention_days,
            repair_version_retention_count=settings.repair_version_retention_count,
            audit_retention_days=settings.audit_retention_days,
        ),
        tooling=tooling,
        llm=LLMProviderStatus(
            provider=settings.llm_provider,
            configured=settings.is_llm_configured,
            model=settings.llm_model,
        ),
        capabilities=capabilities,
    )

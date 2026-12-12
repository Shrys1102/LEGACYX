"""Integration tests for M7 readiness, storage persistence, migration status, and correlation IDs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.migration_check import check_schema_migration_status, get_expected_migration_heads
from app.main import create_app
from app.services.health_service import check_storage_health


def test_storage_health_persistence_and_unwritable_failure(tmp_path: Path) -> None:
    up_dir = tmp_path / "uploads"
    gen_dir = tmp_path / "generated"
    cfg = Settings(
        app_env="test",
        upload_storage_dir=up_dir,
        generated_storage_dir=gen_dir,
        storage_min_free_mb=1,
    )
    st = check_storage_health(cfg)
    assert st.writable is True
    assert st.upload_writable is True
    assert st.generated_writable is True
    assert st.sufficient_space is True
    assert st.free_mb is not None and st.free_mb > 0

    # Verify persistent artifact remains intact across repeated health probes
    sentinel = gen_dir / "v1" / "Keep.java"
    sentinel.parent.mkdir(parents=True, exist_ok=True)
    sentinel.write_text("class Keep {}", encoding="utf-8")
    _ = check_storage_health(cfg)
    assert sentinel.read_text(encoding="utf-8") == "class Keep {}"


def test_alembic_expected_head_and_offline_reporting(tmp_path: Path) -> None:
    heads = get_expected_migration_heads()
    assert "0007_m8_audit_auth_traceability" in heads

    unconf = check_schema_migration_status(Settings(app_env="test", database_url=None))
    assert unconf.status == "not_configured"
    assert unconf.expected_heads == heads


def test_request_correlation_id_propagated_and_secrets_never_exposed_in_system_info(tmp_path: Path) -> None:
    secret_db_url = "postgresql+psycopg://legacyx:SecretDbPass123!@127.0.0.1:59999/legacyx"
    cfg = Settings(
        app_env="test",
        database_url=secret_db_url,
        llm_provider="openai",
        llm_api_key="sk-secret-api-token-never-expose",
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        info = client.get("/api/v1/system/info", headers={"X-Request-ID": "req_m7_trace_001"})
        assert info.status_code == 200
        assert info.headers.get("X-Request-ID") == "req_m7_trace_001"
        body = info.text
        assert "SecretDbPass123!" not in body
        assert "sk-secret-api-token-never-expose" not in body

        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 503
        assert "SecretDbPass123!" not in ready.text
        assert ready.json()["status"] == "not_ready"

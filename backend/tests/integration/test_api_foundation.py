"""Integration tests for FastAPI startup, health, system info, and CORS."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint_reports_honest_unconfigured_db(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert "X-Request-ID" in resp.headers

    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "LEGACYX"
    assert data["environment"] == "test"
    assert data["database"]["configured"] is False
    assert data["database"]["status"] == "not_configured"


def test_liveness_and_readiness_probes_report_honest_dependencies(client: TestClient) -> None:
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"

    # Without PostgreSQL configured, readiness MUST return 503 rather than falsely reporting ready
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 503
    rdata = ready.json()
    assert rdata["status"] == "not_ready"
    assert rdata["database"]["status"] == "not_configured"
    assert rdata["storage"]["writable"] is True


def test_system_info_reports_capabilities_without_faking_future_modules(client: TestClient) -> None:
    resp = client.get("/api/v1/system/info")
    assert resp.status_code == 200

    data = resp.json()
    assert data["storage"]["host_execution_disabled"] is True
    assert data["storage"]["writable"] is True
    assert data["llm"]["configured"] is False
    assert data["llm"]["provider"] == "none"
    assert data["migration_engine_available"] is True
    assert data["schema_status"]["expected_heads"]
    assert data["retention"]["repair_version_retention_count"] == 0

    caps = {item["key"]: item for item in data["capabilities"]}
    assert caps["api_control_plane"]["implemented"] is True
    assert caps["api_control_plane"]["status"] == "operational"
    assert caps["security_ingestion_guards"]["implemented"] is True
    assert caps["security_ingestion_guards"]["status"] == "operational"
    assert caps["cobol_parser_ir"]["implemented"] is True
    assert caps["cobol_parser_ir"]["status"] == "operational"
    assert caps["business_rule_extraction"]["implemented"] is True
    assert caps["business_rule_extraction"]["status"] == "operational"
    assert caps["ai_java_migration"]["implemented"] is True
    assert caps["ai_java_migration"]["status"] == "operational"
    assert caps["equivalence_verification"]["implemented"] is True
    assert caps["deployment_audit_export"]["implemented"] is True
    assert caps["deployment_audit_export"]["status"] == "operational"


def test_cors_allows_configured_origin_and_blocks_unknown(client: TestClient) -> None:
    allowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    blocked = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in blocked.headers

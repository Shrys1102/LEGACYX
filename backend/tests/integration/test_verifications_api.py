"""Integration tests for M5 Verification API Endpoints, Reports, Failure Diagnosis, and Regression History."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.equivalence.preflight import EnvironmentCapabilityReport, ToolProbeResult
from app.equivalence.runners import CobolExecutionAdapter, CommandOutput, JavaExecutionAdapter
from app.main import create_app
from app.migration.compiler import CommandOutput as CompileCommandOutput, CompilationService
from app.models.entities import AuditEvent, VerificationRun


def _make_mock_preflight(sandbox_ready: bool) -> EnvironmentCapabilityReport:
    ok = ToolProbeResult(tool="mock", available=sandbox_ready, detail="test")
    return EnvironmentCapabilityReport(
        overall_status="TOOLING_AVAILABLE" if sandbox_ready else "TOOLING_UNAVAILABLE",
        sandbox_ready=sandbox_ready,
        os_platform="test-os",
        java=ok,
        javac=ok,
        maven=ok,
        gnucobol=ok,
        docker=ok,
        docker_daemon_running=sandbox_ready,
        python=ok,
        missing_tools=[] if sandbox_ready else ["docker", "cobc", "java", "mvn"],
    )


def _setup_client(tmp_path: Path, *, mode: str = "fail_once") -> tuple[TestClient, sessionmaker, dict[str, int]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    settings = Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
        allowed_cobol_extensions=[".cbl", ".cob", ".cobol", ".cpy"],
    )
    app = create_app(settings)
    app.state.compilation_service_override = CompilationService(
        docker_path_override="mock-docker",
        runner=lambda cmd, t: CompileCommandOutput(exit_code=0, stdout="BUILD SUCCESS", stderr=""),
    )

    state_counter = {"java_calls": 0, "cobol_calls": 0}

    if mode == "unavailable":
        app.state.preflight_report_override = _make_mock_preflight(False)
        app.state.cobol_runner_override = CobolExecutionAdapter(docker_path_override="")
        app.state.java_runner_override = JavaExecutionAdapter(docker_path_override="")
    else:
        app.state.preflight_report_override = _make_mock_preflight(True)

        def _cobol_mock(cmd: list[str], timeout: int, stdin_data: str | None) -> CommandOutput:
            state_counter["cobol_calls"] += 1
            return CommandOutput(
                exit_code=0,
                stdout="cobc (GnuCOBOL) 3.1.2\n===LEGACYX_COMPILE_END===\nGROSS-PAY=0001000.00\n",
                stderr="",
            )

        def _java_mock(cmd: list[str], timeout: int, stdin_data: str | None) -> CommandOutput:
            state_counter["java_calls"] += 1
            # On initial run inject deliberate 0.01 rounding discrepancy on 1st call; pass on subsequent calls
            val = "1000.01" if (mode == "fail_once" and state_counter["java_calls"] == 1) else "1000.00"
            return CommandOutput(
                exit_code=0,
                stdout=f"OpenJDK 21.0.5\n===LEGACYX_COMPILE_END===\nGROSS-PAY={val}\n",
                stderr="",
            )

        app.state.cobol_runner_override = CobolExecutionAdapter(runner=_cobol_mock, docker_path_override="mock-docker")
        app.state.java_runner_override = JavaExecutionAdapter(runner=_java_mock, docker_path_override="mock-docker")

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), SessionLocal, state_counter


def _create_migrated_project(client: TestClient) -> tuple[str, str]:
    proj_id = client.post("/api/v1/projects", json={"name": "m5-verify-proj"}).json()["id"]
    cobol_src = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. PAYM5.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01  EMP-HOURS-WORKED PIC 9(3)V99 VALUE 40.00.\n"
        "       01  EMP-HOURLY-RATE  PIC 9(3)V99 VALUE 25.00.\n"
        "       01  EMP-GROSS-PAY    PIC 9(7)V99 VALUE ZERO.\n"
        "       PROCEDURE DIVISION.\n"
        "       1000-MAIN.\n"
        "           IF EMP-HOURS-WORKED > 40.00\n"
        "               COMPUTE EMP-GROSS-PAY ROUNDED = EMP-HOURS-WORKED * EMP-HOURLY-RATE * 1.50\n"
        "           ELSE\n"
        "               COMPUTE EMP-GROSS-PAY ROUNDED = EMP-HOURS-WORKED * EMP-HOURLY-RATE\n"
        "           END-IF\n"
        '           DISPLAY "GROSS-PAY=" EMP-GROSS-PAY\n'
        "           STOP RUN.\n"
    )
    up = client.post(
        f"/api/v1/projects/{proj_id}/source/upload",
        files=[("files", ("PAYM5.cbl", cobol_src.encode("utf-8"), "text/plain"))],
    )
    assert up.status_code == 201
    assert client.post(f"/api/v1/projects/{proj_id}/analysis").status_code == 201
    assert client.post(f"/api/v1/projects/{proj_id}/rules/extract", json={"enable_ai": False}).status_code == 201
    mig = client.post(f"/api/v1/projects/{proj_id}/migrations", json={"enable_ai_planner": False})
    assert mig.status_code == 201
    return proj_id, mig.json()["migration_id"]


def test_verification_api_mocked_execution_failure_diagnosis_and_regression_history(tmp_path: Path) -> None:
    client, SessionLocal, _ = _setup_client(tmp_path, mode="fail_once")
    with client:
        _, mig_id = _create_migrated_project(client)

        pre = client.get("/api/v1/verifications/preflight")
        assert pre.status_code == 200

        # Run v1 (with 1 intentional Decimal mismatch on test 1)
        v1_resp = client.post(f"/api/v1/migrations/{mig_id}/verification", json={})
        assert v1_resp.status_code == 201
        v1 = v1_resp.json()
        v1_id = v1["verification_id"]
        assert v1["version_number"] == 1
        assert v1["verdict"] == "FAILED_EQUIVALENCE"
        assert v1["failed_cases"] == 1
        assert v1["total_cases"] >= 5

        tests = client.get(f"/api/v1/verifications/{v1_id}/tests?outcome=NOT_EQUIVALENT").json()
        assert tests["total"] == 1

        comps = client.get(f"/api/v1/verifications/{v1_id}/comparisons?outcome=NOT_EQUIVALENT").json()
        assert comps["total"] == 1
        assert "DECIMAL_ROUNDING_MISMATCH" in comps["items"][0]["mismatch_categories"]

        failures = client.get(f"/api/v1/verifications/{v1_id}/failures").json()
        assert failures["total"] == 1
        assert failures["items"][0]["is_hypothesis"] is True
        assert failures["items"][0]["auto_applied"] is False

        rep = client.get(f"/api/v1/verifications/{v1_id}/report").json()
        assert rep["claim_scope"] == "NOT_EQUIVALENT"
        assert rep["failed_cases"] == 1

        # Regression rerun -> v2 passes cleanly while keeping v1 immutable
        v2_resp = client.post(f"/api/v1/verifications/{v1_id}/rerun", json={"only_failed_and_boundary": False})
        assert v2_resp.status_code == 201
        v2 = v2_resp.json()
        assert v2["version_number"] == 2
        assert v2["failed_cases"] == 0
        assert v2["verdict"] in ("VERIFIED_EQUIVALENT", "PASSED_WITH_COVERAGE_GAPS")

        hist = client.get(f"/api/v1/migrations/{mig_id}/verification").json()
        assert [r["version_number"] for r in hist["runs"]] == [2, 1]

        with SessionLocal() as db:
            runs = list(db.scalars(select(VerificationRun)).all())
            assert len(runs) == 2
            events = list(db.scalars(select(AuditEvent).where(AuditEvent.event_type == "VERIFICATION_EXECUTED")).all())
            assert len(events) == 2


def test_verification_api_honest_tooling_unavailable_never_fakes_equivalence(tmp_path: Path) -> None:
    client, _, _ = _setup_client(tmp_path, mode="unavailable")
    with client:
        _, mig_id = _create_migrated_project(client)
        resp = client.post(f"/api/v1/migrations/{mig_id}/verification", json={})
        assert resp.status_code == 201
        data = resp.json()
        assert data["run_status"] == "TOOLING_UNAVAILABLE"
        assert data["verdict"] == "TOOLING_UNAVAILABLE"
        assert data["claim_scope"] == "TOOLING_UNAVAILABLE"
        assert data["cases_executed"] == 0
        assert data["passed_cases"] == 0
        assert data["match_percentage"] is None

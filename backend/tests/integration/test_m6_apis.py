"""Integration tests for M6 Self-Healing Repair Lifecycle and Dependency Modernization APIs."""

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
from app.migration.compiler import CommandOutput as CompileOut, CompilationService
from app.models.entities import AuditEvent, MigrationRun


def _make_client(tmp_path: Path) -> tuple[TestClient, sessionmaker, dict[str, int]]:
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
        runner=lambda cmd, t: CompileOut(exit_code=0, stdout="BUILD SUCCESS", stderr=""),
    )
    ok_probe = ToolProbeResult(tool="mock", available=True, detail="mock")
    app.state.preflight_report_override = EnvironmentCapabilityReport(
        overall_status="TOOLING_AVAILABLE",
        sandbox_ready=True,
        os_platform="test-os",
        java=ok_probe,
        javac=ok_probe,
        maven=ok_probe,
        gnucobol=ok_probe,
        docker=ok_probe,
        docker_daemon_running=True,
        python=ok_probe,
    )

    state = {"calls": 0}

    def _cobol_mock(cmd: list[str], timeout: int, stdin: str | None) -> CommandOutput:
        return CommandOutput(exit_code=0, stdout="cobc 3.1\n===LEGACYX_COMPILE_END===\nPAY=100.00\n", stderr="")

    def _java_mock(cmd: list[str], timeout: int, stdin: str | None) -> CommandOutput:
        # Look at container src mount to detect whether v2 (patched) is running!
        src_mount = next((x for x in cmd if ":/work/src:ro" in x), "")
        src_dir_str = src_mount.split(":/work/src:ro")[0]
        is_patched = "v2" in src_dir_str
        # In M5 initial run (v1), force a 0.01 rounding mismatch on the first test; in v2 after repair, return 100.00!
        state["calls"] += 1
        if not is_patched and state["calls"] == 1:
            return CommandOutput(exit_code=0, stdout="JDK21\n===LEGACYX_COMPILE_END===\nPAY=100.01\n", stderr="")
        return CommandOutput(exit_code=0, stdout="JDK21\n===LEGACYX_COMPILE_END===\nPAY=100.00\n", stderr="")

    app.state.cobol_runner_override = CobolExecutionAdapter(runner=_cobol_mock, docker_path_override="mock-docker")
    app.state.java_runner_override = JavaExecutionAdapter(runner=_java_mock, docker_path_override="mock-docker")

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), SessionLocal, state


def test_full_m6_self_healing_lifecycle_and_dependency_modernization_api(tmp_path: Path) -> None:
    client, SessionLocal, _ = _make_client(tmp_path)
    with client:
        proj_id = client.post("/api/v1/projects", json={"name": "m6-e2e"}).json()["id"]
        cobol_src = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. PAYM6.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01  WS-HOURS PIC 9(3)V99 VALUE 40.00.\n"
            "       01  WS-RATE  PIC 9(3)V99 VALUE 2.50.\n"
            "       01  WS-PAY   PIC 9(7)V99 VALUE ZERO.\n"
            "       PROCEDURE DIVISION.\n"
            "       1000-MAIN.\n"
            "           COMPUTE WS-PAY = WS-HOURS * WS-RATE\n"
            '           DISPLAY "PAY=" WS-PAY\n'
            "           EXEC SQL SELECT 1 INTO :WS-RATE FROM DUAL END-EXEC\n"
            "           STOP RUN.\n"
        )
        assert client.post(
            f"/api/v1/projects/{proj_id}/source/upload",
            files=[("files", ("PAYM6.cbl", cobol_src.encode("utf-8"), "text/plain"))],
        ).status_code == 201
        assert client.post(f"/api/v1/projects/{proj_id}/analysis").status_code == 201
        assert client.post(f"/api/v1/projects/{proj_id}/rules/extract", json={"enable_ai": False}).status_code == 201
        mig_v1 = client.post(f"/api/v1/projects/{proj_id}/migrations", json={"enable_ai_planner": False}).json()
        mig_v1_id = mig_v1["migration_id"]

        # 1. Dependency modernization endpoint (Part B)
        dep_res = client.post(f"/api/v1/projects/{proj_id}/dependencies/modernize", json={})
        assert dep_res.status_code == 201
        dep_data = dep_res.json()
        assert dep_data["total_dependencies"] >= 1
        sql_inv = next(i for i in dep_data["inventories"] if i["category"] == "DB2_SQL")
        rev = client.post(
            f"/api/v1/dependencies/{sql_inv['id']}/review",
            json={"decision": "ACCEPTED", "reviewer": "principal-arch", "comment": "Map to PostgreSQL repo"},
        )
        assert rev.status_code == 200
        assert rev.json()["human_review_status"] == "ACCEPTED"

        # 2. M5 Verification finds the intentional bug
        ver1 = client.post(f"/api/v1/migrations/{mig_v1_id}/verification", json={}).json()
        assert ver1["verdict"] == "FAILED_EQUIVALENCE"
        ver1_id = ver1["verification_id"]

        # 3. M6 Failure Analysis + RCA Diagnose
        diags = client.post(f"/api/v1/verifications/{ver1_id}/diagnose", json={"enable_ai_rca": False}).json()
        assert len(diags) >= 1
        diag_id = diags[0]["diagnosis_id"]
        assert diags[0]["failure_category"] == "ROUNDING_MISMATCH"

        # 4. Propose Unified Diff Fix (without modifying v1)
        prop = client.post(
            f"/api/v1/diagnoses/{diag_id}/propose-fix",
            json={"max_attempts": 2},
        ).json()
        repair_id = prop["repair_id"]
        assert prop["status"] == "PATCH_PROPOSED"
        assert prop["patches"][0]["patch_applicable"] is True
        assert prop["patches"][0]["static_validation_passed"] is True

        # Guard: cannot apply prior to explicit human approval
        blocked_apply = client.post(f"/api/v1/repairs/{repair_id}/apply")
        assert blocked_apply.status_code == 409

        # 5. Approve -> Apply (creates immutable v2) -> Validate Regression
        approved = client.post(
            f"/api/v1/repairs/{repair_id}/approve",
            json={"reviewer": "lead-eng", "comment": "Looks clean"},
        ).json()
        assert approved["status"] == "APPROVED"

        applied = client.post(f"/api/v1/repairs/{repair_id}/apply").json()
        assert applied["status"] == "PATCH_APPLIED"
        assert applied["applied_migration_run_id"] != mig_v1_id

        validated = client.post(f"/api/v1/repairs/{repair_id}/validate").json()
        assert validated["status"] == "REGRESSION_PASSED"
        assert validated["regressions"][0]["correction_verified"] is True

        # 6. Rollback preserves version history cleanly
        rb = client.post(
            f"/api/v1/repairs/{repair_id}/rollback",
            json={"reviewer": "lead-eng", "comment": "Testing rollback state"},
        ).json()
        assert rb["status"] == "ROLLED_BACK"

        with SessionLocal() as db:
            migs = list(db.scalars(select(MigrationRun)).all())
            assert len(migs) == 2
            events = list(db.scalars(select(AuditEvent)).all())
            ev_types = {e.event_type for e in events}
            assert {
                "DEPENDENCY_MODERNIZATION_PLANNED",
                "DEPENDENCY_REVIEWED",
                "REPAIR_DIAGNOSIS_COMPLETED",
                "REPAIR_PATCH_PROPOSED",
                "REPAIR_APPROVED",
                "REPAIR_PATCH_APPLIED",
                "REPAIR_REGRESSION_VALIDATED",
                "REPAIR_ROLLED_BACK",
            }.issubset(ev_types)

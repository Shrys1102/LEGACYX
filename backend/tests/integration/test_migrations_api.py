"""Integration tests for all M4 Migration FastAPI endpoints and approval workflow."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.migration.compiler import CommandOutput, CompilationService
from app.models.entities import AuditEvent


def _make_client(tmp_path: Path, compile_exit_code: int = 0) -> tuple[TestClient, sessionmaker]:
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
        runner=lambda cmd, t: CommandOutput(exit_code=compile_exit_code, stdout="BUILD SUCCESS", stderr=""),
    )

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), SessionLocal


def test_full_migration_api_versioning_traceability_and_approval_flow(tmp_path: Path) -> None:
    client, SessionLocal = _make_client(tmp_path)
    with client:
        proj_id = client.post("/api/v1/projects", json={"name": "m4-payroll"}).json()["id"]
        cobol_src = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. PAYAPI.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01  WS-SALARY PIC 9(6)V99 VALUE 5000.00.\n"
            "       01  WS-TAX    PIC 9(6)V99 VALUE ZERO.\n"
            "       PROCEDURE DIVISION.\n"
            "       1000-MAIN.\n"
            "           COMPUTE WS-TAX ROUNDED = WS-SALARY * 0.18\n"
            "           DISPLAY \"TAX=\" WS-TAX\n"
            "           STOP RUN.\n"
        )
        assert (
            client.post(
                f"/api/v1/projects/{proj_id}/source/upload",
                files=[("files", ("PAYAPI.cbl", cobol_src.encode(), "text/plain"))],
            ).status_code
            == 201
        )
        assert client.post(f"/api/v1/projects/{proj_id}/analysis", json={}).status_code == 201
        assert client.post(f"/api/v1/projects/{proj_id}/rules/extract", json={"enable_ai_interpretation": False}).status_code == 201

        # 1. Generate v1 migration
        m1 = client.post(f"/api/v1/projects/{proj_id}/migrations", json={"enable_ai_planner": False})
        assert m1.status_code == 201
        m1_data = m1.json()
        m1_id = m1_data["migration_id"]
        assert m1_data["version_tag"] == "v1"
        assert m1_data["compilation_status"] == "COMPILED"
        assert m1_data["approval_status"] == "PENDING_APPROVAL"
        assert m1_data["verification_status"] == "NOT_VERIFIED_M5_PENDING"

        # 2. Generate v2 migration — v1 directory is preserved, not overwritten
        m2 = client.post(f"/api/v1/projects/{proj_id}/migrations", json={"enable_ai_planner": False})
        assert m2.status_code == 201
        assert m2.json()["version_tag"] == "v2"
        assert Path(m1_data["output_dir"]).exists()
        assert Path(m2.json()["output_dir"]).exists()

        # 3. List & inspect detail, plan, artifacts, traceability, report
        listed = client.get(f"/api/v1/projects/{proj_id}/migrations")
        assert listed.status_code == 200
        assert len(listed.json()) == 2

        assert client.get(f"/api/v1/migrations/{m1_id}").status_code == 200
        plan = client.get(f"/api/v1/migrations/{m1_id}/plan")
        assert plan.status_code == 200
        assert plan.json()["units"][0]["target_service_class"] == "PayapiService"

        arts = client.get(f"/api/v1/migrations/{m1_id}/artifacts")
        assert arts.status_code == 200
        svc_art = next(a for a in arts.json()["items"] if a["artifact_type"] == "JAVA_SERVICE")
        art_detail = client.get(f"/api/v1/migrations/{m1_id}/artifacts/{svc_art['id']}")
        assert art_detail.status_code == 200
        assert "public class PayapiService" in art_detail.json()["content"]

        trace = client.get(f"/api/v1/migrations/{m1_id}/traceability")
        assert trace.status_code == 200
        assert trace.json()["total"] >= 3

        rep = client.get(f"/api/v1/migrations/{m1_id}/report")
        assert rep.status_code == 200
        assert rep.json()["validation_status"] == "PASSED"

        # 4. Re-validate & approve v1, reject v2
        assert client.post(f"/api/v1/migrations/{m1_id}/validate").status_code == 200
        app_resp = client.post(
            f"/api/v1/migrations/{m1_id}/approve",
            json={"reviewer": "architect@legacyx.dev", "comment": "Approved BigDecimal math."},
        )
        assert app_resp.status_code == 200
        assert app_resp.json()["approval_status"] == "APPROVED"

        m2_id = m2.json()["migration_id"]
        rej_resp = client.post(
            f"/api/v1/migrations/{m2_id}/reject",
            json={"reviewer": "architect@legacyx.dev", "comment": "Superseded by v1."},
        )
        assert rej_resp.status_code == 200
        assert rej_resp.json()["approval_status"] == "REJECTED"

        with SessionLocal() as db:
            events = db.scalars(
                select(AuditEvent).where(AuditEvent.event_type.in_(["MIGRATION_APPROVED", "MIGRATION_REJECTED"]))
            ).all()
            assert len(events) == 2

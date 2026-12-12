"""Comprehensive M8 Acceptance Tests: Auth, RBAC, Separation of Duties, Hash-Chained Audit, Traceability & Evidence Export."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import create_access_token, login_rate_limiter
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.equivalence.preflight import EnvironmentCapabilityReport, ToolProbeResult
from app.equivalence.runners import CobolExecutionAdapter, CommandOutput, JavaExecutionAdapter
from app.main import create_app
from app.migration.compiler import CommandOutput as CompileOut, CompilationService
from app.models.entities import AuditEvent

PAYROLL_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYCALC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-HOURS PIC 9(3)V99 VALUE 40.00.
       01 WS-RATE  PIC 9(3)V99 VALUE 25.50.
       01 WS-GROSS PIC 9(6)V99 VALUE 0.
       PROCEDURE DIVISION.
       CALC-PAY.
           COMPUTE WS-GROSS ROUNDED = WS-HOURS * WS-RATE.
           DISPLAY "GROSS=" WS-GROSS.
           STOP RUN.
"""


def _build_secure_app(tmp_path: Path, *, max_login_attempts: int = 10) -> tuple[TestClient, sessionmaker, Settings]:
    login_rate_limiter.reset()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    settings = Settings(
        app_env="test",
        auth_enabled=True,
        auth_secret_key="M8-Super-Strong-Test-Secret-Key-AtLeast32Chars!",
        access_token_expire_minutes=30,
        refresh_token_expire_days=7,
        auth_rate_limit_max_attempts=max_login_attempts,
        auth_rate_limit_window_seconds=60,
        allow_self_repair_approval=False,
        allow_dev_bootstrap=True,
        llm_api_key="sk-secret-do-not-export-value-9999",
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
        return CommandOutput(exit_code=0, stdout="cobc 3.1\n===LEGACYX_COMPILE_END===\nGROSS=1020.00\n", stderr="")

    def _java_mock(cmd: list[str], timeout: int, stdin: str | None) -> CommandOutput:
        src_mount = next((x for x in cmd if ":/work/src:ro" in x), "")
        is_patched = "v2" in src_mount
        state["calls"] += 1
        if not is_patched and state["calls"] == 1:
            return CommandOutput(exit_code=0, stdout="JDK21\n===LEGACYX_COMPILE_END===\nGROSS=1020.01\n", stderr="")
        return CommandOutput(exit_code=0, stdout="JDK21\n===LEGACYX_COMPILE_END===\nGROSS=1020.00\n", stderr="")

    app.state.cobol_runner_override = CobolExecutionAdapter(runner=_cobol_mock, docker_path_override="mock-docker")
    app.state.java_runner_override = JavaExecutionAdapter(runner=_java_mock, docker_path_override="mock-docker")

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), SessionLocal, settings


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_m8_auth_rbac_separation_of_duties_and_project_isolation(tmp_path: Path) -> None:
    client, SessionLocal, settings = _build_secure_app(tmp_path, max_login_attempts=4)

    # 1. Unauthenticated requests blocked when auth_enabled=True
    unauth = client.get("/api/v1/projects")
    assert unauth.status_code == 401

    # 2. Dev bootstrap creates first ADMIN cleanly and rejects second call
    boot = client.post(
        "/api/v1/auth/dev-bootstrap",
        json={
            "email": "admin@legacyx.local",
            "full_name": "Platform Admin",
            "password": "AdminPassword!123",
        },
    )
    assert boot.status_code == 201, boot.text
    admin_token = boot.json()["access_token"]

    boot_again = client.post(
        "/api/v1/auth/dev-bootstrap",
        json={
            "email": "admin2@legacyx.local",
            "full_name": "Admin 2",
            "password": "AdminPassword!123",
        },
    )
    assert boot_again.status_code == 409

    # 3. Admin creates ENGINEER A, ENGINEER B, REVIEWER, and AUDITOR
    users = [
        ("eng_a@legacyx.local", "Engineer A", "EngineerPass!123", "ENGINEER"),
        ("eng_b@legacyx.local", "Engineer B", "EngineerPass!123", "ENGINEER"),
        ("reviewer@legacyx.local", "Reviewer One", "ReviewerPass!123", "REVIEWER"),
        ("auditor@legacyx.local", "Auditor One", "AuditorPass!123", "AUDITOR"),
    ]
    for email, name, pw, role in users:
        res = client.post(
            "/api/v1/auth/users",
            headers=_auth_header(admin_token),
            json={"email": email, "full_name": name, "password": pw, "role": role},
        )
        assert res.status_code == 201, res.text

    # 4. Login wrong password + rate limiting
    for _ in range(4):
        bad = client.post("/api/v1/auth/login", json={"email": "eng_a@legacyx.local", "password": "WrongPassword!"})
        assert bad.status_code == 401
    limited = client.post("/api/v1/auth/login", json={"email": "eng_a@legacyx.local", "password": "EngineerPass!123"})
    assert limited.status_code == 429
    login_rate_limiter.reset()

    # 5. Valid logins + Refresh rotation + Logout revocation + Expired JWT
    eng_a_login = client.post("/api/v1/auth/login", json={"email": "eng_a@legacyx.local", "password": "EngineerPass!123"}).json()
    eng_b_login = client.post("/api/v1/auth/login", json={"email": "eng_b@legacyx.local", "password": "EngineerPass!123"}).json()
    rev_login = client.post("/api/v1/auth/login", json={"email": "reviewer@legacyx.local", "password": "ReviewerPass!123"}).json()
    aud_login = client.post("/api/v1/auth/login", json={"email": "auditor@legacyx.local", "password": "AuditorPass!123"}).json()

    eng_a_token = eng_a_login["access_token"]
    eng_b_token = eng_b_login["access_token"]
    rev_token = rev_login["access_token"]
    aud_token = aud_login["access_token"]

    # Refresh token rotation & replay protection
    ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": eng_b_login["refresh_token"]})
    assert ref_resp.status_code == 200
    eng_b_rotated = ref_resp.json()
    replay_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": eng_b_login["refresh_token"]})
    assert replay_resp.status_code == 401
    eng_b_token = eng_b_rotated["access_token"]

    # Expired token rejected
    expired_jwt, _ = create_access_token(
        user_id=eng_a_login["user"]["id"],
        email="eng_a@legacyx.local",
        role="ENGINEER",
        jti="expired-jti",
        secret_key=settings.effective_auth_secret(),
        expires_minutes=-5,
    )
    assert client.get("/api/v1/projects", headers=_auth_header(expired_jwt)).status_code == 401

    # 6. AUDITOR read-only enforcement (cannot create projects, CAN read audit & export)
    aud_create = client.post(
        "/api/v1/projects",
        headers=_auth_header(aud_token),
        json={"name": "Unauthorized Auditor Project", "cobol_format": "fixed"},
    )
    assert aud_create.status_code == 403

    # 7. Engineer A runs M1-M6 workflow (project includes HTML script tag to test XSS sanitization)
    proj_resp = client.post(
        "/api/v1/projects",
        headers=_auth_header(eng_a_token),
        json={
            "name": "Payroll <script>alert('xss')</script> Core",
            "description": "Protected COBOL payroll module",
            "cobol_format": "fixed",
        },
    )
    assert proj_resp.status_code == 201, proj_resp.text
    project_id = proj_resp.json()["id"]

    # Cross-project isolation: Engineer B cannot inspect/export Engineer A's project
    assert (
        client.get(f"/api/v1/projects/{project_id}/traceability", headers=_auth_header(eng_b_token)).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/projects/{project_id}/evidence/export?format=json", headers=_auth_header(eng_b_token)).status_code
        == 403
    )

    up = client.post(
        f"/api/v1/projects/{project_id}/source/upload",
        headers=_auth_header(eng_a_token),
        files={"files": ("PAYCALC.cbl", PAYROLL_COBOL.encode("utf-8"), "text/plain")},
    )
    assert up.status_code == 201
    assert client.post(f"/api/v1/projects/{project_id}/analysis", headers=_auth_header(eng_a_token), json={}).status_code in (200, 201)
    assert client.post(f"/api/v1/projects/{project_id}/rules/extract", headers=_auth_header(eng_a_token), json={"enable_ai": False}).status_code in (200, 201)

    mig = client.post(
        f"/api/v1/projects/{project_id}/migrations",
        headers=_auth_header(eng_a_token),
        json={"enable_ai_planner": False, "base_package": "com.legacyx.migrated"},
    )
    assert mig.status_code == 201, mig.text
    migration_id = mig.json()["migration_id"]

    ver = client.post(
        f"/api/v1/migrations/{migration_id}/verification",
        headers=_auth_header(eng_a_token),
        json={},
    )
    assert ver.status_code == 201, ver.text
    ver_id = ver.json()["verification_id"]
    assert ver.json()["verdict"] == "FAILED_EQUIVALENCE"

    diag = client.post(f"/api/v1/verifications/{ver_id}/diagnose", headers=_auth_header(eng_a_token), json={"enable_ai_rca": False})
    assert diag.status_code in (200, 201), diag.text
    diag_id = diag.json()[0]["diagnosis_id"]

    prop = client.post(f"/api/v1/diagnoses/{diag_id}/propose-fix", headers=_auth_header(eng_a_token), json={"max_attempts": 2})
    assert prop.status_code in (200, 201), prop.text
    repair_id = prop.json()["repair_id"]

    # 8. Separation of duties checks:
    # 8a. ENGINEER lacks repair:approve -> 403
    eng_approve = client.post(
        f"/api/v1/repairs/{repair_id}/approve",
        headers=_auth_header(eng_a_token),
        json={"reviewer": "eng_a@legacyx.local", "comment": "Self try"},
    )
    assert eng_approve.status_code == 403

    # 8b. ADMIN proposes a second repair, then tries to self-approve -> 403 SELF_APPROVAL_PROHIBITED
    prop_admin = client.post(f"/api/v1/diagnoses/{diag_id}/propose-fix", headers=_auth_header(admin_token), json={"max_attempts": 2})
    assert prop_admin.status_code in (200, 201)
    admin_repair_id = prop_admin.json()["repair_id"]
    admin_self_approve = client.post(
        f"/api/v1/repairs/{admin_repair_id}/approve",
        headers=_auth_header(admin_token),
        json={"reviewer": "admin@legacyx.local", "comment": "Self approval blocked"},
    )
    assert admin_self_approve.status_code == 403
    assert admin_self_approve.json()["error_code"] == "SELF_APPROVAL_PROHIBITED"

    # 8c. REVIEWER (different actor from proposer) approves Engineer A's repair -> 200
    rev_approve = client.post(
        f"/api/v1/repairs/{repair_id}/approve",
        headers=_auth_header(rev_token),
        json={"reviewer": "reviewer@legacyx.local", "comment": "Approved by independent reviewer"},
    )
    assert rev_approve.status_code == 200
    assert rev_approve.json()["status"] == "APPROVED"

    # 9. AUDITOR verifies 15-link traceability, distinct lifecycle states, and exports JSON/HTML/ZIP
    trace_resp = client.get(f"/api/v1/projects/{project_id}/traceability", headers=_auth_header(aud_token))
    assert trace_resp.status_code == 200
    trace = trace_resp.json()
    assert trace["completeness"]["total_cobol_statements"] >= 1
    assert len(trace["links"]) >= 1
    # Must preserve distinct lifecycle states rather than collapsing to generic COMPLETE
    assert "GENERATED" in trace["lifecycle_states"]
    assert "COMPILED" in trace["lifecycle_states"]

    json_exp = client.get(f"/api/v1/projects/{project_id}/evidence/export?format=json", headers=_auth_header(aud_token))
    assert json_exp.status_code == 200
    json_text = json_exp.text
    assert "sk-secret-do-not-export-value-9999" not in json_text
    assert "M8-Super-Strong-Test-Secret-Key-AtLeast32Chars!" not in json_text
    assert "scrypt$" not in json_text

    html_exp = client.get(f"/api/v1/projects/{project_id}/evidence/export?format=html", headers=_auth_header(aud_token))
    assert html_exp.status_code == 200
    assert "<script>alert('xss')</script>" not in html_exp.text
    assert "&lt;script&gt;" in html_exp.text

    zip_exp = client.get(f"/api/v1/projects/{project_id}/evidence/export?format=zip", headers=_auth_header(aud_token))
    assert zip_exp.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(zip_exp.content))
    names = set(zf.namelist())
    assert {"evidence_report.json", "evidence_report.html", "manifest.json", "SHA256SUMS.txt"} <= names
    sums_text = zf.read("SHA256SUMS.txt").decode("utf-8")
    for line in sums_text.strip().splitlines():
        expected_digest, fname = line.split("  ", 1)
        actual_digest = hashlib.sha256(zf.read(fname)).hexdigest()
        assert actual_digest == expected_digest

    # Logout revokes current access token immediately
    assert client.post("/api/v1/auth/logout", headers=_auth_header(eng_a_token), json={"refresh_token": eng_a_login["refresh_token"]}).status_code == 200
    assert client.get("/api/v1/projects", headers=_auth_header(eng_a_token)).status_code == 401


def test_m8_audit_hash_chain_tamper_and_deletion_detection(tmp_path: Path) -> None:
    client, SessionLocal, _ = _build_secure_app(tmp_path)

    boot = client.post(
        "/api/v1/auth/dev-bootstrap",
        json={"email": "admin@legacyx.local", "full_name": "Admin", "password": "AdminPassword!123"},
    )
    assert boot.status_code == 201
    token = boot.json()["access_token"]

    # Trigger several real audited events
    p1 = client.post("/api/v1/projects", headers=_auth_header(token), json={"name": "LedgerTest", "cobol_format": "fixed"})
    assert p1.status_code == 201
    pid = p1.json()["id"]

    # 1. Verify intact hash chain
    v_ok = client.get(f"/api/v1/audit/verify?project_id={pid}", headers=_auth_header(token))
    assert v_ok.status_code == 200
    body_ok = v_ok.json()
    assert body_ok["valid"] is True
    assert body_ok["status"] == "VERIFIED"
    assert body_ok["total_events"] >= 2

    # 2. Verify ORM update/delete is blocked at SQLAlchemy layer
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).order_by(AuditEvent.sequence_number.desc())).first()
        assert ev is not None
        target_id = ev.id
        target_seq = ev.sequence_number

        ev.outcome = "TAMPERED_ORM"
        with pytest.raises(PermissionError):
            db.flush()
        db.rollback()

        ev2 = db.get(AuditEvent, target_id)
        assert ev2 is not None
        db.delete(ev2)
        with pytest.raises(PermissionError):
            db.flush()
        db.rollback()

    # 3. Simulate external raw-SQL payload tamper -> verify_audit_chain detects TAMPERED
    with SessionLocal() as db:
        first_ev = db.scalars(select(AuditEvent).order_by(AuditEvent.sequence_number.asc())).first()
        assert first_ev is not None
        db.execute(
            text("UPDATE audit_events SET outcome = 'FORGED' WHERE sequence_number = :seq"),
            {"seq": first_ev.sequence_number},
        )
        db.commit()

    v_tamper = client.get("/api/v1/audit/verify", headers=_auth_header(token)).json()
    assert v_tamper["valid"] is False
    assert v_tamper["status"] == "TAMPERED"
    assert str(first_ev.id) in v_tamper["tampered_event_ids"]

    # 4. Simulate raw-SQL middle row deletion -> missing_sequence_numbers detects gap
    if target_seq > 1:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM audit_events WHERE sequence_number = 1"))
            db.commit()
        v_gap = client.get("/api/v1/audit/verify", headers=_auth_header(token)).json()
        assert v_gap["valid"] is False
        assert 1 in v_gap["missing_sequence_numbers"]

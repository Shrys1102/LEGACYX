"""Integration tests for FastAPI project, upload, and COBOL analysis endpoints."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


def _make_test_client(tmp_path: Path) -> TestClient:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    settings = Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
        allowed_cobol_extensions=[".cbl", ".cob", ".cobol", ".cpy"],
    )
    app = create_app(settings)

    def _override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_end_to_end_upload_zip_and_analyze_api(tmp_path: Path) -> None:
    with _make_test_client(tmp_path) as client:
        # 1. Create project
        proj_resp = client.post(
            "/api/v1/projects",
            json={"name": "payroll-demo", "cobol_format": "auto"},
        )
        assert proj_resp.status_code == 201
        project_id = proj_resp.json()["id"]

        # 2. Build valid ZIP containing program, copybook, and duplicate copy
        buf = io.BytesIO()
        payrec = (
            "       01  PAY-REC.\n"
            "           05 EMP-HOURS PIC 9(3)V99.\n"
            "           05 EMP-PAY   PIC 9(6)V99.\n"
        )
        paymain = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. PAYAPI.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       COPY PAYREC.\n"
            "       PROCEDURE DIVISION.\n"
            "       1000-CALC.\n"
            "           COMPUTE EMP-PAY ROUNDED = EMP-HOURS * 25.00\n"
            "           DISPLAY EMP-PAY\n"
            "           STOP RUN.\n"
        )
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("payroll/PAYAPI.cbl", paymain)
            zf.writestr("payroll/PAYREC.cpy", payrec)
            zf.writestr("payroll/PAYREC_DUP.cpy", payrec)

        up_resp = client.post(
            f"/api/v1/projects/{project_id}/source/upload",
            files=[("files", ("payroll.zip", buf.getvalue(), "application/zip"))],
        )
        assert up_resp.status_code == 201
        up_data = up_resp.json()
        assert up_data["files_uploaded"] == 3
        assert up_data["programs_count"] == 1
        assert up_data["copybooks_count"] == 2
        assert up_data["duplicate_files_detected"] == 1

        # 3. List and view source content
        list_resp = client.get(f"/api/v1/projects/{project_id}/source")
        assert list_resp.status_code == 200
        files = list_resp.json()
        assert len(files) == 3
        prog_file = next(f for f in files if f["relative_path"] == "payroll/PAYAPI.cbl")
        assert prog_file["is_probable_main"] is True

        content_resp = client.get(f"/api/v1/projects/{project_id}/source/{prog_file['id']}")
        assert content_resp.status_code == 200
        assert "PROGRAM-ID. PAYAPI." in content_resp.json()["content"]

        # 4. Run static analysis
        an_resp = client.post(f"/api/v1/projects/{project_id}/analysis", json={})
        assert an_resp.status_code == 201
        an_data = an_resp.json()
        assert an_data["status"] == "COMPLETED"
        assert an_data["supportability_tier"] == "AUTO_MIGRATABLE"
        assert an_data["report"]["overview"]["programs_identified"] == 1

        # 5. Query all sub-endpoints
        struct_resp = client.get(f"/api/v1/projects/{project_id}/analysis/structure")
        assert struct_resp.status_code == 200
        assert struct_resp.json()["programs"][0]["metadata"]["program_id"] == "PAYAPI"

        vars_resp = client.get(f"/api/v1/projects/{project_id}/analysis/variables")
        assert vars_resp.status_code == 200
        v_names = {v["name"] for v in vars_resp.json()["programs"][0]["variables"]}
        assert {"PAY-REC", "EMP-HOURS", "EMP-PAY"}.issubset(v_names)

        deps_resp = client.get(f"/api/v1/projects/{project_id}/analysis/dependencies")
        assert deps_resp.status_code == 200
        edges = deps_resp.json()["dependency_graph"]["edges"]
        assert any(e["relationship_type"] == "COPY" for e in edges)

        diag_resp = client.get(f"/api/v1/projects/{project_id}/analysis/diagnostics")
        assert diag_resp.status_code == 200
        assert diag_resp.json()["diagnostics"] == []


def test_upload_rejects_disallowed_extension_and_traversal(tmp_path: Path) -> None:
    with _make_test_client(tmp_path) as client:
        proj_resp = client.post("/api/v1/projects", json={"name": "sec-test"})
        project_id = proj_resp.json()["id"]

        bad_ext = client.post(
            f"/api/v1/projects/{project_id}/source/upload",
            files=[("files", ("malware.exe", b"MZ...", "application/octet-stream"))],
        )
        assert bad_ext.status_code == 400
        assert bad_ext.json()["error_code"] == "DISALLOWED_FILE_EXTENSION"

        # Traversal in ZIP
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../../escape.cbl", "DISPLAY 'NO'.")
        bad_zip = client.post(
            f"/api/v1/projects/{project_id}/source/upload",
            files=[("files", ("evil.zip", buf.getvalue(), "application/zip"))],
        )
        assert bad_zip.status_code == 400
        assert bad_zip.json()["error_code"] == "PATH_TRAVERSAL_BLOCKED"

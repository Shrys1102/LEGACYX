"""Unit tests for centralized RFC 7807 exception handling."""

from __future__ import annotations

from fastapi import Depends
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import LegacyXError
from app.db.session import get_db
from app.main import create_app


def test_unconfigured_database_returns_explicit_503_problem_detail(tmp_path) -> None:
    settings = Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
    )
    app = create_app(settings)

    @app.get("/api/v1/_test/db-required")
    def _requires_db(_db=Depends(get_db)):
        return {"ok": True}

    @app.get("/api/v1/_test/domain-error")
    def _domain_error():
        raise LegacyXError(
            status_code=422,
            error_code="UNSUPPORTED_CONSTRUCT",
            title="Unsupported Construct",
            detail="EXEC CICS is not supported.",
        )

    with TestClient(app) as client:
        db_resp = client.get("/api/v1/_test/db-required")
        assert db_resp.status_code == 503
        body = db_resp.json()
        assert body["error_code"] == "DATABASE_NOT_CONFIGURED"
        assert "DATABASE_URL" in body["detail"]
        assert body["trace_id"].startswith("req_")

        err_resp = client.get("/api/v1/_test/domain-error")
        assert err_resp.status_code == 422
        assert err_resp.json()["error_code"] == "UNSUPPORTED_CONSTRUCT"

        not_found = client.get("/api/v1/does-not-exist")
        assert not_found.status_code == 404
        assert not_found.json()["error_code"] == "HTTP_404"

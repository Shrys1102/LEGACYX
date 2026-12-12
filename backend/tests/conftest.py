"""Pytest fixtures for LEGACYX backend tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path) -> Settings:
    """Provide isolated test settings without external DB or LLM secrets."""
    return Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
        cors_origins=["http://localhost:5173"],
        llm_provider="none",
        llm_api_key=None,
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    """Provide a FastAPI TestClient configured with isolated test settings."""
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client

"""Unit tests for environment configuration and secret safety."""

from __future__ import annotations

import logging

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.logging import JsonFormatter, redact_secrets


def test_settings_normalizes_empty_strings_and_extensions() -> None:
    cfg = Settings(
        database_url="   ",
        llm_model="",
        cors_origins="http://localhost:5173, https://app.legacyx.dev",
        allowed_cobol_extensions="cbl, .CPY , cob",
    )
    assert cfg.database_url is None
    assert cfg.llm_model is None
    assert cfg.cors_origins == ["http://localhost:5173", "https://app.legacyx.dev"]
    assert cfg.allowed_cobol_extensions == [".cbl", ".cpy", ".cob"]


def test_settings_llm_configured_flag_and_secret_masking() -> None:
    unconfigured = Settings(llm_provider="openai", llm_api_key=None)
    assert unconfigured.is_llm_configured is False

    configured = Settings(llm_provider="openai", llm_api_key=SecretStr("sk-test-secret-value"))
    assert configured.is_llm_configured is True
    assert "sk-test-secret-value" not in repr(configured)


def test_production_settings_validation_rejects_unsafe_defaults() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(app_env="production", database_url=None)

    with pytest.raises(ValueError, match="placeholder"):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://legacyx:legacyx_dev_password@postgres:5432/legacyx",
        )

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://legacyx:StrongProdPass99!@postgres:5432/legacyx",
            cors_origins=["*"],
        )

    with pytest.raises(ValueError, match="AUTH_SECRET_KEY"):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://legacyx:StrongProdPass99!@postgres:5432/legacyx",
            cors_origins=["https://modernize.example.com"],
            auth_secret_key=SecretStr("short"),
        )

    valid_prod = Settings(
        app_env="production",
        database_url="postgresql+psycopg://legacyx:StrongProdPass99!@postgres:5432/legacyx",
        cors_origins=["https://modernize.example.com"],
        auth_secret_key=SecretStr("prod-signing-secret-key-at-least-32-bytes!"),
        execution_memory_limit="512m",
        execution_pids_limit=64,
    )
    assert valid_prod.app_env == "production"
    assert valid_prod.is_auth_enforced is True
    assert "StrongProdPass99!" in valid_prod.runtime_secrets()
    assert "prod-signing-secret-key-at-least-32-bytes!" in valid_prod.runtime_secrets()


def test_settings_env_csv_cors_and_extensions_loaded_without_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8080,https://legacyx.example.com")
    monkeypatch.setenv("ALLOWED_COBOL_EXTENSIONS", ".cbl,.cpy")
    cfg = Settings()
    assert cfg.cors_origins == ["http://localhost:8080", "https://legacyx.example.com"]
    assert cfg.allowed_cobol_extensions == [".cbl", ".cpy"]


def test_log_redaction_masks_dsn_bearer_and_api_keys() -> None:
    secret_msg = "Failed connecting postgresql+psycopg://admin:SuperSecretPass9@db:5432/legacyx bearer Bearer abcdef1234567890 key sk-live1234567890"
    redacted = redact_secrets(secret_msg, extra_secrets=("SuperSecretPass9",))
    assert "SuperSecretPass9" not in redacted
    assert "abcdef1234567890" not in redacted
    assert "sk-live1234567890" not in redacted

    formatter = JsonFormatter(extra_secrets=("CustomRuntimeSecret",))
    rec = logging.LogRecord(
        name="legacyx.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Token=CustomRuntimeSecret",
        args=(),
        exc_info=None,
    )
    out = formatter.format(rec)
    assert "CustomRuntimeSecret" not in out

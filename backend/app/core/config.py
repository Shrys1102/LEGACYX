"""Environment-driven application configuration using Pydantic Settings."""

from __future__ import annotations

import json
import secrets as py_secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_WEAK_DB_PASSWORDS = frozenset({
    "legacyx_dev_password",
    "postgres",
    "password",
    "changeme",
    "admin",
    "secret",
    "replace-with-strong-password",
})
_EPHEMERAL_DEV_SECRET = py_secrets.token_urlsafe(48)


class Settings(BaseSettings):
    """Application settings loaded from environment variables or optional .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "LEGACYX"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.1.0"
    app_host: str = "0.0.0.0"
    app_port: int = Field(default=8000, ge=1, le=65535)
    uvicorn_workers: int = Field(default=1, ge=1, le=16)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    # CORS configuration restricted by environment
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # PostgreSQL connection string; None indicates DB is intentionally unconfigured.
    database_url: str | None = None
    require_db_in_production: bool = True

    # Untrusted upload vs generated artifact storage boundaries
    upload_storage_dir: Path = Path("./uploads")
    generated_storage_dir: Path = Path("./generated")
    max_upload_size_mb: int = Field(default=50, ge=1, le=500)
    max_archive_files: int = Field(default=500, ge=1, le=10000)
    allowed_cobol_extensions: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [".cbl", ".cob", ".cobol", ".cpy"]
    )
    storage_min_free_mb: int = Field(default=100, ge=1, le=1000000)

    # Non-destructive retention settings (0 = preserve indefinitely)
    artifact_retention_days: int = Field(default=0, ge=0, le=36500)
    repair_version_retention_count: int = Field(default=0, ge=0, le=10000)
    audit_retention_days: int = Field(default=0, ge=0, le=36500)

    # Provider-independent LLM settings (keys never exposed or serialized in logs)
    llm_provider: Literal["none", "openai", "anthropic", "gemini", "openai_compatible"] = "none"
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None

    # Execution limits
    docker_cobol_image: str = "legacyx-cobol-runner:latest"
    docker_java_image: str = "legacyx-java-runner:latest"
    sandbox_timeout_seconds: int = Field(default=15, ge=1, le=300)
    execution_memory_limit: str = "512m"
    execution_cpus: str = "1"
    execution_pids_limit: int = Field(default=64, ge=16, le=512)

    # M8 Authentication, RBAC & Separation of Duties
    auth_enabled: bool | None = None
    auth_secret_key: SecretStr | None = None
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    auth_rate_limit_max_attempts: int = Field(default=10, ge=2, le=200)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=5, le=3600)
    allow_self_repair_approval: bool = False
    allow_dev_bootstrap: bool = False

    @field_validator("database_url", "llm_model", "llm_base_url", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("cors_origins", "allowed_cobol_extensions", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @field_validator("allowed_cobol_extensions")
    @classmethod
    def _normalize_extensions(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for ext in value:
            clean = ext.strip().lower()
            if clean and not clean.startswith("."):
                clean = f".{clean}"
            if clean:
                normalized.append(clean)
        return normalized

    @model_validator(mode="after")
    def _validate_production_safety(self) -> "Settings":
        """Reject unsafe placeholder defaults when running in production mode."""
        if self.app_env != "production":
            return self

        if self.require_db_in_production and not self.database_url:
            raise ValueError("Production mode requires DATABASE_URL to be configured.")

        if self.database_url:
            parsed = urlsplit(self.database_url)
            pw = (parsed.password or "").strip()
            if pw.lower() in _WEAK_DB_PASSWORDS:
                raise ValueError("Production mode rejects default or placeholder PostgreSQL passwords.")

        if any(origin.strip() == "*" for origin in self.cors_origins):
            raise ValueError("CORS_ORIGINS cannot contain '*' in production mode.")

        if self.auth_enabled is False:
            raise ValueError("AUTH_ENABLED cannot be disabled in production mode.")

        raw_secret = self.auth_secret_key.get_secret_value().strip() if self.auth_secret_key else ""
        if len(raw_secret) < 32 or raw_secret.lower() in {"changeme", "replace-with-32-char-random-secret"}:
            raise ValueError("Production mode requires AUTH_SECRET_KEY of at least 32 non-placeholder characters.")

        if self.allow_dev_bootstrap:
            raise ValueError("ALLOW_DEV_BOOTSTRAP must be false in production mode.")

        return self

    @property
    def is_auth_enforced(self) -> bool:
        """Enforce authentication unconditionally in production/staging and dev default; allow opt-in in test suite."""
        if self.app_env in ("production", "staging"):
            return True
        if self.auth_enabled is not None:
            return self.auth_enabled
        return self.app_env == "development"

    def effective_auth_secret(self) -> str:
        """Return configured signing secret (ephemeral random secret only in non-production test/dev when unset)."""
        if self.auth_secret_key is not None and self.auth_secret_key.get_secret_value().strip():
            return self.auth_secret_key.get_secret_value().strip()
        return _EPHEMERAL_DEV_SECRET

    def runtime_secrets(self) -> tuple[str, ...]:
        """Return non-empty configured secrets strictly for in-memory log redaction."""
        secrets: list[str] = []
        if self.llm_api_key is not None:
            raw_key = self.llm_api_key.get_secret_value().strip()
            if len(raw_key) >= 4:
                secrets.append(raw_key)
        if self.auth_secret_key is not None:
            raw_auth = self.auth_secret_key.get_secret_value().strip()
            if len(raw_auth) >= 4:
                secrets.append(raw_auth)
        if self.database_url:
            parsed = urlsplit(self.database_url)
            if parsed.password and len(parsed.password) >= 4:
                secrets.append(parsed.password)
        return tuple(dict.fromkeys(secrets))

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_llm_configured(self) -> bool:
        return (
            self.llm_provider != "none"
            and self.llm_api_key is not None
            and bool(self.llm_api_key.get_secret_value().strip())
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()

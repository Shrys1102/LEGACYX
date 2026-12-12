# LEGACYX — M7 Production Configuration Specification

All runtime configuration is driven by Pydantic Settings (`backend/app/core/config.py`) and documented in `.env.example`.

## 1. Environment Modes

- `development`: Permits local defaults (`http://localhost:5173` CORS, unconfigured `DATABASE_URL` for shell inspection, single Uvicorn worker).
- `production`: Enforces strict startup validation in `Settings._validate_production_safety()`:
  1. `DATABASE_URL` must be non-empty when `REQUIRE_DB_IN_PRODUCTION=true`.
  2. Weak placeholder PostgreSQL passwords (`legacyx_dev_password`, `postgres`, `password`, `changeme`, `admin`, `secret`) are rejected at boot.
  3. Wildcard CORS (`*`) is forbidden when credentials are enabled.
- `test`: Used exclusively during automated pytest execution.

## 2. Variable Reference

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | `development \| staging \| production \| test` |
| `APP_HOST` / `APP_PORT` | `0.0.0.0` / `8000` | Uvicorn bind host and port |
| `UVICORN_WORKERS` | `1` (prod: `2`) | Worker process count |
| `LOG_LEVEL` | `INFO` | Structured redacted JSON log threshold |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Comma-separated allowed browser origins |
| `DATABASE_URL` | `None` | PostgreSQL DSN (`postgresql+psycopg://...`) |
| `UPLOAD_STORAGE_DIR` | `./uploads` | Isolated untrusted upload root |
| `GENERATED_STORAGE_DIR` | `./generated` | Immutable versioned Java artifact root |
| `MAX_UPLOAD_SIZE_MB` | `50` | Maximum uploaded ZIP/source payload |
| `MAX_ARCHIVE_FILES` | `500` | Maximum files per ZIP upload |
| `STORAGE_MIN_FREE_MB` | `100` | Readiness threshold for free disk space |
| `ARTIFACT_RETENTION_DAYS` | `0` | Non-destructive artifact policy (`0` = keep forever) |
| `REPAIR_VERSION_RETENTION_COUNT` | `0` | Non-destructive repair policy (`0` = keep all versions) |
| `AUDIT_RETENTION_DAYS` | `0` | Immutable audit ledger policy (`0` = keep forever) |
| `LLM_PROVIDER` | `none` | `none \| openai \| anthropic \| gemini \| openai_compatible` |
| `LLM_API_KEY` | `None` | SecretStr; redacted from `repr` and logs; falls back to deterministic mode when unset |
| `DOCKER_COBOL_IMAGE` | `legacyx-cobol-runner:latest` | Isolated GnuCOBOL sandbox image |
| `DOCKER_JAVA_IMAGE` | `legacyx-java-runner:latest` | Isolated Java 21 + offline Maven image |
| `SANDBOX_TIMEOUT_SECONDS` | `15` | Sandbox execution timeout (1–300s) |
| `EXECUTION_MEMORY_LIMIT` | `512m` | Docker `--memory` cap for COBOL/Java runners |
| `EXECUTION_CPUS` | `1` | Docker `--cpus` cap for COBOL/Java runners |
| `EXECUTION_PIDS_LIMIT` | `64` | Docker `--pids-limit` fork-bomb guard |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Dev server URL; set `""` for Nginx same-origin `/api` proxy |
| `FRONTEND_PORT` | `8080` | Host port exposed by production Nginx service |

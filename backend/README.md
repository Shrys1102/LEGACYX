# LEGACYX Backend

FastAPI + Pydantic v2 control plane and modular service foundation for **LEGACYX**.

## Structure

- `app/api/v1/` — Versioned REST endpoints (`/api/v1/health`, `/api/v1/system/info`).
- `app/core/` — Environment configuration, structured logging, RFC 7807 exception handlers, path/upload security guards.
- `app/db/` — SQLAlchemy 2.x engine/session factory and Alembic migrations.
- `app/models/` — Core relational + JSONB domain entities (`User`, `Project`, `SourceFile`, `MigrationJob`, `AnalysisResult`, `BusinessRule`, `GeneratedArtifact`, `TestSuite`, `TestExecution`, `EquivalenceReport`, `AuditEvent`).
- `app/schemas/` — Strict Pydantic v2 request/response and error contracts.
- `app/services/` — Application health and real capability introspection services.
- `app/ingestion/` — Untrusted archive validation and path-traversal guardrails.
- `app/{parser,analyzer,business_rules,agents,migration,dependencies,testing,equivalence,deployment,audit}/` — Isolated domain module boundaries for upcoming phases.

## Local Setup

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Running Tests

```bash
pytest
```

## Database Migrations (PostgreSQL)

Ensure PostgreSQL 16+ is running and `DATABASE_URL` is configured (see root `.env.example`):

```bash
alembic upgrade head
```

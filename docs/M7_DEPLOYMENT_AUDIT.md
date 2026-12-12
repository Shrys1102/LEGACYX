# LEGACYX — M7 Deployment & Production Readiness Audit

**Audit Scope:** Full repository inspection prior to M7 production packaging across Frontend (React/Vite/TS), Backend (FastAPI/SQLAlchemy/Alembic), PostgreSQL 16, isolated COBOL/Java Docker runners, Compose definitions, configuration/secrets, health endpoints, CI/CD, backup/storage, and security boundaries.

---

## 1. Executive Summary

LEGACYX M1–M6 functional subsystems are verified (including Docker-isolated GnuCOBOL 3.1.2.0 compilation/execution, OpenJDK 21.0.7 + offline Maven 3.9.9 compilation/execution, M5 differential verification, and M6 self-healing regression). However, the pre-M7 repository was packaged strictly for **local development**:

- Production containers ran development servers (`vite` dev server on port 5173; single-worker `uvicorn` without healthchecks or migration tooling).
- Production configuration lacked startup validation (allowing `APP_ENV=production` to start with empty `DATABASE_URL`, wildcard/localhost CORS, or known dev placeholder passwords).
- `docker/backend.Dockerfile` omitted `alembic.ini` and database readiness/migration entrypoint automation.
- PostgreSQL port `5432` was published on all host interfaces by default in `docker-compose.yml`.
- No `.github/workflows/` CI/CD pipelines, backup/restore scripts, `/health/live`, or `/health/ready` readiness endpoints existed.
- Log formatting did not correlate requests via `contextvars` or redact embedded database/API credentials.

---

## 2. Detailed Findings by Subsystem

### 2.1 Frontend (`frontend/`, `docker/frontend.Dockerfile`, `frontend/src/services/apiClient.ts`)
| Finding | Risk / Impact | M7 Remediation |
| :--- | :--- | :--- |
| `docker/frontend.Dockerfile` executes `npm run dev` on port `5173` | High — Vite HMR dev server is unsuitable for production serving | Replace with multi-stage `node:20-alpine` build -> hardened non-root `nginx:1.27-alpine` runtime serving static assets on port `8080` |
| No Nginx config / SPA fallback | High — Deep React Router links (`/projects/...`) return HTTP 404 on reload | Add `docker/nginx.conf` with `try_files $uri $uri/ /index.html`, gzip, security headers, and `/api/` reverse proxy to `backend:8000` |
| `API_BASE_URL` defaults unconditionally to `http://localhost:8000` | Medium — Breaks browser requests behind reverse proxy / non-localhost origins | Support relative `/api` proxy mode via empty/same-origin `VITE_API_BASE_URL` in Nginx builds while retaining `http://localhost:8000` fallback for local dev |
| `DashboardPage` shows stale M1 phase labels and lacks runner status cards | Low/Medium — Operators cannot distinguish COBOL/Java runner vs DB vs AI readiness in UI | Extend `/api/v1/system/info` & Dashboard UI cleanly |

### 2.2 Backend (`backend/`, `docker/backend.Dockerfile`, `app/core/config.py`, `app/main.py`)
| Finding | Risk / Impact | M7 Remediation |
| :--- | :--- | :--- |
| `docker/backend.Dockerfile` copies `app/` and `pyproject.toml`, but omits `alembic.ini` | High — `alembic upgrade head` fails inside backend container | Copy `alembic.ini`, configure non-root `10001:10001` ownership, add `/app/docker-entrypoint.sh` or dedicated migration job |
| No production validation in `Settings` | High — `APP_ENV=production` can boot without `DATABASE_URL`, with `legacyx_dev_password`, or wildcard `*` CORS | Enforce startup validation in `Settings` (`production` checks DB URL, placeholder secret rejection, strict CORS) |
| `uvicorn` starts single worker with no `HEALTHCHECK` | Medium — Container orchestration cannot monitor readiness/liveness | Add `--workers`, `APP_HOST`/`APP_PORT`, `/api/v1/health/live`, `/api/v1/health/ready`, and Dockerfile `HEALTHCHECK` |
| `JsonFormatter` does not bind `trace_id` via contextvar or redact secrets | Medium — Request logs omit correlation IDs and risk logging credentials in URLs/messages | Propagate `trace_id` via `contextvars` and redact DSN passwords & API token patterns |

### 2.3 Database & Alembic (`backend/app/db/`, `docker-compose.yml`)
| Finding | Risk / Impact | M7 Remediation |
| :--- | :--- | :--- |
| `docker-compose.yml` publishes `5432:5432` with default `legacyx_dev_password` | High — Exposes DB port publicly with weak fallback credential | Separate `docker-compose.prod.yml` (internal `backend_net` only, required password via env, no `5432` host bind) from dev `docker-compose.yml` |
| No automated `alembic upgrade head` + schema verification step on startup | High — Schema drift or empty DB breaks persistence routes | Add `backend/app/db/migration_check.py`, `scripts/migrate.ps1`, `scripts/migrate.sh`, and `db-migrate` one-shot Compose service (`condition: service_completed_successfully`) |
| Alembic chain (`0001`..`0006`) unvalidated via readiness endpoint | Medium — DB could accept TCP connections before migrations complete | Check `alembic` current revision vs script head in `/api/v1/health/ready` and `/api/v1/system/info` |

### 2.4 COBOL & Java Sandboxes (`docker/cobol-runner.Dockerfile`, `docker/java-runner.Dockerfile`, `runners.py`, `compiler.py`)
| Finding | Evidence / Status | M7 Decision |
| :--- | :--- | :--- |
| `cobol-runner` (`debian:bookworm-20250203-slim`, UID `10001`) & `java-runner` (`maven:3.9.9-eclipse-temurin-21-alpine`, offline `/opt/m2-repo`, UID `10001`) | Verified working with `--network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges` | **Preserve** all runtime flags; wire `execution_memory_limit`, `execution_cpus`, `execution_pids_limit`, and `sandbox_timeout_seconds` from `Settings` |
| Backend-in-Docker vs host Docker socket | Mounting `/var/run/docker.sock` directly into the public API backend grants root-equivalent host privilege and fails bind-mount path translation unless host paths match | Keep Docker socket **unmounted** by default in `docker-compose.prod.yml`; expose honest `verification_tooling_available` / `sandbox_ready` status in `/api/v1/system/info`, and document explicit local verification architecture |

### 2.5 CI/CD, Observability, Storage & Security
- **CI/CD**: `.github/` does not exist. Need `.github/workflows/ci.yml` separating unit tests, mocked API/adapter tests, frontend checks/build, Docker image builds, Compose validation, security/dependency checks, and non-silent real-Docker verification handling.
- **Backup & Recovery**: No backup/restore automation exists for PostgreSQL (`legacyx_pgdata`), `./uploads`, or `./generated`. Retention fields (`repair_version_retention_count`, `audit_retention_days`, `artifact_retention_days`) need explicit non-destructive configuration (`0` = retain indefinitely).
- **Security Controls**: Existing path containment (`resolve_within_root`), ZIP traversal guard, extension allowlist, size limits, and human approval gates remain intact; M7 documents remaining production blockers (API authentication/RBAC, TLS termination, secret manager integration).

# LEGACYX — Enterprise AI-Driven Legacy Application Modernization Platform

**LEGACYX** (`Modernize with evidence.`) is a hybrid deterministic and AI-assisted enterprise modernization platform built for **CODERED'26 × Unisys (PS 01 — AI-Driven Legacy Application Modernization, BMS Institute of Technology and Management)**.

Instead of treating raw LLM code translation as proof of correctness, LEGACYX analyzes legacy **COBOL** workloads, builds canonical AST/IR graphs, extracts source-anchored business rules, generates fixed-point **`BigDecimal` Java 21** services, isolates **GnuCOBOL vs Java 21** executions inside `--network=none` Docker containers, synthesizes differential test suites, proposes human-approved self-healing patches, and anchors every artifact in an append-only **SHA-256 hash-chained audit ledger** and **15-link traceability matrix**.

---

## Visual Showcase

| Graphite Dark (`#101216`) — 15 Workstation Routes | Porcelain Light (`#F5F4F0`) — 15 Workstation Routes |
| --- | --- |
| ![Graphite Dark 15-Route Contact Sheet](docs/screenshots/contact_sheet_dark_15routes.png) | ![Porcelain Light 15-Route Contact Sheet](docs/screenshots/contact_sheet_light_15routes.png) |

| Overview Command Center | Migration Studio IDE | 15-Link Provenance Graph |
| --- | --- | --- |
| ![Overview](docs/screenshots/overview_dark.png) | ![Migration Studio](docs/screenshots/studio_dark.png) | ![Traceability](docs/screenshots/traceability_dark.png) |

---

## Architecture & Key Capabilities (M1–M11 + M10.1 + shadcn/ui)

1. **Untrusted Ingestion & Security Guards (M1)** — Safe single-file & ZIP ingestion with SHA-256 source digests, path-traversal and symlink blocking, extension allowlisting, and PostgreSQL + Alembic persistence (`0001`–`0007`).
2. **COBOL Intelligence & Canonical IR (M2)** — ANTLR4 `cobol-py` AST parsing, copybook resolution (`COPY ... REPLACING`), fixed/free format normalization, PIC/USAGE clause parsing, and control/data-flow indexing.
3. **Business Rule Extraction & Dependency Discovery (M3 & M6)** — Deterministic + schema-validated AI business rule discovery linked to exact COBOL source spans (`file:start-end`), plus Copybook, Sequential File, DB2/SQL, VSAM, and CICS modernization adapters.
4. **COBOL-to-Java 21 Migration Engine (M4 & M10.1 P1.1)** — Typed Migration IR, `CobolDecimal` `BigDecimal` arithmetic (`HALF_UP` for `ROUNDED` vs truncation `DOWN`), fail-closed `CobolDecimal.unsupportedCondition(...)` guards so unrecognized COBOL predicates never silently evaluate `true`, Maven project synthesis, and compiler gate separation.
5. **Isolated Functional Equivalence Verification (M5)** — Generic domain + boundary test vector synthesis executing legacy COBOL (`GnuCOBOL 3.1.2.0`) and generated Java (`OpenJDK 21` + `Maven 3.9.9`) inside `--network=none --read-only` non-root containers (`--cap-drop=ALL`, `--security-opt=no-new-privileges`), strictly distinguishing compilation (`COMPILED`) from behavioral equivalence (`VERIFIED_EQUIVALENT`).
6. **Human-Gated AI Self-Healing (M6)** — Differential mismatch classification (e.g., `ROUNDING_MISMATCH`), RCA hypotheses explicitly labeled unconfirmed until verified, unified diff generation, RBAC human approval gate (`409` enforced before apply), and immutable regression versioning (`v1 -> v2 -> v3`).
7. **Deployment & Telemetry Stabilization (M7 & M10.1 P0.1/P1.2)** — Multi-stage containers, strict readiness probes (`/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/system/info`), transaction-safe PostgreSQL `pg_advisory_xact_lock` audit sequencing, backup/restore automation, and GitHub Actions CI.
8. **Enterprise Auditability, Auth & RBAC (M8)** — `scrypt` password hashing, HS256 JWT + single-flight refresh rotation, login rate limiting, 4 roles (`ADMIN`, `ENGINEER`, `REVIEWER`, `AUDITOR`), separation-of-duties (`SELF_APPROVAL_PROHIBITED`), 15-link provenance matrix, SHA-256 hash-chained ledger verification, and ZIP/JSON/HTML evidence exports.
9. **Enterprise Engineering Workstation UI (M9, M11 & shadcn/ui)** — Dual-theme (**Graphite Dark** + **Porcelain Light**) React 18 / TypeScript / Vite application across 15 specialized routes backed by `shadcn/ui` primitives (`CommandDialog`, `Dialog`, `AlertDialog`, `Popover`, `DropdownMenu`, `Sheet`, `Sonner`, `Progress`, `Accordion`, `ScrollArea`, `Alert`, `Badge`, `Table`, `Breadcrumb`), Monaco Editor with local Vite `?worker` bundling, and `@xyflow/react` dependency/provenance graphs.

---

## Technology Stack

- **Backend**: Python `3.12+` / `3.14`, FastAPI, SQLAlchemy ORM, Alembic, Pydantic v2, psycopg v3, ANTLR4 (`cobol-py`), Pytest.
- **Frontend**: React `18.3`, TypeScript `5.6`, Vite `6.0`, Tailwind CSS `3.4`, `shadcn/ui` + `radix-ui` (`1.8`) + `cmdk` + `sonner`, TanStack Query v5, React Router v6, Monaco Editor (`0.58`), React Flow (`@xyflow/react` v13), Motion, Vitest + React Testing Library.
- **Infrastructure**: PostgreSQL 16, Docker & Docker Compose (`docker-compose.yml`, `docker-compose.prod.yml`, `docker-compose.verification.yml`), Nginx (`nginx.conf`, TLS template `nginx.tls.conf`).

---

## Repository Structure

```text
├── backend/                # FastAPI API, M1–M8 engines, Alembic migrations (0001..0007), pytest suite
├── frontend/               # React 18 + TypeScript + Vite + Tailwind v3 + shadcn/ui workstation
├── docker/                 # Multi-stage Dockerfiles, cobol-runner, java-runner, nginx & TLS configs
├── legacy_samples/         # Reference COBOL & copybook fixtures (PAYCALC, PAYREC, FILEPROC, DECPREC)
├── scripts/                # Preflight, Alembic migrate, backup, restore, and prod startup scripts
├── docs/                   # Architecture, M7/M8/M10.1/M11 audits, shadcn integration & screenshots
├── .github/                # CI validation workflows
├── .env.example            # Safe environment configuration template (copy to .env locally)
├── docker-compose.yml      # Local development Compose stack
├── docker-compose.prod.yml # Hardened production Compose template
└── docker-compose.verification.yml # Isolated COBOL & Java 21 sandbox runner build definitions
```

---

## Installation & Environment Setup

### Prerequisites
- **Python 3.12+**
- **Node.js 20+ & npm**
- **Docker Desktop** (for PostgreSQL 16 and isolated COBOL/Java runner images)
- **Git**

### Environment Configuration
```powershell
Copy-Item .env.example .env
# Edit .env locally: set APP_ENV, POSTGRES_PASSWORD, CORS_ORIGINS, and a strong AUTH_SECRET_KEY (min 32 chars in production).
# NEVER commit .env or real secrets to version control.
```

---

## Running LEGACYX

### Option A: Production Docker Compose Stack
```powershell
docker desktop start
.\scripts\preflight.ps1
.\scripts\prod-up.ps1 -WithVerificationRunners

# Verify health & readiness endpoints
Invoke-RestMethod http://localhost:8080/api/v1/health/live
Invoke-RestMethod http://localhost:8080/api/v1/health/ready
Invoke-RestMethod http://localhost:8080/api/v1/system/info
```
Open `http://localhost:8080`.

### Option B: Local Development (Backend + Frontend + PostgreSQL)
```powershell
# 1. Start PostgreSQL 16 & run Alembic migrations
docker compose up -d postgres db-migrate

# 2. Build isolated GnuCOBOL & Java 21 sandbox images (optional for static analysis, required for live M5 container runs)
docker compose -f docker-compose.verification.yml build

# 3. Run FastAPI backend (Terminal 1)
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 4. Run Vite frontend dev server (Terminal 2)
cd ..\frontend
npm ci
npm run dev
```
Open `http://localhost:5173` (API Docs: `http://localhost:8000/docs`).

---

## Observed Test & Verification Results

All numbers below reflect actual observed runs rather than synthetic claims:

| Suite / Check | Command | Observed Result & Exact Scope |
| --- | --- | --- |
| **Frontend Typecheck** | `cd frontend && npm run typecheck` (`tsc --noEmit`) | **Passed** (`exit 0`, run after final `shadcn/ui` edit) |
| **Frontend Unit & Component Suite** | `cd frontend && npm test` (`vitest run`) | **Passed** — `9` test files, `32/32` tests passing under jsdom + API mocks |
| **Frontend Production Bundle** | `cd frontend && npm run build` (`tsc -b && vite build`) | **Passed** (`19.39s`; initial shell chunk `237.55 kB` / `76.13 kB` gzip; Monaco `editor.api` `418.55 kB` gzip lazy-loaded) |
| **Authenticated Playwright MCP QA** | `@playwright/mcp@latest` (`1.66.0-alpha-2026-11-18`) | **Passed** — `40` route/viewport checks across all `15` routes (`1920x1080` Dark `#101216` & Light `#F5F4F0`, `1366x768` Dark, `390x844` Light), `0` horizontal overflows, `0` non-favicon console errors; verified `CommandDialog`, `Popover`, `AlertDialog`, `Dialog`, and `Sonner` toast |
| **Backend Unit & API Integration Suite** | `cd backend && .\.venv\Scripts\python.exe -m pytest -q -k "not real_tooling"` | **Passed** — `69 passed, 1 deselected` (`66.43s`) post-M10.1 (`test_verification_real_tooling.py` deselected in that pass because an earlier run stalled inside Docker container waiting) |
| **Controlled Differential & M10.1 Baseline** | `tests/integration/test_verification_real_tooling.py` | **Historically Verified (M10.1)** — passed `70/70` backend suite prior to M11/UI work (`v1`: 34/34 `PASSED_WITH_COVERAGE_GAPS`; `v2` mutation: 32/34 `FAILED_EQUIVALENCE` Catching `ROUNDING_MISMATCH` `607.03 vs 607.02`; `v3` approved repair: 34/34 `REGRESSION_PASSED`). Equivalence is bounded strictly to tested cases, not universal proof for arbitrary COBOL. |

---

## Known Limitations

- **Verification Runner Isolation**: `docker-compose.prod.yml` intentionally omits `/var/run/docker.sock` for container security, so containerized production deployments report `TOOLING_UNAVAILABLE` for live sandbox execution until a dedicated isolated worker service with an authenticated job queue is attached.
- **TLS & Audit Trust Boundaries**: `docker/nginx.tls.conf` provides a TLS 1.2/1.3 template; local stacks serve HTTP until real certificates are mounted. Database SHA-256 hash chaining detects row tampering, deletions, and sequence gaps at the application layer, while protection against a compromised DBA requires external WORM/KMS anchoring.
- **Test Qualifications**: Finite differential test suites verify behavior only over executed COBOL inputs and supported constructs (`UNSUPPORTED_CONDITION` constructs force manual review and prevent `VERIFIED_EQUIVALENT`). Notice also that synthetic DOM `.click()` calls in automated scripts do not trigger Radix `DropdownMenu`'s `pointerdown` listener directly, whereas real pointer clicks and keyboard `Enter`/`Space` open the menu cleanly.

---

## Documentation Index

- [Complete Project Audit & Report](docs/LEGACYX_COMPLETE_PROJECT_REPORT.md)
- [M10.1 Critical Defect Remediation Report](docs/M10_1_CRITICAL_REMEDIATION_REPORT.md)
- [Final Design System Specification](docs/LEGACYX_FINAL_DESIGN_SYSTEM.md)
- [UX Workstation Architecture](docs/LEGACYX_UX_ARCHITECTURE.md)
- [shadcn/ui Integration Report](docs/LEGACYX_SHADCN_INTEGRATION.md)
- [Visual QA & Contact Sheet Report](docs/LEGACYX_VISUAL_QA_REPORT.md)
- [Frontend Performance Report](docs/LEGACYX_FRONTEND_PERFORMANCE_REPORT.md)
- [Security & Deployment Audit](docs/LEGACYX_SECURITY_DEPLOYMENT_AUDIT.md)
- [MCP Integration Report](docs/MCP_INTEGRATION_REPORT.md)

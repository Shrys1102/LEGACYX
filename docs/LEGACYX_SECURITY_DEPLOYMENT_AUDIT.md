# LEGACYX — Security, RBAC, Auditability & Deployment Audit

**Audit Date**: 2026-12-04  
**Scope**: Phase 8 live 4-role RBAC enforcement (`AUTH_ENABLED=true`), cryptographic controls, audit hash-chain integrity & concurrency safety, and Phase 9 Docker/Compose/CI production readiness.

---

## 1. Phase 8 — Live 4-Role RBAC & Session Security Matrix (`AUTH_ENABLED=true`)

Measured against isolated FastAPI (`:8001`) + PostgreSQL 16 (`scratch/e2e_rbac_results.json`):

| Security Check / Action | Expected HTTP | Observed HTTP | Result |
| :--- | :--- | :--- | :--- |
| Unauthenticated `GET /api/v1/projects` | `401` | `401` | **VERIFIED** |
| Second call to `POST /api/v1/auth/dev-bootstrap` after admin exists | `409` | `409` | **VERIFIED** |
| `POST /api/v1/auth/refresh` (valid refresh token rotation) | `200` | `200` | **VERIFIED** |
| Replay of previously used refresh token (`single-use SHA-256 hash`) | `401` | `401` | **VERIFIED** |
| `POST /api/v1/auth/logout` revocation | `200` | `200` | **VERIFIED** |
| Re-using revoked JWT access token immediately after logout | `401` | `401` | **VERIFIED** |
| Login brute-force protection (`6` sequential invalid logins) | `5 x 401`, `6th -> 429` | `[401, 401, 401, 401, 401, 429]` | **VERIFIED** |
| `ENGINEER #2` cross-project read of `ENGINEER #1` project | `403` | `403` | **VERIFIED** |
| `AUDITOR` attempting `POST /api/v1/projects` | `403` | `403` | **VERIFIED** |
| `REVIEWER` attempting to trigger migration (`POST /migrations`) | `403` | `403` | **VERIFIED** |
| `ENGINEER` attempting compliance export (`GET /evidence/export`) | `403` | `403` | **VERIFIED** |
| `ENGINEER` attempting self-approval (`POST /migrations/{id}/approve`) | `403` | `403` | **VERIFIED** |
| `REVIEWER` approving verified migration (`POST /migrations/{id}/approve`) | `200` | `200` | **VERIFIED** |

---

## 2. Cryptographic Controls, Ledger & Trust Boundaries

| Security Control | Implementation Observed (`backend/app/`) | Audit Assessment |
| :--- | :--- | :--- |
| Password Hashing | RFC 7914 `scrypt` (`N=16384, r=8, p=1`, random per-user salt) in `auth/security.py` | **STRONG** |
| JWT & Token Revocation | HS256 JWT (`30m` default access TTL) + SHA-256 hashed single-use refresh tokens + `auth_tokens` revocation list (`auth/security.py`) | **STRONG Backend / MISSING Client Auto-Refresh** (`apiClient.ts` lacks `401 -> /auth/refresh` retry) |
| Audit Hash-Chain Verification | `GET /api/v1/audit/verify` validated **`81/81 VERIFIED`** global events (`tampered=0`, `broken_link=0`, `missing_sequence_numbers=[]`, tail hash `f2efc61435f0...`) | **VERIFIED (Single-Worker)** |
| **CRITICAL Concurrency Defect** | `backend/app/audit/ledger.py:88-92` queries `select(AuditEvent).order_by(sequence_number.desc()).limit(1)` **without row/advisory locking**. Under `UVICORN_WORKERS=2` (`docker-compose.prod.yml`), concurrent writes can race on identical `sequence_number` or `previous_event_hash`. | **FAILING UNDER CONCURRENCY** (needs PG advisory/table lock or serial queue) |
| **DBA Trust Boundary** | Highlighted explicitly by API `trust_boundary_note`: PostgreSQL hash-chaining detects application edits/reordering, but **does not prevent a privileged DBA with raw SQL write access** from rewriting all rows unless anchored externally (WORM/KMS). | **KNOWN ARCHITECTURAL BOUNDARY** |
| Secret Scanning in Exports | ZIP export (`8,835` bytes) verified `secret_leak_found = false` across `evidence_report.json`, `evidence_report.html`, `manifest.json`, `SHA256SUMS.txt` | **VERIFIED** |

---

## 3. Phase 9 — Containerization, Production Packaging & CI/CD Audit

| Component | Configuration Inspected | Status & Gap |
| :--- | :--- | :--- |
| Compose Manifest Validation | `docker-compose.yml`, `docker-compose.prod.yml`, `docker-compose.verification.yml` | All `3` pass `docker compose config --quiet` (verified via CI rules & local audit runs). |
| Non-Root Container Enforcement | `docker/*.Dockerfile` (`backend`, `frontend`, `cobol-runner`, `java-runner`) | Checked by `.github/workflows/ci.yml` security assertions (`USER` present in all 4 runtime Dockerfiles). |
| Local Runner Images | `codered26-frontend` (`74.8MB`), `codered26-backend` (`359MB`), `codered26-db-migrate` (`359MB`), `legacyx-java-runner` (`669MB`), `legacyx-cobol-runner` (`472MB`) | Verified present locally on Windows Docker Desktop. |
| **Production Sandbox Gap** | `docker-compose.prod.yml` intentionally omits `/var/run/docker.sock` and database/backend host ports (`5432`, `8000`) for hardening. | **BLOCKER FOR PROD M4/M5**: Because **no verification worker service** exists yet, M5 differential execution cannot spawn `cobol-runner` / `java-runner` inside `docker-compose.prod.yml` as currently packaged. |
| **TLS Status (Template vs Live)** | `docker/nginx.tls.conf` exists as an HTTPS configuration template, while `docker-compose.prod.yml` serves plain **HTTP on `:8080`**. | **TEMPLATE ONLY (HTTPS NOT ACTIVE BY DEFAULT)**. |
| CI Pipeline (`.github/workflows/ci.yml`) | Runs backend unit/mocked tests, frontend typecheck/Vitest/Vite build, Compose/Dockerfile security checks, and real M5+M6 Docker runner tests (`exit 1` if sandbox unavailable — never skips silently). | **VERIFIED IN DESIGN** (not connected to remote GitHub Actions because `.git` is absent locally). |

# LEGACYX — Complete Engineering, Verification & Architecture Report (M1–M9.1)

**Product:** LEGACYX (`v0.1.0`) — *Intelligent Legacy Modernization & Verification*  
**Tagline:** *Understand legacy. Engineer the future.*  
**Platform Scope:** End-to-End COBOL-to-Java 21 Modernization, Sandboxed Differential Equivalence Verification, Self-Healing Patch Governance, Production Container Packaging, Enterprise Auditability/RBAC, and Redesigned Engineering Workstation UI (CodeRed '26 × Unisys).

---

## 1. Executive Summary

LEGACYX transforms legacy enterprise **COBOL** applications (fixed- and free-format programs alongside nested copybooks) into structured, maintainable **Java 21** Maven services with deterministic fixed-point decimal semantics (`BigDecimal`), automated differential verification inside isolated Docker sandboxes, evidence-backed AI root-cause repair proposals gated by human approval, immutable migration versioning, cryptographic auditability, and a dual-theme engineering workstation UI.

Rather than relying on unverified LLM text translation, LEGACYX enforces a **Hybrid Deterministic + AI Architecture** where:
1. **Deterministic parsers and static analyzers** establish authoritative syntax, `DATA DIVISION` memory layouts (`PIC`, `USAGE`), control-flow graphs (CFGs), dependency inventories, and exact source-span anchors (`file:start-end`).
2. **Constrained AI agents** operate behind Pydantic schema validation (`LLM_PROVIDER=none` fallback supported across every pipeline stage) and never mutate artifacts directly or claim equivalence without test proof.
3. **Isolated Docker verification sandboxes** compile and execute both the original GnuCOBOL baseline and the generated Java 21 target against identical inputs under `--network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges`, feeding a canonical base-10 `Decimal` oracle.

---

## 2. Three-Tier System Architecture

```mermaid
flowchart TB
    User["Architect / Reviewer / Auditor"] --> FE["Frontend Workstation (React 18 + TS + Monaco + React Flow)"]
    FE <-->|"REST API + JWT / RBAC"| API["FastAPI Control Plane (69 v1 route definitions / 12 routers)"]

    subgraph Core["Backend Engine Tiers (Python 3.12 + Pydantic v2 + SQLAlchemy 2)"]
        ING["M1: Untrusted Ingestion & ZIP Security Guards"]
        PARSE["M2: ANTLR4 cobol-py + Copybook REPLACING + Canonical IR"]
        RULES["M3: Business Rule Extractor + Source Spans"]
        MIG["M4: Migration IR + CobolDecimal Java 21 Codegen"]
        VER["M5: Domain/Boundary Test Synthesizer + Decimal Oracle"]
        HEAL["M6: Structured Failure Analyzer + RCA + Unified Diff Patcher + 5 Dependency Adapters"]
        GOV["M7/M8: Redacted JSON Telemetry + 15-Link Traceability + SHA-256 Hash-Chained Audit Ledger + Evidence ZIP"]
    end

    API --> Core
    Core <--> DB[("PostgreSQL 16 (33 ORM Tables / Alembic 0001..0007)")]
    Core <--> ART[("Immutable Storage (./uploads & ./generated/v1..vN)")]

    subgraph Sandbox["Ephemeral Verification Plane (--network=none --read-only)"]
        COBOL_BOX["legacyx-cobol-runner:latest (GnuCOBOL cobc, UID 10001)"]
        JAVA_BOX["legacyx-java-runner:latest (Eclipse Temurin JDK 21 + Offline Maven 3.9.9, UID 10001)"]
    end

    MIG --> JAVA_BOX
    VER --> COBOL_BOX
    VER --> JAVA_BOX
    COBOL_BOX -->|"Baseline stdout/rc/files"| VER
    JAVA_BOX -->|"Target stdout/rc/files"| VER
```

---

## 3. Milestone Implementation Summary (M1–M9.1)

### M1 — Foundation, Untrusted Ingestion & Persistence
- **Safe Source Ingestion**: Supports direct source upload and ZIP archives via `backend/app/ingestion/archive_guard.py` and `format_detector.py`. Rejects path traversal (`..`), absolute paths, symlinks, disallowed extensions (allowlist default: `.cbl`, `.cob`, `.cobol`, `.cpy`), oversized archives (`MAX_UPLOAD_SIZE_MB=50`), and excessive archive entries (`MAX_ARCHIVE_FILES=500`) using `resolve_within_root()` (`backend/app/core/security.py`).
- **Cryptographic Source Fingerprinting**: Computes SHA-256 digests and line counts per uploaded artifact (`source_files`) stored cleanly under isolated `./uploads`.
- **Relational Persistence**: SQLAlchemy 2.0 ORM (`backend/app/models/entities.py`, **33 tables**) managed non-destructively via **7 Alembic revisions** (`0001_initial_schema` through `0007_m8_audit_auth_traceability`).

### M2 — COBOL Intelligence & Canonical Intermediate Representation (IR)
- **Format Normalization & Parsing**: `format_detector.py` distinguishes fixed-format vs free-format COBOL while preserving original physical line numbers; `parser/cobol_py_adapter.py` + `parser/ast_builder.py` build Canonical IR (`ProgramIR`, paragraphs, statements, variables).
- **Copybook Resolution**: `parser/copybook_resolver.py` resolves nested `COPY ... REPLACING` directives, tracks provenance maps, and explicitly surfaces missing or circular copybook references.
- **Static & Semantic Graphs**: `analyzer/semantic_analyzer.py`, `analyzer/dependency_graph.py`, and `analyzer/pic_parser.py` build control-flow, data-flow, and call graphs while flagging unsupported constructs (`EXEC CICS`, `EXEC SQL`, `ALTER`, unsupported `USAGE`) explicitly rather than skipping them silently.

### M3 — Deterministic + AI Business Rule Extraction
- **Rule Discovery (`backend/app/business_rules/`)**: `deterministic_extractor.py` extracts arithmetic, assignment, conditional (`IF`/`EVALUATE`), loop, and validation logic anchored to immutable `rule_evidence` spans (`file:start-end`), computes structural completeness scores, and builds `rule_dependencies`.
- **AI Semantic Enrichment & Validation**: Optional `ai_interpreter.py` attaches Pydantic-validated business meaning without overwriting deterministic spans; `validator.py` records human review states (`VALIDATED`, `REQUIRES_REVIEW`, `REJECTED`).

### M4 — COBOL-to-Java 21 Migration Engine
- **Fixed-Point Numeric Preservation (`backend/app/migration/type_mapper.py`)**: `CobolTypeMapper` maps `DISPLAY`, `COMP`, `COMP-3`, `COMP-4`, `COMP-5`, `BINARY`, `PACKED-DECIMAL`, and `INDEX` to exact Java 21 `BigDecimal` / fixed-point `CobolDecimal` representations (preserving scale, sign, and COBOL `ROUNDED` (`HALF_UP`) vs default truncation (`DOWN`)), while rejecting `POINTER`, `PROCEDURE-POINTER`, `FUNCTION-POINTER`, `COMP-1`, and `COMP-2` explicitly.
- **Code Generation & Immutable Versioning**: Generates complete Java 21 Maven projects (`Service`, `State`, `Entrypoint`, plus unit harnesses) under versioned directories (`v1`, `v2`, `v3`, ...) with SHA-256 manifests and line-level `MigrationTraceabilityRecord` links.
- **Isolated Compilation Verification (`compiler.py`)**: Compiles generated Maven targets strictly inside `legacyx-java-runner:latest` using offline `/opt/m2-repo`.

### M5 — Sandboxed Differential Equivalence Verification
- **Multi-Layer Test Synthesis (`backend/app/testing/generator.py`)**: Synthesizes boundary-value vectors directly from `PIC`/`88`-level/`OCCURS` schemas, business-rule condition boundaries (`boundary-on`/`boundary-off`), pairwise interacting values, and file-handling edge cases, emitting both canonical JSON test vectors and standalone JUnit 5 `@Test` suites.
- **Dual Container Execution (`backend/app/equivalence/runners.py`, `preflight.py`)**: `EnvironmentPreflightService` checks Docker daemon and image readiness (`legacyx-cobol-runner:latest`, `legacyx-java-runner:latest`). When tooling is absent, runs honestly report `TOOLING_UNAVAILABLE` rather than fabricating pass results.
- **Decimal Oracle & Coverage-Aware Verdicts (`comparator.py`, `report.py`)**: Normalizes COBOL vs Java outputs (`\r\n` -> `\n`, overpunch/leading-zero fixed-point numbers via `Decimal`, exit codes) and emits honest verdicts: `VERIFIED_EQUIVALENT`, `PASSED_WITH_COVERAGE_GAPS`, `FAILED_EQUIVALENCE`, `INCONCLUSIVE`, or `TOOLING_UNAVAILABLE`.

### M6 — AI Self-Healing & Dependency Modernization
- **Structured Failure Analysis (`backend/app/repair/failure_analyzer.py`)**: Classifies failed equivalence runs strictly from real execution evidence across **14 explicit failure categories** (`DECIMAL_PRECISION_MISMATCH`, `ROUNDING_MISMATCH`, `TRUNCATION_MISMATCH`, `INCORRECT_VARIABLE_MAPPING`, `INCORRECT_ARITHMETIC_TRANSLATION`, `INCORRECT_CONDITIONAL_LOGIC`, `INCORRECT_LOOP_BEHAVIOR`, `MISSING_INITIALIZATION`, `INCORRECT_INPUT_CONVERSION`, `UNSUPPORTED_COBOL_CONSTRUCT`, `FILE_HANDLING_MISMATCH`, `RUNTIME_EXCEPTION`, `COMPILATION_ERROR`, `INSUFFICIENT_EVIDENCE`).
- **RCA & Safe Unified Diffs (`rca_agent.py`, `patch_service.py`)**: Treats AI diagnoses strictly as **unconfirmed hypotheses** (`is_confirmed=False`) until post-patch differential regression proves resolution; validates candidate unified diffs statically before persistence.
- **Human Approval Gate & Immutable Patched Versions (`repair/orchestrator.py`)**: Enforces HTTP `409 Conflict` if `/apply` is attempted before `APPROVED` status; applying a repair produces a **new immutable migration version** (e.g., `v3`, leaving `v1`/`v2` untouched on disk), compiles it, and executes targeted differential regression (`REGRESSION_PASSED`).
- **5 Concrete Dependency Modernization Adapters (`backend/app/dependencies/`)**: Discovers external dependencies across `COPYBOOK`, `SEQUENTIAL_FILE`, `INDEXED_FILE_VSAM`, `RELATIVE_FILE`, `DB2_SQL`, `CICS`, `INTERNAL_CALL`, `EXTERNAL_CALL`, `JCL_REFERENCE`, and `MAINFRAME_SYSTEM`, executing:
  1. `CopybookAdapter`
  2. `SequentialFileAdapter`
  3. `Db2SqlAdapter`
  4. `VsamAdapter`
  5. `CicsAdapter`
  with honest `AUTOMATICALLY_MIGRATED`, `PARTIALLY_MIGRATED`, `REQUIRES_HUMAN_REVIEW`, and `UNSUPPORTED` classifications plus human review decisions (`ACCEPTED`, `BLOCKED`, `NEEDS_CHANGES`).

### M7 — Deployment Automation & Production Packaging
- **Production Container Stack (`docker-compose.prod.yml`)**:
  - `postgres` (`postgres:16-alpine`) isolated on `internal: true` `backend_net` with zero published host ports.
  - `db-migrate` one-shot service executing `python -m app.db.migration_check --wait-timeout 45 --upgrade` before `backend` starts.
  - `backend` (`docker/backend.Dockerfile`, UID `10001`, Uvicorn workers) with `/var/run/docker.sock` **intentionally omitted** for host security.
  - `frontend` (`docker/frontend.Dockerfile`, multi-stage `node:20-alpine` -> unprivileged `nginx:1.27-alpine`, port `8080`, SPA fallback + `/api/` proxy).
- **Observability, Validation & Backup/Recovery**: Strict `Settings._validate_production_safety()` rejecting weak DB passwords, wildcard CORS, `auth_enabled=False`, or `allow_dev_bootstrap=True` in production; `/api/v1/health/live` & `/api/v1/health/ready`; redacted JSON logging with `X-Request-ID` / `trace_id` correlation; `scripts/backup.ps1` + `scripts/restore.ps1` + `scripts/migrate.ps1` + `scripts/preflight.ps1` + `scripts/prod-up.ps1`; and `.github/workflows/ci.yml`.

### M8 — Enterprise Auditability, RBAC Security & Evidence Governance
- **15-Link End-to-End Provenance (`backend/app/audit/traceability_service.py`)**: Correlates `SourceFile` + SHA-256 -> COBOL span -> AST/IR -> `BusinessRule` -> Migration IR -> Java artifact + SHA-256 -> Dependency adapters -> Test vectors -> COBOL sandbox -> Java sandbox -> Comparison -> Failure diagnosis -> Repair proposals & approvals -> Immutable migration version -> Post-repair regression, plus explicit coverage gap accounting without synthetic links.
- **Append-Only SHA-256 Hash-Chained Audit Ledger (`backend/app/audit/ledger.py`)**: Sequential monotonic `sequence_number` (`genesis = "0" * 64`), canonical JSON SHA-256 hashing, SQLAlchemy ORM `before_update` & `before_delete` immutability triggers raising `PermissionError`, and live chain tamper/deletion verification (`GET /api/v1/audit/verify`).
- **Authentication & 4-Role RBAC (`backend/app/auth/`)**: RFC 7914 `scrypt` password hashing, short-lived HS256 JWT (`30m`) with `jti` revocation in `auth_tokens`, SHA-256 hashed single-use refresh token rotation (`7d`), `LoginRateLimiter` (`10` attempts / `60s`, HTTP `429`), project ownership scoping (`ENGINEER`), separation of duties (`SELF_APPROVAL_PROHIBITED` HTTP `403`), and zero default credentials.
- **Checksummed Evidence Packages (`backend/app/audit/export_service.py`)**: Exports `evidence_report.json`, XSS-escaped `evidence_report.html`, `manifest.json`, and `SHA256SUMS.txt` ZIP bundles via `GET /api/v1/projects/{project_id}/evidence/export`, strictly excluding secrets/password hashes/DSNs. Includes `docker/nginx.tls.conf` TLS 1.2/1.3 template and `docs/release_manifest.json`.

### M9 / M9.1 — Complete Visual Identity & Engineering Workstation Redesign
- **Frontend Stack (`frontend/package.json`)**: React `18.3.1`, TypeScript `5.6.3`, Vite `6.0.3`, Tailwind CSS `3.4.16`, TanStack Query `5.62.7`, React Router `6.28.0`, `monaco-editor` `0.58.0` / `@monaco-editor/react` `4.7.0`, `@xyflow/react` `13.0.3`, `motion` `14.14.0`, `@radix-ui/react-dialog` `1.3.1`, `@radix-ui/react-tooltip` `1.4.1`, `lucide-react` `0.468.0`.
- **Visual Identity & Shell**:
  - Dual **Graphite Dark** (`#0b0c0f` / `#111317` / `#388bfd`) & **Warm Porcelain Light** (`#faf9f6` / `#ffffff` / `#1d63d8`) themes with tabular numerals across metrics.
  - Custom vector `<BrandMark />`, collapsible navigation rail (`Ctrl+B` + collapsed Radix tooltips), and compact `48px` top bar with workspace selector, Radix `⌘K` Command Palette, backend audit activity popover, theme switcher, and unique `API` / `PG` telemetry indicators.
- **15 Purpose-Built Workspaces (`16` route paths)**:
  1. `/` **Overview Command Center** (`DashboardPage`): Editorial pipeline strip, proportional verification distribution bar, pending human-attention queue, audit preview, and live runtime telemetry.
  2. `/projects` **Projects Portfolio** (`ProjectsPage`): Paginated workspace registry with Radix modal project creation and inspector.
  3. `/studio` **Migration Studio** (`MigrationStudioPage`): Draggable 3-pane IDE featuring dual bundled Monaco editors (`Split View`, `COBOL` custom Monarch syntax highlighter, `Java 21`) and click-to-jump traceability.
  4. `/analysis` **Source Analysis** (`AnalysisPage`): File explorer, Monaco COBOL viewer, and 5-tab Canonical IR / AST / PIC / Dependencies / Unsupported Constructs explorer.
  5. `/rules` **Business Rules** (`RulesPage`): Deterministic + AI semantic rule inspector, source snippets, and human validation controls.
  6. `/dependencies` **Dependency Modernization Center** (`DependenciesPage` + `DependencyFlowGraph`): Interactive `@xyflow/react` Programs -> Dependencies -> Java Adapters architecture map, category/search filters, strategy approval/block controls, and Monaco Java adapter code preview.
  7. `/verification` **Verification Lab** (`VerificationPage` + `ExecutionComparisonPanel`): Proportional outcome bar, sandbox preflight warnings, test vector explorer, and COBOL vs Java split diff comparison.
  8. `/failures` **Failure Analysis** (`FailureAnalysisPage`): Triage separating `UNCONFIRMED AI/RCA HYPOTHESIS — REQUIRES REGRESSION PROOF` from `REGRESSION CONFIRMED`, observed COBOL vs Java outputs, and diff repair triggers.
  9. `/repairs` **Repair Center** (`SelfHealingPage` + `UnifiedDiffViewer`): Unified & Split Before/After patch diff viewer, approval/rejection gates, immutable version creation, and regression delta checks.
  10. `/migration` **Migration Versions** (`MigrationPage` + `SideBySideViewer`): Visual **Immutable Migration Version Timeline**, synchronized dual Monaco COBOL/Java comparison, migration strategy plan, and human approval gate.
  11. `/traceability` **Traceability Center** (`TraceabilityPage` + `ProvenanceFlowGraph`): Interactive `@xyflow/react` 15-stage provenance evidence chain, completeness metrics, clickable provenance matrix, and explicit coverage-gap lists.
  12. `/audit` **Audit Ledger** (`AuditPage`): Append-only SHA-256 timeline, chain-integrity verification banner, filters, and governance authentication controls.
  13. `/evidence` (and `/deployment`) **Evidence & Reports** (`EvidenceReportsPage`): Explicit release-gate checks, SHA-256 artifact manifest, and one-click ZIP/JSON/HTML evidence exports.
  14. `/settings` **Settings** (`SettingsPage`): Live control-plane configuration, schema/retention policy, AI provider status, theme switcher, and container preflight status.
  15. `/profile` **User Profile** (`ProfilePage`): RBAC role capability matrix, session inspection, and ADMIN user/role lifecycle management.

---

## 4. Database, API & Corpus Inventory

- **API Surface**: **69 `@router` endpoint definitions** across `12` FastAPI router modules (`analysis`, `audit`, `auth`, `dependencies`, `health`, `migrations`, `projects`, `repairs`, `rules`, `sources`, `system`, `verifications`).
- **Database Schema**: **33 PostgreSQL tables** across Alembic revisions `0001_initial_schema` -> `0002_source_ingestion_meta` -> `0003_business_rule_engine` -> `0004_migration_engine` -> `0005_equivalence_verification` -> `0006_self_healing_dependencies` -> `0007_m8_audit_auth_traceability`.
- **Legacy COBOL Corpus (`legacy_samples/`)**: **18 files across 13 suites** (`ARITH01.cbl`, `BANKINT.cbl`, `BANKTXN.cbl`, `EVALBR.cbl`, `COPYMAIN.cbl`, `CUSTREC.cpy`, `ADDR.cpy`, `DECPREC.cbl`, `FILEPROC.cbl`, `BADSYNTAX.cbl`, `INVUPD.cbl`, `LOOPPROC.cbl`, `MULTIPARA.cbl`, `NESTEDIF.cbl`, `PAYCALC.cbl`, `PAYREC.cpy`, `PAYROLLTAX.cbl`, `CICSTEST.cbl`).

---

## 5. Verification & Build Results

| Verification Check | Command / Environment | Observed Result |
| :--- | :--- | :--- |
| **Backend Full Suite (incl. Real Docker M5+M6 E2E)** | `pytest -v` (Python 3.14.7 `.venv` + GnuCOBOL & JDK 21/Maven Docker) | **62 passed** in `1244.94s` (`0:20:44`) — 0 failed, 0 skipped; `test_real_container_cobol_vs_java_differential_and_m6_repair_cycle` verified genuine v1 pass -> v2 defect detection (`ROUNDING_MISMATCH`) -> `409` pre-approval block -> human approval -> immutable v3 compilation & regression pass |
| **Backend Unit & API/Security Suite** | `pytest -v --ignore=tests/integration/test_verification_real_tooling.py` | **61 passed** in `53.52s` (0 failed, 0 skipped; real-Docker E2E excluded in fast run) |
| **Frontend Static Typecheck** | `npm run typecheck` (`tsc --noEmit`) & `./node_modules/.bin/tsc -b` (`node:20-alpine`) | **0 errors** (Clean exit `0`) |
| **Frontend Test Suite** | `npm test -- --run` (Vitest `v2.1.9` in `node:20-alpine`, `jsdom`) | **8 test files passed, 28 tests passed** in `8.27s` (0 failed, 0 skipped) |
| **Frontend Production Bundle** | `VITE_API_BASE_URL='' npm run build` (`vite v6.4.6` in `node:20-alpine`) | **Succeeded cleanly** in `51.83s` (`3475 modules transformed`) |
| **Release Readiness Manifest** | `docs/release_manifest.json` | `alembic_head=0007_m8_audit_auth_traceability`, `cobol_runner` & `java_runner` present, `compose_prod_valid=true`, `docker_sock_mounted_into_backend=false` |
| **Live Full-Stack Runtime** | PostgreSQL 16 (`127.0.0.1:5433`) + FastAPI (`127.0.0.1:8000`) + Vite M9.1 (`localhost:5173`) | **Running live** (`db=connected`, `schema=up_to_date`, `VITE v6.4.6 ready in 366 ms`) |

---

## 6. Documented Security Posture & Production Boundaries

1. **Non-Root Containers & Socket Isolation**: Production `frontend` (`nginx`), `backend` (`10001`), `cobol-runner` (`10001`), and `java-runner` (`10001`) drop Linux capabilities (`cap_drop: [ALL]`) and run with `no-new-privileges:true`. `/var/run/docker.sock` is **not** mounted into production web/backend containers.
2. **Fail-Closed Startup**: In `APP_ENV=production`, startup validation blocks `auth_enabled=False`, `allow_dev_bootstrap=True`, weak DB passwords, wildcard `*` CORS, and weak/short `AUTH_SECRET_KEY` (`< 32` chars).
3. **Documented Residual Operational Boundaries** ([M8_SECURITY_ASSESSMENT.md](../docs/M8_SECURITY_ASSESSMENT.md)):
   - `LoginRateLimiter` is process-local in-memory; horizontal multi-replica deployments should add Redis/API-gateway rate limiting.
   - Database-local SHA-256 hash chaining detects SQL payload tampering and sequence gaps, while DBA superuser compromise defense requires periodic off-box WORM checkpointing of `latest_event_hash`.
   - Local `docker-compose.prod.yml` binds HTTP `:8080` for local evaluation; internet-facing deployments must enable TLS termination via `docker/nginx.tls.conf` or an upstream HTTPS ingress.

---

## 7. Quick Links to Milestone Specifications

- [README.md](../README.md)
- [System Architecture](../docs/ARCHITECTURE.md)
- [Equivalence Testing Strategy](../docs/EQUIVALENCE_TESTING.md)
- [M7 Deployment Audit](../docs/M7_DEPLOYMENT_AUDIT.md) & [M7 Deployment Guide](../docs/M7_DEPLOYMENT_GUIDE.md)
- [M8 Platform Audit](../docs/M8_PLATFORM_AUDIT.md) & [M8 Auditability & 15-Link Traceability](../docs/M8_AUDITABILITY.md)
- [M8 Authentication & RBAC](../docs/M8_AUTHENTICATION_RBAC.md) & [M8 Security Assessment](../docs/M8_SECURITY_ASSESSMENT.md)
- [M8 Evidence Export](../docs/M8_EVIDENCE_EXPORT.md) & [M8 Release Readiness](../docs/M8_RELEASE_READINESS.md)

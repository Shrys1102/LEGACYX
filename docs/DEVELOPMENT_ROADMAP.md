# LEGACYX — Development Roadmap

## Overview

The LEGACYX roadmap is structured into **five sequential, verifiable phases** designed to take the platform from a clean workspace scaffold to a hackathon-ready end-to-end showcase, while cleanly separating MVP deliverables from post-hackathon enterprise hardening.

---

## Phase 1: Foundation, Ingestion & Audit Core

**Goal**: Establish the modular monorepo scaffold, relational persistence, untrusted archive ingestion, and append-only audit ledger.

### Milestones
- **M1.1 — Workspace & Infrastructure Scaffold**
  - Initialize `backend/` (FastAPI, Pydantic v2, SQLAlchemy/Alembic, Pytest), `frontend/` (React, TypeScript, Vite, Tailwind CSS), `infra/` (`docker-compose.yml` with PostgreSQL 16), and `samples/` COBOL corpus.
- **M1.2 — PostgreSQL Schema & Audit Ledger**
  - Implement tables for `projects`, `source_files`, `ir_snapshots`, `business_rules`, `migration_plans`, `generated_artifacts`, `test_cases`, `equivalence_runs`, `approvals`, and append-only `audit_events`.
- **M1.3 — Legacy Ingestion Service**
  - Implement ZIP upload & Git clone intake with zip-slip path guards, decompression caps, encoding normalization, file classification (`.cbl`, `.cob`, `.cpy`, `.jcl`), and `SHA-256` hashing.
- **M1.4 — Core API & Live Job Progress**
  - Implement `/api/v1/projects` ingestion endpoints, RFC 7807 error middleware, and SSE job event streaming.

### Dependencies
- Docker + PostgreSQL 16 running locally; Python 3.12+ and Node.js 20+.

### Testing Requirements
- `pytest` unit tests for zip-slip rejection, oversized archive rejection, copybook/program classification, and immutable audit event hashing.
- API contract tests validating FastAPI request/response schemas and PostgreSQL persistence.

### Completion Criteria
- A sample COBOL ZIP containing programs and copybooks ingests cleanly, stores immutable file digests in PostgreSQL, emits audit events, and renders the file inventory in the React UI.

---

## Phase 2: COBOL Parsing, Static Analysis & Canonical IR

**Goal**: Build deterministic structural understanding of COBOL programs before involving any LLM.

### Milestones
- **M2.1 — Preprocessor & Copybook Expander**
  - Normalize fixed-format (cols 1–6 sequence, col 7 indicator, cols 8–72 code) and free-format COBOL; implement `COPY ... REPLACING` expansion with bidirectional line-origin mapping.
- **M2.2 — GnuCOBOL Syntax Integration & Canonical AST**
  - Run `cobc -fsyntax-only` inside a restricted runner to validate syntax; parse `IDENTIFICATION`, `ENVIRONMENT`, `DATA` (`PIC`, `USAGE`, `VALUE`, `88`, `OCCURS`, `REDEFINES`), and `PROCEDURE` divisions into Canonical AST.
- **M2.3 — Static Analyzer & Supportability Classifier**
  - Build paragraph CFGs, inter-program `CALL` graphs, variable read/write sets, cyclomatic complexity scores, and explicit `UnsupportedConstructDiagnostic` warnings (`EXEC CICS`, `EXEC DLI`, `ALTER`, etc.).
- **M2.4 — Canonical IR Serialization**
  - Versioned Pydantic IR schema persisted as JSONB in `ir_snapshots` and visualized in the Frontend Call Graph / IR Inspector.

### Dependencies
- Phase 1 complete; `legacyx-cobol-runner` Docker image with GnuCOBOL (`cobc`).

### Testing Requirements
- Golden-file parser tests across `samples/` (payroll, banking ledger, insurance, and intentionally unsupported CICS sample).
- Verification that copybook line mappings trace expanded lines back to exact `.cpy` file and line numbers.

### Completion Criteria
- Uploading a multi-file COBOL project produces a validated Canonical IR, dependency graph, and accurate supportability report (`AUTO_MIGRATABLE` vs `PARTIAL_STUB_REQUIRED` vs `UNSUPPORTED`).

---

## Phase 3: Business Rule Extraction, AI Orchestration & Java 21 Codegen

**Goal**: Extract human-readable business rules and synthesize compilable, dependency-modernized Java 21 Maven projects under strict deterministic validation.

### Milestones
- **M3.1 — Provider-Independent AI Gateway**
  - Implement `LLMProvider` abstraction, environment-based configuration (no hardcoded keys), Pydantic structured output enforcement, bounded retry/repair on schema failures, and prompt provenance logging.
- **M3.2 — Hybrid Business Rule Extractor**
  - Extract deterministic branch/arithmetic skeletons from IR and enrich via AI into structured `BusinessRule` records linked to `source_spans`.
- **M3.3 — Migration Planner & Dependency Modernizer**
  - Generate `MigrationPlan` (human-approvable) mapping copybooks to Java 21 `record`/DTOs, sequential/indexed file I/O to `RecordReader`/`RecordWriter` adapters, and Maven `pom.xml`.
- **M3.4 — Java 21 Code Generator & Static Guardrails**
  - Emit idiomatic Java 21 code using `BigDecimal` for scaled numerics, run deterministic AST/import safety scans (blocking `Runtime.exec`, raw reflection, etc.), and verify compilation via `mvn compile` in the Java sandbox.

### Dependencies
- Phase 2 Canonical IR; `legacyx-java-runner` Docker image with JDK 21 + offline Maven `.m2` cache; configured LLM API credentials (plus deterministic mock LLM provider for offline CI tests).

### Testing Requirements
- Mocked LLM provider tests verifying structured-output retry logic and guardrail rejection of unsafe Java imports or `double` usage on `PIC V` fields.
- Integration tests compiling generated Maven projects in `legacyx-java-runner`.

### Completion Criteria
- An approved `MigrationPlan` generates a clean, compiling Java 21 Maven project with provenance headers and human-reviewable business rules.

---

## Phase 4: Automated Test Generation & Differential Equivalence Engine

**Goal**: Prove (or disprove) functional equivalence between compiled GnuCOBOL and Java 21 via sandboxed differential execution.

### Milestones
- **M4.1 — Isolated Sandbox Runners (`sandbox/`)**
  - Finalize `legacyx-cobol-runner` and `legacyx-java-runner` Dockerfiles with `--network=none`, `--read-only`, `--cap-drop=ALL`, non-root user, `tmpfs`, and timeout enforcement.
- **M4.2 — Test Vector & JUnit 5 Generator**
  - Synthesize boundary/equivalence/rule-driven test inputs from `PIC` metadata and business rules; generate JUnit 5 test suites and canonical COBOL runner input files.
- **M4.3 — Output Normalizer & Precision-Aware Differential Oracle**
  - Compare stdout, stderr, exit codes, and output files with configurable `PIC X` whitespace normalization and `BigDecimal` scale/rounding validation.
- **M4.4 — Coverage & Equivalence Report Engine**
  - Aggregate JUnit/JaCoCo results, COBOL paragraph coverage estimation, and rule coverage into a structured `EquivalenceReport`.

### Dependencies
- Phase 3 compilable Java 21 artifacts; Docker Engine operational.

### Testing Requirements
- Intentional bug-injection tests (e.g., off-by-one rounding, wrong `IF` operator, truncated `PIC X`) confirming the Equivalence Engine reliably catches and pinpoints mismatches.
- Timeout/infinite-loop containment tests verifying runaway COBOL/Java containers terminate cleanly within wall-clock caps.

### Completion Criteria
- Platform executes a suite of generated test cases in parallel COBOL and Java sandboxes and produces a verifiable pass/fail Equivalence Report with exact diff artifacts on failure.

---

## Phase 5: AI Correction Loop, Deployment Automation & Full Workbench UI

**Goal**: Close the loop with human-approved AI self-healing, deployable packaging, bidirectional audit export, and polished demo readiness.

### Milestones
- **M5.1 — AI-Assisted Correction Workflow**
  - Feed compiler errors or equivalence diffs + COBOL/Java source spans into the Correction Agent to produce targeted unified diffs (`CorrectionProposal`), requiring explicit human approval before re-running verification.
- **M5.2 — Build & Deployment Automation**
  - Generate multi-stage `Dockerfile` for the modernized Java 21 service, run final `mvn test package`, and export a downloadable bundle or Git commit/PR branch.
- **M5.3 — Bidirectional Traceability & Audit Export**
  - Build complete traceability matrix (`COBOL Line <-> IR <-> Business Rule <-> Java File/Line <-> Test Result <-> Approval`) exportable as JSON and printable HTML/Markdown report.
- **M5.4 — End-to-End Frontend Workbench & Hackathon Demo Corpus**
  - Complete React/Tailwind views for Ingestion, IR/Graph Explorer, Business Rules, Side-by-Side Diff & Approvals, Equivalence Matrix, and Audit Report; validate 3+ polished COBOL sample scenarios end-to-end.

### Dependencies
- Phases 1–4 complete.

### Testing Requirements
- End-to-end scenario tests: ingest sample COBOL -> extract rules -> approve plan -> generate Java -> inject or trigger mismatch -> approve AI correction -> pass 100% differential tests -> export audit bundle.

### Completion Criteria
- All 11 platform capabilities operate seamlessly end-to-end with zero bypassed security or approval gates.

---

## Post-Hackathon Enterprise Hardening (Out of Scope for Initial Hackathon Build)

- Full IBM Enterprise COBOL / z/OS JCL / VSAM KSDS-RRDS-ESDS dataset emulation.
- CICS BMS screen-map to React/REST transaction migration.
- Embedded SQL (`EXEC SQL`) DB2-to-PostgreSQL schema and cursor migration.
- Role-based access control (SSO/OIDC), multi-tenant Kubernetes Job sandboxing (replacing local Docker socket), and distributed Celery/Temporal worker queues.

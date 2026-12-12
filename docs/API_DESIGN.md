# LEGACYX — API Design Specification

All API endpoints are served by the FastAPI backend under `/api/v1`, using JSON (`application/json`) unless specified (`multipart/form-data` for archive uploads, `text/event-stream` for live job progress, `application/zip` for bundle exports).

---

## 1. Conventions & Cross-Cutting Contracts

- **Base Path**: `/api/v1`
- **IDs**: UUIDv4 strings (`proj_...` or standard UUIDs).
- **Timestamps**: ISO-8601 UTC (`2026-12-02T17:30:00Z`).
- **Async Operations**: Long-running tasks (parsing, AI extraction, code generation, sandbox equivalence runs) return `202 Accepted` with a `job_id` and stream live progress via SSE (`GET /api/v1/jobs/{job_id}/events`).
- **Idempotency**: Mutating state-transition endpoints (`approve`, `reject`, `deploy`) accept an optional `Idempotency-Key` header.

### Standard Error Envelope (RFC 7807 Problem Details)

```json
{
  "type": "https://legacyx.dev/errors/unsupported-construct",
  "title": "Unsupported COBOL Construct Detected",
  "status": 422,
  "detail": "Program PAYROLL.cbl contains EXEC CICS SEND MAP at line 142, which requires manual stubbing before migration.",
  "instance": "/api/v1/projects/8f3a.../migrate",
  "error_code": "UNSUPPORTED_CONSTRUCT",
  "trace_id": "req_9c12ab",
  "violations": [
    {
      "file": "PAYROLL.cbl",
      "line": 142,
      "construct": "EXEC CICS",
      "severity": "BLOCKING"
    }
  ]
}
```

### Standard HTTP Status Codes
- `200 OK` / `201 Created` — Synchronous read or resource creation.
- `202 Accepted` — Async pipeline job queued.
- `400 Bad Request` — Malformed input, zip-slip path violation, archive exceeds limits.
- `404 Not Found` — Unknown `project_id`, `job_id`, `artifact_id`, or `rule_id`.
- `409 Conflict` — Invalid state transition (e.g., deploying before human approval or compiling unapproved patch).
- `422 Unprocessable Entity` — Pydantic validation error or blocking unsupported COBOL construct.
- `502 Bad Gateway` — Upstream LLM provider failure after bounded retries.
- `504 Gateway Timeout` — Sandbox execution exceeded container timeout.

---

## 2. Endpoints by Domain

### 2.1 Health & Capabilities

- `GET /api/v1/health` — Returns service health, PostgreSQL connectivity, Docker sandbox availability, and configured LLM provider metadata (never exposing API keys).

---

### 2.2 Legacy Ingestion & Discovery

#### `POST /api/v1/projects`
Create a modernization project from a ZIP upload (`multipart/form-data`) or Git repository URL (`application/json`).

**Request (JSON Git Intake)**:
```json
{
  "name": "core-payroll-cobol",
  "source_type": "git",
  "git_url": "https://github.com/example/legacy-payroll.git",
  "git_ref": "main",
  "cobol_format": "auto"
}
```

**Response (`201 Created`)**:
```json
{
  "project_id": "2c8d3b7e-4b2a-4b1e-9d1a-1f2e3d4c5b6a",
  "name": "core-payroll-cobol",
  "status": "INGESTED",
  "files_discovered": 14,
  "programs_count": 4,
  "copybooks_count": 7,
  "other_count": 3,
  "manifest_sha256": "e3b0c44298fc1c149afbf4c8996fb924...",
  "created_at": "2026-12-02T17:30:00Z"
}
```

- `GET /api/v1/projects` — Paginated list of projects (`?limit=20&offset=0`).
- `GET /api/v1/projects/{project_id}` — Project summary, current lifecycle stage, and latest metrics.
- `GET /api/v1/projects/{project_id}/files` — Discovered files with classification (`PROGRAM`, `COPYBOOK`, `JCL`, `DATA`, `UNKNOWN`), encoding, line counts, and `SHA-256`.
- `GET /api/v1/projects/{project_id}/files/{file_id}/content` — Read normalized source lines (capped/paginated).

---

### 2.3 Parsing, Static Analysis & Canonical IR

#### `POST /api/v1/projects/{project_id}/analyze`
Triggers preprocessing, copybook expansion, `cobc` syntax check, static CFG/call-graph analysis, and Canonical IR generation.

**Response (`202 Accepted`)**:
```json
{
  "job_id": "job_analyze_9012",
  "project_id": "2c8d3b7e-4b2a-4b1e-9d1a-1f2e3d4c5b6a",
  "status": "QUEUED",
  "events_url": "/api/v1/jobs/job_analyze_9012/events"
}
```

- `GET /api/v1/projects/{project_id}/ir` — Returns the latest validated Canonical IR snapshot (`ir_version`, programs, data items, paragraphs, call graph, copybook graph).
- `GET /api/v1/projects/{project_id}/analysis/supportability` — Returns per-program supportability classification (`AUTO_MIGRATABLE`, `PARTIAL_STUB_REQUIRED`, `UNSUPPORTED`), cyclomatic complexity, and exact `UnsupportedConstructDiagnostic` locations.

---

### 2.4 Business Rule Extraction

#### `POST /api/v1/projects/{project_id}/rules/extract`
Invokes hybrid deterministic + AI business rule extraction over the Canonical IR. Returns `202 Accepted` with `job_id`.

- `GET /api/v1/projects/{project_id}/rules` — List extracted rules (`?program=PAYCALC&status=DRAFT`).

**Rule Contract**:
```json
{
  "rule_id": "RULE-PAYCALC-004",
  "program": "PAYCALC",
  "title": "Overtime Multiplier Above 40 Hours",
  "category": "COMPENSATION_CALCULATION",
  "statement": "If regular hours exceed 40.00, hours above 40.00 are paid at 1.5x the hourly rate, rounded half-up to 2 decimal places.",
  "condition_expr": "WS-HOURS-WORKED > 40.00",
  "inputs": ["WS-HOURS-WORKED", "WS-HOURLY-RATE"],
  "outputs": ["WS-OVERTIME-PAY", "WS-GROSS-PAY"],
  "source_spans": [
    { "file": "PAYCALC.cbl", "start_line": 118, "end_line": 127 }
  ],
  "confidence": 0.96,
  "review_status": "PENDING_REVIEW"
}
```

- `PATCH /api/v1/projects/{project_id}/rules/{rule_id}` — Allows human architect to edit description/title or mark `APPROVED` / `REJECTED`.

---

### 2.5 Migration Planning & Code Generation

#### `POST /api/v1/projects/{project_id}/migration-plan`
Generates a structured `MigrationPlan` mapping COBOL programs, copybooks, and file I/O to Java 21 packages, classes, `record` DTOs, and repository interfaces. Returns `202 Accepted`.

- `GET /api/v1/projects/{project_id}/migration-plan` — Retrieve the generated plan.
- `POST /api/v1/projects/{project_id}/migration-plan/decision` — **Human Approval Gate**:
  ```json
  {
    "plan_id": "plan_01",
    "decision": "APPROVED",
    "reviewer": "architect@enterprise.com",
    "notes": "Approved package layout and BigDecimal scale mappings."
  }
  ```

#### `POST /api/v1/projects/{project_id}/generate`
Requires an `APPROVED` migration plan (`409 Conflict` otherwise). Synthesizes Java 21 sources, Maven `pom.xml`, dependency adapters, runs deterministic safety/AST validators, and executes `mvn compile` inside `legacyx-java-runner`. Returns `202 Accepted`.

- `GET /api/v1/projects/{project_id}/artifacts` — List generated Java files, `pom.xml`, compile status, and line-level COBOL provenance metadata.
- `GET /api/v1/projects/{project_id}/artifacts/{artifact_id}` — Returns file content + COBOL-to-Java line mapping.
- `POST /api/v1/projects/{project_id}/artifacts/decision` — **Human Approval Gate** for generated code review before test verification/export.

---

### 2.6 Test Generation & Differential Equivalence Verification

#### `POST /api/v1/projects/{project_id}/tests/generate`
Synthesizes boundary/equivalence/rule-targeted test vectors + JUnit 5 suites from `PIC` constraints and approved business rules. Returns `202 Accepted`.

- `GET /api/v1/projects/{project_id}/tests` — List generated test cases with linked `rule_id`s and input vectors.

#### `POST /api/v1/projects/{project_id}/equivalence/run`
Executes all (or selected) test vectors against compiled GnuCOBOL (`legacyx-cobol-runner`) and Java 21 (`legacyx-java-runner`), runs precision-aware output normalization and diffing. Returns `202 Accepted`.

**Response from `GET /api/v1/projects/{project_id}/equivalence/runs/{run_id}`**:
```json
{
  "run_id": "eq_run_771",
  "status": "COMPLETED_WITH_DIFFS",
  "total_cases": 42,
  "passed": 40,
  "failed": 2,
  "equivalence_rate": 0.9524,
  "coverage": {
    "java_line_coverage": 0.91,
    "cobol_paragraph_coverage": 0.88,
    "business_rule_coverage": 1.0
  },
  "failures": [
    {
      "test_case_id": "TC-019",
      "linked_rules": ["RULE-PAYCALC-004"],
      "failure_category": "DECIMAL_ROUNDING_MISMATCH",
      "field": "WS-OVERTIME-PAY",
      "cobol_value": "00150.37",
      "java_value": "00150.38",
      "cobol_span": { "file": "PAYCALC.cbl", "start_line": 122, "end_line": 124 },
      "java_span": { "file": "PayrollCalculator.java", "start_line": 68, "end_line": 71 }
    }
  ]
}
```

---

### 2.7 AI-Assisted Correction (Human-Approved)

#### `POST /api/v1/projects/{project_id}/corrections/propose`
Takes a `compile_failure` or `equivalence_run_id` and generates a targeted `CorrectionProposal` (root-cause diagnosis + unified diff). Returns `202 Accepted`.

- `GET /api/v1/projects/{project_id}/corrections/{proposal_id}` — Returns diagnosis, unified diff, deterministic pre-validation result, and affected source spans.
- `POST /api/v1/projects/{project_id}/corrections/{proposal_id}/decision` — **Human Approval Gate**:
  ```json
  {
    "decision": "APPROVED",
    "reviewer": "architect@enterprise.com",
    "comment": "Confirmed COBOL COMPUTE omitted ROUNDED; approved Java RoundingMode.DOWN fix."
  }
  ```
  *Only upon `APPROVED` does the backend apply the patch to the target workspace and queue re-compilation + re-verification.*

---

### 2.8 Build, Deployment & Audit Traceability

- `POST /api/v1/projects/{project_id}/deploy/package` — Runs clean `mvn test package`, generates multi-stage `Dockerfile` and CI workflow template. Requires human approval (`409` if unapproved or if blocking failures remain without explicit override acknowledgment).
- `GET /api/v1/projects/{project_id}/deploy/bundle` — Downloads `application/zip` containing Maven project, `Dockerfile`, and `README-MIGRATION.md`.
- `GET /api/v1/projects/{project_id}/audit/traceability` — Returns the full Bidirectional Traceability Matrix (`COBOL Span <-> IR Node <-> Business Rule <-> Java Span <-> Test Case <-> Run Result`).
- `GET /api/v1/projects/{project_id}/audit/events` — Paginated append-only audit ledger.
- `GET /api/v1/projects/{project_id}/audit/report?format=json|html` — Downloadable compliance & equivalence audit report.

---

### 2.9 Live Job Event Stream (SSE)

- `GET /api/v1/jobs/{job_id}/events`
  Streams structured Server-Sent Events:
  ```text
  event: stage_progress
  data: {"job_id":"job_analyze_9012","stage":"COPYBOOK_EXPANSION","percent":45,"message":"Expanded 7 copybooks"}

  event: job_completed
  data: {"job_id":"job_analyze_9012","status":"SUCCEEDED","result_ref":"/api/v1/projects/.../ir"}
  ```

# LEGACYX — M10.1 Critical Defect Remediation Report

**Date**: 2026-12-04  
**Milestone**: M10.1 — Critical Defect Remediation (P0.1, P1.1, P1.2)  
**Scope Constraint**: Remediate only the three targeted backend correctness/concurrency defects without adding features, modifying frontend code, refactoring unrelated modules, or disturbing existing data/Docker volumes.

---

## Summary Table

| ID | Defect | Status | Verification Scope |
| :--- | :--- | :---: | :--- |
| **P0.1** | Docker telemetry false negative (`/health/ready`, `/system/info`) | **FIXED & VERIFIED** | Live Docker `29.10.1` probe (`READY_TOOLING=True`, `docker_daemon_running=True`, `cobol_runner_available=True`, `java_runner_available=True`, `verification_tooling_available=True`) + 3 unit/HTTP tests |
| **P1.1** | Java generator unsafe `"true /* REVIEW_CONDITION ... */"` fallback & unflagged verification | **FIXED & VERIFIED** | 3 new unit/pipeline/equivalence tests + regex comparison phrase fix (`GREATER THAN OR EQUAL TO`) + real Docker `test_verification_real_tooling.py` pass |
| **P1.2** | Audit ledger lockless sequence allocation race under concurrent writers | **FIXED & VERIFIED** | 8-thread × 5-commit SQLite concurrency test (`40` contiguous verified events, `verify_audit_chain` = `VERIFIED`) + PostgreSQL `pg_advisory_xact_lock` contract test |

---

## P0.1 — Docker Telemetry False Negative

### Original Defect
The `/api/v1/health/ready` and `/api/v1/system/info` endpoints consistently returned `verification_tooling_available=False`, `docker_daemon_running=False`, `cobol_runner_available=False`, and `java_runner_available=False`, causing the Overview dashboard to display `"Docker Daemon: UNAVAILABLE"` alongside `"34/34 Pass"` even when Docker Desktop and runner images were healthy.

### Root Cause
[preflight.py](../backend/app/equivalence/preflight.py#L96-L99) defines `EnvironmentPreflightService.__init__(self, settings: Settings | None = None)` and `def probe(self) -> EnvironmentCapabilityReport:` (zero arguments).  
Both [health_service.py](../backend/app/services/health_service.py#L107-L110) (`get_readiness_status`) and [system_info_service.py](../backend/app/services/system_info_service.py#L27-L37) (`_detect_tooling`) mistakenly called `EnvironmentPreflightService().probe(cfg)`, raising a `TypeError` that was silently caught and coerced to `False`.

### Changed Files
- [health_service.py](../backend/app/services/health_service.py)
- [system_info_service.py](../backend/app/services/system_info_service.py)

### Technical Solution
- Corrected both call sites to instantiate `EnvironmentPreflightService(cfg)` with application settings and call zero-argument `.probe()`.
- Replaced silent `except Exception:` blocks with structured warning logging (`_logger.warning(... exc.__class__.__name__)`) while preserving safe `False` degradation when the probe raises an operational error (and leaking zero secrets).

### Tests Added
In [test_m10_1_remediation.py](../backend/tests/unit/test_m10_1_remediation.py):
- `test_p0_1_preflight_signature_contract`: Validates `__init__(self, settings)` and `probe(self)` signatures and custom settings binding.
- `test_p0_1_health_ready_and_system_info_reflect_actual_docker_availability`: Verifies `get_readiness_status`, `get_system_info`, and HTTP `GET /api/v1/system/info` accurately propagate `docker_daemon_running`, `cobol_runner_available`, `java_runner_available`, and `verification_tooling_available` as `True`.
- `test_p0_1_preflight_error_degrades_safely_without_crashing`: Simulates a daemon failure exception and verifies clean fallback to `False`.

---

## P1.1 — Java Generator Unsafe Fallback

### Original Defect
Unrecognized COBOL conditions inside `IF`, `EVALUATE`, or `PERFORM ... UNTIL` statements fell through `_translate_condition` in [java_generator.py](../backend/app/migration/java_generator.py) and silently returned `"true /* REVIEW_CONDITION: ... */"`, executing guarded branches unconditionally without recording diagnostics, review flags, or verification downgrades.

### Root Cause
1. `_translate_condition` returned `"true /* REVIEW_CONDITION: ... */"` instead of tracking unrecognized syntax diagnostics or emitting a fail-closed stub.
2. Multi-word comparison normalization ran `EQUAL TO` before `GREATER THAN OR EQUAL TO`, corrupting phrases such as `"WS-HOURS GREATER THAN OR EQUAL TO 40"` into `"WS-HOURS > OR = 40"`.
3. `MigrationOrchestrator` (`orchestrator.py`) computed `MigrationReport.unsupported_constructs` only from `plan.unsupported_constructs`, omitting codegen-discovered unsupported conditions, and `EquivalenceReportGenerator` (`report.py`) only checked IR `supportability_tier` without checking `UNSUPPORTED_STUB` / `REQUIRES_REVIEW` traceability entries.

### Changed Files
- [java_generator.py](../backend/app/migration/java_generator.py)
- [validator.py](../backend/app/migration/validator.py)
- [orchestrator.py](../backend/app/migration/orchestrator.py)
- [migrations.py](../backend/app/api/v1/endpoints/migrations.py)
- [report.py](../backend/app/equivalence/report.py)

### Technical Solution
- Added `CobolDecimal.unsupportedCondition(String detail)` (returning `boolean`, throwing `UnsupportedOperationException("LEGACYX_UNSUPPORTED_CONDITION: ...")`), preventing silent `true` branch execution and avoiding `javac` unreachable-statement compile errors when statements follow the branch.
- Implemented `_translate_condition_with_diagnostics(...)` (with longest-match multi-word phrase ordering first, quote-aware `AND`/`OR` splitting, operand syntax checks, and duplicate `_java_var` conditional cleanup).
- Updated `_emit_statement` across `IF`, `EVALUATE`, and `PERFORM UNTIL` / `VARYING` to emit `// LEGACYX_REVIEW_REQUIRED:` comments, record warnings and structured `UNSUPPORTED_CONDITION` entries, increment `unsupported_count`, propagate `UNSUPPORTED_STUB` up through parent blocks, and tag `MigrationTraceabilityEntry` with `transformation_method="UNSUPPORTED_STUB"` and `validation_status="REQUIRES_REVIEW"`.
- Added `UNSUPPORTED_CONDITION_REVIEW_REQUIRED` `WARNING` diagnostics in `GeneratedCodeValidator`.
- Updated `MigrationReport` (`requires_review`, `review_reasons`, merged `unsupported_constructs`, and `approval_status="REQUIRES_REVIEW"` when review items exist) and synchronized `MigrationRun` / `GeneratedArtifact` persistence in `migrations.py` without breaking existing supported migrations (`PENDING_APPROVAL`).
- Updated `EquivalenceReportGenerator.build_report` to flag `UNSUPPORTED_STUB` / `REQUIRES_REVIEW` traceability entries in `untested_areas` and prevent `"VERIFIED_EQUIVALENT"` / `"FULL_APPLICATION_EQUIVALENCE"` verdicts on affected runs (downgrading cleanly to `"PASSED_WITH_COVERAGE_GAPS"` / `"SUPPORTED_SUBSET_EQUIVALENCE"`).

### Tests Added
In [test_m10_1_remediation.py](../backend/tests/unit/test_m10_1_remediation.py):
- `test_p1_1_recognized_conditions_preserve_translation`: Validates `GREATER THAN OR EQUAL TO`, compound `AND`/`OR` + parenthesized 88-level predicates, and quoted literals inside `NOT`.
- `test_p1_1_unrecognized_conditions_never_emit_true_and_mark_review`: Tests unrecognized, truncated, and empty conditions (`WS-AMT IS POSITIVE`, `WS-NUM >`, `WS-A > 1 AND`, `NOT   `, `""`, `None`).
- `test_p1_1_pipeline_and_equivalence_downgrade_unrecognized_condition`: Verifies full pipeline output (`CobolDecimal.unsupportedCondition`, `REQUIRES_REVIEW`, `UNSUPPORTED_STUB`, validator warning) and asserts `EquivalenceReportGenerator` downgrades even 100%-matching runs to `PASSED_WITH_COVERAGE_GAPS`.

---

## P1.2 — Audit Ledger Concurrency

### Original Defect
Concurrent transactions calling `record_audit_event()` in [ledger.py](../backend/app/audit/ledger.py) performed an unlocked `SELECT ... ORDER BY sequence_number DESC LIMIT 1`, creating a race window (notably under `UVICORN_WORKERS=2` in production Compose) where simultaneous writers could compute duplicate `sequence_number` values and identical `previous_event_hash` links, breaking `verify_audit_chain()`.

### Root Cause
Tail sequence lookup and hash-link chaining had no transaction-scoped serialization lock, and `audit_events` appends began from a shared optimistic read snapshot. Adding a new Alembic migration (`0008`) was deliberately avoided to preserve compatibility with `0007_m8_audit_auth_traceability` assertions and live database schemas.

### Changed Files
- [ledger.py](../backend/app/audit/ledger.py)

### Technical Solution
- **PostgreSQL**: Executed `SELECT pg_advisory_xact_lock(:key)` (`_AUDIT_LEDGER_PG_LOCK_KEY = 4_920_261_001`) prior to reading the trailing `AuditEvent` row. PostgreSQL releases the advisory lock atomically upon transaction commit or rollback, serializing all API workers/processes including Genesis row `sequence_number = 1`.
- **Non-PostgreSQL (SQLite test engines)**: Added per-engine `threading.Semaphore(1)` managed via a `WeakKeyDictionary` and bound to a session-level `after_transaction_end` SQLAlchemy listener so multi-threaded test writers serialize cleanly per top-level transaction without deadlocking multiple `record_audit_event` calls inside the same session.

### Tests Added
In [test_m10_1_remediation.py](../backend/tests/unit/test_m10_1_remediation.py):
- `test_p1_2_concurrent_audit_writers_preserve_hash_chain`: Synchronizes `8` simultaneous worker threads behind `threading.Barrier(8)` writing `5` committed transactions each (`40` total events), asserting exact contiguous sequences `[1..40]` and `verify_audit_chain().status == "VERIFIED"`.
- `test_p1_2_postgresql_dialect_executes_pg_advisory_xact_lock`: Verifies PostgreSQL sessions invoke `pg_advisory_xact_lock` before querying `audit_events`.

---

## Actual Test & Live Verification Results

1. **Live P0.1 Verification against Docker Engine `29.10.1`** (`task-2915`):
   - `get_readiness_status(cfg).verification_tooling_available`: **`True`**
   - `get_system_info(cfg).tooling`:
     `docker_available=True`, **`docker_daemon_running=True`**, **`cobol_runner_available=True`**, **`java_runner_available=True`**, **`verification_tooling_available=True`**.
2. **Full Backend Test Suite (`pytest -v`, `task-2915`)**:
   - Command: `.\.venv\Scripts\python.exe -m pytest -v` (in `backend/`)
   - Result: **`70 passed, 0 failed, 0 skipped`** (`1318.98s` / `21m 58s`, `28` third-party FastAPI/Alembic deprecation warnings).
   - Real Docker Differential & M6 Self-Healing Integration Test (`tests/integration/test_verification_real_tooling.py::test_real_container_cobol_vs_java_differential_and_m6_repair_cycle`): **`PASSED`** (`0` skipped).
   - M10.1 Regression Suite (`tests/unit/test_m10_1_remediation.py`): **`8 passed`**.
3. **Frontend Scope**: No frontend files were modified.

---

## Remaining Risks & Limitations Out of M10.1 Scope

1. **Multi-Host / DBA Audit Boundary (`P1.2` / `M14`)**: `pg_advisory_xact_lock` enforces strict serializability across all application workers sharing one PostgreSQL instance, without requiring schema changes; however, a rogue DBA with direct SQL write access can still rewrite rows unless external WORM/KMS hash anchoring is attached (`trust_boundary_note`). Also, the PostgreSQL multi-process path was verified via dialect contract testing while concurrency stress executed against multi-threaded SQLite (`40` simultaneous writers).
2. **Other COBOL Condition Dialects (`P1.1` / `M11`)**: Unrecognized conditions such as `IS POSITIVE` or `IS NUMERIC` now safely fail closed as `UNSUPPORTED_STUB` + `REQUIRES_REVIEW` rather than silently evaluating `true`; native translation for COBOL class conditions (`IS NUMERIC`, `IS ALPHABETIC`) can be added safely in M11 if required by domain samples.
3. **Production Verification Worker & Frontend M10.2 Work**: `docker-compose.prod.yml` still requires an isolated verification worker (since `docker.sock` is intentionally unmounted on the API container), and frontend items flagged in the Master Audit (`DependencyFlowGraph.tsx` Adapter column/Light contrast, `apiClient.ts` 401 refresh retry, Monaco `MonacoEnvironment` worker errors, `scripts/seed-demo`) remain queued for M10.2+.

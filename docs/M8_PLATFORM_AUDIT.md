# LEGACYX — M8 Platform Audit (M1–M7 Baseline Assessment)

**Audit Scope:** Comprehensive end-to-end engineering inspection of M1–M7 spanning ingestion, COBOL analysis, business rules, Java 21 migration, traceability, differential verification, M6 self-healing, dependency modernization, container deployment, authentication, audit logging, and lifecycle status integrity.

---

## 1. Current Capabilities Verified (M1–M7)

| Subsystem | Verified Implementation |
| :--- | :--- |
| **Ingestion (M1)** | SHA-256 source fingerprinting (`SourceFile`), ZIP traversal/symlink blocking, extension allowlists, PostgreSQL/Alembic persistence. |
| **COBOL Intelligence (M2)** | ANTLR4 `cobol-py` AST parsing, copybook resolver (`COPY ... REPLACING`), fixed/free normalization, CFG/call-graph IR. |
| **Business Rules (M3)** | Deterministic IR rule extraction (`RULE-...`), source-span anchors (`file:start-end`), dependency graph, human review states. |
| **Java 21 Migration (M4)** | `MigrationIR`, `CobolDecimal` fixed-point mapper, offline Maven compilation inside isolated `legacyx-java-runner`, immutable version folders (`v1`, `v2`, ...). |
| **Equivalence Verification (M5)** | Generic domain + nominal + pairwise test generation, isolated `--network=none --read-only` GnuCOBOL 3.1.2.0 and OpenJDK 21 runners, Decimal oracle, coverage-gap-aware verdicts (`VERIFIED_EQUIVALENT`, `PASSED_WITH_COVERAGE_GAPS`, `FAILED_EQUIVALENCE`). |
| **Self-Healing & Dependencies (M6)** | Evidence-backed failure analysis, structured RCA (`ROUNDED` vs `DOWN`), unified diffs, pre-approval `409` gate, immutable patched versions (`v3`), real regression delta (`REGRESSION_PASSED`), 5 legacy adapters. |
| **Deployment & Packaging (M7)** | Non-root Nginx SPA + multi-worker Uvicorn + private PostgreSQL 16 Compose stack, Alembic `0001..0006` readiness gate, redacted JSON logging, backup/restore scripts, GitHub Actions CI. |

---

## 2. Gaps Identified for M8 Remediation

### 2.1 Authentication & RBAC (Critical Production Blocker)
- **Finding**: `users` table exists (`email`, `full_name`, `role`, `is_active`), `Project.owner_id` and `AuditEvent.actor_id` are foreign keys to `users`, yet **no password hashes, login/refresh/logout endpoints, token revocation store, rate limiting, or server-side RBAC dependencies exist**. All M1–M7 REST routes are unauthenticated.
- **Remediation**: Add `ADMIN`, `ENGINEER`, `REVIEWER`, `AUDITOR` roles with explicit permission matrices, `scrypt` password hashing, short-lived signed access tokens + opaque rotated refresh tokens with revocation tracking, login rate limiting, separation-of-duties enforcement (`REVIEWER`/`ADMIN` for repair approval; patch proposer cannot approve their own repair), and safe dev-only bootstrap (`production` rejects default credentials).

### 2.2 Audit Event Integrity & Coverage Gaps
- **Finding**: `AuditEvent` currently records flat rows (`event_type`, `entity_type`, `entity_id`, `payload`, `created_at`) without `actor_role`, `migration_id`, `version_tag`, `outcome`, `correlation_id`, `artifact_hashes`, or **cryptographic hash chaining**. Missing events include auth decisions (`LOGIN_SUCCEEDED`, `LOGIN_FAILED`, `ACCESS_DENIED`), artifact/evidence exports, and `VerificationRun` completion verdicts as separate auditable entries.
- **Finding**: No SQLAlchemy immutability guard prevents application-level `UPDATE`/`DELETE` on `AuditEvent` rows, and no chain-verification service exists to detect tampered, missing, or reordered rows.
- **Remediation**: Extend `audit_events` in Alembic `0007` with monotonic `sequence_number`, `previous_event_hash`, `event_hash`, actor/version/correlation/outcome/hash columns; enforce ORM update/delete blocks; implement `verify_audit_chain()` (explicitly documenting the DBA trust boundary).

### 2.3 Fragmented End-to-End Traceability
- **Finding**: Traceability is spread across `MigrationTraceabilityRecord` (COBOL line <-> Java line + IR node + rules), `DependencyAdapterRun`, `TestCaseRecord` (`related_rule_ids`), `ComparisonResult`, `FailureDiagnosis`, `RepairProposal`, and `RepairRegressionRun` without a unified 15-link correlation query or completeness report identifying unmapped COBOL elements, unmapped Java artifacts, and unsupported constructs.
- **Remediation**: Build a dedicated Traceability Correlation & Completeness engine querying live DB records without fabricating links.

### 2.4 Missing Evidence Export & Enterprise Audit UI
- **Finding**: `frontend/src/features/audit/AuditPage.tsx` displays static M1 "Traceability Matrix Empty" placeholders; no backend evidence bundle export (`JSON` + `HTML` + `SHA256SUMS.txt` ZIP) exists.
- **Remediation**: Implement machine-readable JSON, XSS-safe HTML, and checksummed ZIP evidence export + interactive `/audit` workspace with filters, hash-chain verification, and lifecycle separation indicators.

### 2.5 Security & Lifecycle Inconsistencies
- **Lifecycle**: Ensure evidence exports and UI strictly distinguish `GENERATED`, `VALIDATED`, `COMPILED`, `VERIFIED`, `APPROVED`, `REJECTED`, `NOT_VERIFIED`, and `TOOLING_UNAVAILABLE` rather than collapsing them.
- **TLS Proxy**: Add explicit TLS-ready Nginx configuration (`docker/nginx.tls.conf`) for termination behind external HTTPS certificates without claiming live HTTPS when running HTTP locally.
- **Docker Socket Isolation**: Retain prohibition on mounting `/var/run/docker.sock` inside the API backend; assess dedicated narrow verification-worker architecture in `docs/M8_SECURITY_ASSESSMENT.md`.

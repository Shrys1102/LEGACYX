# M8 Enterprise Auditability & 15-Link Traceability Architecture

## 1. End-to-End 15-Link Traceability Model

LEGACYX correlates modernization evidence without fabricating links via `backend/app/audit/traceability_service.py` (`GET /api/v1/projects/{project_id}/traceability`):

1. **COBOL Source File & SHA-256** (`SourceFile.relative_path`, `SourceFile.sha256`)
2. **COBOL Source Line Span** (`original_file:original_start_line-original_end_line`)
3. **AST / Canonical IR Node** (`program_id`, `ir_node_id`)
4. **Extracted Business Rules** (`rule_code`, `title`, `category`, `confidence`, `validation_status`)
5. **Migration IR Element** (`program_id::ir_node_id`)
6. **Generated Java Artifact & Span** (`generated_file`, `target_class`, `target_method`, `java_line_range`, `target_sha256`)
7. **Dependency Modernization Adapters** (`DependencyInventory`, `DependencyAdapterRun`)
8. **Verification Test Cases** (`TestCaseRecord.test_code`, `category`, `related_rule_ids`)
9. **Sandboxed COBOL Execution** (`TestExecution` where `runtime_target == "COBOL"`)
10. **Sandboxed Java Execution** (`TestExecution` where `runtime_target == "JAVA"`)
11. **Differential Semantic Comparison** (`ComparisonResult.outcome`, `EQUIVALENT` / `NOT_EQUIVALENT`)
12. **Failure Diagnosis** (`FailureDiagnosis.failure_category`, `diagnosis_status`)
13. **AI/Deterministic Repair Proposals & Patches** (`RepairProposal`, `RepairPatch`, `proposed_by_actor_id`)
14. **Immutable Migration Version & Approval** (`MigrationRun.version_tag`, `approval_status`, `RepairApproval`)
15. **Post-Repair Regression Verification** (`RepairRegressionRun.correction_verified`, `final_status`, `new_verification_id`)

### Honest Completeness & Gap Reporting
`TraceabilityCompletenessSummary` reports:
- `total_cobol_statements`, `mapped_cobol_statements`, `cobol_coverage_pct`
- `total_business_rules`, `rules_with_java_mapping`, `rules_with_test_coverage`, `rule_coverage_pct`
- `unmapped_java_artifacts`, `source_elements_without_target`, and `unsupported_constructs` (e.g., `EXEC SQL`, `EXEC CICS`).

---

## 2. Append-Only SHA-256 Hash-Chained Audit Ledger

Implemented in `backend/app/audit/ledger.py`, `backend/app/models/entities.py`, and Alembic migration `0007_m8_audit_auth_traceability`:

- **Canonical Chaining**: Each `AuditEvent` receives a monotonically increasing `sequence_number`, `previous_event_hash` (genesis `"0" * 64` for event `#1`), and `event_hash` computed over canonical sorted JSON of immutable fields (`id`, `sequence_number`, `created_at_iso`, `actor_id`, `actor_role`, `project_id`, `migration_id`, `version_tag`, `event_type`, `entity_type`, `entity_id`, `outcome`, `correlation_id`, `artifact_hashes`, `payload`, `previous_event_hash`).
- **ORM Write Protection**: SQLAlchemy `@event.listens_for(AuditEvent, "before_update")` and `"before_delete"` raise `PermissionError` to block ORM-level mutations or deletions.
- **Chain Integrity Verification (`GET /api/v1/audit/verify`)**: Recomputes canonical hashes in sequence order and reports:
  - `status`: `VERIFIED`, `TAMPERED`, `EMPTY`, or `LEGACY_UNHASHED_ROWS`
  - `tampered_event_ids`: rows whose stored payload/hash differs from recomputed SHA-256
  - `broken_link_event_ids`: rows whose `previous_event_hash` breaks linkage
  - `missing_sequence_numbers`: sequence gaps caused by out-of-band deletions.

### Cryptographic Trust Boundary
Database-local SHA-256 hash chaining detects accidental corruption, ORM bugs, and partial SQL edits, **but a superuser / DBA with direct PostgreSQL write access could rewrite and re-hash the entire table unless event roots are anchored externally**. Production deployments requiring non-repudiation against DBA compromise should ship periodic `latest_event_hash` checkpoints to external WORM / immutable object storage (e.g., S3 Object Lock or external transparency log).

---

## 3. Distinct Non-Collapsed Lifecycle States

`derive_distinct_lifecycle_states` preserves explicit engineering states rather than collapsing to generic `"COMPLETE"`:
`GENERATED`, `VALIDATED`, `COMPILED`, `VERIFIED`, `APPROVED`, `REJECTED`, `NOT_VERIFIED`, `TOOLING_UNAVAILABLE`.

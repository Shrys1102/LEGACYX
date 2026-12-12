# M8 Evidence Export Specification

## 1. Export Endpoint

`GET /api/v1/projects/{project_id}/evidence/export?format=zip|json|html[&migration_id=<UUID>]`

Requires permission `evidence:export` (`ADMIN`, `REVIEWER`, or `AUDITOR`).

## 2. Export Bundle Structure (`format=zip`)

Returns a ZIP archive (`Content-Type: application/zip`) containing:
1. `evidence_report.json` — Full structured evidence payload:
   - `project_summary` (including `distinct_lifecycle_states` and `manifest_sha256`)
   - `source_inventory` (paths, classification, COBOL format, SHA-256, line counts)
   - `business_rule_inventory` (rule code, title, category, validation status, confidence, source spans)
   - `dependency_inventory` (COBOL dependencies, feasibility, human review state)
   - `migration_summary` & `migration_version_history`
   - `generated_artifact_manifest` (Java paths, compilation status, approval status, SHA-256)
   - `compilation_evidence` & `source_to_target_traceability` (15-link report + completeness)
   - `unsupported_construct_report`
   - `differential_verification_results`, `failure_diagnosis_history`, `repair_proposal_and_approval_records`, `final_regression_report`
   - `audit_chain_integrity` & `audit_event_history`
2. `evidence_report.html` — Human-readable standalone report with `html.escape(...)` applied to all project names, artifact paths, verdicts, and audit fields.
3. `manifest.json` — Archive metadata, distinct lifecycle states, and per-file SHA-256 + byte lengths.
4. `SHA256SUMS.txt` — Standard SHA-256 checksums covering `evidence_report.json`, `evidence_report.html`, and `manifest.json`.

## 3. Secret Exclusion Guarantee

Evidence export reads strictly from sanitized ORM columns (`AuditEvent`, `SourceFile`, `BusinessRule`, `MigrationRun`, `VerificationRun`, `RepairProposal`, etc.) and **never reads or emits** `User.password_hash`, `AuthTokenRecord.token_hash`, `AUTH_SECRET_KEY`, `LLM_API_KEY`, or `DATABASE_URL` credentials.

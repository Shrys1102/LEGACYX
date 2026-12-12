# LEGACYX — End-to-End Pipeline & Verification Audit

**Audit Date**: 2026-12-04  
**Execution Target**: Live FastAPI (`AUTH_ENABLED=true`) + PostgreSQL 16 + Isolated Docker Runners (`legacyx-cobol-runner:latest` `472MB`, `legacyx-java-runner:latest` `669MB`).  
**Primary Fixture Executed**: `legacy_samples/PAYCALC.cbl` + `legacy_samples/PAYREC.cpy` (Project ID `715764fa-3767-44ac-85bb-fe4bce4cda27`).

---

## 1. Phase 6 — 21-Step End-to-End Execution Evidence (`scratch/e2e_rbac_results.json`)

| Step(s) | Pipeline Stage Verified | Live Evidence Recorded | Status |
| :--- | :--- | :--- | :--- |
| **1–2** | PostgreSQL & Readiness Probe | Connected to PG 16 (`0007_m8_audit_auth_traceability` active). `/api/v1/health/ready` returned `status=ready`, while P1 bug misreported `docker_daemon_running=False`. | **PARTIALLY_VERIFIED** |
| **3–4** | Auth Bootstrap & JWT Sign-in | Admin bootstrapped via `/api/v1/auth/dev-bootstrap`; `ENGINEER` user created and authenticated (`200 OK`). | **VERIFIED** |
| **5–7** | Workspace & COBOL/Copybook Upload | Created project `715764fa-3767-44ac-85bb-fe4bce4cda27`; uploaded `PAYCALC.cbl` + `PAYREC.cpy` (`sha256: cd52dd8f76c3...`, `23` lines). | **VERIFIED** |
| **8–10** | COBOL Lexing & AST Structure | Analysis `COMPLETED`: `3` structure items (`DATA`, `PROCEDURE`, `PARAGRAPH`), `9` variables parsed. | **VERIFIED** |
| **11** | Business Rule Extraction | Extracted `total_rules = 6` deterministic rules. | **VERIFIED** |
| **12** | Dependency Modernization Scan | Identified `deps = 1` (`DEP-0001` `PAYREC.cpy`) and generated `adapters = 1`. | **VERIFIED** |
| **13–16** | Java 21 Codegen, Validation & Maven Compile | Generated `v1` (`7` artifacts including `pom.xml`, `PaycalcMain.java`, `PaycalcState.java`, `CobolDecimal.java`, `CobolString.java`, `PaycalcServiceSmokeTest.java`), `is_valid=True`, Docker Maven compile status `COMPILED`. | **VERIFIED** |
| **17–18** | Differential Container Execution | Executed **`34` test cases** inside `legacyx-cobol-runner` (`cobol_captured_count = 34`, `VERIFICATION_COMPLETED`) and `legacyx-java-runner` (`java_captured_count = 34`, `VERIFICATION_COMPLETED`). | **VERIFIED** |
| **19–20** | Semantic Differential Comparator | Verification ID `715cf779-a756-4d2a-858a-70217e6b87bd`: **`34/34` `EQUIVALENT` (`passed_cases=34, failed_cases=0, inconclusive_cases=0, match_percentage=100.0`)**; verdict **`PASSED_WITH_COVERAGE_GAPS`** (`5/6` rules covered). Sample `TC-0001`: COBOL `"GROSS-PAY=0000000.00"` vs Java `"GROSS-PAY=0.00"` (`EXACT_SCALE`, `scale=2`, `passed=true`). | **VERIFIED** |
| **21** | Approval, Traceability & Evidence Export | `REVIEWER` approved `v1` (`GENERATED -> VALIDATED -> COMPILED -> VERIFIED -> APPROVED`). ZIP export (`8,835` bytes) contained `evidence_report.json`, `evidence_report.html`, `manifest.json`, `SHA256SUMS.txt` with `secret_leak_found=false`. Audit verification reported **`81/81 VERIFIED`** global events (`11` project events). | **VERIFIED** |

---

## 2. Phase 7 — M6 Self-Healing & Immutable Regression Evidence

### Execution Basis & Truthful Reporting Distinction
- During the live audit test suite execution (`task-2377`, non-`-s` `pytest -v`), `backend/tests/integration/test_verification_real_tooling.py::test_real_container_cobol_vs_java_differential_and_m6_repair_cycle` **PASSED** as part of **`62 passed, 0 failed, 0 skipped`** (`1244.94s`).
- Exact assertion sequence verified by reading `test_verification_real_tooling.py`:
  1. Compiles and verifies baseline **`v1`** in real `legacyx-cobol-runner` and `legacyx-java-runner` containers.
  2. Creates mutated **`v2`** introducing a decimal scale/rounding discrepancy (`ROUNDING_MISMATCH`), confirms differential failure against real GnuCOBOL execution.
  3. Triggers failure diagnosis + AI/deterministic fix proposal, asserting HTTP **`409`** if patch application is attempted **before human approval**.
  4. Approves repair, applies patch to produce immutable migration version **`v3`** (leaving `v2` intact), recompiles `v3` in Java Docker sandbox, and confirms **`REGRESSION_PASSED`**.
- *(Note: Raw test stdout metrics from `test_verification_real_tooling.py` require `pytest -s` and were not printed in the non-`-s` `task-2377` run; completion status rests on pytest passing all assertions cleanly after zero code changes.)*

---

## 3. Verification Rigor & AI Governance Boundaries

| Distinction | Actual Behavior in LEGACYX |
| :--- | :--- |
| **Compilation vs Functional Equivalence** | Enforced strictly: Maven compile sets lifecycle state `COMPILED`; only real COBOL + Java differential execution sets `VERIFIED`; unsupported constructs or uncovered rules downgrade `PASSED` to `PASSED_WITH_COVERAGE_GAPS`. |
| **Silent Stub Edge Case** | `java_generator.py:716` (`_translate_condition`) falls back to `"true /* REVIEW_CONDITION: ... */"` on unrecognized COBOL conditions—this compiles cleanly in Java while altering runtime semantics if a test case fails to exercise that branch. |
| **AI Hypothesis vs Verified Repair** | Repair diagnoses/proposals remain unapplied hypotheses until explicit human approval (`409` pre-approval gate) creates an immutable new version (`v3`) backed by full regression differential verification. |

---

## 4. Phase 11 — Live Hackathon Demo Readiness Gaps

| Check | Status | Audit Finding |
| :--- | :--- | :--- |
| Automated One-Click Demo Seeder | **MISSING** | `scripts/` contains `12` operational scripts (`dev.sh`, `prod-up.ps1`, `release-check.ps1`, etc.) but **no `seed-demo` script**. Clean startup opens an empty Dashboard (`0` projects). |
| Deterministic Non-AI Baseline Demo | **READY** | `PAYCALC` + `PAYREC.cpy` executes 100% deterministically with real Docker GnuCOBOL + Java 21 without external LLM keys. |
| Visual Demo Credibility Bug | **BLOCKER** | Overview banner shows `"Docker Daemon: UNAVAILABLE"` next to `"34/34 Pass"` (`health_service.py` / `system_info_service.py` P1 bug). Must be fixed before judge walkthrough. |

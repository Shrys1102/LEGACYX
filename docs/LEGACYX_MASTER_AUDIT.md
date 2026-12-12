# LEGACYX — Master Project Audit Report

**Project**: LEGACYX — AI-Driven Legacy Application Modernization & Functional Equivalence Verification Platform  
**Event**: *CODERED'26 × Unisys* (PS 01) — BMS Institute of Technology and Management  
**Audit Date**: 2026-12-04  
**Scope**: Comprehensive read-only evidence-based assessment across Milestones M1–M9.1 (`120` backend modules, `82` frontend UI modules + `8` test files, `33` PostgreSQL tables, `69` API operations across `64` routes, `15` UI routes across Dark/Light themes and `4` viewports, `5` local Docker images, live E2E + 4-role RBAC runs).

---

## Executive Summary (Phase 17 — 10 Core Audit Questions)

1. **How much of the project is genuinely built and working (`Engineering Implementation Completion`)?**  
   **`86.1%` (`84% – 89%`)**. Across the full M1–M9.1 stack, COBOL ingestion, deterministic lexing/AST building (`9` PAYCALC vars), rule extraction (`6` rules), dependency discovery (`PAYREC.cpy`), Java 21 Maven generation (`7` artifacts), real Docker GnuCOBOL vs Java 21 differential execution (`34/34` `EQUIVALENT`, `100.0%` match, `PASSED_WITH_COVERAGE_GAPS`), M6 failure RCA + `409`-gated human repair (`v1 -> v2 -> v3` passing `test_verification_real_tooling.py`), 4-role RBAC (`401/403/409/429`), hash-chained `81/81 VERIFIED` audit ledger, `8,835`-byte ZIP evidence exports, and `60/69` frontend-to-backend API operations are built and verified.

2. **How ready is the project right now for *CODERED'26 × Unisys* selection (`Selection Readiness`)?**  
   **`72.4%` (`68% – 76%`)**. While the core verification engine is genuinely hackathon-winning, live presentation readiness is dragged down by first-impression defects: clean startups open an empty `0`-project Dashboard (no `seed-demo` script), `/system/info` & `/health/ready` suffer a P1 `TypeError` that paints **"Docker Daemon: UNAVAILABLE"** right beside **"34/34 Pass"** on Overview, `/dependencies` drops Column 2 (Java Adapters) and has unreadable Light Mode selected-node contrast, Chrome logs `21` uncaught Monaco worker `ErrorEvent`s, and `.git` is uninitialized.

3. **What works cleanly end-to-end right now?**  
   All **`62` backend pytest cases passed** (`task-2377`, `1244.94s`), all **`28` frontend Vitest cases** and TypeScript/Vite checks passed (`task-2378`), and live `AUTH_ENABLED=true` 21-step E2E execution on `PAYCALC.cbl` + `PAYREC.cpy` succeeded end-to-end inside isolated `legacyx-cobol-runner` (`472MB`) and `legacyx-java-runner` (`669MB`) containers, enforcing full 4-role RBAC segregation (`ENGINEER` cannot self-approve or export; `REVIEWER` approves).

4. **What is broken or defectively integrated right now?**  
   - **P0 Telemetry `TypeError`**: `health_service.py:108` and `system_info_service.py:28` call `EnvironmentPreflightService().probe(cfg)` instead of zero-arg `.probe()`, failing silently and reporting `docker_daemon_running=False` while `/api/v1/verifications/preflight` returns `sandbox_ready=True`.  
   - **Dependency Graph Bug + Light-Theme Contrast**: `DependencyFlowGraph.tsx` looks up `adapter_runs` (`"DEP-0001"`) using UUID `item.id` (hiding Java Adapters) and fails Porcelain Light text contrast on selected nodes.  
   - **Audit Ledger Race Condition**: `audit/ledger.py:88-92` reads trailing `sequence_number` without a DB lock—unsafe under `UVICORN_WORKERS=2` in `docker-compose.prod.yml`.  
   - **Missing Client JWT Refresh**: `apiClient.ts` never calls `POST /api/v1/auth/refresh` on `401`, dropping sessions after `30m`.  
   - **Monaco WebWorker Exceptions & Bundle Warning**: `21` uncaught `editorWebWorkerMain.js` `ErrorEvent`s and a `4,236.12 kB` (`1,020.86 kB` gzip) single Vite chunk.

5. **What has not been implemented yet?**  
   An idempotent demo seeder (`scripts/seed-demo`), a socket-isolated production `verification-worker` (since `docker-compose.prod.yml` withholds `docker.sock`), active Compose HTTPS wiring (`nginx.tls.conf` is template-only), `recharts`/`shadcn/ui` (replaced by custom SVG/UI primitives), external WORM audit log anchoring, and Git initialization (`.git` absent).

6. **Is the real COBOL-vs-Java differential verification genuine or mocked?**  
   **Genuine (`VERIFIED`)**. Both `cobc` execution in `legacyx-cobol-runner` and `mvn` + `java` execution in `legacyx-java-runner` executed inside live Docker containers over `34` test cases (`TC-0001`: COBOL `"GROSS-PAY=0000000.00"` vs Java `"GROSS-PAY=0.00"`, `EXACT_SCALE` scale `2`), and `test_verification_real_tooling.py` passed (`task-2377`) confirming baseline `v1` -> `ROUNDING_MISMATCH` `v2` -> `409` pre-approval gate -> immutable `v3` regression.

7. **Can the backend/frontend enforce real enterprise RBAC and audit integrity?**  
   **Yes, with one concurrency caveat**. Live `AUTH_ENABLED=true` probing proved `401` unauthenticated blocks, `scrypt` hashing, single-use refresh rotation + replay rejection, logout JWT revocation, `[401x5, 429]` login rate-limiting, `403` cross-project/role blocks, and `81/81 VERIFIED` ledger verification. Multi-worker concurrency requires an advisory/table lock in `ledger.py`, and raw DBA SQL modifications remain outside PostgreSQL-only tamper prevention without external WORM storage.

8. **What are the top Critical Blockers before showing this to judges?**  
   (1) Fix the P0 `health_service.py` / `system_info_service.py` preflight `TypeError` eliminating `"Docker Daemon: UNAVAILABLE"`; (2) Build `scripts/seed-demo` so cold starts open onto a rich populated workspace; (3) Fix `DependencyFlowGraph.tsx` Adapter column + Light-mode contrast; (4) Initialize Git + silence Monaco worker `ErrorEvent`s.

9. **How much work remains (`Optimistic / Realistic / Conservative`)?**  
   - **Minimum Viable Hackathon Submission (`M10` Stabilization & Demo Prep)**: `14h` / **`22h` (`3 days`)** / `32h`.  
   - **Full Enterprise Production Release (`M10–M14`)**: `68h` / **`104h` (`14–16 days`)** / `152h`.

10. **What is the recommended immediate next milestone?**  
    **Milestone `M10 — System Stabilization, Demo Seeding & Integration Defect Fix`**.

---

## Companion Detailed Audit Reports (`docs/`)

| Report | Focus Area | Link |
| :--- | :--- | :--- |
| **2. Implementation Scorecard** | M1–M9.1 verification table, LOC hotspots & codegen bugs (`java_generator.py:716`) | [LEGACYX_IMPLEMENTATION_SCORECARD.md](../docs/LEGACYX_IMPLEMENTATION_SCORECARD.md) |
| **3. Frontend & UI/UX Audit** | `15` routes in Chrome Dark/Light & `4` viewports, library gaps & Vite chunk bloat | [LEGACYX_FRONTEND_UX_AUDIT.md](../docs/LEGACYX_FRONTEND_UX_AUDIT.md) |
| **4. API Integration Audit** | All `69` HTTP operations across `64` paths wired/unwired status & contract bugs | [LEGACYX_API_INTEGRATION_AUDIT.md](../docs/LEGACYX_API_INTEGRATION_AUDIT.md) |
| **5. End-to-End Verification Audit** | Live 21-step `PAYCALC` E2E trace, M6 `v1->v2->v3` self-healing & demo checks | [LEGACYX_END_TO_END_AUDIT.md](../docs/LEGACYX_END_TO_END_AUDIT.md) |
| **6. Security & Deployment Audit** | Live 4-role RBAC matrix, `ledger.py` concurrency lock gap & Docker/TLS posture | [LEGACYX_SECURITY_DEPLOYMENT_AUDIT.md](../docs/LEGACYX_SECURITY_DEPLOYMENT_AUDIT.md) |
| **7. Remaining Work & Roadmap** | Categories A–P breakdown, weighted completion scores & M10–M14 plan | [LEGACYX_REMAINING_WORK_ROADMAP.md](../docs/LEGACYX_REMAINING_WORK_ROADMAP.md) |
| **8. Selection Readiness Report** | PS 01 competitive scoring across `10` capabilities & judge pitch differentiators | [LEGACYX_SELECTION_READINESS_REPORT.md](../docs/LEGACYX_SELECTION_READINESS_REPORT.md) |
| **9. Prioritized Risk Register** | `12` ranked risks (`P0–P3`) with owners and exact mitigations | [LEGACYX_RISK_REGISTER.md](../docs/LEGACYX_RISK_REGISTER.md) |
| **10. Audit Evidence Index** | Exact commands run, `22` Chrome screenshots & captured JSON proof logs | [LEGACYX_AUDIT_EVIDENCE_INDEX.md](../docs/LEGACYX_AUDIT_EVIDENCE_INDEX.md) |

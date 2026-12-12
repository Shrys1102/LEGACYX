# LEGACYX — Remaining Work, Dual Completion Scoring & Roadmap (M10–M14)

**Audit Date**: 2026-12-04  
**Methodology**: Bottom-up inventory of verified vs defective vs missing work across Categories A–P, separating **Engineering Implementation Completion** from **Selection Readiness**.

---

## 1. Dual Completion Scores & Transparent Weighting Model

| Score Dimension | Weighted Score | Honest Range | Interpretation |
| :--- | :--- | :--- | :--- |
| **Engineering Implementation Completion** | **`86.1%`** | **`84% – 89%`** | Core M1–M8 architecture, AST parser, rule extractor, Java 21 codegen, real Docker GnuCOBOL/Java runners, M6 repair gate, RBAC, and M9.1 UI are built and largely verified; deducted for P1 preflight `TypeError`, audit ledger concurrency race, missing prod verification worker, `DependencyFlowGraph` UI bugs, client `/auth/refresh` gap, and Monaco worker rejections. |
| **Selection Readiness (*CODERED'26 × Unisys*)** | **`72.4%`** | **`68% – 76%`** | Accounts for live judge walk-through polish, demo reliability, repo readiness, and pitch assets; pulled down by missing one-click demo seeder (cold start opens empty workspace), contradictory `"Docker Daemon: UNAVAILABLE"` banner beside `"34/34 Pass"`, Monaco Chrome `ErrorEvent`s, uninitialized `.git`, and unexecuted live M10 fix/rehearsal pass. |

### Exact Score Breakdown
| Engineering Sub-Domain | Weight | Score | Rationale |
| :--- | :---: | :---: | :--- |
| Parsing, Analysis & Rule Extraction (M1–M2) | `20%` | `90%` | Works end-to-end on `18` fixtures (`PAYCALC` verified live); `ast_builder.py` (`930` LOC) monolithic. |
| Translation, Self-Healing & Dependency Adapters (M3, M6) | `20%` | `85%` | Generates valid compilable Maven/Java 21 + immutable `v3` self-healing; `_translate_condition` falls back silently to `true`. |
| Differential Verification Engine & Containers (M4–M5) | `15%` | `88%` | Real Docker `34/34` `EQUIVALENT` proven live; deducted for P1 preflight telemetry bug (`health_service` / `system_info`). |
| Security, 4-Role RBAC, Audit Ledger & Traceability (M8) | `15%` | `85%` | RBAC `401/403/429` & `81/81 VERIFIED` hash chain proven; deducted for lockless `AuditEvent` race under 2 workers + no WORM anchoring. |
| Frontend M9.1 Workstation & API Integration | `15%` | `84%` | `15` routes zero overflow, `60/69` ops wired; deducted for missing column 2 & light-mode contrast in `DependencyFlowGraph`, 21 Monaco worker rejections, missing `401` refresh retry. |
| Packaging, CI/CD & Production Operability (M7) | `15%` | `80%` | All `3` Compose files valid, non-root Dockerfiles, CI pipeline strict; deducted for unmounted TLS template, missing prod verification worker, absent `.git`. |
| **Total Engineering Completion** | **`100%`** | **`86.1%`** | — |

| Selection Readiness Dimension | Weight | Score | Rationale |
| :--- | :---: | :---: | :--- |
| Live Verification & Self-Healing Proof | `25%` | `90%` | Real Docker GnuCOBOL vs Java `34/34` equivalence & M6 repair test pass proven. |
| First-Impression UI Credibility | `25%` | `60%` | `"Docker Daemon: UNAVAILABLE"` contradiction on Overview + broken Dependency Graph Java column + Light-mode contrast hurt technical credibility. |
| Frontend Stability & Clean DevTools Telemetry | `20%` | `72%` | Zero horizontal overflow & zero console errors, but `21` unhandled Monaco worker Promise `ErrorEvent`s + `4.24MB` bundle warning. |
| Demo Seeding & Reproducible Judge Flow | `15%` | `45%` | No `seed-demo` script in `scripts/`; clean cold boot shows `0` projects until manually created. |
| Git Hygiene, Docs & Selection Presentation | `15%` | `70%` | Strong internal technical docs (`22` existing files), but `.git` missing (`"git_commit": "unavailable"`) and pitch/rehearsal package still needed. |
| **Total Selection Readiness** | **`100%`** | **`72.4%`** | — |

---

## 2. Categories A–P Exhaustive Remaining Work Inventory

| Category | Status Label | Specific Remaining Items | Est. Effort (Hours) |
| :--- | :--- | :--- | :---: |
| **A. Core COBOL Parsing & Analysis** | `Complete and verified` | Modularize `ast_builder.py` (`930` LOC); broaden CICS/DB2 embedded diagnostics tests. | `4–8h` |
| **B. Business Rule Extraction & Dependency Modeling** | `Implemented but not fully verified` | Fix `DependencyFlowGraph.tsx` `dependency_id` vs UUID key mismatch (`"DEP-0001"`) so Column 2 Java Adapters render; harmonize `rules_with_java_mapping` vs test coverage attribution (`16.7%` vs `83.3%`). | `3–5h` |
| **C. COBOL-to-Java Codegen** | `Implemented but not fully verified` | Replace silent `true /* REVIEW_CONDITION */` fallback (`java_generator.py:716`) with explicit review stub/diagnostic; remove identical branch in `_java_var` (`lines 513-517`). | `3–6h` |
| **D. Verification Engine & Sandboxing** | `Implemented but not fully verified` | **Fix P1 bug**: `health_service.py:108` & `system_info_service.py:28` `.probe(cfg)` -> `EnvironmentPreflightService(cfg).probe()` / `.probe()`. | `1–2h` |
| **E. Self-Healing & Failure Analysis** | `Complete and verified` | Refactor `endpoints/repairs.py` (`889` LOC) orchestration into service classes; expose `get_diagnosis_detail` / `get_repair_detail` if drill-down needed. | `4–6h` |
| **F. Traceability & Auditability** | `Implemented but not fully verified` | Fix lockless sequence read in `audit/ledger.py:88-92` (`pg_advisory_xact_lock` / table lock) for safe `UVICORN_WORKERS > 1`; optional WORM/S3 hash anchoring for DBA threat model. | `3–8h` |
| **G. Auth, RBAC & Security** | `Implemented but not fully verified` | Implement automatic `401 -> POST /api/v1/auth/refresh` rotation & retry in `apiClient.ts`. | `2–4h` |
| **H. Frontend UI/UX & Polish** | `Partially implemented` | Fix Monaco Vite `MonacoEnvironment` worker config (eliminating 21 `ErrorEvent`s) + Vite `manualChunks` splitting (`4.24MB` -> `<1MB`); fix Porcelain Light React Flow node/canvas colors; fix mobile `API: ONLINE` wrap (`390x844`); delete dead `DeploymentPage.tsx`. | `5–8h` |
| **I. API & Integration Gaps** | `Implemented but not fully verified` | Wire or remove remaining 7 unwired/2 orphan routes (`auth/refresh` mandatory; rest cleanup/drilldown). | `2–4h` |
| **J. Testing, QA & E2E Coverage** | `Implemented but not fully verified` | Add Playwright/Chrome automated smoke CI check verifying `0` console/Promise `ErrorEvent`s across all 15 routes and multi-worker ledger stress test. | `6–10h` |
| **K. Deployment, HTTPS & Workers** | `Partially implemented` | Build dedicated `verification-worker` queue/service so M4/M5 runs securely under `docker-compose.prod.yml` without mounting `docker.sock` on API; wire `nginx.tls.conf` Compose override + run live `prod-up` verification. | `12–20h` |
| **L. Documentation & Runbooks** | `Implemented but not fully verified` | Document production TLS cert activation and worker queue setup; update stale status snippets in older milestone reports once M10 lands. | `3–5h` |
| **M. Demo Seeding & Judge Experience** | `Not implemented` | Add idempotent `scripts/seed-demo.ps1` + `.sh` (loading `PAYCALC` + pre-computed verification + audit chain, plus optional seeded `v2 -> v3` repair scenario) so fresh startups showcase a live populated workspace immediately. | `3–4h` |
| **N. Hackathon Presentation & Submission** | `Not implemented` | Initialize Git repository (`git init` + clean `.gitignore` + tagged release baseline), record fallback demo video, finalize 5-min pitch deck & timed Q&A sheet. | `6–10h` |
| **O. Refactoring & Technical Debt** | `Partially implemented` | Decompose `AuditPage.tsx` (`950` LOC), `MigrationStudioPage.tsx` (`943` LOC), `DashboardPage.tsx` (`630` LOC), `verifications.py` (`700` LOC), `migrations.py` (`587` LOC). | `12–20h` |
| **P. Post-Hackathon Enterprise Scaling** | `Future scope` | Multi-program JCL batch DAG orchestration, VSAM/DB2/CICS runtime adapters, WORM audit sink, Prometheus metrics + OpenTelemetry tracing, Kubernetes Helm charts. | `40h+` |

---

## 3. Timeline & Effort Scenarios

| Scenario | Scope | Optimistic | Realistic | Conservative |
| :--- | :--- | :---: | :---: | :---: |
| **Minimum Viable Hackathon Submission (`M10` Only)** | Fix P1 preflight `TypeError`, fix `DependencyFlowGraph` Column 2 + Light contrast, fix Monaco `MonacoEnvironment` + bundle split, implement `apiClient` 401 refresh, create `seed-demo` script, initialize `.git`, fix ledger advisory lock, timed live demo rehearsal. | `14 hrs` (`2 days`) | `22 hrs` (`3 days`) | `32 hrs` (`4–5 days`) |
| **Full Enterprise Production Release (`M10–M14`)** | Includes `M10` + dedicated isolated `verification-worker`, active TLS override verification, CI Playwright regression gate, parser/generator edge hardening, router/UI refactoring (`A–O`). | `68 hrs` (`9–10 days`) | `104 hrs` (`14–16 days`) | `152 hrs` (`20–24 days`) |

---

## 4. Recommended Post-Audit Roadmap (M10 – M14)

- **Milestone M10 — System Stabilization, Demo Seeding & Integration Defect Fix *(IMMEDIATE NEXT MILESTONE)***:
  Fix `health_service.py` & `system_info_service.py` `.probe()` `TypeError`; fix `DependencyFlowGraph.tsx` key lookup & Porcelain Light contrast; configure Vite `MonacoEnvironment` + manual chunks; wire `apiClient.ts` `401 -> /auth/refresh`; lock `AuditLedgerService` sequence allocation; delete `DeploymentPage.tsx`; initialize Git; add `scripts/seed-demo.ps1/.sh`.
- **Milestone M11 — Compiler & Verification Coverage Hardening**:
  Replace `java_generator.py:716` silent `true` condition fallback with explicit diagnostic stub; remove `_java_var` duplicate branch; align traceability rule-to-Java attribution metric (`16.7%` vs `83.3%`); add automated Playwright Chrome console/exception gate.
- **Milestone M12 — Production Worker Isolation & TLS Operations**:
  Introduce asynchronous Redis/DB-backed `verification-worker` container for `docker-compose.prod.yml` so M4/M5 differential testing runs securely without `docker.sock` on the public API container; activate `nginx.tls.conf` Let's Encrypt / local PKI override and verify full `prod` stack health.
- **Milestone M13 — Hackathon Packaging & Presentation Readiness**:
  Dry-run timed 5-minute judge flow from cold start -> seeded `PAYCALC` + live `v2->v3` self-healing + RBAC `403` segregation + ZIP evidence export; prepare fallback screen-capture video and architecture/risk FAQ.
- **Milestone M14 — Architectural Refactoring & Enterprise Extension**:
  Split `ast_builder.py`, `java_generator.py`, `repairs.py`, `verifications.py`, `AuditPage.tsx`, and `MigrationStudioPage.tsx`; add external WORM audit log anchoring and expanded CICS/DB2/VSAM runtime semantics.

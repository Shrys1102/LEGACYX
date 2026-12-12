# LEGACYX — Audit Evidence Index & Artifact Manifest

**Audit Date**: 2026-12-04  
**Workspace Constraint Honored**: Strict read-only diagnostic execution during Phases 0–15. Zero source code, Dockerfiles, or existing `docs/` files were modified. All ephemeral audit containers (`legacyx-audit-pg`, `legacyx-audit-fe`) and local uvicorn/vite audit processes were torn down cleanly.

---

## 1. Automated Verification Runs Recorded During Audit

| Run Type | Command / Tool / Task | Observed Result | Timestamp / Context |
| :--- | :--- | :--- | :--- |
| **Python Dependency Integrity** | `backend\.venv\Scripts\python.exe -m pip check` | `"No broken requirements found."` (`Python 3.14.7`) | Phase 0 (Pre-audit baseline) |
| **Backend Full Pytest Suite** | `pytest -v` in `backend/` (`task-2377`) | **`62 passed, 0 failed, 0 skipped`** in **`1244.94s`** (includes real GnuCOBOL + Java 21 Docker differential & M6 self-healing `test_verification_real_tooling.py`) | Zero code edits between run and audit report authoring |
| **Frontend Typecheck, Unit Tests & Prod Build** | `npm run typecheck`, `npm test`, `npm run build` in `frontend/` (`task-2378`) | `tsc --noEmit` & `tsc -b` (`0` errors); Vitest **`8` test files / `28` tests passed** in `8.27s`; Vite `6.4.6` built `3,475` modules in `51.83s` (emits `4,236.12 kB` / `1,020.86 kB` gzip bundle warning) | Zero code edits between run and audit report authoring |
| **Compose Syntax Validation** | `docker compose -f docker-compose.yml / .prod.yml / .verification.yml config --quiet` | All `3` exit code `0` | Phase 0 & Phase 9 |
| **Local Docker Images Present** | `docker images` | `codered26-frontend:latest` (`74.8MB`), `codered26-backend:latest` (`359MB`), `codered26-db-migrate:latest` (`359MB`), `legacyx-java-runner:latest` (`669MB`), `legacyx-cobol-runner:latest` (`472MB`) | Phase 0 & Phase 9 |

---

## 2. Live E2E, RBAC, API & Browser Capture Artifacts (`scratch/`)

All raw machine-captured audit JSON traces and Chrome DevTools screenshots reside in the session artifact workspace (`~/.gemini\antigravity\brain\c1ee7ae6-6309-45f2-a08a-8ce46c85c8ae\scratch\`):

| Artifact Path | Contents & Purpose |
| :--- | :--- |
| `scratch/e2e_rbac_results.json` (`179` lines) | Live 21-step E2E JSON proof (`PAYCALC.cbl` + `PAYREC.cpy`, project `715764fa-3767-44ac-85bb-fe4bce4cda27`, `34/34 EQUIVALENT`, `TC-0001` sample COBOL vs Java comparison, `8,835`-byte ZIP SHA-256 sums, `secret_leak_found: false`, `81/81 VERIFIED` ledger, `13` RBAC/security status checks `[401, 409, 200, 401, 200, 401, 401x5->429, 403x5, 200]`). |
| `scratch/api_audit_full.json` (`866` lines) | Complete `69`-operation / `64`-path FastAPI-to-TypeScript-service-to-React-component integration mapping (`60` wired, `7` unwired, `2` orphan wrappers). |
| `scratch/ui_browser_audit.json` (`1,283` lines) | Chrome CDP route inspection metrics across all `15` routes, viewports, dark/light themes, `console_errors: []`, and `21` Monaco `editorWebWorkerMain.js` Promise `ErrorEvent` records. |

### Visual Browser Screenshots (`scratch/screenshots/` — `22` PNG Captures)
1. `01_overview_1920x1080_dark.png` — Route `/`, `1920x1080` Dark
2. `02_projects_1920x1080_dark.png` — Route `/projects`, `1920x1080` Dark
3. `03_studio_1920x1080_dark.png` — Route `/studio`, `1920x1080` Dark
4. `04_analysis_1920x1080_dark.png` — Route `/analysis`, `1920x1080` Dark
5. `05_rules_1920x1080_dark.png` — Route `/rules`, `1920x1080` Dark
6. `06_dependencies_1920x1080_dark.png` — Route `/dependencies`, `1920x1080` Dark (shows missing Adapter Column 2)
7. `07_verification_1920x1080_dark.png` — Route `/verification`, `1920x1080` Dark
8. `08_failures_1920x1080_dark.png` — Route `/failures`, `1920x1080` Dark
9. `09_repairs_1920x1080_dark.png` — Route `/repairs`, `1920x1080` Dark
10. `10_migration_1920x1080_dark.png` — Route `/migration`, `1920x1080` Dark
11. `11_traceability_1920x1080_dark.png` — Route `/traceability`, `1920x1080` Dark
12. `12_audit_1920x1080_dark.png` — Route `/audit`, `1920x1080` Dark
13. `13_evidence_1920x1080_dark.png` — Route `/evidence`, `1920x1080` Dark
14. `14_settings_1920x1080_dark.png` — Route `/settings`, `1920x1080` Dark
15. `15_profile_1920x1080_dark.png` — Route `/profile`, `1920x1080` Dark
16. `overview_1440x900_dark.png` — Route `/`, `1440x900` Dark
17. `studio_1366x768_dark.png` — Route `/studio`, `1366x768` Dark (tight horizontal Split View)
18. `overview_390x844_mobile_dark.png` — Route `/`, `390x844` Mobile Dark (2-line `API: ONLINE` badge wrap)
19. `overview_1920x1080_light.png` — Route `/`, `1920x1080` Porcelain Light
20. `dependencies_1920x1080_light.png` — Route `/dependencies`, `1920x1080` Porcelain Light (selected node contrast failure)
21. `studio_1920x1080_light.png` — Route `/studio`, `1920x1080` Porcelain Light
22. `modal_command_palette_light.png` — `CommandPalette` modal overlay in Porcelain Light

---

## 3. Master Audit Deliverables Created (`docs/`)

1. [LEGACYX_MASTER_AUDIT.md](../docs/LEGACYX_MASTER_AUDIT.md) — Executive summary, dual completion scores, critical blockers, & audit synthesis
2. [LEGACYX_IMPLEMENTATION_SCORECARD.md](../docs/LEGACYX_IMPLEMENTATION_SCORECARD.md) — Feature-by-feature M1–M9.1 verification matrix & code hotspots
3. [LEGACYX_FRONTEND_UX_AUDIT.md](../docs/LEGACYX_FRONTEND_UX_AUDIT.md) — 15-route Chrome inspection, Dark/Light themes, viewports, libraries & Vite bundle audit
4. [LEGACYX_API_INTEGRATION_AUDIT.md](../docs/LEGACYX_API_INTEGRATION_AUDIT.md) — All `69` FastAPI operations mapped to TypeScript services and UI routes
5. [LEGACYX_END_TO_END_AUDIT.md](../docs/LEGACYX_END_TO_END_AUDIT.md) — 21-step live pipeline execution, M6 self-healing proof & live demo readiness
6. [LEGACYX_SECURITY_DEPLOYMENT_AUDIT.md](../docs/LEGACYX_SECURITY_DEPLOYMENT_AUDIT.md) — Live 4-role RBAC matrix, ledger concurrency/trust boundaries, Docker/Compose/CI audit
7. [LEGACYX_REMAINING_WORK_ROADMAP.md](../docs/LEGACYX_REMAINING_WORK_ROADMAP.md) — Categories A–P effort breakdown, weighted scores, estimates & M10–M14 plan
8. [LEGACYX_SELECTION_READINESS_REPORT.md](../docs/LEGACYX_SELECTION_READINESS_REPORT.md) — *CODERED'26 × Unisys* PS 01 competitive evaluation across 10 capabilities
9. [LEGACYX_RISK_REGISTER.md](../docs/LEGACYX_RISK_REGISTER.md) — Prioritized engineering, UI, security & demo risk register
10. [LEGACYX_AUDIT_EVIDENCE_INDEX.md](../docs/LEGACYX_AUDIT_EVIDENCE_INDEX.md) — Complete test runs, JSON captures, screenshots & report links

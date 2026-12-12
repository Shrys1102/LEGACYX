# LEGACYX — Frontend & UI/UX Audit Report

**Audit Date**: 2026-12-04  
**Scope**: React `18.3.1` + TypeScript + Vite `6.4.6` SPA across `15` routes, Dark (*Obsidian Graphite*) & Light (*Porcelain Light*) themes, `4` viewports (`1920x1080`, `1440x900`, `1366x768`, `390x844`), Chrome DevTools console/exception instrumentation, bundle build analysis, and dependency inventory.

---

## 1. Visual Identity & Cross-Viewport Audit Matrix

All `15` routes rendered non-empty content and **zero horizontal overflow (`scrollW === innerW`)** across tested viewports. Zero `console.error` messages were emitted, but **21 uncaught Promise `ErrorEvent`s** occurred from Monaco web workers on editor-mounting routes.

| # | Route | Page Heading (`h1`) | Viewport & Theme Tested | Overflow (`scrollW > innerW`) | Runtime Errors / Visual Defects Observed |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `/` | `Platform Overview` | `1920x1080` Dark & Light, `1440x900` Dark, `390x844` Dark | `false` | **High**: Displays `"Docker Daemon: UNAVAILABLE"` right beside `"34/34 Pass"` due to backend P1 preflight `TypeError`. On `390x844`, topbar `"API: ONLINE"` pill wraps onto 2 lines. Empty state if DB lacks projects (no demo seeder). |
| 2 | `/projects` | `Projects` | `1920x1080` Dark | `false` | Clean table & KPI hierarchy; displays seeded `PAYCALC` workspace metrics cleanly. |
| 3 | `/studio` | `Migration Studio` | `1920x1080` Dark & Light, `1366x768` Dark | `false` | **High**: Triggers Monaco `editorWebWorkerMain.js` uncaught Promise `ErrorEvent`s. On `1366x768`, Split View compresses COBOL and Java code editors tightly horizontally, and bottom sidebar crowds User Profile block. |
| 4 | `/analysis` | `Code Analysis` | `1920x1080` Dark | `false` | Renders AST divisions & 9 variables; mounts `MonacoWorkbenchEditor` (emits Monaco worker rejections). |
| 5 | `/rules` | `Business Rules` | `1920x1080` Dark | `false` | Dense tabular rule inspector (`6` PAYCALC rules) with source trace viewer; `getBusinessRule` endpoint wrapper unused by detail view. |
| 6 | `/dependencies` | `Dependency Modernization Center` | `1920x1080` Dark & Light | `false` | **High**: `DependencyFlowGraph.tsx` drops Column-2 Java Adapter nodes (`adapter_runs.dependency_id` `"DEP-0001"` vs `inventories.id` UUID mismatch). **High (Light Mode)**: React Flow canvas stays dark while selected `DEP-0001` (`PAYREC.cpy`) node renders dark text `#14161a` on translucent emerald background, failing contrast readability. Also mounts Monaco workers. |
| 7 | `/verification` | `Verification Center` | `1920x1080` Dark | `false` | Displays `34/34` `PASSED_WITH_COVERAGE_GAPS`, `100.0%` match, and preflight status cleanly (`VERIFICATION` endpoint `/preflight` works directly). |
| 8 | `/failures` | `Failure Analysis & AI RCA Hypotheses` | `1920x1080` Dark | `false` | Clean empty/active states (`0` failures on baseline `v1`). |
| 9 | `/repairs` | `AI Self-Healing Studio` | `1920x1080` Dark | `false` | Displays human-approval workflow & patch lifecycle clearly; `get_diagnosis_detail` and `get_repair_detail` backend endpoints lack direct wrappers. |
| 10 | `/migration` | `Migration Workspace` | `1920x1080` Dark | `false` | Shows `v1` `7` Maven artifacts, `COMPILED` + `APPROVED` status, and code viewer; emits Monaco worker Promise rejections. |
| 11 | `/traceability` | `Traceability Center` | `1920x1080` Dark | `false` | **Medium**: Shows `"16.7% — 5 tested / 6 total"` (`rules_with_java_mapping = 1/6`), conflicting with Verification's `83.3%` rule coverage figure. |
| 12 | `/audit` | `Audit Reports` | `1920x1080` Dark | `false` | Displays hash-chained ledger (`81/81 VERIFIED`), SHA-256 tail hash, and sequence filter cleanly (`AuditPage.tsx` `950` LOC). |
| 13 | `/evidence` (`/deployment`) | `Evidence & Reports` | `1920x1080` Dark | `false` | Unified export center works for HTML & ZIP (`8,835` bytes); note `/deployment` routes here rather than dead `DeploymentPage.tsx`. |
| 14 | `/settings` | `Settings & Environment` | `1920x1080` Dark | `false` | **High**: Shows host `GnuCOBOL/Java/Maven: MISSING` without Docker runner status because `/api/v1/system/info` fails preflight call silently. |
| 15 | `/profile` | `User Profile & RBAC Identity` | `1920x1080` Dark | `false` | Role badge, login, dev-bootstrap, user directory, and role switcher render cleanly; missing auto-refresh leaves stale JWT after `30m`. |
| — | `CommandPalette` (`⌘K` / Modal) | Quick Search & Navigation | `1920x1080` Light | `false` | High polish, accessible overlay, crisp Porcelain Light typography (`modal_command_palette_light.png`). |

---

## 2. Frontend Technology & Library Audit (Phase 4)

Installed package versions verified from `frontend/package-lock.json` and `frontend/package.json`:

| Capability / Library Checked | Installed Version | Actual Status in Codebase |
| :--- | :--- | :--- |
| React / React Router / React Query | `react 18.3.1`, `react-router-dom 6.30.6`, `@tanstack/react-query 5.108.4` | Active across all `15` routes (`verified`). |
| Tailwind CSS / Build / Test | `tailwindcss 3.4.19`, `vite 6.4.6`, `vitest 2.1.9`, `@testing-library/react 16.3.3` | `tsc --noEmit` + `tsc -b` (`0` errors); `8` test files / `28` tests passed (`8.27s`, `task-2378`). |
| Monaco Editor | `@monaco-editor/react 4.7.0`, `monaco-editor 0.58.0` | Mounted in `MonacoWorkbenchEditor.tsx`, but **lacks `MonacoEnvironment.getWorker` setup**, causing `21` uncaught `blob:` dynamic import Promise rejections in Chrome + `4.24 MB` main JS bundle. |
| React Flow | `@xyflow/react 13.0.3` | Used for rule graph (`/rules`) and dependency graph (`/dependencies`); suffers from UUID vs `DEP-0001` lookup bug and Porcelain Light contrast mismatch. |
| Motion & Dialog/Tooltip Primitives | `motion 14.14.0`, `@radix-ui/react-dialog 1.3.1`, `@radix-ui/react-tooltip 1.4.1`, `lucide-react 0.468.0` | Active in Command Palette, dialogs, and navigation shell. |
| `recharts` | **NOT INSTALLED** | **Missing**: Charts/KPI visualizations rely on custom SVG/CSS bars and numeric cards rather than `recharts`. |
| `shadcn/ui` | **NOT INSTALLED** | **Missing**: Custom UI components (`Panel`, `StatusBadge`, `EmptyState`, etc.) replace shadcn component primitives. |

### Dead Code & Bundle Hygiene Findings
1. **Unreachable Dead Route File**: `frontend/src/features/deployment/DeploymentPage.tsx` (`47` LOC, displaying `"PHASE 5 MODULE"` placeholder copy) is unreferenced because `/deployment` redirects/renders `EvidenceReportsPage`.
2. **Vite Production Bundle Size**: `npm run build` (`vite 6.4.6`, `task-2378`) transformed `3,475` modules in `51.83s`, producing a single `4,236.12 kB` (`1,020.86 kB` gzip) JavaScript bundle warning due to unsplit `monaco-editor` + `@xyflow/react` vendor chunks.

---

## 3. Critical UI/UX & Client Defects Prioritized

1. **Defect UX-01 (High — Functional + Visual)**: `DependencyFlowGraph.tsx` matches `adapter_runs` using `run.dependency_id` (`"DEP-0001"`) against `inventory.id` (UUID), causing Java adapters never to render in Column 2.
2. **Defect UX-02 (High — Contrast / Light Theme)**: On `/dependencies` in Porcelain Light (`dependencies_1920x1080_light.png`), dark graph canvas + dark ink `#14161a` on translucent emerald node `DEP-0001` severely degrades readability.
3. **Defect UX-03 (High — Runtime Reliability)**: `21` unhandled Promise rejections (`Uncaught TypeError: Failed to fetch dynamically imported module ... editorWebWorkerMain.js#editorWorkerService` from `blob:`) recorded across `/studio`, `/analysis`, and `/dependencies`. Falls back to main thread but degrades DevTools cleanliness and worker responsiveness.
4. **Defect UX-04 (High — Trust Contradiction)**: Overview (`/`) and Settings (`/settings`) display `"Docker Daemon: UNAVAILABLE"` / missing tooling while Verification Center shows `34/34 Pass` (`sandbox_ready: True`). Root cause is backend `TypeError` in `health_service.py` / `system_info_service.py`.
5. **Defect UX-05 (Medium — Session UX)**: `apiClient.ts` exports `getRefreshToken()` yet never retries `401` responses against `POST /api/v1/auth/refresh`, dropping sessions after the `30`-minute JWT TTL.
6. **Defect UX-06 (Low — Responsive / Polish)**: `390x844` topbar badge `"API: ONLINE"` wraps onto 2 lines (`overview_390x844_mobile_dark.png`); `1366x768` Studio split pane feels horizontally constrained (`studio_1366x768_dark.png`).

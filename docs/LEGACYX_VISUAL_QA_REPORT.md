# LEGACYX — Visual QA, Cross-Viewport & Contact Sheet Report

## 1. Automated Unit, Typecheck & Build Verification (Post-Final-Edit)
Executed after the final edit to [MigrationStudioPage.tsx](../frontend/src/features/studio/MigrationStudioPage.tsx):

- `npm run typecheck` (`tsc --noEmit`): **Passed** (`exit 0`, zero TypeScript errors).
- `npm test` (`vitest run`): **Passed** — `9` test files passed, `31/31` assertions green (`M11PrimitivesAndAuth.test.tsx`, `VerificationPage.test.tsx`, `M6Pages.test.tsx`, `RulesPage.test.tsx`, `AnalysisPage.test.tsx`, `MigrationPage.test.tsx`, `AuditPage.test.tsx`, `EnterprisePages.test.tsx`, `App.test.tsx`).
- `npm run build` (`tsc -b && vite build`): **Passed** in `20.02s` cleanly outputting production chunks into `frontend/dist/`.
- Backend `pytest -q -k "not real_tooling"`: **Passed** (`69 passed, 1 deselected`, `66.43s`). Note: the Docker container tooling integration test (`test_verification_real_tooling.py`) was deselected in the verification pass because an earlier run stalled waiting on Docker container execution; live Docker availability (`legacyx-cobol-runner:latest` + `legacyx-java-runner:latest`) was subsequently confirmed ready (`Local Docker sandbox images available: True`) during isolated QA.

---

## 2. Live Authenticated Full-Database Browser QA (`m11_live_qa.py`)
Executed against an isolated PostgreSQL 16 container (`:5434`), Alembic `0007_m8_audit_auth_traceability` head migration, live Uvicorn API (`:8000`), production `vite preview` bundle (`:5173`), and seeded projects (`Core Payroll COBOL` with `PAYCALC.cbl` + `PAYREC.cpy`, extracted business rules, Java 21 migration `v1`, verification report, diagnosis/repair, and `Retail File I/O Suite`):

| Metric | Observed Result |
| --- | --- |
| Total Automated Browser Captures | `45` core route/viewport captures + `3` interactive captures (`00_command_palette`, `03_studio_drawer`, `14_settings_env`) |
| Routes Covered | All `15` primary routes (`/`, `/projects`, `/studio`, `/analysis`, `/dependencies`, `/rules`, `/migration`, `/verification`, `/failures`, `/repairs`, `/traceability`, `/evidence`, `/audit`, `/settings`, `/profile`) |
| Themes Tested | **Graphite Dark** (`1920x1080`, `1366x768`, `390x844`) & **Porcelain Light** (`1920x1080`, `1440x900`, `390x844`) |
| Console Errors / Uncaught Exceptions | `0` console errors, `0` uncaught exceptions |
| Asset / `/favicon.svg` HTTP Errors | `0` (`5xx` or `/assets/*` / `favicon` `4xx`) |
| Horizontal Overflow (`scrollWidth > innerWidth + 1`) | `0` routes (`overflow_routes: []` across desktop, laptop, and `390x844` mobile) |
| Interactive Drawer & Tabs Verified | `studio_drawer_toggled: true`; `settings_tabs`: `["All Sections", "Appearance", "Workspace", "Environment", "Integrations", "Security", "Notifications"]` |

### 2.1 Contact Sheet Inspection
- **Graphite Dark 15-Route Contact Sheet** (`2400x1180`, 5x3 grid): [contact_sheet_dark_15routes.png](screenshots/contact_sheet_dark_15routes.png)
- **Porcelain Light 15-Route Contact Sheet** (`2400x1180`, 5x3 grid): [contact_sheet_light_15routes.png](screenshots/contact_sheet_light_15routes.png)
- **Full-Resolution Visual Spot-Checks**:
  - [dark_1920x1080_03_studio_drawer.png](local-qa-scratch/screenshots_m11/dark_1920x1080_03_studio_drawer.png): verified COBOL fixed-format ruler, multi-file tabs, Monaco Java 21 pane, and expanded Output & Verification Console drawer.
  - [dark_1920x1080_11_traceability.png](local-qa-scratch/screenshots_m11/dark_1920x1080_11_traceability.png) and [light_1920x1080_11_traceability.png](local-qa-scratch/screenshots_m11/light_1920x1080_11_traceability.png): verified React Flow zoom `<Controls position="top-right" />` sit completely clear of stage nodes `1`–`15`.
  - [dark_1920x1080_14_settings.png](local-qa-scratch/screenshots_m11/dark_1920x1080_14_settings.png): verified 6-section Settings architecture and host telemetry cards.
  - [dark_390x844_03_studio.png](local-qa-scratch/screenshots_m11/dark_390x844_03_studio.png): verified responsive mobile tab switcher (`Code Editors / Files (9) / Inspector`) with `390px` exact viewport fit.

---

## 3. Live Playwright MCP Verification (`@playwright/mcp@latest` `1.66.0-alpha-2026-11-18`)
Executed via stdio MCP against the local Vite dev server (`http://localhost:5173`):
- **Discovered MCP Tools**: `25` (`browser_navigate`, `browser_resize`, `browser_evaluate`, `browser_console_messages`, `browser_take_screenshot`, `browser_snapshot`, etc.).
- **Checks Executed**: `39` route/theme/viewport checks across all 15 routes (`1920x1080` dark & light) plus `1440x900`, `1366x768`, and `390x844` responsive breakpoints.
- **Overflow & Headings**: `overflows: []` (`0`), `missing_h1: []` (`0`).
- **Interactive Shell & ARIA**: Sidebar collapse/expand verified (`sidebarToggleWorked: true`), Command Palette verified (`paletteOpen: true`), and `12,874`-char ARIA accessibility tree captured cleanly.
- **Unauthenticated Dev Notes (Honest Scope)**: Because `AUTH_ENABLED=true` is active without a signed-in JWT in the fresh Playwright profile, unauthenticated `/api/v1/projects` calls expectedly logged `401 (Unauthorized)` handled cleanly by `ErrorBanner` (visually verified in [pw_light_390x844_03_studio.png](local-qa-scratch/playwright_mcp_shots/pw_light_390x844_03_studio.png)). On the initial `/` dev-server load, Chromium also emitted one default `/favicon.ico` `404` probe alongside the linked `/favicon.svg` icon (resolved as `0` asset errors on the production `vite preview` pass).

# LEGACYX M11 — Live Browser Visual & Functional QA Report

## 1. Test Environment & Live Execution Setup

- **Build Under Test**: Production `vite preview` bundle served from `frontend/dist/` on `http://localhost:5173`.
- **Live Backend & Persistence**: Real FastAPI `uvicorn` (`http://127.0.0.1:8000`) connected to an ephemeral **PostgreSQL 16** container (`postgres:16-alpine` on isolated port `5434`, `alembic upgrade head` clean at `0007_m8_audit_auth_traceability`) and isolated scratch upload/generated storage directories so existing host workspace data remained completely untouched.
- **Seeded Workspaces**:
  - `Core Payroll COBOL`: Ingested `PAYCALC.cbl` + `PAYREC.cpy`, executed M2 Static Analysis (`1` program, `31` code lines, `AUTO_MIGRATABLE`), M3 Business Rules (`6` deterministic rules), M7 Dependency Modernization (`DEP-0001 PAYREC.cpy -> CopybookAdapter`), M4 Java 21 Codegen (`v1`), M5 differential test generation + report (`34` boundary/regression cases, `TOOLING_UNAVAILABLE` because `uvicorn` child `PATH` excluded the Docker CLI during QA seeding so verification completed deterministically in ~1.5s without waiting on 30+ container builds), and M6 Diagnosis + Repair proposal (`Attempt 1/3`).
  - `Retail File I/O Suite`: Ingested `FILEPROC.cbl` + `DECPREC.cbl`, executed static analysis and dependency modernization.
- **Browser Harness**: Headless Chromium (`C:\Program Files\Google\Chrome\Application\chrome.exe`) driven via Chrome DevTools Protocol (`--headless=new --no-proxy-server`), verifying runtime telemetry, console logs, unhandled JS exceptions, HTTP errors, and `document.documentElement.scrollWidth <= window.innerWidth + 1`.

## 2. Automated Coverage Matrix (`qa_summary.json`)

| Sweep Scope | Viewport | Theme | Routes Covered | Captures |
| --- | --- | --- | --- | --- |
| Full Application Desktop | `1920x1080` | Graphite Dark | All 15 routes (`/` .. `/profile`) + `⌘K` Palette | 16 (`15` + `1` overlay) |
| Full Application Desktop | `1920x1080` | Porcelain Light | All 15 routes (`/` .. `/profile`) | 15 |
| Laptop Compact | `1366x768` | Graphite Dark | `/`, `/studio`, `/dependencies`, `/verification`, `/audit` | 5 |
| Standard Desktop | `1440x900` | Porcelain Light | `/`, `/projects`, `/studio` | 3 |
| Mobile Responsive | `390x844` | Graphite Dark & Porcelain Light | `/`, `/projects`, `/studio`, `/verification`, `/audit` | 7 |
| **Total Verified Captures** | — | **Both Themes** | **All 15 Routes** | **46 Captures (45 indexed + Palette)** |

### Live Runtime Telemetry Results

- **Console Errors (`Runtime.consoleAPICalled` error)**: `0`
- **Uncaught Exceptions (`Runtime.exceptionThrown`)**: `0` (verified **0** Monaco `editorWebWorkerMain.js` Promise `ErrorEvent` crashes)
- **Asset/Server HTTP Errors (`>=500` or `/assets/` `>=400`)**: `0`
- **Horizontal Overflow Routes (`scrollWidth > innerWidth + 1`)**: `0` (`overflow_routes: []`)
- **All 15 Route `<h1>` Headings Verified**: Every visited route rendered its exact expected `<h1>` in live Chromium DOM (`Platform Overview`, `Projects`, `Migration Studio`, `Code Analysis`, `Dependency Modernization Center`, `Business Rules`, `Migration Workspace`, `Verification Center`, `Failure Analysis & AI RCA Hypotheses`, `AI Self-Healing Studio`, `Traceability Center`, `Evidence & Reports`, `Audit Reports`, `Settings & Environment`, `User Profile & RBAC Identity`).

## 3. Defects Discovered & Fixed During Live Visual QA

Direct inspection of captured PNG frames uncovered four concrete UI defects that unit tests alone did not catch, all of which were fixed cleanly and re-verified on re-capture:

1. **Dependencies MiniMap Overlap**: On `/dependencies`, React Flow `<MiniMap />` overlapped the lower-right corner of the `CopybookAdapter` Column-2 node. Adjusted `fitViewOptions={{ padding: 0.3 }}`, raised canvas height to `h-[410px]`, and constrained MiniMap to `108×68 px`.
2. **Traceability Bottom Node Tightness**: On `/traceability`, bottom-row stages (`9-10`, `12-13`, `14-15`) touched the lower viewport border. Raised `ProvenanceFlowGraph` canvas height from `h-[315px]` to `h-[355px]` with `fitViewOptions={{ padding: 0.2 }}`.
3. **Fixed-Format 80-Column Ruler Wrapping on Mobile**: On `390x844` Migration Studio, the COBOL column ruler wrapped onto multiple lines. Added `overflow-x-auto whitespace-nowrap` in `CobolCodeViewer.tsx`.
4. **React Flow Canvas Background in Porcelain Light**: React Flow canvas background remained dark charcoal when switching to `.theme-light`. Added `.react-flow, .react-flow__background { background-color: rgb(var(--color-canvas)) !important; }` in `frontend/src/styles/index.css`, and tuned initial Studio side pane widths (`228px` / `292px`) for `1366x768` split-editor breathing room.

## 4. Remaining Minor Observations & Cleanup Status

- **Remaining Low-Severity Observation**: In `light_1920x1080_11_traceability.png`, React Flow's bottom-left zoom `<Controls>` box slightly touches the left border of node `9-10. SANDBOX RUNS` before pan/zoom (low impact; interactive zoom/fit-view controls remain usable).
- **Clean Ephemeral Teardown**: Ephemeral Postgres container `legacyx-m11-pg`, temporary QA upload/generated storage, Chrome temporary profile, Uvicorn, and Vite preview processes were terminated automatically upon QA script completion; zero lingering background tasks or modified production databases remain.

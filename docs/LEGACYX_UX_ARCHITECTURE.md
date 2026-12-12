# LEGACYX — Enterprise Workstation UX Architecture

## 1. Navigation & Command Chrome ([AppShell.tsx](../frontend/src/components/layout/AppShell.tsx))
LEGACYX uses an IDE-inspired shell separating global navigation, workspace selection, live system probes, and high-density task canvases:

- **Collapsible Navigation Rail (`228px` expanded / `64px` collapsed)**:
  - **Workspace**: `/` (Overview), `/projects` (Projects), `/studio` (Migration Studio)
  - **Intelligence**: `/analysis` (Source Analysis), `/dependencies` (Dependencies), `/rules` (Business Rules)
  - **Verification**: `/migration` (Migration Versions), `/verification` (Verification Lab), `/failures` (Failure Analysis), `/repairs` (Repair Center)
  - **Governance**: `/traceability` (Traceability), `/evidence` (Evidence & Reports), `/audit` (Audit Ledger)
  - **System**: `/settings` (Settings), `/profile` (User Profile)
  - Mobile breakpoints (`<= 420px` / `< lg`) transition cleanly to an accessible slide-over navigation drawer triggered from the top chrome.
- **Persistent Top Bar (`TopBar.tsx`)**:
  - Active project switcher dropdown (`Core Payroll COBOL`, `Retail File I/O Suite`, etc.)
  - Global Command Palette trigger (`Cmd/Ctrl+K`, accessible search modal jumping across all 15 routes)
  - Live telemetry status badges (`API: ONLINE`, `PG: CONNECTED`, `SANDBOX: OFFLINE`)
  - Theme toggle (`Graphite Dark` <-> `Porcelain Light`) persisted in `localStorage` (`legacyx_theme_mode`)
  - Authenticated RBAC session badge (`ADMIN` / `LOCAL SESSION`)

---

## 2. Complete 15-Route Information Architecture ([router.tsx](../frontend/src/app/router.tsx))

| # | Route | Primary Persona / Purpose | Core Workstation Surface |
| --- | --- | --- | --- |
| 1 | `/` | Platform Lead / Architect | Overview control plane: active project onboarding, verification observability, approval queue, runtime readiness, recent audit events |
| 2 | `/projects` | Migration Engineer | Project inventory table, creation modal, format auto-detection controls, workspace selection |
| 3 | `/studio` | Senior COBOL/Java Engineer | Dual-language IDE: workspace tree, multi-file `openTabs`, COBOL column ruler + Java 21 Monaco viewers, 4-tab inspector (`Workflow`, `Structure`, `Rules & Deps`, `Validation`), and collapsible **Output & Verification Console** bottom drawer |
| 4 | `/analysis` | Static Analysis Engineer | Source code explorer, COBOL AST/IR telemetry, sections/paragraphs/data-items breakdown |
| 5 | `/dependencies` | Architecture Lead | Interactive `@xyflow/react` dependency topology + adapter inventory (`CopybookAdapter`, etc.) |
| 6 | `/rules` | Business Analyst / SME | Deterministic business rule cards, COBOL line provenance, AI interpretation, human review controls |
| 7 | `/migration` | Java Backend Architect | Versioned Java 21 artifact viewer, compilation status, unsupported-construct alerts, `LifecycleStateStrip` |
| 8 | `/verification` | QA / Verification Engineer | Preflight banner, differential test explorer, side-by-side stdout/exit-code comparison diff |
| 9 | `/failures` | Debugging Engineer | Failed verification cases, divergence diagnostics, AI RCA hypotheses |
| 10 | `/repairs` | Self-Healing Maintainer | Proposed repair patches, unified code diff preview, approval/rejection gates |
| 11 | `/traceability` | Technical Auditor | Lifecycle completeness strip + interactive 15-stage `@xyflow/react` Provenance Graph (`Controls` positioned `top-right`) + chain relationship inspector |
| 12 | `/evidence` (`/deployment` alias) | Release / Compliance Lead | Evidence bundle JSON/HTML export + release readiness checklist (`All 5 checks`) |
| 13 | `/audit` | Security & Compliance Officer | Scope selector, SHA-256 hash-chain integrity verification, audit event ledger timeline, RBAC actions |
| 14 | `/settings` | DevOps / Workspace Admin | 6-section organized control center (`All Sections`, `Appearance`, `Workspace`, `Environment`, `Integrations`, `Security`, `Notifications`) consuming live `useSystemInfoQuery`, `getVerificationPreflight`, and `getAuthToken` |
| 15 | `/profile` | Authenticated Operator | Identity summary, JWT sign-in/rotation panel, RBAC role matrix, governance retention info |

---

## 3. State Truthfulness & Error Boundaries
- Every route fetches directly from FastAPI `/api/v1/*` endpoints via TanStack Query (`@tanstack/react-query`) and JWT Bearer storage (`apiClient.ts`).
- When signed out under `AUTH_ENABLED=true`, workspaces render crisp, legible `ErrorBanner` alerts (`Unable to reach workspace API — Valid Bearer access token is required to access this endpoint.`) with a single-click `Retry` action rather than fabricated placeholder records.
- `MigrationStudioPage` guards nested `.compilation` and `.report` telemetry defensively with optional chaining (`migDetail.compilation?.status ?? migDetail.compilation_status`) so partial/empty states never crash the IDE chrome.

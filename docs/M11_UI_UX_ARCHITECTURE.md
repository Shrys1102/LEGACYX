# LEGACYX M11 — UI/UX Information Architecture

## 1. Global Application Shell & Navigation Topology

`AppShell.tsx` coordinates four persistent architectural zones without modifying backend API contracts or removing capabilities:

1. **Left Navigation Rail (`Sidebar.tsx`)**: Fixed `220px` collapsible desktop rail (with responsive mobile drawer under `lg`) grouped into five domain sections mirroring the M1–M8 engineering workflow:
   - **Workspace**: `Overview` (`/`), `Projects` (`/projects`), `Migration Studio` (`/studio`)
   - **Intelligence**: `Source Analysis` (`/analysis`), `Business Rules` (`/rules`), `Dependencies` (`/dependencies`)
   - **Verification**: `Verification Lab` (`/verification`), `Failure Analysis` (`/failures`), `Repair Center` (`/repairs`), `Migration Versions` (`/migration`)
   - **Governance**: `Traceability` (`/traceability`), `Audit Ledger` (`/audit`), `Evidence & Reports` (`/evidence`)
   - **System**: `Settings` (`/settings`), `User Profile` (`/profile`)
   - **Footer RBAC Identity Badge**: Displays current authenticated role (`ADMIN`, `ENGINEER`, `REVIEWER`, `AUDITOR`, or dev fallback) and quick Sign Out control.
2. **Global TopBar (`TopBar.tsx`)**: Sticky utility strip housing:
   - Dynamic `Breadcrumbs.tsx` path trail
   - Global active Workspace selector (`useWorkspace` synchronized across routes via `sessionStorage` + URL query params)
   - `⌘K` Command Palette trigger (`Search ⌘K`)
   - Porcelain Light / Graphite Dark toggle (`legacyx_theme_mode` / `.theme-light`)
   - Live telemetry pills: `API: ONLINE`, `PG: CONNECTED`, and `SANDBOX READY` / `SANDBOX: OFFLINE`
   - Manual refresh trigger for `/api/v1/health`, `/api/v1/system/info`, and `/api/v1/verifications/preflight`
3. **`⌘K` Command Palette (`TopBar.tsx`)**: Radix Dialog modal offering fast filtering across active projects, live workspace actions (theme toggle, sidebar collapse, telemetry sync), and direct route jumping across all 15 engineering screens.
4. **Main Workspace Canvas**: Scrollable single-page viewport constrained cleanly without horizontal overflow, wrapped in `<MotionConfig reducedMotion="user">` (`App.tsx`) and `React.lazy()` + `<Suspense>` (`router.tsx`).

## 2. Dead Code Removal & Consolidated Routing

- Removed unused legacy stub `frontend/src/features/deployment/DeploymentPage.tsx` (the `/deployment` route cleanly targets `EvidenceReportsPage` for release gates and compliance artifact bundles).
- All 15 active routes (`/`, `/projects`, `/studio`, `/analysis`, `/dependencies`, `/rules`, `/migration`, `/verification`, `/failures`, `/repairs`, `/traceability`, `/evidence`, `/deployment`, `/audit`, `/settings`, `/profile`) preserve their exact URL paths, query parameters (`projectId`, `project_id`, `migration_id`), and tested `<h1>` headings.

## 3. State Management, Auth & Data Flow Integrity

- **Zero Synthetic Fallbacks**: Every route fetches exclusively from existing FastAPI endpoints via `React Query` (`services/*Service.ts`). Where PostgreSQL, sandbox containers, or LLM keys are unavailable, interfaces explicitly show empty states or `TOOLING_UNAVAILABLE` warnings rather than fabricating equivalence or green readiness.
- **Single-Flight JWT Refresh (`apiClient.ts`)**: Concurrent `401 Unauthorized` responses from expired short-lived JWTs synchronize around one in-flight `POST /api/v1/auth/refresh` request (`refreshPromise`), rotate stored `sessionStorage` access + refresh tokens, and transparently replay queued requests; refresh failure clears the session cleanly.
- **Separation of Truth**: AI interpretations (`RulesPage`), AI RCA hypotheses (`FailureAnalysisPage`, `VerificationPage`), and compilation vs equivalence states (`MigrationPage`, `TraceabilityPage`, `DashboardPage`) are visually segregated so heuristics or compilation never impersonate differential equivalence proof.

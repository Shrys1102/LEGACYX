# LEGACYX — shadcn/ui MCP Integration & Component System Upgrade

## 1. MCP Connection & Registry Verification Status
The official shadcn MCP server was registered in `~/.gemini/config/mcp_config.json` alongside the existing `StitchMCP`, `context7`, and `playwright` servers:

```json
"shadcn": {
  "command": "npx",
  "args": ["-y", "shadcn@latest", "mcp"]
}
```

Verified live via stdio JSON-RPC against `frontend/`:
- **MCP Server**: `shadcn` (`version: 1.0.0`), CLI version **`4.24.1`**.
- **Discovered MCP Tools (7)**: `get_project_registries`, `list_items_in_registries`, `search_items_in_registries`, `view_items_in_registries`, `get_item_examples_from_registries`, `get_add_command_for_items`, `get_audit_checklist`.
- **Registry Check**: `get_project_registries` confirmed `@shadcn`; `search_items_in_registries`, `view_items_in_registries`, `get_item_examples_from_registries`, `get_add_command_for_items`, and `get_audit_checklist` all returned clean registry metadata and examples.

---

## 2. Stack Compatibility & Configuration
Context7 documentation (`/websites/ui_shadcn`) confirmed that existing React 18 + Tailwind CSS v3 projects remain fully supported using `tailwind-merge` v2 alongside CSS variables, while Tailwind v4-specific utilities (`tw-animate-css`, `@tailwindcss/vite`, `outline-hidden`) should not be forced blindly onto a Tailwind v3 pipeline.

- **Stack Versions (`frontend/package.json`)**:
  - `react` `^18.3.1`, `react-dom` `^18.3.1`, `typescript` `^5.6.3`, `vite` `^6.0.3`, `tailwindcss` `^3.4.16`
- **Added Runtime Dependencies**:
  - `radix-ui` `^1.8.2` (unified Radix primitives)
  - `cmdk` `^1.1.1`
  - `sonner` `^2.0.8`
  - `class-variance-authority` `^0.7.1`
  - `clsx` `^2.1.1`
  - `tailwind-merge` `^2.6.2` (Tailwind v3-compatible v2 branch)
- **Configuration Files**:
  - [components.json](../frontend/components.json) (`"style": "new-york"`, `"tsx": true`, `"rsc": false`, `"tailwind.config": "tailwind.config.js"`, `"tailwind.css": "src/styles/index.css"`, `"cssVariables": true`, `"iconLibrary": "lucide"`)
  - `@/*` path alias configured in [tsconfig.json](../frontend/tsconfig.json) and [vite.config.ts](../frontend/vite.config.ts)
  - `cn()` helper created in [utils.ts](../frontend/src/lib/utils.ts)
  - Vitest JSDOM polyfills (`scrollIntoView`, `hasPointerCapture`, `releasePointerCapture`) added in [testSetup.ts](../frontend/src/app/testSetup.ts)

---

## 3. Installed & Integrated Component Primitives (`frontend/src/components/ui/`)

| Component File | Role / Underlying Primitive | Wrapper / Route Usage |
| --- | --- | --- |
| [accordion.tsx](../frontend/src/components/ui/accordion.tsx) | `radix-ui` `Accordion` | Collapsible 15-Link Chain Inspector sections in `TraceabilityPage` |
| [alert.tsx](../frontend/src/components/ui/alert.tsx) | `cva` Alert / Title / Description | Powers `ErrorBanner`, `VerificationPage` sandbox warning, `SelfHealingPage` SoD notice, `DependenciesPage` & `TraceabilityPage` notices |
| [alert-dialog.tsx](../frontend/src/components/ui/alert-dialog.tsx) | `radix-ui` `AlertDialog` | Powers [ConfirmDialog.tsx](../frontend/src/components/ui/ConfirmDialog.tsx) (e.g., `SelfHealingPage` destructive patch rejection gate) |
| [badge.tsx](../frontend/src/components/ui/badge.tsx) | `cva` semantic badges | Available cleanly across status displays alongside `StatusBadge` |
| [breadcrumb.tsx](../frontend/src/components/ui/breadcrumb.tsx) | `radix-ui` `Slot` breadcrumb semantics | Powers [Breadcrumbs.tsx](../frontend/src/components/layout/Breadcrumbs.tsx) |
| [command.tsx](../frontend/src/components/ui/command.tsx) | `cmdk` + shadcn `Dialog` | Upgrades Global Command Palette (`Cmd/Ctrl+K`) in [TopBar.tsx](../frontend/src/components/layout/TopBar.tsx) |
| [dialog.tsx](../frontend/src/components/ui/dialog.tsx) | `radix-ui` `Dialog` | Powers `CommandDialog` and `MigrationStudioPage` "New Studio Workspace" modal |
| [dropdown-menu.tsx](../frontend/src/components/ui/dropdown-menu.tsx) | `radix-ui` `DropdownMenu` | Powers [DropdownMenu.tsx](../frontend/src/components/ui/DropdownMenu.tsx) (`AuditPage` "All Formats" bundle export menu) |
| [popover.tsx](../frontend/src/components/ui/popover.tsx) | `radix-ui` `Popover` | Upgrades "Recent Audit Activity" bell panel in [TopBar.tsx](../frontend/src/components/layout/TopBar.tsx) |
| [progress.tsx](../frontend/src/components/ui/progress.tsx) | `radix-ui` `Progress` | `DashboardPage` gate completion, `VerificationPage` rule coverage, `TraceabilityPage` & `AuditPage` completeness cards |
| [scroll-area.tsx](../frontend/src/components/ui/scroll-area.tsx) | `radix-ui` `ScrollArea` | Audit activity popover feed in [TopBar.tsx](../frontend/src/components/layout/TopBar.tsx) |
| [select.tsx](../frontend/src/components/ui/select.tsx) | `radix-ui` `Select` | Accessible Radix Select primitives aligned to theme inputs |
| [sheet.tsx](../frontend/src/components/ui/sheet.tsx) | `radix-ui` `Dialog` slide-over | Powers [Drawer.tsx](../frontend/src/components/ui/Drawer.tsx) |
| [sonner.tsx](../frontend/src/components/ui/sonner.tsx) | `sonner` `Toaster` | Mounted in [AppShell.tsx](../frontend/src/components/layout/AppShell.tsx), triggered via `useNotifications().notify()` |
| [table.tsx](../frontend/src/components/ui/table.tsx) | Semantic table primitives | Powers [DataTable.tsx](../frontend/src/components/ui/DataTable.tsx) |

---

## 4. Components Reused Without Replacement
To prevent regressions and retain domain ergonomics:
- **Specialist Engineering Surfaces**: [MonacoWorkbenchEditor.tsx](../frontend/src/components/code/MonacoWorkbenchEditor.tsx), `JavaCodeViewer.tsx`, `UnifiedDiffViewer.tsx`, `ProvenanceFlowGraph.tsx`, and `DependencyFlowGraph.tsx` were preserved untouched.
- **Accessible Domain Primitives**: [Button.tsx](../frontend/src/components/ui/Button.tsx), [Tabs.tsx](../frontend/src/components/ui/Tabs.tsx), [Tooltip.tsx](../frontend/src/components/ui/Tooltip.tsx), [Skeleton.tsx](../frontend/src/components/ui/Skeleton.tsx), [Sidebar.tsx](../frontend/src/components/layout/Sidebar.tsx), `StatusBadge.tsx`, `LifecycleStateStrip.tsx`, `MetricCard.tsx`, `PageHeader.tsx`, `Panel.tsx`, and native form `<Select>` in [FormControls.tsx](../frontend/src/components/ui/FormControls.tsx) remain intact.

---

## 5. Theme Integration (`Graphite Dark` & `Porcelain Light`)
Both theme tokens in [index.css](../frontend/src/styles/index.css) and [tailwind.config.js](../frontend/tailwind.config.js) bind shadcn tokens (`--background`, `--foreground`, `--card`, `--popover`, `--primary`, `--secondary`, `--muted`, `--destructive`, `--input`, `--ring`) to LEGACYX RGB channels with `<alpha-value>` support:
- **Graphite Dark (`:root`)**: Canvas `#101216` (`rgb(16, 18, 22)`), Surface `#191D24`, Elevated `#252B34`, Accent Gold `#D2B47A`, Text `#E6E8EC`.
- **Porcelain Light (`.theme-light`)**: Background `#F5F4F0` (`rgb(245, 244, 240)`), Surface `#FFFFFF`, Elevated/Secondary `#E6E4DE`, Accent `#927342`, Text `#24272C`.

---

## 6. Routes & Shell Updated
- **Global Shell**: [AppShell.tsx](../frontend/src/components/layout/AppShell.tsx), [TopBar.tsx](../frontend/src/components/layout/TopBar.tsx), [Breadcrumbs.tsx](../frontend/src/components/layout/Breadcrumbs.tsx), [useNotifications.tsx](../frontend/src/hooks/useNotifications.tsx).
- **Priority Routes**:
  1. **Overview** ([DashboardPage.tsx](../frontend/src/features/dashboard/DashboardPage.tsx))
  2. **Migration Studio** ([MigrationStudioPage.tsx](../frontend/src/features/studio/MigrationStudioPage.tsx))
  3. **Verification Lab** ([VerificationPage.tsx](../frontend/src/features/verification/VerificationPage.tsx))
  4. **Repair Center** ([SelfHealingPage.tsx](../frontend/src/features/repairs/SelfHealingPage.tsx))
  5. **Dependencies** ([DependenciesPage.tsx](../frontend/src/features/dependencies/DependenciesPage.tsx))
  6. **Traceability** ([TraceabilityPage.tsx](../frontend/src/features/traceability/TraceabilityPage.tsx))
  7. **Audit Ledger** ([AuditPage.tsx](../frontend/src/features/audit/AuditPage.tsx))

---

## 7. Verification Results (Post-Final-Edit)
- `npm run typecheck` (`tsc --noEmit`): **Passed** (`exit 0`).
- `npm test` (`vitest run`): **Passed** — `9` test files, `32/32` assertions passing (`M11PrimitivesAndAuth.test.tsx` expanded to verify `ConfirmDialog`, `Drawer`, `Badge`, `Alert`, `Progress`, `Accordion`, and `DropdownMenu`).
- `npm run build` (`tsc -b && vite build`): **Passed** in `19.39s` (`index-WZ5xO4F2.js`: `237.55 kB` / `76.13 kB` gzip; Monaco `editor.api-BvlUifSs.js`: `418.55 kB` gzip lazy-loaded).
- **Authenticated Playwright MCP QA** (`@playwright/mcp@latest` `1.66.0-alpha-2026-11-18` against seeded PG 16 + `vite preview`):
  - **`40` route/viewport checks** across all `15` routes (`1920x1080` Graphite Dark & Porcelain Light, `1366x768` Dark, `390x844` Light): `0` horizontal overflows (`overflows: []`), `0` missing `<h1>` tags (`missing_h1: []`), `0` non-favicon console errors (`errors: []`).
  - Verified exact computed body themes: `rgb(16, 18, 22)` / `rgb(230, 232, 236)` (Dark) and `rgb(245, 244, 240)` / `rgb(36, 39, 44)` (Light).
  - Verified live interactive states: `CommandDialog` (`[role="dialog"]`, search input), `Popover` (`Recent Audit Activity`), `ConfirmDialog` (`[role="alertdialog"]`), Migration Studio `Dialog` (`New Studio Workspace`), and `Sonner` toast (`[data-sonner-toast]`, `"Telemetry synchronized"`).

---

## 8. Known Limitations & Notes
1. **Repository Backup Scope**: The workspace folder has no `.git` repository (`Test-Path ".git"` was `False`); pre-integration backups of `frontend/src` and `frontend/package.json` were saved in the conversation scratch folder (`checkpoint_pre_shadcn_src`, `package.json.pre_shadcn.bak`).
2. **Radix DropdownMenu Synthetic DOM Clicks**: In automated `page.evaluate` checks, synthetic DOM `element.click()` on `AuditPage`'s `"All Formats"` `DropdownMenuTrigger` did not open `[role="menu"]` because Radix `DropdownMenu` listens for real `pointerdown` / keyboard `Enter`/`Space` events rather than synthetic DOM click calls.
3. **Form Select Strategy**: Existing filter/form `<select>` controls using [FormControls.tsx](../frontend/src/components/ui/FormControls.tsx) were preserved alongside [select.tsx](../frontend/src/components/ui/select.tsx) so existing React Testing Library `fireEvent.change` interactions continue functioning reliably.

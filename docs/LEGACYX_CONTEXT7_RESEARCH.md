# LEGACYX — Context7 MCP Library & Patterns Research Report

## 1. Context7 Integration Overview
`context7_context7` (`antigravity-plugins-partners/plugin/context7`) was configured at `https://mcp.context7.com/mcp/oauth` in `mcp_config.json` and queried live via `resolve-library-id` and `query-docs` to align LEGACYX frontend engineering with official up-to-date library documentation.

---

## 2. Verified Library Documentation Queries & Applied Architectural Patterns

| Library | Context7 ID & Docs Coverage | Researched Guidance | Application in LEGACYX |
| --- | --- | --- | --- |
| **Vite** | `/vitejs/vite` (`2,224` snippets) | Use `?worker` suffix imports (`docs/guide/features.md`) so heavy workers bundle into isolated static assets without blocking the main bundle | [MonacoWorkbenchEditor.tsx](../frontend/src/components/code/MonacoWorkbenchEditor.tsx) loads Monaco's core editor worker via Vite `monaco-editor/editor/editor.worker.js?worker` |
| **Monaco React** | `/suren-atoyan/monaco-react` (`240` snippets) | Configure `self.MonacoEnvironment.getWorker` cleanly before importing `monaco-editor/editor/editor.api.js` and language modules (`java`, `xml`, `findController`, `folding`, `bracketMatching`, `clipboard`) to bundle locally without external CDNs | Local zero-CDN Monaco bundle inside [MonacoWorkbenchEditor.tsx](../frontend/src/components/code/MonacoWorkbenchEditor.tsx), kept out of the initial route chunk (`editor.api`: `418.55 kB` gzipped lazy chunk) |
| **React** | `/reactjs/react.dev` (`5,030` snippets) | Wrap route-level `React.lazy()` dynamic imports inside `<Suspense fallback={...}>` for crisp bundle splitting | [router.tsx](../frontend/src/app/router.tsx) lazy-loads all 15 route page modules inside `<Suspense fallback={<LoadingState ... />}>` |
| **React Router** | `/remix-run/react-router` (v6.30.6 reference) | Enable future flags `<BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>` to opt in cleanly toward v7 transition & splat semantics | Applied in [App.tsx](../frontend/src/app/App.tsx) |
| **React Flow** | `/websites/reactflow_dev` (`2,387` snippets) | Keep `nodeTypes` and `edgeTypes` memoized or module-scoped; configure `<Controls position="top-right" ... />` (`PanelPosition`) and `fitViewOptions` cleanly | Applied in [ProvenanceFlowGraph.tsx](../frontend/src/features/traceability/components/ProvenanceFlowGraph.tsx) to keep controls clear of lower-row nodes (`9-10`) |
| **Tailwind CSS** | `/tailwindlabs/tailwindcss.com` (`2,385` snippets) | Define theme color tokens using CSS space-separated RGB channels wrapped with `rgb(var(--color-*) / <alpha-value>)` for runtime opacity modifier support | Implemented in [index.css](../frontend/src/styles/index.css) and [tailwind.config.js](../frontend/tailwind.config.js) |
| **Motion** | `/websites/motion_dev` (`4,441` snippets) | Wrap application chrome with `<MotionConfig reducedMotion="user">` to honor system reduced-motion accessibility settings automatically | Configured in [App.tsx](../frontend/src/app/App.tsx) alongside `@media (prefers-reduced-motion: reduce)` in [index.css](../frontend/src/styles/index.css) |
| **Vitest & Playwright** | `/vitest-dev/vitest` (`6,856`), `/websites/playwright_dev` (`6,638`) | Structure deterministic jsdom component tests (`vitest run`) alongside isolated multi-viewport Chromium checks and ARIA accessibility snapshots | `9` Vitest test suites (`31` tests) + `39`-check Playwright MCP QA pass |

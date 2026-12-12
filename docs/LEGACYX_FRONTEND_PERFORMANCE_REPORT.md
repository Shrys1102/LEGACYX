# LEGACYX — Frontend Architecture & Performance Report

## 1. Bundle & Code-Splitting Strategy
Configured cleanly in [vite.config.ts](../frontend/vite.config.ts) and [router.tsx](../frontend/src/app/router.tsx):

- **Route-Level Lazy Splitting (`React.lazy` + `<Suspense>`)**: All `15` feature route modules load on demand rather than inflating the initial entry chunk.
- **Manual Vendor Chunks (`rollupOptions.output.manualChunks`)**:
  - `react-vendor`: `react`, `react-dom`, `react-router-dom`
  - `query-vendor`: `@tanstack/react-query`
  - `flow-vendor`: `@xyflow/react`
  - `motion-vendor`: `motion`
- **Zero-CDN Local Monaco Bundling**: [MonacoWorkbenchEditor.tsx](../frontend/src/components/code/MonacoWorkbenchEditor.tsx) loads `monaco-editor/editor/editor.worker.js?worker` via Vite's native `?worker` pipeline and dynamically imports `editor.api.js`, `java`, `xml`, `findController`, `folding`, `bracketMatching`, and `clipboard` only when a code/IDE workspace mounts.

---

## 2. Production Build Telemetry (`tsc -b && vite build`)
Measured directly on the final verified codebase (`✓ built in 20.02s`):

| Chunk / Asset | Raw Size | Gzipped Size | Load Strategy |
| --- | --- | --- | --- |
| `dist/assets/index-zpOWLpGt.js` (App Shell + Entry) | `146.68 kB` | `48.05 kB` | Initial load |
| `dist/assets/react-vendor-CXeKFFrJ.js` | `157.88 kB` | `51.80 kB` | Initial vendor cache |
| `dist/assets/query-vendor-BBwW-Ht4.js` | `49.61 kB` | `15.20 kB` | Initial vendor cache |
| `dist/assets/motion-vendor-BX5N_3r0.js` | `129.83 kB` | `44.26 kB` | Initial vendor cache |
| `dist/assets/flow-vendor-D-biWvuh.js` | `252.15 kB` | `87.14 kB` | Lazy on `/dependencies` & `/traceability` |
| `dist/assets/editor.api-BvlUifSs.js` | `1,669.02 kB` | `418.55 kB` | Lazy on IDE/Code workspaces only |
| `dist/assets/textModel-kX33CGPC.js` | `718.26 kB` | `199.99 kB` | Lazy with Monaco editor |
| `dist/assets/AnalysisPage-_8UJxkzR.js` | `33.88 kB` | `9.02 kB` | Route lazy chunk |
| `dist/assets/MigrationStudioPage-1L_aRGuz.js` | `31.84 kB` | `8.09 kB` | Route lazy chunk |
| `dist/assets/AuditPage-CCKaBAJA.js` | `27.72 kB` | `7.36 kB` | Route lazy chunk |
| `dist/assets/VerificationPage-Cf6CQ1Wy.js` | `24.39 kB` | `6.49 kB` | Route lazy chunk |
| `dist/assets/RulesPage-Chjuy-GV.js` | `22.11 kB` | `6.30 kB` | Route lazy chunk |
| `dist/assets/DashboardPage-CEOI6Bjv.js` | `20.00 kB` | `5.45 kB` | Route lazy chunk |
| `dist/assets/DependenciesPage-o4KYB4qK.js` | `18.97 kB` | `5.93 kB` | Route lazy chunk |
| `dist/assets/MigrationPage-BpRJwubx.js` | `18.91 kB` | `5.35 kB` | Route lazy chunk |
| `dist/assets/SelfHealingPage-B-VgMJ3b.js` | `18.40 kB` | `5.05 kB` | Route lazy chunk |
| `dist/assets/TraceabilityPage-DuJGEG4h.js` | `14.96 kB` | `4.95 kB` | Route lazy chunk |
| `dist/assets/ProjectsPage-liTnG_s3.js` | `14.90 kB` | `4.88 kB` | Route lazy chunk |
| `dist/assets/SettingsPage-DOyA-2tE.js` | `14.05 kB` | `4.03 kB` | Route lazy chunk |
| `dist/assets/ProfilePage-DDgcybQ6.js` | `12.69 kB` | `3.78 kB` | Route lazy chunk |
| `dist/assets/FailureAnalysisPage-DU5skaDJ.js` | `12.28 kB` | `3.87 kB` | Route lazy chunk |
| `dist/assets/EvidenceReportsPage-DpuIQRNa.js` | `9.81 kB` | `3.52 kB` | Route lazy chunk |
| `dist/assets/MonacoWorkbenchEditor-C_eZzHRz.js` | `6.77 kB` | `2.94 kB` | Component lazy wrapper |

**Key Efficiency Outcome**: Overview (`DashboardPage`: `5.45 kB` gz), Projects (`4.88 kB` gz), Rules (`6.30 kB` gz), Audit (`7.36 kB` gz), and Settings (`4.03 kB` gz) load cleanly without paying the `418.55 kB` gz cost of `editor.api` or `87.14 kB` gz cost of `@xyflow/react`, keeping cold navigation lightweight across both dev and `vite preview`.

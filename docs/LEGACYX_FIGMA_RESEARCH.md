# LEGACYX — Figma MCP & Design Pattern Research Report

## 1. Figma MCP Connectivity & Verified Capabilities
Tested via `figma_figma` MCP (`whoami`, `list_shaders`, `list_generative_plugins`):

| Check | Observed Result |
| --- | --- |
| Account Identity (`whoami`) | `<redacted-user>` (`user_id: <redacted>`, `<redacted-email>`) |
| Team / Plan / Seat | `"<redacted-team>"`, `tier: "starter"`, `seat: "View"`, `role: "admin"` |
| Feature Flags Reported | `specs_enabled: true`, `code_layers_enabled: true` |
| Available Figma MCP Tools | 51 schemas indexed under `figma_figma` (`get_design_context`, `get_variable_defs`, `get_screenshot`, `get_metadata`, `use_figma`, `create_new_file`, `create_shader`, etc.) |
| Account Shaders / Plugins | `list_shaders`: `35` items; `list_generative_plugins`: `0` items |

**Seat Scope Observation**: The connected Figma account currently carries a `View` seat on a Starter plan, so design-system authoring was implemented directly as CSS custom properties and TypeScript/React primitives in `frontend/` rather than mutating any external Figma team file. No Figma design files were modified without explicit user selection.

---

## 2. Reference Benchmark Craftsmanship Probes (Playwright MCP Live Evaluation)
Public design references were inspected over Chromium via Playwright MCP (with CAPTCHA/challenge detection confirming `hasChallenge: false` across all three probes) to ground typography, contrast, and density decisions:

| Benchmark | Observed Computed `font-family` | Observed Computed `background-color` | Engineering Workstation Takeaways |
| --- | --- | --- | --- |
| `https://toolfolio.io/` | `Inter, system-ui, arial` | `rgb(8, 8, 8)` | Disciplined near-black surface separation paired with dense structured grid cards |
| `https://www.framer.com/` | `sans-serif` | `rgb(0, 0, 0)` | Restrained motion physics and crisp edge borders without ornamental clutter |
| `https://webflow.com/` | `"WF Visual Sans Variable", Arial, sans-serif` | `rgb(255, 255, 255)` | Clear hierarchy between primary headings, muted helper text, and interactive split panes |

---

## 3. Product Design Translation for LEGACYX
Instead of copying generic SaaS marketing layouts, LEGACYX applies an original two-theme developer workstation identity tailored to enterprise COBOL -> Java 21 migration and equivalence auditing:

1. **Dual-Theme Discipline (`Graphite Dark` + `Porcelain Light`)**:
   - `Graphite Dark` uses charcoal surfaces (`#101216` canvas, `#191D24` cards, `#252B34` elevated controls) paired with Warm Gold accent (`#D4A74A` / `212 167 74`) and emerald/amber/crimson semantic states (`#34D399`, `#F59E0B`, `#F87171`).
   - `Porcelain Light` provides a paper-bright alternative (`#F8F6F1` canvas, `#FFFFFF` cards, `#F0EDE6` elevated controls) with darkened accessible Warm Gold (`#9E7118` / `158 113 24` with `#FFFFFF` button ink) and WCAG-conscious semantic tones (`#047857`, `#B45309`, `#B91C1C`, `#1D4ED8`).
2. **IDE-Grade Information Density**:
   - Dedicated `/` Overview acts as a control-plane hub without hiding engineering detail.
   - `/studio` operates as a multi-pane workbench featuring workspace explorer, multi-file IDE tabs (`openTabs`), synchronized COBOL column ruler + Java 21 Monaco viewers, right-hand pipeline inspector, and a collapsible bottom **Output & Verification Console** drawer.
   - `/traceability` and `/dependencies` render interactive node-link graphs (`@xyflow/react`) with zoom controls positioned cleanly at `top-right` to avoid obscuring terminal stage nodes (`9-10`, `12-13`, `14-15`).
3. **Truthful State Representation**:
   - Every compiler badge (`COMPILED`, `TOOLING_UNAVAILABLE`, `COMPILE_FAILED`), differential verdict (`VERIFIED_EQUIVALENT`, `FAILED_EQUIVALENCE`), and host telemetry indicator (`API: ONLINE`, `PG: CONNECTED`, `SANDBOX: OFFLINE`) reflects real backend probes (`GET /api/v1/system/info`, `GET /api/v1/verification/preflight`, and JWT auth state) without synthetic metrics.

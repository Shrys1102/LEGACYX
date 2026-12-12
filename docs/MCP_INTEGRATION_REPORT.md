# LEGACYX — MCP Tooling & Design Intelligence Integration Report

## 1. Executive Summary

This report documents the inspection, backup, configuration, verification, and security posture of Model Context Protocol (MCP) integrations for the LEGACYX platform (`frontend/`, `backend/`), along with live Playwright MCP QA against the running LEGACYX stack (`http://localhost:5173` & `http://127.0.0.1:8000`) and enterprise IDE design research.

**Configuration Backup**: Existing global MCP configuration `~/.gemini\config\mcp_config.json` (which originally contained only `StitchMCP`) was backed up to `~/.gemini\config\mcp_config.json.bak` prior to adding `context7` and `playwright`.

---

## 2. Connected & Configured MCP Servers

| Server ID / Name | Source / Transport | Configuration Status | Authentication Status | Verified Operational Status |
| --- | --- | --- | --- | --- |
| `figma_figma` (`antigravity-plugins-partners/plugin/figma`) | Antigravity Plugin MCP (HTTP/OAuth) | Installed & active in live session | **Authenticated** (`<redacted-email>`, `<redacted-team>`, `tier: starter`, `seat: View`, `role: admin`) | **Verified Live**: `51` tool schemas discovered; `whoami`, `list_shaders` (`35` items), and `list_generative_plugins` executed cleanly via `call_mcp_tool`. |
| `StitchMCP` | Pre-existing in `mcp_config.json` (`npx -y mcp-remote https://stitch.googleapis.com/mcp`) | Preserved unmodified in `mcp_config.json` | Existing API key header preserved (redacted in reports) | Active in `<mcp_servers>`; left untouched per scope. |
| `playwright` (`@playwright/mcp@latest`) | Added to `mcp_config.json` (`command: npx`, `args: ["-y", "@playwright/mcp@latest"]`, Stdio) | Configured cleanly in `mcp_config.json` (default workspace isolation; `--allow-unrestricted-file-access` omitted) | Local browser automation (no credentials needed) | **Verified Live over Stdio JSON-RPC (`Playwright 1.66.0-alpha-2026-11-18`)**: `25` tools discovered via `tools/list`; `39` route/viewport/theme checks executed against `http://localhost:5173`. Requires new host session reload for native IDE `<mcp_servers>` injection. |
| `context7` (`context7_context7` via `antigravity-plugins-partners/plugin/context7` + `mcp_config.json` `https://mcp.context7.com/mcp/oauth`) | Plugin Installed & Active + OAuth URL configured in `mcp_config.json` | **Connected via Plugin** (Remote `/mcp/oauth` endpoint returns `401` requiring OAuth when called directly) | **Verified Live**: Discovered `resolve-library-id` & `query-docs`; tested live `/vitejs/vite` lookup (`2,224` snippets) and `?worker` TypeScript Web Worker docs query. |
| `github` (`https://api.githubcopilot.com/mcp/`) | Remote Streamable HTTP (not written to `mcp_config.json`) | **Not Configured** (blocked by missing host auth credentials) | **Unauthenticated (`401`)**: `missing required Authorization header`; no `gh` CLI, `GITHUB_TOKEN`, or `GH_TOKEN` present, and no `.git` repository detected | Exact failure and least-privilege remediation documented in Section 5. |

---

## 3. Verification Details & Discovered Tools

### A. Figma MCP (`figma_figma`)

- **Discovered Toolset (`51` schemas under `~/.gemini\antigravity\mcp\figma_figma\`)**:
  - *Auth, Session & Libraries*: `whoami`, `create_session`, `create_new_file`, `create_branch`, `send_feedback`, `get_libraries`
  - *Inspection*: `get_design_context`, `get_motion_context`, `get_screenshot`, `get_metadata`, `get_comments`, `get_variable_defs`, `get_figjam`
  - *Authoring & Generation*: `use_figma`, `generate_figma_design`, `generate_diagram`, `generate_image`, `generate_vector_illustration`, `upload_assets`, `download_assets`, `export_video`
  - *Design Systems & Code Connect*: `search_design_system`, `get_code_connect_map`, `add_code_connect_map`, `get_code_connect_suggestions`, `get_context_for_code_connect`, `send_code_connect_mappings`, `send_code_to_figma`
  - *Weave Workflows (14)*: `weave_list_tools`, `weave_get_tool_inputs`, `weave_run_tool`, `weave_get_tool_run_output`, `weave_cancel_tool_run`, `weave_upload_asset`, `weave_find_model`, `weave_run_model`, `weave_get_model_run_output`, `weave_build_workflow`, `weave_get_workflow`, `weave_get_node_catalog`, `weave_search_workspace`, `weave_request_report`
  - *Shaders & Generative Plugins (9)*: `list_shaders`, `list_file_shaders`, `get_shader`, `create_shader`, `update_shader`, `list_generative_plugins`, `get_generative_plugin`, `create_generative_plugin`, `update_generative_plugin`
- **Read & Write Scope Assessment**:
  - Live `whoami`, `list_shaders` (`35` built-in shader fills/effects), and `list_generative_plugins` (`0` user plugins) succeeded with zero mutations.
  - File/component/variable inspection tools (`create_session`, `get_metadata`, `get_design_context`, `get_variable_defs`, `get_libraries`, `search_design_system`) require an explicit Figma document `fileKey` / `nodeId` from a Figma URL; the MCP schema does not provide a `list_files` endpoint to browse files without a key.
  - Authoring tools (`create_new_file`, `use_figma`, `create_branch`) exist in the tool schema, but `whoami` reports `seat: "View"` on `"<redacted-team>"` (`starter` tier), meaning editing shared team design files typically requires an Editor/Full seat upgrade. No existing Figma files were modified or created.

### B. Playwright MCP (`@playwright/mcp@latest`)

- **Discovered Toolset (`25` tools via live `initialize` + `tools/list` stdio JSON-RPC)**:
  `browser_close`, `browser_resize`, `browser_console_messages`, `browser_handle_dialog`, `browser_emulate_media`, `browser_evaluate`, `browser_file_upload`, `browser_drop`, `browser_find`, `browser_fill_form`, `browser_press_key`, `browser_type`, `browser_navigate`, `browser_navigate_back`, `browser_network_requests`, `browser_network_request`, `browser_run_code_unsafe`, `browser_take_screenshot`, `browser_snapshot`, `browser_click`, `browser_drag`, `browser_hover`, `browser_select_option`, `browser_tabs`, `browser_wait_for`.
- **Live Browser Verification Against `http://localhost:5173` (`39` checks)**:
  - **Routes & Viewports**: Tested all `15` LEGACYX routes (`/`, `/projects`, `/studio`, `/analysis`, `/dependencies`, `/rules`, `/migration`, `/verification`, `/failures`, `/repairs`, `/traceability`, `/evidence`, `/audit`, `/settings`, `/profile`) in **Graphite Dark** and **Porcelain Light** at `1920x1080`, plus key workstation routes (`/`, `/studio`, `/verification`) at `1440x900`, `1366x768`, and `390x844`.
  - **Layout & Overflow**: Every check reported `overflow: false` (`scrollWidth === innerWidth`), expected `<h1>` headings present on all 15 routes, interactive sidebar collapse/expand (`sidebarToggleWorked: true`) and `⌘K` Command Palette (`paletteOpen: true`), and a `12,874`-character ARIA accessibility snapshot.
  - **Console Errors Observed**: When unauthenticated (`AUTH_ENABLED=true` on `:8000`), Chromium logged expected HTTP `401 (Unauthorized)` network responses from protected API calls (`/api/v1/projects`, etc.) plus missing `/favicon.ico` `404` on `/`; zero uncaught JS exceptions or Monaco worker crashes occurred.
  - **Defect Found & Fixed via Playwright QA**: Screenshot inspection of Porcelain Light unauthenticated `/studio` (`pw_light_1920x1080_03_studio.png`) revealed washed-out pastel rose text (`text-rose-200`, `text-rose-300/90`) inside [ErrorBanner.tsx](../frontend/src/components/shared/ErrorBanner.tsx). Updated `ErrorBanner.tsx` to `text-danger` and `text-ink-primary` semantic tokens and verified clean rebuild (`tsc --noEmit` `0` errors, `9` Vitest suites / `31` tests passing) + re-captured contrast-verified PNGs.

### C. Context7 (`context7_context7` & `https://mcp.context7.com/mcp/oauth`)

- Added `"context7": { "url": "https://mcp.context7.com/mcp/oauth" }` to `~/.gemini\config\mcp_config.json`, and installed the official Antigravity **Context7** plugin (`antigravity-plugins-partners/plugin/context7`) which loaded `context7_context7` natively into the active session.
- **Discovered Tools (`2` tools)**: `resolve-library-id`, `query-docs` (schemas verified under `mcp/` and `context7-mcp/SKILL.md`).
- **Tested Live Operations**:
  - `resolve-library-id` (`libraryName: "Vite"`) resolved `/vitejs/vite` (`2,224` code snippets, Source Reputation: `High`, Benchmark Score: `77.67`).
  - `query-docs` (`libraryId: "/vitejs/vite"`, `language: "TypeScript"`) retrieved current Vite `?worker` Web Worker bundling documentation confirming our Monaco `editor.worker.js?worker` setup.
- **Remote OAuth Probe**: Direct unauthenticated `POST https://mcp.context7.com/mcp/oauth` returned HTTP `401` (`Bearer resource_metadata="https://mcp.context7.com/.well-known/oauth-protected-resource/mcp/oauth"`).

---

## 4. Design Intelligence Research Findings

Researched developer workstation, IDE, and modern SaaS UI systems across `toolfolio.io`, `framer.com`, `webflow.com`, and documented `mobbin.com` / `figma.com/community` patterns (observed `Inter` / geometric sans + deep slate vs crisp paper contrast tokens on Toolfolio `rgb(8, 8, 8)` & Framer `rgb(0, 0, 0)` vs Webflow `rgb(255, 255, 255)`):

- **3-Column Workstation Anatomy**: Left primary domain navigation + contextual file explorer, split/tabbed central code canvas (`Monaco`), and collapsible right contextual inspector (`Workflow | Structure | Rules & Deps | Validation`).
- **Command-First Navigation**: Persistent top breadcrumb bar, global workspace context switcher, and keyboard `⌘K` Command Palette reduce cross-route travel.
- **Dense Tabular Discipline**: Compact typography scales (`11px`–`13px` UI controls paired with tabular-nums `JetBrains Mono` digests/line ranges), hairline `1px` structural borders instead of decorative heavy shadows, and unified semantic tokens across light/dark surfaces.
- All findings align with LEGACYX's existing M11 **Graphite Dark** (`#101216`/`#191D24`/`#D4A74A`) and **Porcelain Light** (`#F8F6F1`/`#FFFFFF`/`#9E7118`) identity without copying external branding.

---

## 5. Failed Integrations & Exact Remediations

### GitHub MCP (`https://api.githubcopilot.com/mcp/`) — Not Configured

- **Observed Failure**: Unauthenticated `POST https://api.githubcopilot.com/mcp/` returned HTTP `401` (`bad request: missing required Authorization header`) with `www-authenticate: Bearer ..., resource_metadata="https://api.githubcopilot.com/.well-known/oauth-protected-resource/mcp/"`. Environment inspection confirmed `gh` CLI is not installed, neither `GITHUB_TOKEN` nor `GH_TOKEN` is present, and the project directory currently contains no `.git` repository (`Test-Path .git` → `False`).
- **Exact Remediation (Least-Privilege)**:
  1. Do **not** store raw Personal Access Tokens directly inside shared/versioned dotfiles.
  2. When ready to inspect GitHub repositories/PRs:
     - **Preferred (OAuth)**: Register `"github": { "url": "https://api.githubcopilot.com/mcp/" }` via IDE MCP Settings and complete the GitHub OAuth sign-in flow with scope restricted solely to the target organization/repository.
     - **Alternative (Fine-Grained PAT / Read-Only)**: Generate a GitHub Fine-Grained PAT scoped strictly to the target repository with `Metadata: Read-only` and `Contents: Read-only` (and optional `/readonly` MCP path `https://api.githubcopilot.com/mcp/readonly`), injected only via host credential manager or runtime bearer header.

---

## 6. Security Considerations

- **Backup & Secret Hygiene**: Preserved original `mcp_config.json` in `mcp_config.json.bak`; zero secrets, API keys, JWTs, or PATs committed to `CodeRed'26/` or printed in logs/docs.
- **Playwright Least-Privilege Sandbox**: Configured `npx -y @playwright/mcp@latest` **without** `--allow-unrestricted-file-access` (restricting browser access to CWD/workspace and blocking unauthorized `file://` access). No CAPTCHA or Cloudflare Turnstile walls were bypassed or automated.
- **Verification Runner Isolation**: Backend Docker sandbox execution (`docker/cobol-runner.Dockerfile`, `docker/java-runner.Dockerfile`) remains unexposed publicly and bound strictly to localhost dev/internal networks.
- **M10/M11 Preservation**: Zero backend Python files, database tables, migrations, or M11 route layouts were altered during integration setup (only `ErrorBanner.tsx` light-mode token text color was fixed).

---

## 7. Recommended Next Steps & Future Integrations

1. **Optional GitHub OAuth / Read-Only PAT Setup**: Follow Section 5 when repository inspection or PR intelligence is required.
2. **Reload Antigravity Session for Native Playwright Tooling**: After opening a new session, the `playwright` Stdio entry in `mcp_config.json` will be injected natively into `<mcp_servers>` alongside `figma_figma` and `context7_context7`.
3. **Optional `favicon.ico` Asset**: Adding a static `frontend/public/favicon.ico` matching `BrandMark.tsx` will eliminate the minor `404 /favicon.ico` network console error on cold loads.
4. **PostgreSQL Read-Only MCP (Post-Demo)**: Optionally add read-only PostgreSQL schema inspection after project deployment.

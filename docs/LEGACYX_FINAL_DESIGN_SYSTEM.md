# LEGACYX — Final Enterprise Design System Specification

## 1. Visual Identity & Dual-Theme Token Architecture
Tokens are declared as space-separated RGB channels in [index.css](../frontend/src/styles/index.css) and mapped with `<alpha-value>` support in [tailwind.config.js](../frontend/tailwind.config.js).

### 1.1 Color Palette (`Graphite Dark` vs `Porcelain Light`)

| Semantic Token | CSS Custom Property | Graphite Dark (`:root`) | Porcelain Light (`.theme-light`) | Usage |
| --- | --- | --- | --- | --- |
| `canvas` | `--color-canvas` | `#101216` (`16 18 22`) | `#F8F6F1` (`248 246 241`) | Viewport background |
| `surface` | `--color-surface` | `#191D24` (`25 29 36`) | `#FFFFFF` (`255 255 255`) | Primary cards, panes, sidebar |
| `surface-elevated` | `--color-surface-elevated` | `#252B34` (`37 43 52`) | `#F0EDE6` (`240 237 230`) | Hover states, nested panels, chips |
| `surface-subtle` | `--color-surface-subtle` | `#14171D` (`20 23 29`) | `#F4F2EC` (`244 242 236`) | Secondary headers, table striping |
| `border` | `--color-border` | `#2C323E` (`44 50 62`) | `#DDD9D0` (`221 217 208`) | 1px hairlines & pane splitters |
| `border-strong` | `--color-border-strong` | `#444D5F` (`68 77 95`) | `#BAB5AA` (`186 181 170`) | Interactive control outlines |
| `ink-primary` | `--color-ink-primary` | `#E6E8EC` (`230 232 236`) | `#17191E` (`23 25 30`) | Headings, body copy, code labels |
| `ink-secondary` | `--color-ink-secondary` | `#9EA6B5` (`158 166 181`) | `#484E5A` (`72 78 90`) | Supporting descriptions, metadata |
| `ink-muted` | `--color-ink-muted` | `#70798A` (`112 121 138`) | `#6D737F` (`109 115 127`) | Eyebrows, timestamps, placeholders |
| `accent` | `--color-accent` | `#D4A74A` (`212 167 74`) | `#9E7118` (`158 113 24`) | Primary CTAs, active tabs, highlights |
| `accent-ink` | `--color-accent-ink` | `#101216` (`16 18 22`) | `#FFFFFF` (`255 255 255`) | Foreground label on solid accent fills |
| `verified` | `--color-verified` | `#34D399` (`52 211 153`) | `#047857` (`4 120 87`) | Verified parity / healthy services |
| `warning` | `--color-warning` | `#F59E0B` (`245 158 11`) | `#B45309` (`180 83 9`) | Review required / tooling missing |
| `danger` | `--color-danger` | `#F87171` (`248 113 113`) | `#B91C1C` (`185 28 28`) | Compilation or equivalence failures |
| `info` | `--color-info` | `#60A5FA` (`96 165 250`) | `#1D4ED8` (`29 78 216`) | Determinism / validated metadata |

---

## 2. Typography & Numeric Precision
- **UI Sans (`font-sans`)**: `"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif` with OpenType features `"cv02", "cv03", "cv04", "cv11"` and subpixel antialiasing enabled globally.
- **Technical Monospace (`font-mono`)**: `"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`.
- **Tabular Alignment (`.tabular-nums`)**: Enforced across telemetry counters, line numbers, verification test totals, and SHA-256 chain timestamps.

---

## 3. Shared Component Primitives (`frontend/src/components/ui/`)
All pages share a unified UI kit:
- [Button.tsx](../frontend/src/components/ui/Button.tsx): Variants (`primary`, `secondary`, `ghost`, `danger`), accessible disabled/loading states.
- [Tabs.tsx](../frontend/src/components/ui/Tabs.tsx): Accessible `role="tablist"` and `role="tab"` bars with count badges (used in Studio, Settings 6-section switch, Rules, Analysis, Verification).
- [DataTable.tsx](../frontend/src/components/ui/DataTable.tsx): Keyboard-friendly enterprise tables with row selection and hover states.
- [Panel.tsx](../frontend/src/components/ui/Panel.tsx) & [PageHeader.tsx](../frontend/src/components/ui/PageHeader.tsx): Standardized card shells and page headers with `<h1 />` hierarchy.
- [StatusBadge.tsx](../frontend/src/components/ui/StatusBadge.tsx) & [LifecycleStateStrip.tsx](../frontend/src/components/ui/LifecycleStateStrip.tsx): Enforces exact pipeline distinctions (`GENERATED`, `VALIDATED`, `COMPILED`, `VERIFIED`, `APPROVED`, `REQUIRES_REVIEW`, `REJECTED`, `TOOLING_UNAVAILABLE`).
- [Tooltip.tsx](../frontend/src/components/ui/Tooltip.tsx) (`@radix-ui/react-tooltip`) & [Skeleton.tsx](../frontend/src/components/ui/Skeleton.tsx) (`Skeleton`, `TableSkeleton`).
- [ErrorBanner.tsx](../frontend/src/components/shared/ErrorBanner.tsx): Uses `text-danger` + `text-ink-primary` + `bg-danger/10` so error copy remains legible across both dark and porcelain-light themes.

---

## 4. Accessibility & Motion Discipline
- **Reduced Motion**: `<MotionConfig reducedMotion="user">` in [App.tsx](../frontend/src/app/App.tsx) backed by `@media (prefers-reduced-motion: reduce)` CSS fallback.
- **Keyboard Focus**: Global `:focus-visible` `2px solid rgb(var(--color-accent) / 0.72)` ring with `2px` offset.
- **Skip Navigation**: `"Skip to workspace"` `#main-workspace` link rendered as first focusable element inside [AppShell.tsx](../frontend/src/components/layout/AppShell.tsx).

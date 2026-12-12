# LEGACYX M11 — Design System Specification

## 1. Visual Identity & Aesthetic Direction

LEGACYX establishes an original enterprise engineering-workstation identity tailored for COBOL-to-Java 21 modernization and differential equivalence governance. Rather than bright purple/blue SaaS card grids or generic admin templates, the interface pairs warm slate **Graphite Dark** surfaces and archival **Porcelain Light** paper with restrained warm-brass/gold interactive accents, crisp hairline borders, and monospace tabular telemetry.

### Color Token Architecture

All UI components consume RGB triplet CSS custom properties defined in `frontend/src/styles/index.css` and mapped in `frontend/tailwind.config.js`:

| Token Role | CSS Custom Property | Tailwind Utility | Graphite Dark (`:root`) | Porcelain Light (`.theme-light`) |
| --- | --- | --- | --- | --- |
| Primary Canvas | `--color-canvas` | `bg-canvas` | `#101216` (`16 18 22`) | `#F8F6F1` (`248 246 241`) |
| Surface Card | `--color-surface` | `bg-surface` | `#191D24` (`25 29 36`) | `#FFFFFF` (`255 255 255`) |
| Elevated Control | `--color-surface-elevated` | `bg-surface-elevated` | `#252B34` (`37 43 52`) | `#F0EDE6` (`240 237 230`) |
| Recessed Well | `--color-surface-subtle` | `bg-surface-subtle` | — | — |
| Primary Ink | `--color-ink-primary` | `text-ink-primary` | `#E6E8EC` (`230 232 236`) | `#17191E` (`23 25 30`) |
| Secondary / Muted Ink | `--color-ink-secondary`, `--color-ink-muted` | `text-ink-secondary`, `text-ink-muted` | Slate hierarchy | Warm charcoal hierarchy |
| Warm Brass Accent | `--color-accent` | `bg-accent`, `text-accent` | `#D4A74A` (`212 167 74`) | `#9E7118` (`158 113 24`) |
| Accent Contrast Ink | `--color-accent-ink` | `text-accent-ink` | Dark `#101216` ink on gold | Light `#FFFFFF` ink on brass |
| Semantic Statuses | `--color-verified`, `--color-warning`, `--color-danger`, `--color-info` | `text-verified`, `text-warning`, `text-danger`, `text-info` | High-contrast dark-safe hues | High-contrast light-safe hues |

> **Key Contrast Guardrail**: Because `--color-accent` is bright warm gold (`#D4A74A`) in Graphite Dark, primary filled CTA buttons use `text-accent-ink` (`#101216` in dark mode, `#FFFFFF` in light mode) rather than `text-white`.

## 2. Typography & Tabular Precision

- **UI Sans**: `Inter` (`index.html`, Tailwind `font-sans`), tight heading tracking (`tracking-[-0.025em]` on `h1` page titles, `tracking-[0.12em]` uppercase `10px` monospace eyebrows).
- **Technical Monospace**: `JetBrains Mono` (`font-mono`), applied to COBOL/Java identifiers, SHA-256 digests, sequence numbers, PIC clauses, line ranges, and metric counters with `tabular-nums`.

## 3. Core Component Primitives (`frontend/src/components/ui/`)

| Primitive | Purpose & Design Contract |
| --- | --- |
| `BrandMark.tsx` | Custom geometric SVG monogram (`[>]` with verified pulse square) paired with `LEGACYX` wordmark (`Modernize with evidence.`). |
| `Button.tsx` | Standardized `primary` (`bg-accent text-accent-ink`), `secondary`, `ghost`, and `danger` variants with `sm`/`md` sizes, `whitespace-nowrap`, and loading spinner state. |
| `PageHeader.tsx` | Uniform workspace page header slot with monospace eyebrow, `h1`, description, status badges, and right action toolbar. |
| `Panel.tsx` | Structural container with crisp `1px` border (`border-border`), optional `noPadding` mode for flush code viewers and tables, header subtitle, and action slot. |
| `StatusBadge.tsx` | Monospace status pills (`whitespace-nowrap shrink-0`, optional dot and icon) supporting `neutral`, `info`, `success`, `warning`, `danger`, and `accent` variants. |
| `LifecycleStateStrip.tsx` | Explicit non-collapsed state pipeline (`GENERATED`, `VALIDATED`, `COMPILED`, `VERIFIED`, `NOT_VERIFIED`, `TOOLING_UNAVAILABLE`, `REQUIRES_REVIEW`, `APPROVED`, `REJECTED`). |
| `DataTable.tsx` | Sticky-header scrollable table with row selection highlighting, aligned numeric columns, and empty state fallback. |
| `Tabs.tsx` | Accessible segmented or underline tab bars (`role="tablist"`, `role="tab"`, `aria-selected`). |
| `FormControls.tsx` | Tokenized `Input`, `Select`, `Textarea`, and `SearchField` controls with `:focus-visible` ring styling. |
| `Drawer.tsx`, `ConfirmDialog.tsx`, `DropdownMenu.tsx` | Radix Dialog/Dropdown-backed overlays with keyboard Escape dismissal and backdrop focus containment. |
| `MetricCard.tsx` | High-density KPI readout with `tabular-nums` primary metric, delta subtitle, and semantic tone indicator. |

## 4. Code & Graph Surfaces

- **Monaco Syntax Workbenches (`MonacoWorkbenchEditor.tsx`)**: Custom `legacyx-dark` and `legacyx-light` editor themes matched to Graphite Dark and Porcelain Light surfaces, paired with selective COBOL Monarch tokenization, Java 21, and XML syntax grammars.
- **React Flow Engineering Graphs (`DependencyFlowGraph.tsx`, `ProvenanceFlowGraph.tsx`)**: Theme-reactive canvas (`rgb(var(--color-canvas))`), opaque node cards, non-color `[AUTO]` / `[REVIEW]` / `[BLOCKED]` indicators, custom `<Controls>`, and compact `<MiniMap>`.

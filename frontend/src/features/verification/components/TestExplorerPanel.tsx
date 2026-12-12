import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { VerificationTestItem } from "../../../types/verification";

interface TestExplorerPanelProps {
  tests: VerificationTestItem[];
  outcomeFilter: string;
  categoryFilter: string;
  invalidOnly: boolean;
  onOutcomeChange: (v: string) => void;
  onCategoryChange: (v: string) => void;
  onInvalidOnlyChange: (v: boolean) => void;
  onInspectTest: (code: string) => void;
}

const CATEGORIES = [
  "ALL",
  "NORMAL",
  "BOUNDARY",
  "ZERO",
  "MINIMUM",
  "MAXIMUM",
  "NEGATIVE",
  "DECIMAL_PRECISION",
  "INVALID_INPUT",
  "CONDITIONAL_BRANCH",
  "LOOP_BOUNDARY",
  "OVERFLOW",
  "ERROR_HANDLING",
];

function testOutcomeVariant(status: string) {
  if (status === "EQUIVALENT") return "success" as const;
  if (status === "NOT_EQUIVALENT") return "danger" as const;
  return "warning" as const;
}

export function TestExplorerPanel({
  tests,
  outcomeFilter,
  categoryFilter,
  invalidOnly,
  onOutcomeChange,
  onCategoryChange,
  onInvalidOnlyChange,
  onInspectTest,
}: TestExplorerPanelProps) {
  return (
    <Panel
      title="Generated Test Suite Explorer"
      description="Filter vectors by execution outcome, boundary/arithmetic category, or intentional invalid probes"
    >
      <div className="mb-4 flex flex-wrap items-center gap-3 text-xs">
        <label className="flex items-center gap-1.5 text-ink-secondary">
          Outcome:
          <select
            aria-label="Filter by outcome"
            value={outcomeFilter}
            onChange={(e) => onOutcomeChange(e.target.value)}
            className="rounded border border-border bg-surface-elevated px-2 py-1 text-ink-primary"
          >
            <option value="ALL">ALL</option>
            <option value="EQUIVALENT">PASSED (EQUIVALENT)</option>
            <option value="NOT_EQUIVALENT">FAILED (NOT_EQUIVALENT)</option>
            <option value="INCONCLUSIVE">INCONCLUSIVE</option>
            <option value="NOT_EXECUTED">NOT EXECUTED</option>
          </select>
        </label>

        <label className="flex items-center gap-1.5 text-ink-secondary">
          Category:
          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => onCategoryChange(e.target.value)}
            className="rounded border border-border bg-surface-elevated px-2 py-1 text-ink-primary"
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5 text-ink-secondary">
          <input
            type="checkbox"
            checked={invalidOnly}
            onChange={(e) => onInvalidOnlyChange(e.target.checked)}
          />
          Invalid Input Probes Only
        </label>
      </div>

      {tests.length === 0 ? (
        <div className="text-xs text-ink-muted">No test cases match the active filter.</div>
      ) : (
        <div className="space-y-2">
          {tests.map((tc) => (
            <div
              key={tc.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-surface-elevated p-3 text-xs"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onInspectTest(tc.test_code)}
                    className="font-mono font-semibold text-accent hover:underline"
                  >
                    {tc.test_code}
                  </button>
                  <span className="font-medium text-ink-primary">{tc.title}</span>
                  <StatusBadge label={tc.category} variant="info" />
                  <StatusBadge label={tc.generation_method} variant="neutral" />
                  {tc.is_intentionally_invalid && (
                    <StatusBadge label="INTENTIONALLY INVALID" variant="warning" />
                  )}
                </div>
                <div className="font-mono text-[11px] text-ink-muted">
                  Inputs: {JSON.stringify(tc.input_values)}
                </div>
                {tc.related_rule_ids.length > 0 && (
                  <div className="text-[11px] text-ink-secondary">
                    Rules: {tc.related_rule_ids.join(", ")}
                  </div>
                )}
              </div>
              <StatusBadge label={tc.execution_status} variant={testOutcomeVariant(tc.execution_status)} />
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}

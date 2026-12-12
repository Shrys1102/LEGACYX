import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { VerificationComparisonItem } from "../../../types/verification";

interface ExecutionComparisonPanelProps {
  comparisons: VerificationComparisonItem[];
  selectedTestCode: string | null;
  onSelectTestCode: (code: string) => void;
}

function outcomeVariant(outcome: string) {
  if (outcome === "EQUIVALENT") return "success" as const;
  if (outcome === "NOT_EQUIVALENT") return "danger" as const;
  return "warning" as const;
}

export function ExecutionComparisonPanel({
  comparisons,
  selectedTestCode,
  onSelectTestCode,
}: ExecutionComparisonPanelProps) {
  const active =
    comparisons.find((c) => c.test_code === selectedTestCode) ?? comparisons[0] ?? null;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      <div className="lg:col-span-4">
        <Panel title="Executed Test Comparisons" description="Select a vector to inspect COBOL vs Java diff">
          <div className="max-h-96 space-y-1.5 overflow-y-auto pr-1">
            {comparisons.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTestCode(item.test_code)}
                className={`flex w-full items-center justify-between rounded-md border px-2.5 py-2 text-left text-xs transition ${
                  active?.test_code === item.test_code
                    ? "border-accent bg-accent/10 text-ink-primary"
                    : "border-border bg-surface-elevated text-ink-secondary hover:border-border-strong"
                }`}
              >
                <div className="min-w-0">
                  <div className="font-mono font-medium text-ink-primary">{item.test_code}</div>
                  <div className="truncate text-[11px] text-ink-muted">{item.program_id}</div>
                </div>
                <StatusBadge label={item.outcome} variant={outcomeVariant(item.outcome)} />
              </button>
            ))}
          </div>
        </Panel>
      </div>

      <div className="lg:col-span-8 space-y-4">
        {active ? (
          <>
            <Panel
              title={`Side-by-Side Execution: ${active.test_code} (${active.program_id})`}
              description={active.summary}
            >
              {active.inconclusive_reason && (
                <div className="mb-3 rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-500">
                  Inconclusive Reason: <span className="font-mono font-semibold">{active.inconclusive_reason}</span>
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="rounded-md border border-border bg-canvas p-3">
                  <div className="mb-1.5 flex items-center justify-between text-[11px] font-medium text-ink-secondary">
                    <span>COBOL Baseline Output</span>
                    <span className="font-mono text-ink-muted tabular-nums">
                      exit={active.cobol_captured?.exit_code ?? "N/A"}
                    </span>
                  </div>
                  <pre className="max-h-48 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-5 text-ink-primary">
                    {active.cobol_captured?.raw_stdout || "(no stdout captured)"}
                  </pre>
                </div>

                <div className="rounded-md border border-border bg-canvas p-3">
                  <div className="mb-1.5 flex items-center justify-between text-[11px] font-medium text-ink-secondary">
                    <span>Java 21 Target Output</span>
                    <span className="font-mono text-ink-muted tabular-nums">
                      exit={active.java_captured?.exit_code ?? "N/A"}
                    </span>
                  </div>
                  <pre className="max-h-48 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-5 text-ink-primary">
                    {active.java_captured?.raw_stdout || "(no stdout captured)"}
                  </pre>
                </div>
              </div>
            </Panel>

            <Panel
              title="Difference Viewer & Exact Decimal Checks"
              description="Channel-level and base-10 Decimal comparisons"
            >
              {active.comparisons.length === 0 ? (
                <div className="text-xs text-ink-muted">
                  No completed channel comparisons recorded (execution skipped or incomplete).
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border text-ink-muted">
                        <th className="py-1.5 pr-3">Channel / Field</th>
                        <th className="py-1.5 pr-3">Type</th>
                        <th className="py-1.5 pr-3">COBOL Expected</th>
                        <th className="py-1.5 pr-3">Java Actual</th>
                        <th className="py-1.5 pr-3">Diff</th>
                        <th className="py-1.5">State</th>
                      </tr>
                    </thead>
                    <tbody>
                      {active.comparisons.map((cmp, idx) => (
                        <tr
                          key={`${cmp.field_or_channel}-${idx}`}
                          className={`border-b border-border/50 ${
                            cmp.passed ? "" : "bg-rose-500/10"
                          }`}
                        >
                          <td className="py-1.5 pr-3 font-mono text-ink-primary">{cmp.field_or_channel}</td>
                          <td className="py-1.5 pr-3 text-ink-secondary">{cmp.comparison_type}</td>
                          <td className="py-1.5 pr-3 font-mono text-ink-secondary">{cmp.expected_result}</td>
                          <td className="py-1.5 pr-3 font-mono text-ink-secondary">{cmp.actual_result}</td>
                          <td className="py-1.5 pr-3 font-mono text-rose-500">{cmp.difference ?? "—"}</td>
                          <td className="py-1.5">
                            <StatusBadge
                              label={cmp.passed ? "MATCH" : "MISMATCH"}
                              variant={cmp.passed ? "success" : "danger"}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </>
        ) : (
          <Panel title="Differential Output Comparison" description="Run verification to view execution diffs">
            <div className="text-xs text-ink-muted">No comparison records available yet.</div>
          </Panel>
        )}
      </div>
    </div>
  );
}

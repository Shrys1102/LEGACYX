import { AlertTriangle, CheckCircle2, Info } from "lucide-react";
import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { AnalysisOverview } from "../../../types/analysis";

export function OverviewTab({ overview }: { overview: AnalysisOverview }) {
  const { report } = overview;
  const { overview: ov, operation_inventory: inv, compatibility, fact_vs_inference } = report;

  const tierVariant =
    compatibility.overall_tier === "AUTO_MIGRATABLE"
      ? "success"
      : compatibility.overall_tier === "PARTIAL_STUB_REQUIRED"
        ? "warning"
        : "danger";

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">Files / Programs / CPY</div>
          <div className="mt-1 font-mono text-base font-semibold text-ink-primary">
            {ov.files_analyzed} / {ov.programs_identified} / {ov.copybooks_identified}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">Lines (Code / Comment / Blank)</div>
          <div className="mt-1 font-mono text-base font-semibold text-ink-primary">
            {ov.code_lines} / {ov.comment_lines} / {ov.blank_lines}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">Diagnostics (Err / Warn)</div>
          <div className="mt-1 font-mono text-base font-semibold text-ink-primary">
            {ov.error_count} / {ov.warning_count}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">Overall Compatibility</div>
          <div className="mt-1.5">
            <StatusBadge label={compatibility.overall_tier} variant={tierVariant} />
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Business Operation Inventory" description={`Parser: ${overview.parser_name} v${overview.parser_version} | IR v${overview.ir_version}`}>
          <div className="grid grid-cols-2 gap-2 text-xs">
            {[
              ["Assignments (MOVE/INIT)", inv.assignments],
              ["Arithmetic Ops", inv.arithmetic_ops],
              ["Conditionals (IF/EVAL)", inv.conditionals],
              ["Loops (PERFORM)", inv.loops],
              ["Paragraph Calls", inv.paragraph_invocations],
              ["Program CALLs", inv.program_calls],
              ["File / Console I/O", inv.io_operations],
              ["String Ops", inv.string_operations],
            ].map(([label, count]) => (
              <div key={String(label)} className="flex items-center justify-between rounded border border-border bg-canvas/50 px-3 py-2">
                <span className="text-ink-secondary">{label}</span>
                <span className="font-mono font-semibold text-ink-primary">{count}</span>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Compatibility & Migration Risks" description="Construct support classification">
          <div className="space-y-3 text-xs">
            <div>
              <div className="mb-1 text-ink-muted">Supported Verbs</div>
              <div className="flex flex-wrap gap-1.5">
                {compatibility.supported_constructs.map((v) => (
                  <StatusBadge key={v} label={v} variant="success" />
                ))}
              </div>
            </div>
            {compatibility.partially_supported_constructs.length > 0 && (
              <div>
                <div className="mb-1 text-ink-muted">Partially Supported</div>
                <div className="flex flex-wrap gap-1.5">
                  {compatibility.partially_supported_constructs.map((v) => (
                    <StatusBadge key={v} label={v} variant="warning" />
                  ))}
                </div>
              </div>
            )}
            {compatibility.unsupported_constructs.length > 0 && (
              <div>
                <div className="mb-1 text-ink-muted">Unsupported Constructs</div>
                <div className="flex flex-wrap gap-1.5">
                  {compatibility.unsupported_constructs.map((v) => (
                    <StatusBadge key={v} label={v} variant="danger" />
                  ))}
                </div>
              </div>
            )}
            {compatibility.migration_risks.length > 0 && (
              <ul className="space-y-1 border-t border-border pt-2 text-[11px] text-amber-300">
                {compatibility.migration_risks.map((risk) => (
                  <li key={risk} className="flex items-start gap-1.5">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{risk}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Confirmed Deterministic Facts">
          <ul className="space-y-1.5 text-xs text-ink-secondary">
            {fact_vs_inference.confirmed_facts.map((fact) => (
              <li key={fact} className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-verified" />
                <span>{fact}</span>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Heuristic / Inferred Findings">
          <ul className="space-y-1.5 text-xs text-ink-secondary">
            {fact_vs_inference.inferred_findings.map((inf) => (
              <li key={inf} className="flex items-start gap-2">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-400" />
                <span>{inf}</span>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  );
}

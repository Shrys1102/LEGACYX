import { Download } from "lucide-react";
import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { EquivalenceReportDocument } from "../../../types/verification";

interface VerificationReportPanelProps {
  report: EquivalenceReportDocument;
}

export function VerificationReportPanel({ report }: VerificationReportPanelProps) {
  function handleDownloadJson() {
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `equivalence-report-${report.version_tag}-${report.verification_id.slice(0, 8)}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <Panel
        title="Formal Equivalence Verification Report"
        description="Scope-limited claim classification preserving conservative audit integrity"
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              label={`Claim Scope: ${report.claim_scope}`}
              variant={
                report.verdict === "VERIFIED_EQUIVALENT"
                  ? "success"
                  : report.verdict === "FAILED_EQUIVALENCE"
                  ? "danger"
                  : "warning"
              }
            />
            <span className="text-xs text-ink-secondary">{report.claim_rationale}</span>
          </div>

          <button
            type="button"
            onClick={handleDownloadJson}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
          >
            <Download className="h-3.5 w-3.5" />
            Download Report JSON
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 text-xs md:grid-cols-2">
          <div className="rounded border border-border bg-background/50 p-3 space-y-1">
            <div className="font-medium text-ink-primary">Environment & Compilers</div>
            <div className="text-ink-secondary">
              COBOL Compiler: <span className="font-mono">{report.compiler_versions.cobol ?? "Unavailable"}</span>
            </div>
            <div className="text-ink-secondary">
              Java Compiler: <span className="font-mono">{report.compiler_versions.java ?? "Unavailable"}</span>
            </div>
            <div className="text-ink-secondary">
              Decimal Checks Passed:{" "}
              <span className="font-mono">
                {report.decimal_comparisons_passed} / {report.decimal_comparisons_total}
              </span>
            </div>
          </div>

          <div className="rounded border border-border bg-background/50 p-3 space-y-1">
            <div className="font-medium text-ink-primary">Coverage & Untested Boundaries</div>
            <div className="text-ink-secondary">
              Rule Coverage:{" "}
              <span className="font-mono">{report.business_rule_coverage_pct.toFixed(1)}%</span> (
              {report.covered_rule_ids.length} covered / {report.uncovered_rule_ids.length} uncovered)
            </div>
            <div className="text-ink-secondary">
              Untested Areas ({report.untested_areas.length}):
            </div>
            <ul className="list-disc pl-4 text-[11px] text-warning">
              {report.untested_areas.slice(0, 6).map((area, i) => (
                <li key={i}>{area}</li>
              ))}
              {report.untested_areas.length === 0 && (
                <li className="text-ink-muted">No untested gaps detected in active target subset.</li>
              )}
            </ul>
          </div>
        </div>
      </Panel>
    </div>
  );
}

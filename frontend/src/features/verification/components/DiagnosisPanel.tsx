import { AlertTriangle } from "lucide-react";
import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { VerificationFailureItem } from "../../../types/verification";

interface DiagnosisPanelProps {
  failures: VerificationFailureItem[];
}

export function DiagnosisPanel({ failures }: DiagnosisPanelProps) {
  return (
    <Panel
      title="Failure Diagnosis Hypotheses"
      description="AI and deterministic root-cause hypotheses linked to COBOL sources and Java methods (code is never modified automatically)"
    >
      {failures.length === 0 ? (
        <div className="text-xs text-ink-muted">
          No verification mismatches or failure hypotheses recorded for this run.
        </div>
      ) : (
        <div className="space-y-3">
          {failures.map((item, idx) => (
            <div
              key={`${item.test_code}-${idx}`}
              className="space-y-2 rounded-md border border-danger/30 bg-danger/5 p-3 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-danger" />
                  <span className="font-mono font-semibold text-ink-primary">
                    {item.test_code} ({item.program_id})
                  </span>
                  <StatusBadge label={item.likely_category} variant="danger" />
                  <StatusBadge label={item.generation_mode} variant="neutral" />
                  {item.is_hypothesis && <StatusBadge label="HYPOTHESIS ONLY" variant="warning" />}
                </div>
                <span className="font-mono text-[11px] text-ink-muted">
                  Confidence {(item.confidence * 100).toFixed(0)}%
                </span>
              </div>

              <div className="text-ink-primary">{item.root_cause_hypothesis}</div>
              <div className="font-mono text-[11px] text-ink-secondary">
                Evidence: {item.evidence_summary}
              </div>
              <div className="font-medium text-[11px] text-warning">
                Suggested Human Review Action: {item.suggested_review_action}
              </div>

              <div className="flex flex-wrap gap-3 text-[11px] text-ink-muted">
                <span>COBOL Refs: {item.cobol_source_refs.join(", ") || "—"}</span>
                <span>Rules: {item.related_rule_ids.join(", ") || "—"}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}

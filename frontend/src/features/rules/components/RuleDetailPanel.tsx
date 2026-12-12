import { useState } from "react";
import { AlertTriangle, CheckCircle2, Cpu, FileCode2, ShieldCheck, XCircle } from "lucide-react";
import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { BusinessRuleItem, RuleSourceTraceResponse } from "../../../types/rules";
import { statusVariant } from "./RuleExplorer";

interface RuleDetailPanelProps {
  rule: BusinessRuleItem | null;
  sourceTrace: RuleSourceTraceResponse | undefined;
  isReviewPending: boolean;
  onValidate: (status: "VALIDATED" | "REQUIRES_REVIEW" | "REJECTED", comment: string) => void;
}

export function RuleDetailPanel({
  rule,
  sourceTrace,
  isReviewPending,
  onValidate,
}: RuleDetailPanelProps) {
  const [comment, setComment] = useState("");

  if (!rule) {
    return (
      <Panel title="Rule Inspector">
        <p className="text-xs text-ink-muted">Select a business rule from the explorer to inspect evidence, dependencies, source lines, and review status.</p>
      </Panel>
    );
  }

  return (
    <div className="space-y-4">
      <Panel
        title={`${rule.rule_code} — ${rule.rule_name}`}
        description={`Program: ${rule.program_id} | Method: ${rule.extraction_method}`}
        actions={<StatusBadge label={rule.validation_status} variant={statusVariant(rule.validation_status)} />}
      >
        <div className="space-y-4 text-xs">
          <div>
            <div className="text-ink-muted">Deterministic Description</div>
            <p className="mt-1 leading-relaxed text-ink-primary">{rule.natural_language_description}</p>
          </div>

          <div className="rounded-md border border-border bg-canvas p-3">
            <div className="text-ink-muted">Formal Expression ({rule.formal_expression.operation_type})</div>
            <pre className="mt-1 overflow-x-auto font-mono text-xs text-verified">
              {rule.formal_expression.normalized_expression}
            </pre>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-md border border-border bg-canvas/50 p-3">
              <div className="mb-1.5 font-medium text-ink-secondary">Input Variables ({rule.input_variables.length})</div>
              <ul className="space-y-1 font-mono text-[11px]">
                {rule.input_variables.map((v) => (
                  <li key={`in-${v.name}`} className="flex items-center justify-between text-ink-primary">
                    <span>{v.name}</span>
                    <span className="text-ink-muted">{v.pic_raw ?? v.data_type ?? "UNDECLARED"}</span>
                  </li>
                ))}
                {rule.input_variables.length === 0 && <li className="text-ink-muted">None</li>}
              </ul>
            </div>
            <div className="rounded-md border border-border bg-canvas/50 p-3">
              <div className="mb-1.5 font-medium text-ink-secondary">Output Variables ({rule.output_variables.length})</div>
              <ul className="space-y-1 font-mono text-[11px]">
                {rule.output_variables.map((v) => (
                  <li key={`out-${v.name}`} className="flex items-center justify-between text-ink-primary">
                    <span>{v.name}</span>
                    <span className="text-ink-muted">{v.pic_raw ?? v.data_type ?? "UNDECLARED"}</span>
                  </li>
                ))}
                {rule.output_variables.length === 0 && <li className="text-ink-muted">None</li>}
              </ul>
            </div>
          </div>

          {rule.conditions.length > 0 && (
            <div>
              <div className="mb-1.5 font-medium text-ink-secondary">Control-Flow Conditions</div>
              <div className="space-y-1">
                {rule.conditions.map((c, idx) => (
                  <div key={idx} className="flex items-center justify-between rounded border border-border bg-canvas/50 px-2.5 py-1.5 font-mono text-[11px]">
                    <span className="text-ink-primary">{c.expression}</span>
                    <StatusBadge label={`${c.polarity} (depth ${c.nesting_depth})`} variant="neutral" />
                  </div>
                ))}
              </div>
            </div>
          )}

          {rule.branches.length > 0 && (
            <div>
              <div className="mb-1.5 font-medium text-ink-secondary">Conditional Branches</div>
              <div className="space-y-1.5">
                {rule.branches.map((br, idx) => (
                  <div key={idx} className="rounded border border-border bg-canvas/50 p-2.5 text-[11px]">
                    <div className="flex items-center justify-between font-mono">
                      <span className="font-semibold text-accent">{br.branch_label}</span>
                      <span className="text-ink-muted">{br.condition.expression}</span>
                    </div>
                    <div className="mt-1 font-mono text-ink-secondary">
                      {br.assignments.join(" ; ") || "Nested control block"}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {rule.ambiguity_notes.length > 0 && (
            <div className="rounded-md border border-amber-500/30 bg-amber-500/10 p-3">
              <div className="flex items-center gap-1.5 font-medium text-amber-500">
                <AlertTriangle className="h-3.5 w-3.5" /> Ambiguity / Review Notes
              </div>
              <ul className="mt-1 list-disc pl-4 text-[11px] text-ink-primary">
                {rule.ambiguity_notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-md border border-border bg-canvas/40 p-3 text-[11px]">
            <span className="text-ink-muted">Structural Completeness Score: </span>
            <span className="font-mono font-semibold text-ink-primary">{(rule.confidence * 100).toFixed(0)}%</span>
            <p className="mt-0.5 text-ink-secondary">{rule.confidence_rationale}</p>
          </div>
        </div>
      </Panel>

      <Panel
        title="Immutable Source Evidence & Traceability"
        description="Deterministic IR anchor (cannot be overwritten by AI or review edits)"
      >
        <div className="space-y-3 text-xs">
          {rule.evidence.map((ev) => (
            <div key={ev.evidence_id} className="rounded border border-border bg-canvas/60 p-2.5 font-mono text-[11px]">
              <div className="flex flex-wrap items-center justify-between gap-2 text-ink-secondary">
                <span>
                  {ev.ir_node_id} &middot; {ev.paragraph_name ?? "MAIN"} &middot; {ev.verb}
                </span>
                <span className="text-accent">
                  {ev.source_span.file}:{ev.source_span.start_line}-{ev.source_span.end_line}
                </span>
              </div>
              <div className="mt-1 text-ink-primary">{ev.original_statement}</div>
            </div>
          ))}

          {sourceTrace?.source_snippets.map((snip, idx) => (
            <div key={idx} className="overflow-hidden rounded border border-border bg-canvas">
              <div className="flex items-center justify-between border-b border-border bg-surface-elevated px-3 py-1.5 font-mono text-[11px]">
                <span className="flex items-center gap-1.5 text-ink-primary">
                  <FileCode2 className="h-3.5 w-3.5 text-info" /> {snip.file}
                </span>
                <span className="text-ink-muted">
                  lines {snip.start_line}-{snip.end_line}
                </span>
              </div>
              <div className="overflow-x-auto py-1 font-mono text-[11px] leading-5">
                {snip.lines.map((ln) => {
                  const active = ln.line_number >= snip.start_line && ln.line_number <= snip.end_line;
                  return (
                    <div
                      key={ln.line_number}
                      className={`flex px-3 ${active ? "bg-amber-500/15 text-ink-primary" : "text-ink-muted"}`}
                    >
                      <span className="w-10 shrink-0 select-none pr-3 text-right">{ln.line_number}</span>
                      <pre className="whitespace-pre">{ln.text}</pre>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </Panel>

      <Panel
        title="AI Business Semantics Interpretation"
        description="Stored separately from deterministic evidence"
      >
        {rule.ai_interpretation ? (
          <div className="space-y-2 text-xs">
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-ink-muted">
              <Cpu className="h-3.5 w-3.5 text-accent" />
              <span>
                {rule.ai_interpretation.provider}/{rule.ai_interpretation.model} ({rule.ai_interpretation.prompt_version})
              </span>
              <StatusBadge label={rule.ai_interpretation.ambiguity_status} variant="info" />
            </div>
            <p className="leading-relaxed text-ink-primary">{rule.ai_interpretation.business_meaning}</p>
            {rule.ai_interpretation.branch_explanation && (
              <p className="text-[11px] text-ink-secondary">{rule.ai_interpretation.branch_explanation}</p>
            )}
          </div>
        ) : (
          <p className="text-xs text-ink-muted">
            No AI interpretation attached (extracted in pure deterministic IR mode or LLM provider not configured).
          </p>
        )}
      </Panel>

      <Panel
        title="Architect Review Workflow"
        description="Validate, flag for review, or reject without modifying deterministic evidence"
      >
        <div className="space-y-3 text-xs">
          {rule.review_comment && (
            <div className="rounded border border-border bg-canvas/50 px-3 py-2 text-[11px] text-ink-secondary">
              Last review note: <span className="text-ink-primary">{rule.review_comment}</span>
            </div>
          )}
          <input
            type="text"
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Optional review comment (recorded in audit ledger)..."
            className="w-full rounded-md border border-border bg-canvas px-3 py-1.5 text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={isReviewPending}
              onClick={() => onValidate("VALIDATED", comment)}
              className="inline-flex items-center gap-1.5 rounded-md border border-verified/40 bg-verified/15 px-3 py-1.5 font-medium text-verified transition hover:bg-verified/25 disabled:opacity-40"
            >
              <CheckCircle2 className="h-3.5 w-3.5" /> Validate Rule
            </button>
            <button
              type="button"
              disabled={isReviewPending}
              onClick={() => onValidate("REQUIRES_REVIEW", comment)}
              className="inline-flex items-center gap-1.5 rounded-md border border-warning/40 bg-warning/15 px-3 py-1.5 font-medium text-warning transition hover:bg-warning/25 disabled:opacity-40"
            >
              <ShieldCheck className="h-3.5 w-3.5" /> Mark for Review
            </button>
            <button
              type="button"
              disabled={isReviewPending}
              onClick={() => onValidate("REJECTED", comment)}
              className="inline-flex items-center gap-1.5 rounded-md border border-danger/40 bg-danger/15 px-3 py-1.5 font-medium text-danger transition hover:bg-danger/25 disabled:opacity-40"
            >
              <XCircle className="h-3.5 w-3.5" /> Reject
            </button>
          </div>
        </div>
      </Panel>
    </div>
  );
}

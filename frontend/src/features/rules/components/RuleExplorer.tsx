import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { BusinessRuleItem, RuleValidationStatus } from "../../../types/rules";

interface RuleExplorerProps {
  rules: BusinessRuleItem[];
  selectedRuleId: string | null;
  onSelectRule: (rule: BusinessRuleItem) => void;
}

export function statusVariant(status: RuleValidationStatus): "success" | "warning" | "danger" | "info" | "neutral" {
  switch (status) {
    case "VALIDATED":
      return "success";
    case "EXTRACTED":
      return "info";
    case "AMBIGUOUS":
    case "REQUIRES_REVIEW":
    case "INFERRED":
      return "warning";
    case "UNSUPPORTED":
    case "REJECTED":
      return "danger";
    default:
      return "neutral";
  }
}

export function RuleExplorer({ rules, selectedRuleId, onSelectRule }: RuleExplorerProps) {
  if (rules.length === 0) {
    return (
      <div className="rounded-md border border-dashed border-border-strong p-6 text-center text-xs text-ink-muted">
        No business rules match the active filters.
      </div>
    );
  }

  return (
    <div className="max-h-[560px] space-y-2 overflow-y-auto pr-1" role="list" aria-label="Extracted Business Rules">
      {rules.map((rule) => {
        const isSelected = rule.rule_id === selectedRuleId;
        const primarySpan = rule.source_references[0];
        return (
          <button
            key={rule.rule_id}
            type="button"
            onClick={() => onSelectRule(rule)}
            className={`w-full rounded-md border p-3 text-left text-xs transition ${
              isSelected
                ? "border-accent/60 bg-accent-subtle"
                : "border-border bg-canvas/50 hover:border-border-strong"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <span className="font-mono font-semibold text-ink-primary">{rule.rule_code}</span>
              <div className="flex items-center gap-1.5">
                <StatusBadge label={rule.rule_category} variant="neutral" />
                <StatusBadge label={rule.validation_status} variant={statusVariant(rule.validation_status)} />
              </div>
            </div>
            <div className="mt-1.5 font-medium text-ink-primary">{rule.rule_name}</div>
            <p className="mt-1 line-clamp-2 text-[11px] text-ink-secondary">
              {rule.natural_language_description}
            </p>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-ink-muted">
              <span>
                in:[{rule.input_variables.map((v) => v.name).join(", ") || "—"}] &rarr; out:[
                {rule.output_variables.map((v) => v.name).join(", ") || "—"}]
              </span>
              {primarySpan && (
                <span className="text-accent">
                  {primarySpan.file}:{primarySpan.start_line}
                </span>
              )}
            </div>
          </button>
        );
      })}
    </div>
  );
}

import { AlertTriangle } from "lucide-react";
import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { MigrationPlan } from "../../../types/migration";

export function MigrationPlanPanel({ plan }: { plan: MigrationPlan }) {
  return (
    <div className="space-y-4 text-xs">
      <Panel
        title="Migration Strategy & Units"
        description={`Planning mode: ${plan.planning_mode} | Base package: ${plan.base_package}`}
      >
        <p className="leading-relaxed text-ink-secondary">{plan.transformation_strategy}</p>
        <div className="mt-4 space-y-3">
          {plan.units.map((u) => (
            <div key={u.program_id} className="rounded-md border border-border bg-canvas/50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-mono font-semibold text-ink-primary">
                  {u.program_id} &rarr; {u.target_package}.{u.target_service_class}
                </div>
                <StatusBadge
                  label={u.supportability_tier}
                  variant={u.supportability_tier === "AUTO_MIGRATABLE" ? "success" : "warning"}
                />
              </div>
              <div className="mt-2 overflow-x-auto rounded border border-border">
                <table className="w-full border-collapse text-left text-[11px]">
                  <thead className="border-b border-border bg-surface-elevated text-ink-secondary">
                    <tr>
                      <th className="px-2.5 py-1.5">COBOL Var</th>
                      <th className="px-2.5 py-1.5">PIC / Usage</th>
                      <th className="px-2.5 py-1.5">Target Java Type</th>
                      <th className="px-2.5 py-1.5">Semantic Mapping</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border font-mono">
                    {u.type_mappings.map((tm) => (
                      <tr key={tm.variable_name}>
                        <td className="px-2.5 py-1.5 text-ink-primary">{tm.variable_name}</td>
                        <td className="px-2.5 py-1.5 text-ink-secondary">
                          {tm.source_pic ?? "GROUP"} ({tm.source_usage})
                        </td>
                        <td className="px-2.5 py-1.5 font-medium text-verified">{tm.target_java_type}</td>
                        <td className="px-2.5 py-1.5 text-ink-muted">{tm.conversion_logic}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      </Panel>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Dependency Adapters & Blockers">
          {plan.dependency_plan.decisions.length === 0 ? (
            <p className="text-ink-muted">No external dependencies detected.</p>
          ) : (
            <div className="space-y-2">
              {plan.dependency_plan.decisions.map((d, idx) => (
                <div key={idx} className="rounded border border-border bg-canvas/50 p-2.5">
                  <div className="flex items-center justify-between font-mono">
                    <span className="text-ink-primary">{d.source_dependency}</span>
                    <StatusBadge
                      label={d.support_level}
                      variant={
                        d.support_level === "AUTOMATED"
                          ? "success"
                          : d.support_level === "ADAPTER_STUB_REQUIRED"
                            ? "warning"
                            : "danger"
                      }
                    />
                  </div>
                  <p className="mt-1 text-[11px] text-ink-secondary">{d.target_java_strategy}</p>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Risks & Human Review Gates">
          <ul className="space-y-1.5 text-[11px] text-amber-500">
            {plan.potential_risks.map((r) => (
              <li key={r} className="flex items-start gap-1.5">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{r}</span>
              </li>
            ))}
          </ul>
          <ul className="mt-3 space-y-1 border-t border-border pt-2 text-[11px] text-ink-secondary">
            {plan.human_review_requirements.map((req) => (
              <li key={req}>&bull; {req}</li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  );
}

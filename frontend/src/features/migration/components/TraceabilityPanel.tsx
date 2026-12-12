import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { MigrationTraceabilityEntry } from "../../../types/migration";

interface TraceabilityPanelProps {
  entries: MigrationTraceabilityEntry[];
  onSelectTrace: (entry: MigrationTraceabilityEntry) => void;
}

export function TraceabilityPanel({ entries, onSelectTrace }: TraceabilityPanelProps) {
  if (entries.length === 0) {
    return <p className="text-xs text-ink-muted">No traceability records generated.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-md border border-border">
      <table className="w-full border-collapse text-left text-xs">
        <thead className="border-b border-border bg-surface-elevated text-ink-secondary">
          <tr>
            <th className="px-3 py-2 font-medium">COBOL Source</th>
            <th className="px-3 py-2 font-medium">IR / Rules</th>
            <th className="px-3 py-2 font-medium">Generated Java Location</th>
            <th className="px-3 py-2 font-medium">Method</th>
            <th className="px-3 py-2 font-medium">Inspect</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border font-mono text-[11px]">
          {entries.map((entry) => (
            <tr key={entry.trace_id} className="hover:bg-surface-elevated/40">
              <td className="px-3 py-2 text-ink-primary">
                {entry.original_file}:{entry.original_start_line}-{entry.original_end_line}
              </td>
              <td className="px-3 py-2 text-ink-secondary">
                {entry.ir_node_id}
                {entry.business_rule_ids.length > 0 && ` (${entry.business_rule_ids.join(", ")})`}
              </td>
              <td className="px-3 py-2 font-medium text-verified">
                {entry.target_class}.{entry.target_method}():{entry.target_start_line}-{entry.target_end_line}
              </td>
              <td className="px-3 py-2">
                <StatusBadge
                  label={entry.transformation_method}
                  variant={entry.transformation_method === "UNSUPPORTED_STUB" ? "danger" : "info"}
                />
              </td>
              <td className="px-3 py-2">
                <button
                  type="button"
                  onClick={() => onSelectTrace(entry)}
                  className="text-accent hover:underline"
                >
                  Compare
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

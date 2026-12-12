import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { AnalysisDependenciesResponse } from "../../../types/analysis";

interface DependenciesTabProps {
  dependencies: AnalysisDependenciesResponse;
  onJumpToLocation: (file: string, line: number) => void;
}

const NODE_COLORS: Record<string, string> = {
  MAIN_PROGRAM: "#3b82f6",
  SUBPROGRAM: "#60a5fa",
  EXTERNAL_PROGRAM: "#a855f7",
  COPYBOOK: "#f59e0b",
  MISSING_COPYBOOK: "#f43f5e",
  FILE_RESOURCE: "#10b981",
  DATABASE_SUBSYSTEM: "#ec4899",
  EXTERNAL_INTERFACE: "#ef4444",
};

export function DependenciesTab({ dependencies, onJumpToLocation }: DependenciesTabProps) {
  const { dependency_graph: graph, copybook_reports } = dependencies;
  const allCopyRefs = Object.values(copybook_reports).flatMap((r) => r.references);

  // Compute deterministic grid positions for SVG graph
  const width = 760;
  const cols = 3;
  const rowHeight = 76;
  const height = Math.max(220, Math.ceil(graph.nodes.length / cols) * rowHeight + 48);

  const posMap = new Map<string, { x: number; y: number }>();
  graph.nodes.forEach((node, idx) => {
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    posMap.set(node.id, {
      x: 120 + col * 260,
      y: 52 + row * rowHeight,
    });
  });

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">Internal Dependencies</div>
          <div className="mt-1 font-mono text-base font-semibold text-ink-primary">
            {graph.internal_dependencies.length}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">External Dependencies</div>
          <div className="mt-1 font-mono text-base font-semibold text-ink-primary">
            {graph.external_dependencies.length}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">Missing Copybooks</div>
          <div className="mt-1 font-mono text-base font-semibold text-rose-300">
            {graph.missing_dependencies.length}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3 text-xs">
          <div className="text-ink-muted">Circular Copybooks</div>
          <div className="mt-1 font-mono text-base font-semibold text-rose-300">
            {graph.circular_dependencies.length}
          </div>
        </div>
      </div>

      <Panel title="Dependency Graph Visualization" description="Programs, Copybooks, Files, External Calls, and Subsystems">
        {graph.nodes.length === 0 ? (
          <p className="text-xs text-ink-muted">No dependency nodes extracted.</p>
        ) : (
          <div className="overflow-x-auto rounded border border-border bg-canvas p-2">
            <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full min-w-[640px]">
              <defs>
                <marker id="dep-arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
                  <polygon points="0 0, 8 3, 0 6" fill="#646d82" />
                </marker>
              </defs>
              {graph.edges.map((edge) => {
                const src = posMap.get(edge.source);
                const dst = posMap.get(edge.target);
                if (!src || !dst) return null;
                const isAlert = edge.relationship_type === "MISSING_COPY" || edge.relationship_type === "CIRCULAR_COPY";
                return (
                  <g key={edge.id}>
                    <line
                      x1={src.x}
                      y1={src.y}
                      x2={dst.x}
                      y2={dst.y}
                      stroke={isAlert ? "#f43f5e" : "#303648"}
                      strokeWidth="1.5"
                      markerEnd="url(#dep-arrow)"
                    />
                    <text
                      x={(src.x + dst.x) / 2}
                      y={(src.y + dst.y) / 2 - 4}
                      fill={isAlert ? "#fda4af" : "#9aa2b6"}
                      fontSize="9"
                      textAnchor="middle"
                      fontFamily="monospace"
                    >
                      {edge.relationship_type}
                    </text>
                  </g>
                );
              })}
              {graph.nodes.map((node) => {
                const pos = posMap.get(node.id);
                if (!pos) return null;
                const stroke = NODE_COLORS[node.node_type] ?? "#646d82";
                return (
                  <g key={node.id} transform={`translate(${pos.x - 86}, ${pos.y - 18})`}>
                    <rect
                      width="172"
                      height="36"
                      rx="6"
                      fill="#101218"
                      stroke={stroke}
                      strokeWidth="1.4"
                    />
                    <text
                      x="86"
                      y="15"
                      fill="#eceef4"
                      fontSize="10"
                      fontWeight="600"
                      textAnchor="middle"
                      fontFamily="monospace"
                    >
                      {node.label.slice(0, 22)}
                    </text>
                    <text
                      x="86"
                      y="28"
                      fill="#9aa2b6"
                      fontSize="8.5"
                      textAnchor="middle"
                      fontFamily="monospace"
                    >
                      {node.node_type}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        )}
      </Panel>

      <Panel title="Copybook Resolution Matrix" description="Project-relative & configured directory resolution">
        {allCopyRefs.length === 0 ? (
          <p className="text-xs text-ink-muted">No COPY statements discovered in analyzed programs.</p>
        ) : (
          <div className="overflow-x-auto rounded border border-border">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="border-b border-border bg-surface-elevated text-ink-secondary">
                <tr>
                  <th className="px-3 py-2 font-medium">Copybook</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Referenced From</th>
                  <th className="px-3 py-2 font-medium">Resolved File</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border font-mono text-[11px]">
                {allCopyRefs.map((ref, idx) => (
                  <tr key={`${ref.copybook_name}-${idx}`}>
                    <td className="px-3 py-2 text-ink-primary">{ref.copybook_name}</td>
                    <td className="px-3 py-2">
                      <StatusBadge
                        label={ref.status}
                        variant={ref.status === "RESOLVED" ? "success" : "danger"}
                      />
                    </td>
                    <td className="px-3 py-2">
                      <button
                        type="button"
                        onClick={() => onJumpToLocation(ref.referenced_from_file, ref.referenced_at_line)}
                        className="text-accent hover:underline"
                      >
                        {ref.referenced_from_file}:{ref.referenced_at_line}
                      </button>
                    </td>
                    <td className="px-3 py-2 text-ink-secondary">
                      {ref.resolved_file ?? (ref.cycle_path.length ? ref.cycle_path.join(" -> ") : "UNRESOLVED")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}

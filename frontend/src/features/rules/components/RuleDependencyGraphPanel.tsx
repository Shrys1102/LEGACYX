import { Panel } from "../../../components/ui/Panel";
import { useWorkspace } from "../../../hooks/useWorkspace";
import type { RuleDependencyGraph } from "../../../types/rules";

const NODE_COLORS_DARK: Record<string, string> = {
  VARIABLE: "#60A5FA",
  RULE: "#34D399",
  OUTPUT: "#D4A74A",
  PROCEDURE: "#9EA6B5",
};

const NODE_COLORS_LIGHT: Record<string, string> = {
  VARIABLE: "#1D4ED8",
  RULE: "#047857",
  OUTPUT: "#9E7118",
  PROCEDURE: "#484E5A",
};

export function RuleDependencyGraphPanel({ graph }: { graph: RuleDependencyGraph }) {
  const { theme } = useWorkspace();
  const isLight = theme === "light";
  if (graph.nodes.length === 0) {
    return (
      <Panel title="Business Rule Dependency Graph">
        <p className="text-xs text-ink-muted">Extract business rules to visualize variable-to-rule-to-output dependencies.</p>
      </Panel>
    );
  }

  const width = 820;
  const cols = 3;
  const rowHeight = 74;
  const height = Math.max(240, Math.ceil(graph.nodes.length / cols) * rowHeight + 48);
  const posMap = new Map<string, { x: number; y: number }>();

  graph.nodes.forEach((node, idx) => {
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    posMap.set(node.id, { x: 130 + col * 280, y: 50 + row * rowHeight });
  });

  return (
    <Panel
      title={`Business Rule Dependency Graph (${graph.nodes.length} nodes, ${graph.edges.length} edges)`}
      description="Variables, Business Rules, Procedures, and Derived Outputs"
    >
      <div className="space-y-4">
        <div className="overflow-x-auto rounded border border-border bg-canvas p-2">
          <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full min-w-[680px]">
            <defs>
              <marker id="rule-arrow" markerWidth="7" markerHeight="6" refX="6" refY="3" orient="auto">
                <polygon points="0 0, 7 3, 0 6" fill="#646d82" />
              </marker>
            </defs>
            {graph.edges.map((edge) => {
              const s = posMap.get(edge.source);
              const t = posMap.get(edge.target);
              if (!s || !t) return null;
              return (
                <g key={edge.id}>
                  <line
                    x1={s.x}
                    y1={s.y}
                    x2={t.x}
                    y2={t.y}
                    stroke={edge.relationship_type === "RULE_DEPENDS_ON_RULE" ? "#10b981" : "#303648"}
                    strokeWidth="1.4"
                    markerEnd="url(#rule-arrow)"
                  />
                  <text
                    x={(s.x + t.x) / 2}
                    y={(s.y + t.y) / 2 - 4}
                    fill="#9aa2b6"
                    fontSize="8.5"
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
              const palette = isLight ? NODE_COLORS_LIGHT : NODE_COLORS_DARK;
              const stroke = palette[node.node_type] ?? "#646d82";
              return (
                <g key={node.id} transform={`translate(${pos.x - 95}, ${pos.y - 18})`}>
                  <rect
                    width="190"
                    height="36"
                    rx="6"
                    fill={isLight ? "#FFFFFF" : "#191D24"}
                    stroke={stroke}
                    strokeWidth="1.4"
                  />
                  <text
                    x="95"
                    y="15"
                    fill={isLight ? "#17191E" : "#E6E8EC"}
                    fontSize="9.5"
                    fontWeight="600"
                    textAnchor="middle"
                    fontFamily="monospace"
                  >
                    {node.label.slice(0, 26)}
                  </text>
                  <text
                    x="95"
                    y="28"
                    fill={isLight ? "#525866" : "#8b93a6"}
                    fontSize="8"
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

        <div className="max-h-60 overflow-y-auto rounded border border-border">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-border bg-surface-elevated text-ink-secondary">
              <tr>
                <th className="px-3 py-2 font-medium">Source</th>
                <th className="px-3 py-2 font-medium">Relationship</th>
                <th className="px-3 py-2 font-medium">Target</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border font-mono text-[11px]">
              {graph.edges.map((e) => (
                <tr key={e.id}>
                  <td className="px-3 py-1.5 text-ink-primary">{e.source}</td>
                  <td className="px-3 py-1.5 text-emerald-500">{e.relationship_type}</td>
                  <td className="px-3 py-1.5 text-ink-primary">{e.target}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </Panel>
  );
}

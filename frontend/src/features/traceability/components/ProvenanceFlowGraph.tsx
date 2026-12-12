import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
import { useWorkspace } from "../../../hooks/useWorkspace";
import type { TraceabilityChainItem } from "../../../types/audit";

interface ProvenanceFlowGraphProps {
  link: TraceabilityChainItem;
}

const isJsdom =
  typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent ?? "");

interface StageSpec {
  id: string;
  label: string;
  value: string;
  state: "verified" | "warning" | "neutral";
}

function stateBorder(state: StageSpec["state"], isLight: boolean): string {
  if (state === "verified") return isLight ? "#047857" : "#34D399";
  if (state === "warning") return isLight ? "#B45309" : "#F59E0B";
  return isLight ? "#C7C3BA" : "#3E4758";
}

export function ProvenanceFlowGraph({ link }: ProvenanceFlowGraphProps) {
  const { theme } = useWorkspace();

  const stages = useMemo<StageSpec[]>(() => {
    const compEq = Number(link.comparison_summary.equivalent ?? 0);
    const compFail = Number(link.comparison_summary.not_equivalent ?? 0);
    return [
      {
        id: "s1",
        label: "1. COBOL Source",
        value: link.source_line_range,
        state: "verified",
      },
      {
        id: "s2",
        label: "2. Source Digest",
        value: link.source_sha256 ? `${link.source_sha256.slice(0, 10)}…` : "unhashed",
        state: link.source_sha256 ? "verified" : "warning",
      },
      {
        id: "s3",
        label: "3. AST / IR Node",
        value: link.ast_ir_node_id || "—",
        state: link.ast_ir_node_id ? "verified" : "warning",
      },
      {
        id: "s4",
        label: "4. Business Rules",
        value: `${link.business_rules.length} linked`,
        state: link.business_rules.length > 0 ? "verified" : "neutral",
      },
      {
        id: "s5",
        label: "5. Migration IR",
        value: link.migration_ir_element || "—",
        state: link.migration_ir_element ? "verified" : "warning",
      },
      {
        id: "s6",
        label: "6. Java Artifact",
        value: `${link.target_class}.${link.target_method}`,
        state: link.java_line_range ? "verified" : "warning",
      },
      {
        id: "s7",
        label: "7. Dependency Adapters",
        value: `${link.dependency_adapters.length} mapped`,
        state: link.dependency_adapters.length > 0 ? "verified" : "neutral",
      },
      {
        id: "s8",
        label: "8. Test Vectors",
        value: `${link.test_cases.length} case(s)`,
        state: link.test_cases.length > 0 ? "verified" : "warning",
      },
      {
        id: "s9",
        label: "9-10. Sandbox Runs",
        value: `COBOL ${String(link.cobol_execution_summary.completed ?? 0)} / Java ${String(link.java_execution_summary.completed ?? 0)}`,
        state:
          Number(link.cobol_execution_summary.completed ?? 0) > 0 &&
          Number(link.java_execution_summary.completed ?? 0) > 0
            ? "verified"
            : "neutral",
      },
      {
        id: "s10",
        label: "11. Differential Verdict",
        value: `${compEq} eq · ${compFail} diff`,
        state: compFail > 0 ? "warning" : compEq > 0 ? "verified" : "neutral",
      },
      {
        id: "s11",
        label: "12-13. RCA & Repairs",
        value: `${link.failure_diagnoses.length} diag · ${link.repair_history.length} patch`,
        state: link.failure_diagnoses.length > 0 ? "warning" : "neutral",
      },
      {
        id: "s12",
        label: "14-15. Version & Regressions",
        value: `${String(link.migration_version.version_tag ?? "v1")} · ${link.regression_results.length} reg`,
        state: link.regression_results.length > 0 ? "verified" : "neutral",
      },
    ];
  }, [link]);

  const { nodes, edges } = useMemo(() => {
    const isLight = theme === "light";
    const bg = isLight ? "#FFFFFF" : "#191D24";
    const text = isLight ? "#17191E" : "#E6E8EC";
    const labelColor = isLight ? "#484E5A" : "#9EA6B5";
    const cols = 4;

    const flowNodes: Node[] = stages.map((st, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const borderColor = stateBorder(st.state, isLight);
      return {
        id: st.id,
        position: { x: 20 + col * 235, y: 20 + row * 94 },
        data: {
          label: (
            <div className="text-left">
              <div
                style={{ color: labelColor }}
                className="text-[9px] font-semibold uppercase tracking-wider"
              >
                {st.label}
              </div>
              <div className="mt-0.5 truncate font-mono text-[11px] font-semibold">
                {st.value}
              </div>
            </div>
          ),
        },
        style: {
          width: 200,
          borderRadius: 6,
          padding: "8px 10px",
          background: bg,
          color: text,
          border: `1.5px solid ${borderColor}`,
        },
      };
    });

    const flowEdges: Edge[] = stages.slice(0, -1).map((st, idx) => {
      const next = stages[idx + 1];
      const stroke = stateBorder(next.state, isLight);
      return {
        id: `e-${st.id}-${next.id}`,
        source: st.id,
        target: next.id,
        type: "smoothstep",
        style: { stroke, strokeWidth: 1.5 },
        markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
      };
    });

    return { nodes: flowNodes, edges: flowEdges };
  }, [stages, theme]);

  if (isJsdom) {
    return (
      <div
        className="grid grid-cols-2 gap-2 rounded-md border border-border bg-canvas p-3 text-xs sm:grid-cols-4"
        aria-label="Provenance Evidence Graph"
      >
        {stages.map((st) => (
          <div key={st.id} className="rounded border border-border bg-surface px-2.5 py-2">
            <div className="text-[10px] text-ink-muted">{st.label}</div>
            <div className="mt-0.5 truncate font-mono text-[11px] font-semibold text-ink-primary">
              {st.value}
            </div>
          </div>
        ))}
      </div>
    );
  }

  return (
    <div
      className="h-[355px] w-full overflow-hidden rounded-md border border-border bg-surface-subtle"
      aria-label="Provenance Evidence Graph"
    >
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        fitViewOptions={{ padding: 0.25 }}
        proOptions={{ hideAttribution: true }}
      >
        <Background
          color={theme === "light" ? "#CFC8B8" : "#2D3440"}
          gap={18}
          size={1}
        />
        <Controls position="top-right" showInteractive={false} />
      </ReactFlow>
    </div>
  );
}

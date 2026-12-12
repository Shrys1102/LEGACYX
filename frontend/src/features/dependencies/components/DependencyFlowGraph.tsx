import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
import type {
  AdapterExecutionOutput,
  DependencyInventoryItem,
} from "../../../types/dependency";
import { useWorkspace } from "../../../hooks/useWorkspace";

type MigrationFeasibility = DependencyInventoryItem["migration_feasibility"];

interface DependencyFlowGraphProps {
  inventories: DependencyInventoryItem[];
  adapterRuns: AdapterExecutionOutput[];
  selectedItemId: string | null;
  onSelectItem: (id: string) => void;
}

const isJsdom =
  typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent ?? "");

function feasibilityAccent(
  feasibility: MigrationFeasibility,
  isLight: boolean,
): {
  stroke: string;
  selectedBg: string;
  border: string;
  tag: string;
} {
  switch (feasibility) {
    case "AUTOMATICALLY_MIGRATED":
      return {
        stroke: isLight ? "#047857" : "#34D399",
        selectedBg: isLight ? "#ECFDF5" : "#152922",
        border: isLight ? "#6EE7B7" : "rgba(52, 211, 153, 0.55)",
        tag: "AUTO",
      };
    case "PARTIALLY_MIGRATED":
    case "REQUIRES_HUMAN_REVIEW":
      return {
        stroke: isLight ? "#B45309" : "#F59E0B",
        selectedBg: isLight ? "#FFFBEB" : "#2A2112",
        border: isLight ? "#FCD34D" : "rgba(245, 158, 11, 0.55)",
        tag: "REVIEW",
      };
    case "UNSUPPORTED":
      return {
        stroke: isLight ? "#B91C1C" : "#F87171",
        selectedBg: isLight ? "#FEF2F2" : "#2D161A",
        border: isLight ? "#FCA5A5" : "rgba(248, 113, 113, 0.55)",
        tag: "BLOCKED",
      };
    default:
      return {
        stroke: isLight ? "#9E7118" : "#D4A74A",
        selectedBg: isLight ? "#FDF8EB" : "#262218",
        border: isLight ? "#D4B872" : "rgba(212, 167, 74, 0.45)",
        tag: "MAPPED",
      };
  }
}

export function DependencyFlowGraph({
  inventories,
  adapterRuns,
  selectedItemId,
  onSelectItem,
}: DependencyFlowGraphProps) {
  const { theme } = useWorkspace();

  const { nodes, edges, uniquePrograms } = useMemo(() => {
    const programs = Array.from(
      new Set(inventories.map((item) => item.related_program || "MAIN")),
    );
    const adapterByKey = new Map<string, AdapterExecutionOutput>();
    for (const run of adapterRuns) {
      adapterByKey.set(run.dependency_id, run);
      adapterByKey.set(run.dependency_id.toUpperCase(), run);
    }

    const flowNodes: Node[] = [];
    const flowEdges: Edge[] = [];
    const isLight = theme === "light";

    const surfaceBg = isLight ? "#FFFFFF" : "#191D24";
    const textPrimary = isLight ? "#17191E" : "#E6E8EC";
    const textMuted = isLight ? "#484E5A" : "#9EA6B5";
    const defaultBorder = isLight ? "#C7C3BA" : "#3E4758";
    const goldAccent = isLight ? "#9E7118" : "#D4A74A";

    // Column 0: COBOL Programs
    programs.forEach((prog, idx) => {
      flowNodes.push({
        id: `prog:${prog}`,
        position: { x: 24, y: 24 + idx * 108 },
        data: {
          label: (
            <div className="text-left">
              <div
                style={{ color: textMuted }}
                className="text-[9px] font-semibold uppercase tracking-wider"
              >
                COBOL Program
              </div>
              <div className="mt-0.5 font-mono text-[11px] font-semibold">{prog}</div>
            </div>
          ),
        },
        style: {
          width: 185,
          borderRadius: 6,
          padding: "8px 10px",
          background: surfaceBg,
          color: textPrimary,
          border: `1px solid ${defaultBorder}`,
        },
      });
    });

    // Column 1: Dependencies & Column 2: Java 21 Adapters
    inventories.forEach((item, idx) => {
      const y = 24 + idx * 108;
      const accent = feasibilityAccent(item.migration_feasibility, isLight);
      const isSelected = item.id === selectedItemId;

      flowNodes.push({
        id: `dep:${item.id}`,
        position: { x: 270, y },
        data: {
          label: (
            <div className="text-left">
              <div className="flex items-center justify-between gap-2 text-[9px] font-semibold uppercase tracking-wider">
                <span style={{ color: accent.stroke }}>
                  [{accent.tag}] {item.category}
                </span>
                <span style={{ color: textMuted }} className="font-mono">
                  {item.dependency_code}
                </span>
              </div>
              <div className="mt-0.5 truncate font-mono text-[11px] font-semibold">
                {item.name}
              </div>
              <div style={{ color: textMuted }} className="mt-0.5 text-[9px]">
                {item.migration_feasibility.replaceAll("_", " ")} &middot; Review:{" "}
                {item.human_review_status}
              </div>
            </div>
          ),
        },
        style: {
          width: 265,
          borderRadius: 6,
          padding: "8px 10px",
          background: isSelected ? accent.selectedBg : surfaceBg,
          color: textPrimary,
          border: `${isSelected ? 2 : 1}px solid ${isSelected ? goldAccent : accent.border}`,
          cursor: "pointer",
        },
      });

      const progId = `prog:${item.related_program || "MAIN"}`;
      flowEdges.push({
        id: `e-${progId}-dep-${item.id}`,
        source: progId,
        target: `dep:${item.id}`,
        type: "smoothstep",
        animated:
          item.migration_feasibility === "REQUIRES_HUMAN_REVIEW" ||
          item.migration_feasibility === "PARTIALLY_MIGRATED",
        style: { stroke: accent.stroke, strokeWidth: isSelected ? 2.2 : 1.5 },
        markerEnd: { type: MarkerType.ArrowClosed, color: accent.stroke },
      });

      const run =
        adapterByKey.get(item.id) ??
        adapterByKey.get(item.dependency_code) ??
        adapterByKey.get(item.dependency_code.toUpperCase());

      if (run) {
        const adpId = `adp:${item.id}:${run.adapter_name}`;
        const adpBg = isSelected ? accent.selectedBg : surfaceBg;
        flowNodes.push({
          id: adpId,
          position: { x: 605, y },
          data: {
            label: (
              <div className="text-left">
                <div className="flex items-center justify-between gap-1 text-[9px] font-semibold uppercase tracking-wider">
                  <span style={{ color: goldAccent }}>Java 21 Adapter</span>
                  <span style={{ color: textMuted }} className="font-mono">
                    {run.generated_artifacts.length} file(s)
                  </span>
                </div>
                <div className="mt-0.5 truncate font-mono text-[11px] font-semibold">
                  {run.adapter_name}
                </div>
                <div style={{ color: textMuted }} className="mt-0.5 text-[9px]">
                  {run.compatible ? "COMPATIBLE" : "REVIEW REQUIRED"}
                </div>
              </div>
            ),
          },
          style: {
            width: 225,
            borderRadius: 6,
            padding: "8px 10px",
            background: adpBg,
            color: textPrimary,
            border: `${isSelected ? 2 : 1}px solid ${
              isSelected ? goldAccent : run.compatible ? accent.border : defaultBorder
            }`,
            cursor: "pointer",
          },
        });

        flowEdges.push({
          id: `e-dep-${item.id}-${adpId}`,
          source: `dep:${item.id}`,
          target: adpId,
          type: "smoothstep",
          style: { stroke: accent.stroke, strokeWidth: isSelected ? 2.2 : 1.5 },
          markerEnd: { type: MarkerType.ArrowClosed, color: accent.stroke },
        });
      }
    });

    return { nodes: flowNodes, edges: flowEdges, uniquePrograms: programs };
  }, [inventories, adapterRuns, selectedItemId, theme]);

  if (inventories.length === 0) {
    return null;
  }

  if (isJsdom) {
    return (
      <div
        className="rounded-md border border-border bg-canvas p-3 text-xs"
        aria-label="Dependency Topology Graph"
      >
        <div className="mb-2 flex items-center justify-between font-mono text-[11px] text-ink-muted">
          <span>
            Topology: {uniquePrograms.length} program(s) &rarr; {inventories.length}{" "}
            dependency node(s) &rarr; {adapterRuns.length} adapter run(s)
          </span>
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {inventories.slice(0, 6).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectItem(item.id)}
              className={`rounded border px-2.5 py-1.5 text-left font-mono text-[11px] ${
                item.id === selectedItemId
                  ? "border-accent bg-accent-subtle text-ink-primary"
                  : "border-border bg-surface text-ink-secondary"
              }`}
            >
              {item.related_program || "MAIN"} &rarr; {item.name}
            </button>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div
      className="h-[410px] w-full overflow-hidden rounded-md border border-border bg-surface-subtle"
      aria-label="Dependency Topology Graph"
    >
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        fitViewOptions={{ padding: 0.3 }}
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_evt, node) => {
          if (node.id.startsWith("dep:")) {
            onSelectItem(node.id.slice(4));
          } else if (node.id.startsWith("adp:")) {
            const parts = node.id.split(":");
            if (parts[1]) onSelectItem(parts[1]);
          } else if (node.id.startsWith("prog:")) {
            const prog = node.id.slice(5);
            const match = inventories.find(
              (item) => (item.related_program || "MAIN") === prog,
            );
            if (match) onSelectItem(match.id);
          }
        }}
      >
        <Background
          color={theme === "light" ? "#CFC8B8" : "#2D3440"}
          gap={18}
          size={1}
        />
        <Controls showInteractive={false} />
        <MiniMap
          pannable
          zoomable
          style={{ width: 108, height: 68 }}
          nodeColor={(n) => {
            if (n.id.startsWith("dep:")) return theme === "light" ? "#9E7118" : "#D4A74A";
            if (n.id.startsWith("adp:")) return theme === "light" ? "#047857" : "#34D399";
            return "#64748B";
          }}
        />
      </ReactFlow>
    </div>
  );
}

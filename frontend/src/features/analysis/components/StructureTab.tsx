import { useState } from "react";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { AnalysisStructureResponse, StatementIR } from "../../../types/analysis";

interface StructureTabProps {
  structure: AnalysisStructureResponse;
  onJumpToLocation: (file: string, line: number) => void;
}

function StatementRows({
  statements,
  depth = 0,
  onJumpToLocation,
}: {
  statements: StatementIR[];
  depth?: number;
  onJumpToLocation: (file: string, line: number) => void;
}) {
  return (
    <>
      {statements.map((stmt) => (
        <div key={stmt.id} className="space-y-1">
          <div
            className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-canvas/50 px-2.5 py-1.5 text-xs"
            style={{ marginLeft: `${depth * 14}px` }}
          >
            <div className="flex items-center gap-2">
              <StatusBadge
                label={stmt.verb}
                variant={
                  stmt.support_status === "UNSUPPORTED"
                    ? "danger"
                    : stmt.support_status === "PARTIAL"
                      ? "warning"
                      : "neutral"
                }
              />
              <span className="font-mono text-[11px] text-ink-secondary">
                {stmt.targets.length > 0 && `writes=[${stmt.targets.join(", ")}] `}
                {stmt.reads.length > 0 && `reads=[${stmt.reads.join(", ")}] `}
                {stmt.perform_targets.length > 0 && `perform=[${stmt.perform_targets.join(" THRU ")}] `}
                {stmt.call_target && `call=${stmt.call_target} `}
                {stmt.file_target && `file=${stmt.file_target}`}
              </span>
            </div>
            <button
              type="button"
              onClick={() => onJumpToLocation(stmt.source_span.file, stmt.source_span.start_line)}
              className="font-mono text-[11px] text-accent hover:underline"
            >
              {stmt.source_span.file}:{stmt.source_span.start_line}
            </button>
          </div>
          {stmt.children.length > 0 && (
            <StatementRows statements={stmt.children} depth={depth + 1} onJumpToLocation={onJumpToLocation} />
          )}
        </div>
      ))}
    </>
  );
}

export function StructureTab({ structure, onJumpToLocation }: StructureTabProps) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const program = structure.programs[selectedIdx];

  if (!program) {
    return <p className="text-xs text-ink-muted">No parsed program structures available.</p>;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {structure.programs.map((prog, idx) => (
          <button
            key={`${prog.metadata.source_filename}-${idx}`}
            type="button"
            onClick={() => setSelectedIdx(idx)}
            className={`rounded-md border px-3 py-1.5 font-mono text-xs transition ${
              idx === selectedIdx
                ? "border-accent/50 bg-accent-subtle text-ink-primary"
                : "border-border bg-canvas/50 text-ink-secondary hover:text-ink-primary"
            }`}
          >
            {prog.metadata.program_id} ({prog.metadata.source_filename})
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {Object.values(program.divisions).map((div) => (
          <div key={div.name} className="flex items-center justify-between rounded border border-border bg-canvas/50 px-3 py-2 text-xs">
            <span className="font-mono text-ink-primary">{div.name}</span>
            <StatusBadge label={div.present ? "PRESENT" : "ABSENT"} variant={div.present ? "success" : "neutral"} />
          </div>
        ))}
      </div>

      {program.files.length > 0 && (
        <div className="space-y-1.5">
          <h3 className="text-xs font-medium text-ink-secondary">File Descriptors (SELECT / FD)</h3>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
            {program.files.map((fd) => (
              <div key={fd.logical_name} className="rounded border border-border bg-canvas/50 p-2.5 text-xs">
                <div className="flex items-center justify-between font-mono">
                  <span className="font-semibold text-ink-primary">{fd.logical_name}</span>
                  <span className="text-ink-muted">{fd.organization ?? "SEQUENTIAL"}</span>
                </div>
                <div className="mt-1 font-mono text-[11px] text-ink-secondary">
                  assign={fd.assign_to ?? "—"} | records=[{fd.record_names.join(", ")}]
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="space-y-3">
        <h3 className="text-xs font-medium text-ink-secondary">
          Paragraphs & Statements ({program.paragraphs.length})
        </h3>
        {program.paragraphs.map((para) => (
          <div key={para.id} className="space-y-2 rounded-md border border-border bg-surface-elevated/40 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-semibold text-ink-primary">{para.name}</span>
                {para.section_name && <StatusBadge label={para.section_name} variant="info" />}
              </div>
              <button
                type="button"
                onClick={() => onJumpToLocation(para.source_span.file, para.source_span.start_line)}
                className="font-mono text-[11px] text-accent hover:underline"
              >
                {para.source_span.file}:{para.source_span.start_line}-{para.source_span.end_line}
              </button>
            </div>
            <div className="space-y-1">
              <StatementRows statements={para.statements} onJumpToLocation={onJumpToLocation} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

import { useState } from "react";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { AnalysisVariablesResponse } from "../../../types/analysis";

interface VariablesTabProps {
  variablesData: AnalysisVariablesResponse;
  onJumpToLocation: (file: string, line: number) => void;
}

export function VariablesTab({ variablesData, onJumpToLocation }: VariablesTabProps) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [search, setSearch] = useState("");
  const prog = variablesData.programs[selectedIdx];

  if (!prog) {
    return <p className="text-xs text-ink-muted">No variable metadata available.</p>;
  }

  const filtered = prog.variables.filter((v) =>
    v.name.toLowerCase().includes(search.trim().toLowerCase()),
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {variablesData.programs.map((p, idx) => (
            <button
              key={`${p.source_filename}-${idx}`}
              type="button"
              onClick={() => setSelectedIdx(idx)}
              className={`rounded-md border px-3 py-1.5 font-mono text-xs transition ${
                idx === selectedIdx
                  ? "border-accent/50 bg-accent-subtle text-ink-primary"
                  : "border-border bg-canvas/50 text-ink-secondary hover:text-ink-primary"
              }`}
            >
              {p.program_id} ({p.variables.length})
            </button>
          ))}
        </div>

        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter variables..."
          className="rounded-md border border-border bg-canvas px-3 py-1.5 text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
        />
      </div>

      {prog.undefined_identifiers.length > 0 && (
        <div className="rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
          <div className="font-medium text-amber-200">
            Undefined Identifiers ({prog.undefined_identifiers.length})
          </div>
          <div className="mt-1.5 flex flex-wrap gap-2">
            {prog.undefined_identifiers.map((u, i) => (
              <button
                key={`${u.identifier}-${i}`}
                type="button"
                onClick={() => onJumpToLocation(u.source_span.file, u.source_span.start_line)}
                className="rounded border border-amber-500/30 bg-canvas/70 px-2 py-0.5 font-mono text-[11px] text-amber-200 hover:underline"
              >
                {u.identifier} @ {u.source_span.file}:{u.source_span.start_line}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-md border border-border">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="border-b border-border bg-surface-elevated text-ink-secondary">
            <tr>
              <th className="px-3 py-2 font-medium">Lvl</th>
              <th className="px-3 py-2 font-medium">Name</th>
              <th className="px-3 py-2 font-medium">Section</th>
              <th className="px-3 py-2 font-medium">PIC</th>
              <th className="px-3 py-2 font-medium">Type</th>
              <th className="px-3 py-2 font-medium">Precision</th>
              <th className="px-3 py-2 font-medium">Usage</th>
              <th className="px-3 py-2 font-medium">R / W</th>
              <th className="px-3 py-2 font-medium">Source</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border font-mono text-[11px]">
            {filtered.map((v, idx) => (
              <tr key={`${v.name}-${idx}`} className="hover:bg-surface-elevated/40">
                <td className="px-3 py-2 text-ink-muted">{String(v.level).padStart(2, "0")}</td>
                <td className="px-3 py-2 text-ink-primary">
                  <div className="flex items-center gap-1.5">
                    <span>{v.name}</span>
                    {v.is_unused && <StatusBadge label="UNUSED" variant="warning" />}
                  </div>
                </td>
                <td className="px-3 py-2 text-ink-secondary">{v.section}</td>
                <td className="px-3 py-2 font-medium text-verified">{v.pic_raw ?? (v.is_group ? "<GROUP>" : "—")}</td>
                <td className="px-3 py-2 text-ink-secondary">{v.canonical_type}</td>
                <td className="px-3 py-2 text-ink-secondary">
                  {v.digits !== null ? `${v.signed ? "S" : ""}${v.digits} (scale ${v.scale ?? 0})` : "—"}
                </td>
                <td className="px-3 py-2 text-ink-secondary">{v.usage}</td>
                <td className="px-3 py-2 text-ink-secondary">
                  {v.read_count} / {v.write_count}
                </td>
                <td className="px-3 py-2">
                  <button
                    type="button"
                    onClick={() => onJumpToLocation(v.declaration_span.file, v.declaration_span.start_line)}
                    className="text-accent hover:underline"
                  >
                    {v.declaration_span.file}:{v.declaration_span.start_line}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

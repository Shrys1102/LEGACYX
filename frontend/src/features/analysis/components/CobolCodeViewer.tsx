import { Download, Search } from "lucide-react";
import { useState } from "react";
import { MonacoWorkbenchEditor } from "../../../components/code/MonacoWorkbenchEditor";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { SourceFileContent } from "../../../types/analysis";

interface CobolCodeViewerProps {
  file: SourceFileContent | null;
  highlightLine?: number | null;
  height?: string;
}

export function CobolCodeViewer({
  file,
  highlightLine,
  height = "460px",
}: CobolCodeViewerProps) {
  const [showRuler, setShowRuler] = useState(true);
  const [searchTerm, setSearchTerm] = useState("");

  if (!file) {
    return (
      <div className="flex h-72 items-center justify-center rounded-md border border-dashed border-border-strong bg-canvas/50 text-xs text-ink-muted">
        Select a COBOL program or copybook from the file explorer to inspect its immutable source.
      </div>
    );
  }

  const handleDownloadSource = () => {
    const blob = new Blob([file.content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = file.relative_path.split("/").pop() ?? "source.cbl";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="overflow-hidden rounded-md border border-border bg-canvas">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface-elevated px-3 py-2 text-xs">
        <div className="flex items-center gap-2 font-mono">
          <span className="font-medium text-ink-primary">{file.relative_path}</span>
          <StatusBadge
            label={file.classification}
            variant={file.classification === "COPYBOOK" ? "warning" : "info"}
          />
          <StatusBadge label={file.source_format} variant="neutral" />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="relative flex items-center">
            <Search className="pointer-events-none absolute left-2 h-3 w-3 text-ink-muted" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Find in file..."
              aria-label="Search in COBOL file"
              className="w-32 rounded border border-border bg-canvas py-0.5 pl-6 pr-2 text-[11px] text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </label>
          <span className="font-mono text-[11px] text-ink-muted tabular-nums" title={file.sha256}>
            sha:{file.sha256.slice(0, 8)}
          </span>
          <button
            type="button"
            onClick={handleDownloadSource}
            className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 font-mono text-[10px] text-ink-secondary hover:border-border-strong hover:text-ink-primary"
          >
            <Download className="h-3 w-3" /> Save
          </button>
          {file.source_format === "FIXED" && (
            <button
              type="button"
              onClick={() => setShowRuler((v) => !v)}
              className="rounded border border-border px-2 py-0.5 font-mono text-[10px] text-ink-secondary hover:border-border-strong hover:text-ink-primary"
            >
              {showRuler ? "Hide Ruler" : "Col Ruler"}
            </button>
          )}
        </div>
      </div>

      {file.source_format === "FIXED" && showRuler && (
        <div className="overflow-x-auto whitespace-nowrap border-b border-border bg-surface-subtle px-3 py-1 font-mono text-[10px] text-ink-muted">
          <span className="inline-block w-11 select-none" />
          <span>1---5-7-8----15---+----25---+----35---+----45---+----55---+----65---+--72|73--80</span>
        </div>
      )}

      <MonacoWorkbenchEditor
        value={file.content}
        language="cobol"
        height={height}
        highlightLine={highlightLine}
        searchQuery={searchTerm}
      />
    </div>
  );
}

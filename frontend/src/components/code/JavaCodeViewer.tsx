import { Download, Search } from "lucide-react";
import { useState } from "react";
import type { GeneratedArtifactDetail } from "../../types/migration";
import { StatusBadge } from "../ui/StatusBadge";
import { MonacoWorkbenchEditor } from "./MonacoWorkbenchEditor";

interface JavaCodeViewerProps {
  file: GeneratedArtifactDetail | null;
  highlightRange?: { start: number; end: number } | null;
  height?: string;
}

export function JavaCodeViewer({
  file,
  highlightRange,
  height = "460px",
}: JavaCodeViewerProps) {
  const [searchTerm, setSearchTerm] = useState("");

  const handleDownload = () => {
    if (!file) return;
    const blob = new Blob([file.content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = file.relative_path.split("/").pop() ?? "artifact.java";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  if (!file) {
    return (
      <div className="flex h-72 items-center justify-center rounded-md border border-dashed border-border-strong bg-canvas/40 text-xs text-ink-muted">
        Select a generated Java 21 or Maven artifact to inspect code and BigDecimal mappings.
      </div>
    );
  }

  const bigDecimalCount = (file.content.match(/\bBigDecimal\b/g) ?? []).length;

  return (
    <div className="overflow-hidden rounded-md border border-border bg-canvas">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface-elevated px-3 py-2 text-xs">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="truncate font-mono font-medium text-ink-primary">{file.relative_path}</span>
          <StatusBadge label={file.artifact_type} variant="info" />
          {bigDecimalCount > 0 && (
            <StatusBadge label={`BigDecimal ×${bigDecimalCount}`} variant="warning" />
          )}
          <span className="font-mono text-[10px] text-ink-muted tabular-nums" title={file.sha256}>
            sha:{file.sha256.slice(0, 8)}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <label className="relative flex items-center">
            <Search className="pointer-events-none absolute left-2 h-3 w-3 text-ink-muted" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Find in file..."
              aria-label="Search in Java file"
              className="w-32 rounded-md border border-border bg-canvas py-1 pl-6 pr-2 text-[11px] text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </label>
          <button
            type="button"
            onClick={handleDownload}
            className="inline-flex items-center gap-1 rounded-md border border-border bg-canvas px-2 py-1 text-[11px] font-medium text-ink-secondary transition hover:border-border-strong hover:text-ink-primary"
          >
            <Download className="h-3 w-3" /> Save
          </button>
        </div>
      </div>

      <MonacoWorkbenchEditor
        value={file.content}
        language={
          file.relative_path.endsWith(".xml")
            ? "xml"
            : file.relative_path.endsWith(".java")
              ? "java"
              : "plaintext"
        }
        height={height}
        highlightRange={highlightRange}
        searchQuery={searchTerm}
      />
    </div>
  );
}

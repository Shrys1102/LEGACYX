import { FileCode2, FileText, Folder, Star } from "lucide-react";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { SourceFileItem } from "../../../types/analysis";

interface FileTreeExplorerProps {
  files: SourceFileItem[];
  selectedFileId: string | null;
  onSelectFile: (file: SourceFileItem) => void;
}

export function FileTreeExplorer({
  files,
  selectedFileId,
  onSelectFile,
}: FileTreeExplorerProps) {
  if (files.length === 0) {
    return (
      <div className="rounded-md border border-dashed border-border-strong p-4 text-center text-xs text-ink-muted">
        No COBOL files uploaded yet.
      </div>
    );
  }

  // Group files by parent directory for clean tree browsing
  const grouped = new Map<string, SourceFileItem[]>();
  for (const file of files) {
    const idx = file.relative_path.lastIndexOf("/");
    const dir = idx === -1 ? "/" : file.relative_path.slice(0, idx);
    const list = grouped.get(dir) ?? [];
    list.push(file);
    grouped.set(dir, list);
  }

  return (
    <div className="space-y-3" role="tree" aria-label="COBOL Source Explorer">
      {Array.from(grouped.entries()).map(([dir, entries]) => (
        <div key={dir} className="space-y-1">
          <div className="flex items-center gap-1.5 px-1.5 font-mono text-[11px] text-ink-muted">
            <Folder className="h-3.5 w-3.5" />
            <span>{dir}</span>
          </div>
          <ul className="space-y-1 pl-2">
            {entries.map((file) => {
              const name = file.relative_path.split("/").pop() ?? file.relative_path;
              const isSelected = file.id === selectedFileId;
              const isCopybook = file.classification === "COPYBOOK";
              return (
                <li key={file.id}>
                  <button
                    type="button"
                    onClick={() => onSelectFile(file)}
                    className={`flex w-full items-center justify-between gap-2 rounded-md border px-2.5 py-2 text-left text-xs transition ${
                      isSelected
                        ? "border-accent/50 bg-accent-subtle text-ink-primary"
                        : "border-border bg-canvas/50 text-ink-secondary hover:border-border-strong hover:text-ink-primary"
                    }`}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      {isCopybook ? (
                        <FileText className="h-3.5 w-3.5 shrink-0 text-warning" />
                      ) : (
                        <FileCode2 className="h-3.5 w-3.5 shrink-0 text-info" />
                      )}
                      <span className="truncate font-mono">{name}</span>
                      {file.is_probable_main && (
                        <span title="Probable Main Program (heuristic)">
                          <Star className="h-3 w-3 shrink-0 text-verified" />
                        </span>
                      )}
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {file.is_duplicate_content && (
                        <StatusBadge label="DUP" variant="warning" />
                      )}
                      <StatusBadge
                        label={isCopybook ? "CPY" : file.source_format}
                        variant={isCopybook ? "warning" : "neutral"}
                      />
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </div>
  );
}

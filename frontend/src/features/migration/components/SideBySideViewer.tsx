import { JavaCodeViewer } from "../../../components/code/JavaCodeViewer";
import { MonacoWorkbenchEditor } from "../../../components/code/MonacoWorkbenchEditor";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { SourceFileContent } from "../../../types/analysis";
import type { GeneratedArtifactDetail, GeneratedArtifactSummary } from "../../../types/migration";

interface SideBySideViewerProps {
  cobolFile: SourceFileContent | null;
  cobolHighlightLine: number | null;
  artifacts: GeneratedArtifactSummary[];
  selectedArtifactId: string | null;
  onSelectArtifact: (artifactId: string) => void;
  javaFile: GeneratedArtifactDetail | null;
  javaHighlightRange: { start: number; end: number } | null;
}

export function SideBySideViewer({
  cobolFile,
  cobolHighlightLine,
  artifacts,
  selectedArtifactId,
  onSelectArtifact,
  javaFile,
  javaHighlightRange,
}: SideBySideViewerProps) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {artifacts.map((art) => {
          const shortName = art.relative_path.split("/").pop() ?? art.relative_path;
          const active = art.id === selectedArtifactId;
          return (
            <button
              key={art.id}
              type="button"
              onClick={() => onSelectArtifact(art.id)}
              className={`rounded-md border px-2.5 py-1 font-mono text-[11px] transition ${
                active
                  ? "border-accent/60 bg-accent-subtle text-ink-primary"
                  : "border-border bg-canvas/50 text-ink-secondary hover:text-ink-primary"
              }`}
            >
              {shortName}
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="overflow-hidden rounded-md border border-border bg-canvas">
          <div className="flex items-center justify-between border-b border-border bg-surface-elevated px-3 py-2 text-xs">
            <span className="font-mono font-medium text-ink-primary">
              COBOL: {cobolFile?.relative_path ?? "Select traceability row"}
            </span>
            <StatusBadge label="ORIGINAL" variant="neutral" />
          </div>
          {cobolFile ? (
            <MonacoWorkbenchEditor
              value={cobolFile.content}
              language="cobol"
              height="440px"
              highlightLine={cobolHighlightLine}
            />
          ) : (
            <div className="p-6 text-center font-mono text-xs text-ink-muted">
              Select a traceability link or COBOL source to compare.
            </div>
          )}
        </div>

        <JavaCodeViewer
          file={javaFile}
          highlightRange={javaHighlightRange}
          height="440px"
        />
      </div>
    </div>
  );
}

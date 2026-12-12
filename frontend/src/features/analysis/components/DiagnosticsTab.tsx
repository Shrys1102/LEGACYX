import { Panel } from "../../../components/ui/Panel";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import type { AnalysisDiagnosticsResponse } from "../../../types/analysis";

interface DiagnosticsTabProps {
  diagnosticsData: AnalysisDiagnosticsResponse;
  onJumpToLocation: (file: string, line: number) => void;
}

export function DiagnosticsTab({ diagnosticsData, onJumpToLocation }: DiagnosticsTabProps) {
  const { diagnostics, construct_findings } = diagnosticsData;

  return (
    <div className="space-y-4">
      <Panel
        title={`Parser & Copybook Diagnostics (${diagnostics.length})`}
        description="Syntax errors, missing copybooks, and circular include chains"
      >
        {diagnostics.length === 0 ? (
          <p className="text-xs font-medium text-verified">Zero parser or copybook errors detected.</p>
        ) : (
          <div className="space-y-2">
            {diagnostics.map((d, idx) => (
              <div
                key={`${d.code}-${idx}`}
                className="flex flex-wrap items-start justify-between gap-2 rounded-md border border-border bg-canvas/60 p-3 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <StatusBadge
                      label={d.severity}
                      variant={d.severity === "ERROR" ? "danger" : d.severity === "WARNING" ? "warning" : "info"}
                    />
                    <span className="font-mono font-medium text-ink-primary">{d.code}</span>
                    <span className="font-mono text-[11px] text-ink-muted">[{d.phase}]</span>
                  </div>
                  <p className="text-ink-secondary">{d.message}</p>
                </div>
                <button
                  type="button"
                  onClick={() => onJumpToLocation(d.location.file, d.location.line)}
                  className="font-mono text-[11px] text-accent hover:underline"
                >
                  {d.location.file}:{d.location.line}
                  {d.location.column !== null ? `:${d.location.column}` : ""}
                </button>
              </div>
            ))}
          </div>
        )}
      </Panel>

      <Panel
        title={`Unsupported & Partially Supported Constructs (${construct_findings.length})`}
        description="Explicitly flagged constructs requiring manual architectural review or stubbing"
      >
        {construct_findings.length === 0 ? (
          <p className="text-xs font-medium text-verified">All analyzed statements fall within the supported COBOL subset.</p>
        ) : (
          <div className="space-y-2">
            {construct_findings.map((f, idx) => (
              <div
                key={`${f.verb}-${idx}`}
                className="flex flex-wrap items-start justify-between gap-2 rounded-md border border-border bg-canvas/60 p-3 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <StatusBadge
                      label={f.classification}
                      variant={f.classification === "UNSUPPORTED" ? "danger" : "warning"}
                    />
                    <span className="font-mono font-semibold text-ink-primary">{f.verb}</span>
                  </div>
                  <p className="text-ink-secondary">{f.reason}</p>
                </div>
                <button
                  type="button"
                  onClick={() => onJumpToLocation(f.source_span.file, f.source_span.start_line)}
                  className="font-mono text-[11px] text-accent hover:underline"
                >
                  {f.source_span.file}:{f.source_span.start_line}
                </button>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}

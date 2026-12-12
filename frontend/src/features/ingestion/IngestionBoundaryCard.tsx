import { ShieldAlert } from "lucide-react";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import type { StorageBoundaryStatus } from "../../types/system";

interface IngestionBoundaryCardProps {
  storage?: StorageBoundaryStatus;
}

export function IngestionBoundaryCard({ storage }: IngestionBoundaryCardProps) {
  return (
    <Panel
      title="Untrusted Ingestion Security Boundaries"
      description="Enforced by backend/app/ingestion/archive_guard.py"
      actions={<StatusBadge label="HOST EXEC BLOCKED" variant="info" />}
    >
      <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-md border border-border bg-canvas/60 p-3">
          <div className="text-ink-muted">Upload Staging Dir</div>
          <div className="mt-1 font-mono text-ink-primary">
            {storage?.upload_dir ?? "./uploads"}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3">
          <div className="text-ink-muted">Generated Output Dir</div>
          <div className="mt-1 font-mono text-ink-primary">
            {storage?.generated_dir ?? "./generated"}
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3">
          <div className="text-ink-muted">Archive Size Cap</div>
          <div className="mt-1 font-mono text-ink-primary">
            {storage?.max_upload_size_mb ?? 50} MB
          </div>
        </div>
        <div className="rounded-md border border-border bg-canvas/60 p-3">
          <div className="text-ink-muted">Max Archive Entries</div>
          <div className="mt-1 font-mono text-ink-primary">
            {storage?.max_archive_files ?? 500} files
          </div>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-2 text-[11px] text-ink-secondary">
        <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-400" />
        <span>
          Zip-slip path traversal, POSIX symlinks, zip bombs, and disallowed extensions are rejected prior to extraction.
        </span>
      </div>
    </Panel>
  );
}

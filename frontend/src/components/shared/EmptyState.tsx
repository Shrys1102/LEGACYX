import type { LucideIcon } from "lucide-react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  requirement?: string;
}

export function EmptyState({ icon: Icon, title, description, requirement }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-border-strong bg-canvas/50 px-6 py-10 text-center">
      <div className="flex h-9 w-9 items-center justify-center rounded-md border border-border bg-surface-elevated">
        <Icon className="h-4 w-4 text-ink-secondary" />
      </div>
      <h3 className="mt-3 text-sm font-medium text-ink-primary">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-ink-secondary">{description}</p>
      {requirement && (
        <p className="mt-3 rounded border border-border bg-surface px-2.5 py-1 font-mono text-[11px] text-ink-muted">
          {requirement}
        </p>
      )}
    </div>
  );
}

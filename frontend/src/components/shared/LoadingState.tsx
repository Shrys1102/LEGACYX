import { Loader2 } from "lucide-react";

interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label = "Loading workspace telemetry..." }: LoadingStateProps) {
  return (
    <div className="flex items-center justify-center gap-2.5 rounded-lg border border-border bg-surface px-4 py-8 text-xs text-ink-secondary">
      <Loader2 className="h-4 w-4 animate-spin text-accent" />
      <span>{label}</span>
    </div>
  );
}

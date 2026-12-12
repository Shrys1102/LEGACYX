import { AlertTriangle, RefreshCw } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "../ui/alert";

interface ErrorBannerProps {
  title: string;
  message: string;
  onRetry?: () => void;
}

/** Accessible alert banner backed by shadcn Alert primitive with light/dark token legibility. */
export function ErrorBanner({ title, message, onRetry }: ErrorBannerProps) {
  return (
    <Alert variant="destructive" className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
        <div>
          <AlertTitle className="text-sm text-danger">{title}</AlertTitle>
          <AlertDescription className="mt-0.5 text-ink-primary">{message}</AlertDescription>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-md border border-danger/40 bg-surface px-2.5 py-1 text-xs font-medium text-danger transition hover:bg-surface-elevated focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </Alert>
  );
}

import { CheckCircle2, Info, AlertTriangle, X, XCircle } from "lucide-react";
import { useNotifications, type NotificationTone } from "../../hooks/useNotifications";

const TONE_STYLES: Record<NotificationTone, { border: string; icon: typeof Info; color: string }> = {
  info: { border: "border-blue-500/30", icon: Info, color: "text-blue-400" },
  success: { border: "border-emerald-500/30", icon: CheckCircle2, color: "text-emerald-400" },
  warning: { border: "border-amber-500/30", icon: AlertTriangle, color: "text-amber-400" },
  error: { border: "border-rose-500/30", icon: XCircle, color: "text-rose-400" },
};

export function NotificationStack() {
  const { notifications, dismiss } = useNotifications();
  if (notifications.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed bottom-4 right-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
    >
      {notifications.map((item) => {
        const style = TONE_STYLES[item.tone];
        const Icon = style.icon;
        return (
          <div
            key={item.id}
            className={`flex items-start gap-2.5 rounded-lg border ${style.border} bg-surface-elevated p-3 shadow-xl`}
          >
            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${style.color}`} />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-ink-primary">{item.title}</p>
              {item.message && (
                <p className="mt-0.5 text-[11px] text-ink-secondary">{item.message}</p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismiss(item.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-ink-muted transition hover:text-ink-primary"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}

import type { LucideIcon } from "lucide-react";
import { StatusBadge, type BadgeVariant } from "./StatusBadge";

interface MetricCardProps {
  label: string;
  value: string;
  detail: string;
  icon: LucideIcon;
  badge?: { label: string; variant: BadgeVariant };
}

export function MetricCard({ label, value, detail, icon: Icon, badge }: MetricCardProps) {
  return (
    <div className="rounded-md border border-border bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-muted">
          {label}
        </span>
        <Icon aria-hidden="true" className="h-3.5 w-3.5 text-ink-muted" />
      </div>
      <div className="mt-2 flex items-baseline justify-between gap-2">
        <span className="font-mono text-2xl font-semibold tracking-tight text-ink-primary tabular-nums">
          {value}
        </span>
        {badge && <StatusBadge label={badge.label} variant={badge.variant} />}
      </div>
      <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">{detail}</p>
    </div>
  );
}

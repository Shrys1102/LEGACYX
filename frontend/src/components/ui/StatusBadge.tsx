import type { LucideIcon } from "lucide-react";

export type BadgeVariant = "neutral" | "success" | "warning" | "danger" | "info" | "accent";

interface StatusBadgeProps {
  label: string;
  variant?: BadgeVariant;
  dot?: boolean;
  icon?: LucideIcon;
  className?: string;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "border-border-strong/70 bg-surface-elevated text-ink-secondary",
  accent: "border-accent/40 bg-accent-subtle text-accent",
  success: "border-emerald-600/30 bg-emerald-500/10 text-emerald-700 dark:border-emerald-500/35 dark:text-emerald-300",
  warning: "border-amber-600/35 bg-amber-500/10 text-amber-800 dark:border-amber-500/35 dark:text-amber-300",
  danger: "border-rose-600/35 bg-rose-500/10 text-rose-700 dark:border-rose-500/35 dark:text-rose-300",
  info: "border-blue-600/30 bg-blue-500/10 text-blue-700 dark:border-blue-500/35 dark:text-blue-300",
};

const DOT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "bg-ink-muted",
  accent: "bg-accent",
  success: "bg-emerald-600 dark:bg-emerald-400",
  warning: "bg-amber-600 dark:bg-amber-400",
  danger: "bg-rose-600 dark:bg-rose-400",
  info: "bg-blue-600 dark:bg-blue-400",
};

export function StatusBadge({
  label,
  variant = "neutral",
  dot = false,
  icon: Icon,
  className = "",
}: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded border px-2 py-0.5 font-mono text-[11px] font-medium leading-tight tracking-[0.01em] ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {dot && <span aria-hidden="true" className={`h-1.5 w-1.5 shrink-0 rounded-full ${DOT_CLASSES[variant]}`} />}
      {Icon && <Icon aria-hidden="true" className="h-3 w-3 shrink-0" />}
      <span>{label}</span>
    </span>
  );
}

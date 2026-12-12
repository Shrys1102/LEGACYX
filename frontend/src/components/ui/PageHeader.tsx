import type { ReactNode } from "react";

interface PageHeaderProps {
  kicker?: string;
  title: string;
  subtitle?: string;
  metadata?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({
  kicker,
  title,
  subtitle,
  metadata,
  actions,
}: PageHeaderProps) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div className="min-w-0 space-y-1">
        {kicker && (
          <div className="font-mono text-[10.5px] font-medium uppercase tracking-[0.09em] text-accent">
            {kicker}
          </div>
        )}
        <h1 className="text-xl font-semibold tracking-[-0.02em] text-ink-primary sm:text-[22px]">
          {title}
        </h1>
        {subtitle && (
          <p className="max-w-3xl text-xs leading-relaxed text-ink-secondary">{subtitle}</p>
        )}
        {metadata && (
          <div className="flex flex-wrap items-center gap-2.5 pt-1 text-xs text-ink-secondary">
            {metadata}
          </div>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

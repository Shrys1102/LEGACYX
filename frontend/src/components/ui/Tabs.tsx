import type { ReactNode } from "react";

export interface TabOption<T extends string> {
  key: T;
  label: string;
  count?: number | string;
}

interface TabsProps<T extends string> {
  items: TabOption<T>[];
  value: T;
  onChange: (key: T) => void;
  ariaLabel?: string;
  variant?: "underline" | "segmented";
  rightSlot?: ReactNode;
}

export function Tabs<T extends string>({
  items,
  value,
  onChange,
  ariaLabel = "Section tabs",
  variant = "underline",
  rightSlot,
}: TabsProps<T>) {
  if (variant === "segmented") {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div
          role="tablist"
          aria-label={ariaLabel}
          className="inline-flex items-center rounded-md border border-border bg-surface-subtle p-0.5"
        >
          {items.map((tab) => {
            const active = tab.key === value;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => onChange(tab.key)}
                className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition ${
                  active
                    ? "bg-surface-elevated text-ink-primary"
                    : "text-ink-muted hover:text-ink-primary"
                }`}
              >
                <span>{tab.label}</span>
                {tab.count !== undefined && (
                  <span className="font-mono text-[10px] text-ink-muted tabular-nums">
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
        {rightSlot}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border">
      <div role="tablist" aria-label={ariaLabel} className="flex flex-wrap items-center gap-1">
        {items.map((tab) => {
          const active = tab.key === value;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onChange(tab.key)}
              className={`relative inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium transition ${
                active ? "text-ink-primary" : "text-ink-muted hover:text-ink-secondary"
              }`}
            >
              <span>{tab.label}</span>
              {tab.count !== undefined && (
                <span className="rounded bg-surface-elevated px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary tabular-nums">
                  {tab.count}
                </span>
              )}
              {active && (
                <span aria-hidden="true" className="absolute inset-x-2 -bottom-px h-[2px] bg-accent" />
              )}
            </button>
          );
        })}
      </div>
      {rightSlot}
    </div>
  );
}

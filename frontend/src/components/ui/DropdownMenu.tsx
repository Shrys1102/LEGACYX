import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import {
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuRoot,
  DropdownMenuTrigger,
} from "./dropdown-menu";

export interface DropdownOption {
  id: string;
  label: string;
  detail?: string;
  onSelect: () => void;
  disabled?: boolean;
}

interface DropdownMenuProps {
  triggerLabel: string;
  icon?: ReactNode;
  options: DropdownOption[];
  align?: "left" | "right";
}

/** Accessible keyboard-navigable menu wrapper backed by shadcn DropdownMenu. */
export function DropdownMenu({
  triggerLabel,
  icon,
  options,
  align = "right",
}: DropdownMenuProps) {
  return (
    <DropdownMenuRoot>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 text-xs font-medium text-ink-primary transition hover:border-border-strong hover:bg-surface-elevated focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {icon}
          <span>{triggerLabel}</span>
          <ChevronDown aria-hidden="true" className="h-3.5 w-3.5 text-ink-muted" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align={align === "left" ? "start" : "end"} className="min-w-[210px]">
        {options.map((opt) => (
          <DropdownMenuItem
            key={opt.id}
            disabled={opt.disabled}
            onSelect={() => opt.onSelect()}
            className="flex-col items-start gap-0.5"
          >
            <span className="text-xs font-medium text-ink-primary">{opt.label}</span>
            {opt.detail && <span className="text-[10px] text-ink-muted">{opt.detail}</span>}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenuRoot>
  );
}

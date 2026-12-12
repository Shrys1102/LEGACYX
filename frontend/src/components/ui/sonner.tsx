import type { ComponentProps } from "react";
import { Toaster as Sonner } from "sonner";
import { useWorkspace } from "@/hooks/useWorkspace";

type ToasterProps = ComponentProps<typeof Sonner>;

/** LEGACYX-themed Sonner toast viewport synchronized with Graphite Dark & Porcelain Light. */
export function Toaster({ ...props }: ToasterProps) {
  const { theme } = useWorkspace();

  return (
    <Sonner
      theme={theme}
      position="bottom-right"
      className="toaster group"
      toastOptions={{
        classNames: {
          toast:
            "group toast group-[.toaster]:bg-surface-elevated group-[.toaster]:text-ink-primary group-[.toaster]:border-border-strong group-[.toaster]:shadow-xl group-[.toaster]:rounded-lg group-[.toaster]:text-xs",
          title: "group-[.toast]:font-medium group-[.toast]:text-ink-primary",
          description: "group-[.toast]:text-[11px] group-[.toast]:text-ink-secondary",
          actionButton: "group-[.toast]:bg-accent group-[.toast]:text-accent-ink",
          cancelButton: "group-[.toast]:bg-surface group-[.toast]:text-ink-secondary",
        },
      }}
      {...props}
    />
  );
}

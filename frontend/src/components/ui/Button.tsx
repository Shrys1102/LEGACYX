import { type ButtonHTMLAttributes, forwardRef } from "react";
import { Loader2 } from "lucide-react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-accent text-accent-ink font-semibold hover:brightness-95 border border-transparent",
  secondary:
    "border border-border-strong bg-surface text-ink-primary hover:bg-surface-elevated",
  ghost:
    "border border-transparent bg-transparent text-ink-secondary hover:bg-surface-elevated hover:text-ink-primary",
  danger:
    "border border-rose-500/40 bg-rose-500/10 text-danger hover:bg-rose-500/20",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-7 px-2.5 text-[11px] gap-1.5",
  md: "h-8 px-3.5 text-xs gap-1.5",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = "secondary", size = "md", loading = false, disabled, className = "", children, ...rest }, ref) => (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={`inline-flex shrink-0 items-center justify-center whitespace-nowrap rounded-md font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...rest}
    >
      {loading && <Loader2 aria-hidden="true" className="h-3.5 w-3.5 animate-spin" />}
      {children}
    </button>
  ),
);

Button.displayName = "Button";

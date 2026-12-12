import { Search } from "lucide-react";
import { forwardRef, type InputHTMLAttributes, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";

const FIELD_BASE =
  "w-full rounded-md border border-border bg-surface px-2.5 text-xs text-ink-primary placeholder:text-ink-muted transition focus:border-accent focus:outline-none disabled:cursor-not-allowed disabled:opacity-50";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className = "", ...rest }, ref) => (
    <input ref={ref} className={`h-8 ${FIELD_BASE} ${className}`} {...rest} />
  ),
);
Input.displayName = "Input";

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className = "", children, ...rest }, ref) => (
    <select ref={ref} className={`h-8 ${FIELD_BASE} ${className}`} {...rest}>
      {children}
    </select>
  ),
);
Select.displayName = "Select";

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className = "", ...rest }, ref) => (
    <textarea ref={ref} className={`py-2 ${FIELD_BASE} ${className}`} {...rest} />
  ),
);
Textarea.displayName = "Textarea";

interface SearchFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  wrapperClassName?: string;
}

export function SearchField({ wrapperClassName = "", className = "", ...rest }: SearchFieldProps) {
  return (
    <div className={`relative ${wrapperClassName}`}>
      <Search
        aria-hidden="true"
        className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted"
      />
      <input
        type="search"
        className={`h-8 ${FIELD_BASE} pl-8 ${className}`}
        {...rest}
      />
    </div>
  );
}

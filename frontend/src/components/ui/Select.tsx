import React from "react";
import { cn } from "@/lib/cn";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps
  extends React.SelectHTMLAttributes<HTMLSelectElement> {
  options?: SelectOption[];
  hasError?: boolean;
}

export function Select({
  options,
  hasError = false,
  className,
  children,
  ...props
}: SelectProps) {
  return (
    <select
      aria-invalid={hasError || undefined}
      className={cn(
        "block w-full h-10 rounded-[var(--radius-md)] border bg-[var(--color-bg-surface)] px-3 text-[var(--text-sm)] text-[var(--color-ink-primary)]",
        "disabled:cursor-not-allowed disabled:bg-[var(--color-bg-subtle)] disabled:text-[var(--color-ink-muted)]",
        hasError
          ? "border-[var(--color-error-fg)]"
          : "border-[var(--color-border-strong)] focus:border-[var(--color-accent-primary)]",
        className
      )}
      {...props}
    >
      {options
        ? options.map((opt) => (
            <option key={opt.value} value={opt.value} disabled={opt.disabled}>
              {opt.label}
            </option>
          ))
        : children}
    </select>
  );
}

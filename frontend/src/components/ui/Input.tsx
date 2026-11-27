import React from "react";
import { cn } from "@/lib/cn";

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  hasError?: boolean;
}

export function Input({
  hasError = false,
  className,
  ...props
}: InputProps) {
  return (
    <input
      aria-invalid={hasError || undefined}
      className={cn(
        "block w-full h-10 rounded-[var(--radius-md)] border bg-[var(--color-bg-surface)] px-3 text-[var(--text-sm)] text-[var(--color-ink-primary)]",
        "placeholder:text-[var(--color-ink-muted)]",
        "disabled:cursor-not-allowed disabled:bg-[var(--color-bg-subtle)] disabled:text-[var(--color-ink-muted)]",
        hasError
          ? "border-[var(--color-error-fg)]"
          : "border-[var(--color-border-strong)] focus:border-[var(--color-accent-primary)]",
        className
      )}
      {...props}
    />
  );
}

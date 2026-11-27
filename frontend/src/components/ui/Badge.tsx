import React from "react";
import { cn } from "@/lib/cn";
import type { SemanticTone } from "@/lib/design-tokens";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  tone?: SemanticTone;
}

const toneClasses: Record<SemanticTone, string> = {
  verified:
    "bg-[var(--color-verified-bg)] text-[var(--color-verified-fg)] border-[var(--color-verified-border)]",
  warning:
    "bg-[var(--color-warning-bg)] text-[var(--color-warning-fg)] border-[var(--color-warning-border)]",
  error:
    "bg-[var(--color-error-bg)] text-[var(--color-error-fg)] border-[var(--color-error-border)]",
  neutral:
    "bg-[var(--color-neutral-bg)] text-[var(--color-neutral-fg)] border-[var(--color-neutral-border)]",
};

export function Badge({
  tone = "neutral",
  className,
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-[var(--radius-sm)] border px-2 py-0.5 text-[var(--text-xs)] font-medium leading-tight",
        toneClasses[tone],
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}

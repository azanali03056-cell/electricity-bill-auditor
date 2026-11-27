import React from "react";
import { cn } from "@/lib/cn";
import type { SemanticTone } from "@/lib/design-tokens";

export interface StatusIndicatorProps {
  tone?: SemanticTone;
  label: string;
  className?: string;
}

const dotClasses: Record<SemanticTone, string> = {
  verified: "bg-[var(--color-verified-fg)]",
  warning: "bg-[var(--color-warning-fg)]",
  error: "bg-[var(--color-error-fg)]",
  neutral: "bg-[var(--color-ink-muted)]",
};

const textClasses: Record<SemanticTone, string> = {
  verified: "text-[var(--color-verified-fg)]",
  warning: "text-[var(--color-warning-fg)]",
  error: "text-[var(--color-error-fg)]",
  neutral: "text-[var(--color-ink-secondary)]",
};

export function StatusIndicator({
  tone = "neutral",
  label,
  className,
}: StatusIndicatorProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 text-[var(--text-sm)] font-medium",
        textClasses[tone],
        className
      )}
    >
      <span
        aria-hidden="true"
        className={cn("h-2 w-2 rounded-full shrink-0", dotClasses[tone])}
      />
      <span>{label}</span>
    </span>
  );
}

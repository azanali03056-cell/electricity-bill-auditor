import React from "react";
import { cn } from "@/lib/cn";
import { Card } from "./Card";

export interface LoadingStateProps {
  label?: string;
  className?: string;
}

export function LoadingState({
  label = "Loading…",
  className,
}: LoadingStateProps) {
  return (
    <Card
      padding="md"
      role="status"
      aria-live="polite"
      className={cn("flex items-center gap-3", className)}
    >
      <span
        aria-hidden="true"
        className="h-4 w-4 rounded-full border-2 border-[var(--color-border-strong)] border-t-[var(--color-accent-primary)] animate-spin"
      />
      <span className="text-[var(--text-sm)] font-medium text-[var(--color-ink-secondary)]">
        {label}
      </span>
    </Card>
  );
}

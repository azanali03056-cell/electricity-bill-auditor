import React from "react";
import { cn } from "@/lib/cn";

export interface PageHeaderProps {
  title: string;
  description?: string;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
}

export function PageHeader({
  title,
  description,
  badge,
  actions,
  className,
}: PageHeaderProps) {
  return (
    <header
      className={cn(
        "flex flex-col gap-4 border-b border-[var(--color-border-default)] pb-5 sm:flex-row sm:items-start sm:justify-between",
        className
      )}
    >
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-[var(--text-2xl)] font-semibold tracking-tight text-[var(--color-ink-primary)] sm:text-[var(--text-3xl)]">
            {title}
          </h1>
          {badge}
        </div>
        {description && (
          <p className="max-w-2xl text-[var(--text-sm)] text-[var(--color-ink-secondary)] sm:text-[var(--text-base)]">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2.5">{actions}</div>}
    </header>
  );
}

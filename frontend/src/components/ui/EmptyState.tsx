import React from "react";
import { cn } from "@/lib/cn";
import { Card } from "./Card";
import { Icon, type IconName } from "./Icon";

export interface EmptyStateProps {
  icon?: IconName;
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}

export function EmptyState({
  icon = "file-text",
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <Card
      padding="lg"
      className={cn(
        "flex flex-col items-center justify-center text-center",
        className
      )}
    >
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-[var(--radius-md)] border border-[var(--color-border-default)] bg-[var(--color-bg-subtle)] text-[var(--color-ink-secondary)]">
        <Icon name={icon} size={20} />
      </div>
      <h3 className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
        {title}
      </h3>
      <p className="mt-1.5 max-w-md text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
        {description}
      </p>
      {action && <div className="mt-5">{action}</div>}
    </Card>
  );
}

import React from "react";
import { cn } from "@/lib/cn";
import { Card } from "./Card";
import { Icon } from "./Icon";

export interface ErrorStateProps {
  title?: string;
  message: string;
  action?: React.ReactNode;
  className?: string;
}

export function ErrorState({
  title = "Unable to complete request",
  message,
  action,
  className,
}: ErrorStateProps) {
  return (
    <Card
      padding="md"
      role="alert"
      className={cn(
        "border-[var(--color-error-border)] bg-[var(--color-error-bg)]",
        className
      )}
    >
      <div className="flex items-start gap-3 text-[var(--color-error-fg)]">
        <Icon name="alert-octagon" size={18} className="mt-0.5 shrink-0" />
        <div className="space-y-1.5">
          <h3 className="text-[var(--text-sm)] font-semibold">{title}</h3>
          <p className="text-[var(--text-sm)]">{message}</p>
          {action && <div className="pt-2">{action}</div>}
        </div>
      </div>
    </Card>
  );
}

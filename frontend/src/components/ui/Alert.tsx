import React from "react";
import { cn } from "@/lib/cn";
import type { SemanticTone } from "@/lib/design-tokens";
import { Icon, type IconName } from "./Icon";

export interface AlertProps {
  tone?: SemanticTone;
  title?: string;
  children: React.ReactNode;
  className?: string;
}

const toneStyles: Record<SemanticTone, { container: string; icon: IconName }> = {
  verified: {
    container:
      "bg-[var(--color-verified-bg)] text-[var(--color-verified-fg)] border-[var(--color-verified-border)]",
    icon: "check-circle",
  },
  warning: {
    container:
      "bg-[var(--color-warning-bg)] text-[var(--color-warning-fg)] border-[var(--color-warning-border)]",
    icon: "alert-triangle",
  },
  error: {
    container:
      "bg-[var(--color-error-bg)] text-[var(--color-error-fg)] border-[var(--color-error-border)]",
    icon: "alert-octagon",
  },
  neutral: {
    container:
      "bg-[var(--color-neutral-bg)] text-[var(--color-neutral-fg)] border-[var(--color-neutral-border)]",
    icon: "info",
  },
};

export function Alert({
  tone = "neutral",
  title,
  children,
  className,
}: AlertProps) {
  const { container, icon } = toneStyles[tone];
  const role = tone === "error" || tone === "warning" ? "alert" : "status";

  return (
    <div
      role={role}
      className={cn(
        "flex items-start gap-3 rounded-[var(--radius-md)] border px-4 py-3 text-[var(--text-sm)]",
        container,
        className
      )}
    >
      <Icon name={icon} size={18} className="mt-0.5 shrink-0" />
      <div className="space-y-1">
        {title && <p className="font-semibold leading-snug">{title}</p>}
        <div className="leading-relaxed">{children}</div>
      </div>
    </div>
  );
}

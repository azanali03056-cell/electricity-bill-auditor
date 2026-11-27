import React from "react";
import { cn } from "@/lib/cn";
import { Icon, type IconName } from "./Icon";

export interface IconButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  icon: IconName;
  label: string;
  variant?: "ghost" | "secondary";
  size?: "sm" | "md";
}

export function IconButton({
  icon,
  label,
  variant = "ghost",
  size = "md",
  className,
  type = "button",
  ...props
}: IconButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      className={cn(
        "inline-flex items-center justify-center rounded-[var(--radius-md)] transition-colors cursor-pointer",
        "disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-8 w-8" : "h-10 w-10",
        variant === "secondary"
          ? "bg-[var(--color-bg-surface)] text-[var(--color-ink-primary)] border border-[var(--color-border-default)] hover:bg-[var(--color-bg-subtle)]"
          : "bg-transparent text-[var(--color-ink-secondary)] hover:bg-[var(--color-bg-subtle)] hover:text-[var(--color-ink-primary)]",
        className
      )}
      {...props}
    >
      <Icon name={icon} size={size === "sm" ? 16 : 18} />
    </button>
  );
}

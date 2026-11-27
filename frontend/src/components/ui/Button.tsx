import React from "react";
import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  fullWidth?: boolean;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--color-accent-primary)] text-[var(--color-ink-inverse)] border border-transparent hover:bg-[var(--color-accent-primary-hover)] active:bg-[var(--color-accent-primary-active)]",
  secondary:
    "bg-[var(--color-bg-surface)] text-[var(--color-ink-primary)] border border-[var(--color-border-strong)] hover:bg-[var(--color-bg-subtle)]",
  ghost:
    "bg-transparent text-[var(--color-ink-secondary)] border border-transparent hover:bg-[var(--color-bg-subtle)] hover:text-[var(--color-ink-primary)]",
  danger:
    "bg-[var(--color-error-fg)] text-white border border-transparent hover:opacity-90",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-[var(--text-xs)] gap-1.5",
  md: "h-10 px-4 text-[var(--text-sm)] gap-2",
  lg: "h-11 px-5 text-[var(--text-base)] gap-2",
};

export function Button({
  variant = "primary",
  size = "md",
  fullWidth = false,
  className,
  type = "button",
  disabled,
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled}
      className={cn(
        "inline-flex items-center justify-center rounded-[var(--radius-md)] font-medium transition-colors cursor-pointer",
        "disabled:cursor-not-allowed disabled:opacity-50",
        variantClasses[variant],
        sizeClasses[size],
        fullWidth && "w-full",
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

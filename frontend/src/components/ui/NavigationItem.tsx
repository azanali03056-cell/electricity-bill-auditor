import React from "react";
import Link from "next/link";
import { cn } from "@/lib/cn";
import { Icon, type IconName } from "./Icon";

export interface NavigationItemProps {
  href: string;
  label: string;
  icon: IconName;
  active?: boolean;
  onClick?: () => void;
}

export function NavigationItem({
  href,
  label,
  icon,
  active = false,
  onClick,
}: NavigationItemProps) {
  return (
    <Link
      href={href}
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 rounded-[var(--radius-md)] px-3 py-2.5 text-[var(--text-sm)] font-medium transition-colors",
        active
          ? "bg-[var(--color-bg-sidebar-active)] text-[var(--color-ink-inverse)]"
          : "text-[var(--color-ink-sidebar-muted)] hover:bg-[var(--color-bg-sidebar-hover)] hover:text-[var(--color-ink-inverse)]"
      )}
    >
      <Icon name={icon} size={18} className="shrink-0" />
      <span>{label}</span>
    </Link>
  );
}

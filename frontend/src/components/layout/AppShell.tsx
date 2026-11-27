"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Badge, Icon, IconButton, NavigationItem, type IconName } from "@/components/ui";

export interface NavDestination {
  href: string;
  label: string;
  icon: IconName;
}

export const NAV_DESTINATIONS: NavDestination[] = [
  { href: "/dashboard", label: "Dashboard", icon: "dashboard" },
  { href: "/upload", label: "Upload Bill", icon: "upload" },
  { href: "/history", label: "Audit History", icon: "history" },
  { href: "/settings", label: "Settings", icon: "settings" },
];

export interface AppShellProps {
  children: React.ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const pathname = usePathname();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileMenuOpen]);

  const isActive = (href: string) => {
    if (href === "/") return pathname === "/";
    return pathname === href || pathname.startsWith(`${href}/`);
  };

  return (
    <div className="min-h-screen bg-[var(--color-bg-canvas)] text-[var(--color-ink-primary)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-[var(--radius-md)] focus:bg-[var(--color-bg-surface)] focus:px-4 focus:py-2 focus:text-[var(--text-sm)] focus:font-semibold focus:text-[var(--color-ink-primary)] focus:shadow-[var(--shadow-md)]"
      >
        Skip to main content
      </a>

      {/* Desktop Sidebar */}
      <aside
        aria-label="Primary navigation"
        className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:flex lg:w-[var(--layout-sidebar-width)] lg:flex-col lg:bg-[var(--color-bg-sidebar)] lg:text-[var(--color-ink-inverse)]"
      >
        <div className="flex h-[var(--layout-header-height)] items-center gap-2.5 border-b border-white/10 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-[var(--radius-md)] bg-white/10 text-[var(--color-ink-inverse)]">
            <Icon name="shield-check" size={18} />
          </div>
          <div className="min-w-0">
            <Link
              href="/"
              className="block truncate text-[var(--text-sm)] font-semibold tracking-tight text-[var(--color-ink-inverse)]"
            >
              Electricity Bill Auditor
            </Link>
            <p className="truncate text-[var(--text-xs)] text-[var(--color-ink-sidebar-muted)]">
              Consumer Audit Tool
            </p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4" aria-label="Main sections">
          {NAV_DESTINATIONS.map((item) => (
            <NavigationItem
              key={item.href}
              href={item.href}
              label={item.label}
              icon={item.icon}
              active={isActive(item.href)}
            />
          ))}
        </nav>

        <div className="border-t border-white/10 p-4 text-[var(--text-xs)] text-[var(--color-ink-sidebar-muted)]">
          <p className="font-medium text-[var(--color-ink-inverse)]">
            Independent Audit Scope
          </p>
          <p className="mt-1 leading-relaxed">
            Informational verification only. Not an official utility or
            regulatory service.
          </p>
        </div>
      </aside>

      {/* Mobile Drawer Navigation */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div
            className="fixed inset-0 bg-black/40"
            aria-hidden="true"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="fixed inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-[var(--color-bg-sidebar)] text-[var(--color-ink-inverse)] shadow-[var(--shadow-md)]">
            <div className="flex h-[var(--layout-header-height)] items-center justify-between border-b border-white/10 px-4">
              <div className="flex items-center gap-2.5">
                <Icon name="shield-check" size={18} />
                <span className="text-[var(--text-sm)] font-semibold">
                  Electricity Bill Auditor
                </span>
              </div>
              <IconButton
                icon="close"
                label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
                className="text-[var(--color-ink-sidebar-muted)] hover:bg-white/10 hover:text-white"
              />
            </div>

            <nav className="flex-1 space-y-1 px-3 py-4" aria-label="Mobile sections">
              {NAV_DESTINATIONS.map((item) => (
                <NavigationItem
                  key={item.href}
                  href={item.href}
                  label={item.label}
                  icon={item.icon}
                  active={isActive(item.href)}
                  onClick={() => setMobileMenuOpen(false)}
                />
              ))}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="lg:pl-[var(--layout-sidebar-width)]">
        <header className="sticky top-0 z-30 flex h-[var(--layout-header-height)] items-center justify-between border-b border-[var(--color-border-default)] bg-[var(--color-bg-surface)] px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="lg:hidden">
              <IconButton
                icon="menu"
                label="Open navigation menu"
                aria-expanded={mobileMenuOpen}
                onClick={() => setMobileMenuOpen(true)}
              />
            </div>
            <span className="text-[var(--text-sm)] font-semibold text-[var(--color-ink-primary)] lg:hidden">
              Electricity Bill Auditor
            </span>
            <span className="hidden text-[var(--text-sm)] text-[var(--color-ink-secondary)] lg:inline">
              Electricity Bill Auditor &amp; Complaint Preparation
            </span>
          </div>

          <div className="flex items-center gap-2">
            <Badge tone="neutral">UI Shell (v0.1)</Badge>
          </div>
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto max-w-[var(--layout-content-max)] px-4 py-6 sm:px-6 sm:py-8 lg:px-8"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

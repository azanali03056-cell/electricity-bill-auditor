"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Button, Icon, IconButton } from "@/components/ui";

const PUBLIC_NAV_LINKS = [
  { href: "#how-it-works", label: "How It Works" },
  { href: "#capabilities", label: "Capabilities" },
  { href: "#trust", label: "Trust & Rules" },
  { href: "#scope", label: "Supported Scope" },
];

export function PublicHeader() {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <header className="sticky top-0 z-30 border-b border-[var(--color-border-default)] bg-[var(--color-bg-surface)]/95 backdrop-blur-xs">
      <div className="mx-auto flex h-[var(--layout-header-height)] max-w-[var(--layout-content-max)] items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link
          href="/"
          className="flex items-center gap-2.5 text-[var(--color-ink-primary)]"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-[var(--radius-md)] bg-[var(--color-bg-sidebar)] text-[var(--color-ink-inverse)]">
            <Icon name="shield-check" size={18} />
          </span>
          <span className="text-[var(--text-sm)] font-semibold tracking-tight sm:text-[var(--text-base)]">
            Electricity Bill Auditor
          </span>
        </Link>

        <nav
          aria-label="Public page sections"
          className="hidden items-center gap-6 md:flex"
        >
          {PUBLIC_NAV_LINKS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="text-[var(--text-sm)] font-medium text-[var(--color-ink-secondary)] transition-colors hover:text-[var(--color-ink-primary)]"
            >
              {item.label}
            </a>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <Link href="/dashboard" className="hidden sm:inline-flex">
            <Button variant="primary" size="sm">
              <span>Open Dashboard</span>
              <Icon name="arrow-right" size={14} />
            </Button>
          </Link>
          <div className="md:hidden">
            <IconButton
              icon={mobileOpen ? "close" : "menu"}
              label={mobileOpen ? "Close menu" : "Open menu"}
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen((prev) => !prev)}
            />
          </div>
        </div>
      </div>

      {mobileOpen && (
        <nav
          aria-label="Mobile public navigation"
          className="border-t border-[var(--color-border-default)] bg-[var(--color-bg-surface)] px-4 py-3 md:hidden"
        >
          <div className="flex flex-col space-y-2">
            {PUBLIC_NAV_LINKS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="rounded-[var(--radius-md)] px-3 py-2 text-[var(--text-sm)] font-medium text-[var(--color-ink-secondary)] hover:bg-[var(--color-bg-subtle)] hover:text-[var(--color-ink-primary)]"
              >
                {item.label}
              </a>
            ))}
            <Link
              href="/dashboard"
              onClick={() => setMobileOpen(false)}
              className="pt-1"
            >
              <Button variant="primary" fullWidth>
                Open Dashboard
              </Button>
            </Link>
          </div>
        </nav>
      )}
    </header>
  );
}

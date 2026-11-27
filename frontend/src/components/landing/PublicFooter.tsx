import React from "react";
import Link from "next/link";

export function PublicFooter() {
  return (
    <footer className="border-t border-[var(--color-border-default)] bg-[var(--color-bg-surface)]">
      <div className="mx-auto max-w-[var(--layout-content-max)] px-4 py-10 sm:px-6 lg:px-8">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-2">
            <p className="text-[var(--text-sm)] font-semibold text-[var(--color-ink-primary)]">
              Electricity Bill Auditor &amp; Complaint Agent
            </p>
            <p className="text-[var(--text-xs)] leading-relaxed text-[var(--color-ink-secondary)]">
              An independent consumer bill-auditing tool built for transparent,
              deterministic verification. Not affiliated with any utility
              company, PITC, or NEPRA.
            </p>
          </div>

          <div className="space-y-2">
            <p className="text-[var(--text-sm)] font-semibold text-[var(--color-ink-primary)]">
              Application Routes
            </p>
            <ul className="space-y-1.5 text-[var(--text-xs)] text-[var(--color-ink-secondary)]">
              <li>
                <Link href="/dashboard" className="hover:text-[var(--color-ink-primary)] hover:underline">
                  Dashboard
                </Link>
              </li>
              <li>
                <Link href="/upload" className="hover:text-[var(--color-ink-primary)] hover:underline">
                  Upload Bill
                </Link>
              </li>
              <li>
                <Link href="/history" className="hover:text-[var(--color-ink-primary)] hover:underline">
                  Audit History
                </Link>
              </li>
              <li>
                <Link href="/settings" className="hover:text-[var(--color-ink-primary)] hover:underline">
                  Settings
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2">
            <p className="text-[var(--text-sm)] font-semibold text-[var(--color-ink-primary)]">
              Limitations &amp; Contact
            </p>
            <p className="text-[var(--text-xs)] leading-relaxed text-[var(--color-ink-secondary)]">
              Does not submit complaints automatically, provide legal advice, or
              guarantee billing outcomes.
            </p>
            <p className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
              Contact: Project Maintainers (placeholder — no live support
              channel configured in v0.1).
            </p>
          </div>
        </div>
      </div>
    </footer>
  );
}

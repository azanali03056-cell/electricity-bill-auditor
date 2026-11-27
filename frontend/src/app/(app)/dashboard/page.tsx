import Link from "next/link";
import { AuditStatusGuide } from "@/components/audit/AuditStatusGuide";
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Icon,
  PageHeader,
  SectionHeader,
} from "@/components/ui";

export default function DashboardPage() {
  return (
    <div className="space-y-8">
      <PageHeader
        title="Electricity Bill Audit Workspace"
        description="Start a single-bill check, review how deterministic reconciliation works, and inspect what each audit status means."
        badge={<Badge tone="neutral">Workspace Preview</Badge>}
        actions={
          <Link href="/upload">
            <Button variant="primary">
              <span>Start Bill Audit</span>
              <Icon name="arrow-right" size={16} />
            </Button>
          </Link>
        }
      />

      <Alert tone="neutral" title="Independent Informational Tool">
        This auditor verifies meter math and visible bill totals using
        deterministic rules. It is not affiliated with any utility or regulator,
        and does not submit complaints automatically.
      </Alert>

      {/* First-use empty state */}
      <section aria-labelledby="recent-audits-heading" className="space-y-4">
        <SectionHeader
          title="Your Bill Audits"
          description="No audits have been run yet. Completed checks will appear here once bill upload and backend integration are connected."
        />
        <EmptyState
          icon="file-text"
          title="No audits have been performed yet"
          description="Begin by reviewing the upload workflow and supported format status. Uncertain digits or missing multipliers are always flagged for your confirmation before any calculation runs."
          action={
            <div className="flex flex-wrap items-center justify-center gap-3">
              <Link href="/upload">
                <Button variant="primary">Start Bill Audit</Button>
              </Link>
              <Link href="/">
                <Button variant="secondary">View Public Overview</Button>
              </Link>
            </div>
          }
        />
      </section>

      {/* Quick navigation & how the audit works */}
      <section aria-labelledby="how-audit-works-heading" className="space-y-4">
        <SectionHeader
          title="How an Audit Works"
          description="Every check separates confirmed bill facts from unverified rules."
        />
        <div className="grid gap-4 sm:grid-cols-3">
          <Card subtle className="flex flex-col justify-between gap-3">
            <div>
              <span className="font-mono-tabular text-[var(--text-xs)] font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Step 1 — Upload &amp; Confirm
              </span>
              <h3 className="mt-1 text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                Upload Bill
              </h3>
              <p className="mt-1 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                Review planned file types and current bill-format verification
                status before uploading.
              </p>
            </div>
            <div>
              <Link
                href="/upload"
                className="inline-flex items-center gap-1.5 text-[var(--text-sm)] font-medium text-[var(--color-accent-primary)] hover:underline"
              >
                <span>Open Upload Bill</span>
                <Icon name="arrow-right" size={14} />
              </Link>
            </div>
          </Card>

          <Card subtle className="flex flex-col justify-between gap-3">
            <div>
              <span className="font-mono-tabular text-[var(--text-xs)] font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Step 2 — Review Records
              </span>
              <h3 className="mt-1 text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                Audit History
              </h3>
              <p className="mt-1 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                Inspect past single-bill audit reports once private persistence
                is enabled.
              </p>
            </div>
            <div>
              <Link
                href="/history"
                className="inline-flex items-center gap-1.5 text-[var(--text-sm)] font-medium text-[var(--color-accent-primary)] hover:underline"
              >
                <span>Open Audit History</span>
                <Icon name="arrow-right" size={14} />
              </Link>
            </div>
          </Card>

          <Card subtle className="flex flex-col justify-between gap-3">
            <div>
              <span className="font-mono-tabular text-[var(--text-xs)] font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Step 3 — Preferences
              </span>
              <h3 className="mt-1 text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                Settings
              </h3>
              <p className="mt-1 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                Preview English and Urdu explanation preferences and review
                privacy commitments.
              </p>
            </div>
            <div>
              <Link
                href="/settings"
                className="inline-flex items-center gap-1.5 text-[var(--text-sm)] font-medium text-[var(--color-accent-primary)] hover:underline"
              >
                <span>Open Settings</span>
                <Icon name="arrow-right" size={14} />
              </Link>
            </div>
          </Card>
        </div>
      </section>

      {/* Audit status visual language */}
      <section aria-labelledby="status-language-heading" className="space-y-4">
        <SectionHeader
          title="Understanding Audit Statuses"
          description="Each status explains what was verified and what remains uncertain—potential anomalies never automatically imply fraud."
        />
        <AuditStatusGuide />
      </section>
    </div>
  );
}

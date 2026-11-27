import Link from "next/link";
import { AuditStatusGuide } from "@/components/audit/AuditStatusGuide";
import { PublicFooter } from "@/components/landing/PublicFooter";
import { PublicHeader } from "@/components/landing/PublicHeader";
import {
  Alert,
  Badge,
  Button,
  Card,
  Icon,
  SectionHeader,
  StatusIndicator,
} from "@/components/ui";

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Upload an electricity bill",
    status: "Planned",
    tone: "neutral" as const,
    detail:
      "Accepts validated PDF, JPG, JPEG, or PNG files with private storage and size checks.",
  },
  {
    step: "02",
    title: "Extract and validate its information",
    status: "Schema & Validation Ready",
    tone: "verified" as const,
    detail:
      "AI extraction is planned; deterministic Pydantic validation already checks readings, dates, and low-confidence flags.",
  },
  {
    step: "03",
    title: "Independently reconcile supported values",
    status: "Implemented in Backend",
    tone: "verified" as const,
    detail:
      "Deterministic Decimal arithmetic verifies meter consumption and sums provided bill line items.",
  },
  {
    step: "04",
    title: "Investigate potential discrepancies",
    status: "Planned",
    tone: "neutral" as const,
    detail:
      "Agent workflow will gather tool outputs and surface missing inputs without overriding math.",
  },
  {
    step: "05",
    title: "Explain findings",
    status: "Planned",
    tone: "neutral" as const,
    detail:
      "Plain-language English and Urdu explanations linking each finding to observed bill figures.",
  },
  {
    step: "06",
    title: "Prepare an evidence-based complaint draft",
    status: "Planned",
    tone: "neutral" as const,
    detail:
      "Generates an editable draft and attachment checklist for the consumer to review and submit.",
  },
];

const CAPABILITIES = [
  {
    title: "Bill Data Extraction",
    badge: "Contract Ready",
    tone: "neutral" as const,
    description:
      "Structured extraction schemas preserve raw text, normalized values, and per-field confidence. Live OCR/AI extraction is planned for a later module.",
  },
  {
    title: "Reading & Consumption Verification",
    badge: "Implemented (Backend)",
    tone: "verified" as const,
    description:
      "Independently computes (Current − Previous) × Multiplier when readings and multiplier are confirmed, and compares against billed units.",
  },
  {
    title: "Bill Arithmetic Reconciliation",
    badge: "Implemented (Backend)",
    tone: "verified" as const,
    description:
      "Reconciles explicitly provided energy charges, fixed charges, taxes, adjustments, arrears, and credits against amount payable without double-counting.",
  },
  {
    title: "Tariff Verification",
    badge: "Awaiting Verified Sources",
    tone: "warning" as const,
    description:
      "Versioned tariff schemas are implemented, but no official NEPRA notifications are verified yet. Unverified rates are never guessed.",
  },
  {
    title: "Urdu & English Explanations",
    badge: "Planned",
    tone: "neutral" as const,
    description:
      "Planned bilingual explanations that distinguish confirmed arithmetic mismatches from potential anomalies and unverifiable items.",
  },
  {
    title: "Complaint Preparation",
    badge: "Planned",
    tone: "neutral" as const,
    description:
      "Editable complaint draft and evidence checklist based strictly on confirmed bill facts. Never auto-submits or fabricates ticket IDs.",
  },
];

const TRUST_PRINCIPLES = [
  "Calculations are performed by deterministic code independently of AI explanations.",
  "Uncertain or low-confidence digits require explicit user confirmation before dependent checks run.",
  "Unsupported charges, missing tariffs, and missing line items remain UNVERIFIABLE — never guessed.",
  "A mathematical inconsistency is reported as a possible discrepancy, never automatically labeled as fraud.",
  "Every finding separates verified errors from potential anomalies and unverifiable items.",
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[var(--color-bg-canvas)] text-[var(--color-ink-primary)]">
      <a
        href="#landing-main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-[var(--radius-md)] focus:bg-[var(--color-bg-surface)] focus:px-4 focus:py-2 focus:text-[var(--text-sm)] focus:font-semibold focus:shadow-[var(--shadow-md)]"
      >
        Skip to main content
      </a>

      <PublicHeader />

      <main id="landing-main" tabIndex={-1}>
        {/* 1. Hero Section */}
        <section className="border-b border-[var(--color-border-default)] bg-[var(--color-bg-surface)]">
          <div className="mx-auto grid max-w-[var(--layout-content-max)] gap-10 px-4 py-12 sm:px-6 sm:py-16 lg:grid-cols-12 lg:items-center lg:px-8 lg:py-20">
            <div className="space-y-6 lg:col-span-7">
              <Badge tone="neutral">
                Independent Consumer Bill Auditor — UI Preview
              </Badge>
              <h1 className="text-[var(--text-3xl)] font-bold tracking-tight text-[var(--color-ink-primary)] sm:text-4xl">
                Check your electricity bill with transparent, deterministic math.
              </h1>
              <p className="max-w-2xl text-[var(--text-base)] leading-relaxed text-[var(--color-ink-secondary)]">
                Electricity bills combine meter readings, multipliers, taxes,
                and adjustments that are difficult to verify by hand. This
                auditor helps consumers:
              </p>
              <ul className="space-y-2 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                <li className="flex items-start gap-2.5">
                  <Icon
                    name="check-circle"
                    size={16}
                    className="mt-0.5 shrink-0 text-[var(--color-verified-fg)]"
                  />
                  <span>Understand electricity bills and line-item structure</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Icon
                    name="check-circle"
                    size={16}
                    className="mt-0.5 shrink-0 text-[var(--color-verified-fg)]"
                  />
                  <span>Check meter readings and billed units independently</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Icon
                    name="check-circle"
                    size={16}
                    className="mt-0.5 shrink-0 text-[var(--color-verified-fg)]"
                  />
                  <span>Identify mathematical inconsistencies in provided totals</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Icon
                    name="check-circle"
                    size={16}
                    className="mt-0.5 shrink-0 text-[var(--color-verified-fg)]"
                  />
                  <span>
                    See clearly which items can and cannot be independently verified
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Icon
                    name="check-circle"
                    size={16}
                    className="mt-0.5 shrink-0 text-[var(--color-verified-fg)]"
                  />
                  <span>Prepare evidence-backed complaint drafts and checklists</span>
                </li>
              </ul>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <Link href="/dashboard">
                  <Button variant="primary" size="lg">
                    <span>Open Auditor Dashboard</span>
                    <Icon name="arrow-right" size={16} />
                  </Button>
                </Link>
                <a href="#how-it-works">
                  <Button variant="secondary" size="lg">
                    How It Works
                  </Button>
                </a>
              </div>

              <p className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Note: An audit checks available arithmetic and confirmed inputs;
                it cannot guarantee that every billing issue will be detected or
                result in savings.
              </p>
            </div>

            {/* Custom structural verification diagram (no fake metrics) */}
            <div className="lg:col-span-5">
              <Card
                subtle
                aria-label="Deterministic bill verification flow diagram"
                className="space-y-4"
              >
                <div className="flex items-center justify-between border-b border-[var(--color-border-default)] pb-3">
                  <span className="text-[var(--text-xs)] font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                    Verification Pipeline
                  </span>
                  <Badge tone="verified">Deterministic Core</Badge>
                </div>

                <div className="space-y-3">
                  <div className="rounded-[var(--radius-md)] border border-[var(--color-border-default)] bg-[var(--color-bg-surface)] p-3.5">
                    <p className="text-[var(--text-xs)] font-medium text-[var(--color-ink-muted)]">
                      1. Confirmed Inputs
                    </p>
                    <p className="mt-1 font-mono-tabular text-[var(--text-sm)] text-[var(--color-ink-primary)]">
                      (Current − Previous) × Multiplier
                    </p>
                  </div>

                  <div className="flex justify-center text-[var(--color-ink-muted)]" aria-hidden="true">
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                      <path
                        d="M8 2v10m0 0-3.5-3.5M8 12l3.5-3.5"
                        stroke="currentColor"
                        strokeWidth="1.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  </div>

                  <div className="rounded-[var(--radius-md)] border border-[var(--color-border-default)] bg-[var(--color-bg-surface)] p-3.5">
                    <p className="text-[var(--text-xs)] font-medium text-[var(--color-ink-muted)]">
                      2. Component Reconciliation
                    </p>
                    <p className="mt-1 font-mono-tabular text-[var(--text-sm)] text-[var(--color-ink-primary)]">
                      Sum(Provided Charges) vs Amount Payable
                    </p>
                  </div>

                  <div className="flex justify-center text-[var(--color-ink-muted)]" aria-hidden="true">
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                      <path
                        d="M8 2v10m0 0-3.5-3.5M8 12l3.5-3.5"
                        stroke="currentColor"
                        strokeWidth="1.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  </div>

                  <div className="rounded-[var(--radius-md)] border border-[var(--color-border-default)] bg-[var(--color-bg-surface)] p-3.5">
                    <p className="text-[var(--text-xs)] font-medium text-[var(--color-ink-muted)]">
                      3. Explicit Outcome States
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <Badge tone="verified">PASS</Badge>
                      <Badge tone="warning">NEEDS_CONFIRMATION</Badge>
                      <Badge tone="neutral">UNVERIFIABLE</Badge>
                      <Badge tone="error">MISMATCH</Badge>
                    </div>
                  </div>
                </div>
              </Card>
            </div>
          </div>
        </section>

        {/* 2. How It Works */}
        <section
          id="how-it-works"
          className="mx-auto max-w-[var(--layout-content-max)] px-4 py-14 sm:px-6 lg:px-8"
        >
          <SectionHeader
            title="How It Works"
            description="The end-to-end audit workflow, with each stage labeled by its current implementation status."
          />
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {WORKFLOW_STEPS.map((item) => (
              <Card key={item.step} className="flex flex-col justify-between gap-3">
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-tabular text-[var(--text-xs)] font-semibold text-[var(--color-ink-muted)]">
                      STEP {item.step}
                    </span>
                    <Badge tone={item.tone}>{item.status}</Badge>
                  </div>
                  <h3 className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                    {item.title}
                  </h3>
                  <p className="text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                    {item.detail}
                  </p>
                </div>
              </Card>
            ))}
          </div>
        </section>

        {/* 3. Product Capabilities */}
        <section
          id="capabilities"
          className="border-y border-[var(--color-border-default)] bg-[var(--color-bg-surface)]"
        >
          <div className="mx-auto max-w-[var(--layout-content-max)] px-4 py-14 sm:px-6 lg:px-8">
            <SectionHeader
              title="Product Capabilities"
              description="Clear separation between implemented deterministic backend checks and upcoming modules."
            />
            <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {CAPABILITIES.map((cap) => (
                <Card key={cap.title} subtle className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                      {cap.title}
                    </h3>
                    <Badge tone={cap.tone}>{cap.badge}</Badge>
                  </div>
                  <p className="text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                    {cap.description}
                  </p>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* 4. Audit Status Visual Language */}
        <section className="mx-auto max-w-[var(--layout-content-max)] px-4 py-14 sm:px-6 lg:px-8">
          <SectionHeader
            title="Audit Status Language"
            description="Every check result explains what was verified and what remains uncertain."
          />
          <div className="mt-6">
            <AuditStatusGuide />
          </div>
        </section>

        {/* 5. Trust & Transparency */}
        <section
          id="trust"
          className="border-y border-[var(--color-border-default)] bg-[var(--color-bg-surface)]"
        >
          <div className="mx-auto max-w-[var(--layout-content-max)] px-4 py-14 sm:px-6 lg:px-8">
            <SectionHeader
              title="Trust & Transparency Principles"
              description="Built to prevent silent guessing, fabricated tariff rules, and overstated conclusions."
            />
            <div className="mt-6 grid gap-6 lg:grid-cols-12">
              <Card className="lg:col-span-7">
                <ul className="space-y-3">
                  {TRUST_PRINCIPLES.map((principle) => (
                    <li
                      key={principle}
                      className="flex items-start gap-3 text-[var(--text-sm)] text-[var(--color-ink-secondary)]"
                    >
                      <Icon
                        name="shield-check"
                        size={18}
                        className="mt-0.5 shrink-0 text-[var(--color-accent-primary)]"
                      />
                      <span>{principle}</span>
                    </li>
                  ))}
                </ul>
              </Card>
              <div className="space-y-4 lg:col-span-5">
                <Alert tone="warning" title="No Automatic Fraud Claims">
                  A discrepancy between billed units and meter readings or
                  between line items and totals is reported factually as a
                  mathematical inconsistency for review—never as proof of
                  utility fraud.
                </Alert>
                <Alert tone="neutral" title="Evidence-First Tariff Policy">
                  Tariff slab and tax rules are only applied when backed by an
                  official, effective-dated notification in the versioned tariff
                  register.
                </Alert>
              </div>
            </div>
          </div>
        </section>

        {/* 6. Supported Scope */}
        <section
          id="scope"
          className="mx-auto max-w-[var(--layout-content-max)] px-4 py-14 sm:px-6 lg:px-8"
        >
          <SectionHeader
            title="Supported Scope"
            description="Current coverage reflects verified documentation in docs/supported-scope.md and docs/bill-formats.md."
          />
          <div className="mt-6 grid gap-4 sm:grid-cols-3">
            <Card>
              <StatusIndicator tone="warning" label="Being Validated" />
              <h3 className="mt-2 text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                Utilities &amp; Providers
              </h3>
              <p className="mt-1 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                Pakistani state-owned DISCOs share a unified PITC bill layout,
                but the pilot provider is TBD pending authorized sample bills.
              </p>
            </Card>

            <Card>
              <StatusIndicator tone="warning" label="Pending Samples" />
              <h3 className="mt-2 text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                Bill Formats
              </h3>
              <p className="mt-1 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                Standard single-phase domestic and TOU/three-phase candidates
                are documented, but not yet verified with redacted bill samples.
              </p>
            </Card>

            <Card>
              <StatusIndicator tone="neutral" label="Unverified" />
              <h3 className="mt-2 text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                Tariff &amp; Tax Rules
              </h3>
              <p className="mt-1 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
                NEPRA determinations and S.R.O. notifications are catalogued as
                UNVERIFIED until official documents are directly inspected.
              </p>
            </Card>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}

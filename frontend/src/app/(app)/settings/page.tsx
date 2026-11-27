"use client";

import React, { useState } from "react";
import {
  Alert,
  Badge,
  Card,
  Label,
  PageHeader,
  SectionHeader,
  Select,
  StatusIndicator,
} from "@/components/ui";

export default function SettingsPage() {
  const [language, setLanguage] = useState("en");

  return (
    <div className="space-y-8">
      <PageHeader
        title="Settings"
        description="Display preferences and scope information for the Electricity Bill Auditor."
        badge={<Badge tone="neutral">Local Preview</Badge>}
      />

      <Alert tone="neutral" title="No account required in this shell">
        Authentication and user profile management are not implemented in this
        module. Preferences shown below apply only to this preview view and are
        not saved to a backend.
      </Alert>

      <section className="space-y-4">
        <SectionHeader
          title="Explanation Language Preference"
          description="Select the preferred language for future bilingual (English / Urdu) audit findings."
        />
        <Card className="max-w-xl space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="preferred-language">Preferred explanation language</Label>
            <Select
              id="preferred-language"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              options={[
                { value: "en", label: "English (Default)" },
                { value: "ur", label: "Urdu — اردو (Planned)" },
              ]}
            />
          </div>
          <p className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
            Selected preview value: <span className="font-mono-tabular">{language}</span>.
            Original extracted bill values are always preserved alongside
            localized explanations.
          </p>
        </Card>
      </section>

      <section className="space-y-4">
        <SectionHeader
          title="Privacy &amp; Data Handling Commitments"
          description="Baseline rules defined in SPEC.md."
        />
        <Card className="max-w-xl space-y-3">
          <StatusIndicator
            tone="verified"
            label="Secrets and API credentials remain server-side"
          />
          <p className="text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
            Uploaded bills will be stored privately with ownership checks, and
            personal identifiers (such as reference numbers, CNICs, and
            addresses) are excluded from diagnostic logs.
          </p>
        </Card>
      </section>
    </div>
  );
}

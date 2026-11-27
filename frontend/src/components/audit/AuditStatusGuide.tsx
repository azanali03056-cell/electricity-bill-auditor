import React from "react";
import { Badge, Card, StatusIndicator } from "@/components/ui";
import type { SemanticTone } from "@/lib/design-tokens";

export interface AuditStatusDefinition {
  id: string;
  label: string;
  badgeText: string;
  tone: SemanticTone;
  meaning: string;
  userGuidance: string;
}

export const AUDIT_STATUS_DEFINITIONS: AuditStatusDefinition[] = [
  {
    id: "verified",
    label: "Verified",
    badgeText: "PASS / MATCH",
    tone: "verified",
    meaning:
      "The calculation or line-item check reconciled exactly (or within documented rounding tolerance) using confirmed inputs.",
    userGuidance: "No arithmetic discrepancy was found for this check.",
  },
  {
    id: "potential-anomaly",
    label: "Potential anomaly",
    badgeText: "REVIEW",
    tone: "warning",
    meaning:
      "A pattern or difference merits closer review, but does not establish a confirmed billing error or its cause.",
    userGuidance:
      "Inspect the supporting bill figures before treating this as a dispute item.",
  },
  {
    id: "requires-confirmation",
    label: "Requires confirmation",
    badgeText: "NEEDS_CONFIRMATION",
    tone: "warning",
    meaning:
      "A material extracted value is ambiguous or low-confidence. Dependent calculations are paused.",
    userGuidance:
      "Confirm or correct the highlighted reading, multiplier, or amount first.",
  },
  {
    id: "unable-to-verify",
    label: "Unable to verify",
    badgeText: "UNVERIFIABLE",
    tone: "neutral",
    meaning:
      "Required official tariff rules, supporting bill fields, or meter documentation are unavailable or out of scope.",
    userGuidance:
      "The system does not guess missing rates or unsupported calculations.",
  },
  {
    id: "incomplete-audit",
    label: "Incomplete audit",
    badgeText: "INCOMPLETE",
    tone: "neutral",
    meaning:
      "One or more required inputs or bill components are missing, preventing a full reconciliation.",
    userGuidance:
      "Missing components are never assumed to be zero unless explicitly confirmed.",
  },
  {
    id: "invalid-data",
    label: "Invalid data",
    badgeText: "INVALID",
    tone: "error",
    meaning:
      "Provided values violate physical or logical rules (such as negative readings or out-of-order billing dates).",
    userGuidance:
      "Correct the invalid input values before relying on reconciliation results.",
  },
];

export function AuditStatusGuide() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {AUDIT_STATUS_DEFINITIONS.map((item) => (
        <Card key={item.id} className="flex flex-col justify-between gap-3">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <StatusIndicator tone={item.tone} label={item.label} />
              <Badge tone={item.tone}>{item.badgeText}</Badge>
            </div>
            <p className="text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
              {item.meaning}
            </p>
          </div>
          <p className="border-t border-[var(--color-border-subtle)] pt-2.5 text-[var(--text-xs)] text-[var(--color-ink-muted)]">
            {item.userGuidance}
          </p>
        </Card>
      ))}
    </div>
  );
}

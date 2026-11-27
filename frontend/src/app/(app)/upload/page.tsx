import Link from "next/link";
import { BillUploadPanel } from "@/components/upload/BillUploadPanel";
import {
  Badge,
  Button,
  Card,
  PageHeader,
  SectionHeader,
  StatusIndicator,
} from "@/components/ui";

export default function UploadBillPage() {
  return (
    <div className="space-y-8">
      <PageHeader
        title="Upload Electricity Bill"
        description="Upload, extract, review, and confirm bill data for deterministic auditing."
        badge={<Badge tone="verified">Secure Upload Active</Badge>}
        actions={
          <Link href="/dashboard">
            <Button variant="secondary">Back to Dashboard</Button>
          </Link>
        }
      />

      <BillUploadPanel />

      <section className="space-y-4">
        <SectionHeader
          title="Bill Layout Verification Status"
          description="Layout-specific extraction support is governed by docs/bill-formats.md."
        />
        <Card className="space-y-3">
          <StatusIndicator
            tone="warning"
            label="No bill layouts verified for automated extraction yet"
          />
          <p className="text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
            Pakistani state-owned DISCOs share a unified PITC layout, with
            standard single-phase domestic and TOU/three-phase candidates
            documented. Automated parsing remains pending authorized sample
            verification.
          </p>
        </Card>
      </section>
    </div>
  );
}

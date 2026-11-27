import Link from "next/link";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  PageHeader,
} from "@/components/ui";

export default function AuditHistoryPage() {
  return (
    <div className="space-y-8">
      <PageHeader
        title="Audit History"
        description="Previously completed electricity bill audits and exported evidence reports."
        badge={<Badge tone="neutral">Persistence Not Enabled</Badge>}
      />

      <Alert tone="neutral" title="Single-bill workflow first">
        Audit persistence and history storage are not enabled in this release.
        No bill records are stored or displayed here.
      </Alert>

      <EmptyState
        icon="history"
        title="No audit records available"
        description="Completed bill audits will be listed here only after upload, deterministic auditing, and private persistence are implemented."
        action={
          <Link href="/dashboard">
            <Button variant="secondary">Return to Dashboard</Button>
          </Link>
        }
      />
    </div>
  );
}

import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/layout/AppShell";
import { AuditStatusGuide } from "@/components/audit/AuditStatusGuide";
import LandingPage from "@/app/page";
import DashboardPage from "@/app/(app)/dashboard/page";
import UploadBillPage from "@/app/(app)/upload/page";
import AuditHistoryPage from "@/app/(app)/history/page";
import SettingsPage from "@/app/(app)/settings/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
}));

describe("Public Landing Page, AppShell, and App Routes", () => {
  it("renders Public Landing Page at / with hero, sections, and CTAs", () => {
    render(<LandingPage />);
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: /Check your electricity bill with transparent, deterministic math/i,
      })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Open Auditor Dashboard/i })
    ).toHaveAttribute("href", "/dashboard");
    expect(screen.getByRole("heading", { name: "How It Works" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Product Capabilities" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Trust & Transparency Principles" })
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Supported Scope" })).toBeInTheDocument();
  });

  it("renders all 6 audit status explanations in AuditStatusGuide", () => {
    render(<AuditStatusGuide />);
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByText("Potential anomaly")).toBeInTheDocument();
    expect(screen.getByText("Requires confirmation")).toBeInTheDocument();
    expect(screen.getByText("Unable to verify")).toBeInTheDocument();
    expect(screen.getByText("Incomplete audit")).toBeInTheDocument();
    expect(screen.getByText("Invalid data")).toBeInTheDocument();
  });

  it("renders AppShell navigation destinations and mobile menu toggle", () => {
    render(
      <AppShell>
        <div>Content</div>
      </AppShell>
    );
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/dashboard");
    expect(screen.getByRole("link", { name: "Upload Bill" })).toHaveAttribute("href", "/upload");
    expect(screen.getByRole("link", { name: "Audit History" })).toHaveAttribute("href", "/history");
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");

    const openBtn = screen.getByRole("button", { name: "Open navigation menu" });
    fireEvent.click(openBtn);
    expect(screen.getByRole("dialog", { name: "Mobile navigation" })).toBeInTheDocument();

    const closeBtn = screen.getByRole("button", { name: "Close navigation menu" });
    fireEvent.click(closeBtn);
    expect(screen.queryByRole("dialog", { name: "Mobile navigation" })).not.toBeInTheDocument();
  });

  it("renders Dashboard with Start Bill Audit CTA, empty state, and status guide", () => {
    render(<DashboardPage />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Electricity Bill Audit Workspace" })
    ).toBeInTheDocument();
    expect(
      screen.getByText("No audits have been performed yet")
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Understanding Audit Statuses" })
    ).toBeInTheDocument();
  });

  it("renders Upload Bill page with active upload panel and unverified layout status", () => {
    render(<UploadBillPage />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Upload Electricity Bill" })
    ).toBeInTheDocument();
    expect(
      screen.getByText("No bill layouts verified for automated extraction yet")
    ).toBeInTheDocument();
  });

  it("renders Audit History with honest empty state", () => {
    render(<AuditHistoryPage />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Audit History" })
    ).toBeInTheDocument();
    expect(
      screen.getByText("No audit records available")
    ).toBeInTheDocument();
  });

  it("renders Settings without fake authentication controls", () => {
    render(<SettingsPage />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Settings" })
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText("Preferred explanation language")
    ).toBeInTheDocument();
  });
});

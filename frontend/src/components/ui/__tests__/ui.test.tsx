import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  ErrorState,
  IconButton,
  Input,
  Label,
  LoadingState,
  PageHeader,
  Select,
  StatusIndicator,
} from "@/components/ui";

describe("UI Components", () => {
  it("renders Button variants and handles clicks", () => {
    const onClick = vi.fn();
    render(
      <Button variant="primary" onClick={onClick}>
        Audit Bill
      </Button>
    );
    const btn = screen.getByRole("button", { name: "Audit Bill" });
    fireEvent.click(btn);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("renders IconButton with accessible label", () => {
    render(<IconButton icon="menu" label="Open navigation menu" />);
    expect(
      screen.getByRole("button", { name: "Open navigation menu" })
    ).toBeInTheDocument();
  });

  it("renders Badge and StatusIndicator", () => {
    render(
      <div>
        <Badge tone="verified">Verified</Badge>
        <StatusIndicator tone="warning" label="Pending Confirmation" />
      </div>
    );
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByText("Pending Confirmation")).toBeInTheDocument();
  });

  it("renders Label, Input, and Select with accessible associations", () => {
    render(
      <div>
        <Label htmlFor="ref-num" required>
          Reference Number
        </Label>
        <Input id="ref-num" hasError placeholder="00123456789012" />
        <Select
          aria-label="Category"
          options={[{ value: "a1", label: "Domestic (A-1)" }]}
        />
      </div>
    );
    const input = screen.getByLabelText(/Reference Number/);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("combobox", { name: "Category" })).toBeInTheDocument();
  });

  it("renders Alert with appropriate ARIA role", () => {
    render(
      <Alert tone="error" title="Mismatch Detected">
        Readings do not match billed units.
      </Alert>
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Mismatch Detected");
  });

  it("renders LoadingState and ErrorState", () => {
    render(
      <div>
        <LoadingState label="Validating bill…" />
        <ErrorState message="File could not be parsed." />
      </div>
    );
    expect(screen.getByRole("status")).toHaveTextContent("Validating bill…");
    expect(screen.getByRole("alert")).toHaveTextContent("File could not be parsed.");
  });

  it("renders PageHeader and EmptyState", () => {
    render(
      <div>
        <PageHeader title="Audit Dashboard" description="Overview" />
        <EmptyState
          title="No audits yet"
          description="Upload a bill to begin."
        />
      </div>
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "Audit Dashboard" })
    ).toBeInTheDocument();
    expect(screen.getByText("No audits yet")).toBeInTheDocument();
  });
});

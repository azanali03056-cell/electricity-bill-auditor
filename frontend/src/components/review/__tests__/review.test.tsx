import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BillReviewPanel } from "@/components/review/BillReviewPanel";
import * as reviewClient from "@/lib/review-client";
import type { BillReviewResponse, ReviewFieldView } from "@/lib/review-client";

const PROVIDER_FIELD: ReviewFieldView = {
  field_name: "provider",
  field_label: "Electricity Provider / DISCO",
  original_extracted_value: "FESCO",
  original_raw_text: "FESCO",
  normalized_extracted_value: "FESCO",
  extraction_confidence: 0.92,
  evidence_snippet: "Header: FESCO",
  page_number: 1,
  extraction_status: "EXTRACTED",
  current_value: "FESCO",
  review_state: "NOT_REVIEWED",
  correction_occurred: false,
  correction_reason: null,
  correction_timestamp: null,
};

const UNITS_FIELD: ReviewFieldView = {
  field_name: "meter_readings.units_billed",
  field_label: "Units Billed",
  original_extracted_value: "428",
  original_raw_text: "428",
  normalized_extracted_value: "428",
  extraction_confidence: 0.55,
  evidence_snippet: "Units: 428",
  page_number: 1,
  extraction_status: "EXTRACTED",
  current_value: "428",
  review_state: "NEEDS_CONFIRMATION",
  correction_occurred: false,
  correction_reason: null,
  correction_timestamp: null,
};

function makeReviewResponse(
  overrides: Partial<BillReviewResponse> = {}
): BillReviewResponse {
  return {
    upload_id: "upl_review123",
    overall_status: "IN_PROGRESS",
    version: 1,
    created_at: "2026-11-26T16:00:00Z",
    updated_at: "2026-11-26T16:00:00Z",
    extraction_status: "REQUIRES_REVIEW",
    provider_metadata: {},
    limitations: [],
    corrections_history: [],
    review_fields: {
      provider: { ...PROVIDER_FIELD },
      "meter_readings.units_billed": { ...UNITS_FIELD },
    },
    ...overrides,
  };
}

describe("BillReviewPanel", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("loads and renders extracted fields grouped by section", async () => {
    vi.spyOn(reviewClient, "getReview").mockResolvedValue(makeReviewResponse());

    render(
      <BillReviewPanel uploadId="upl_review123" uploadToken="tok_secret" />
    );

    await waitFor(() => {
      expect(screen.getByText("Consumer Bill Review")).toBeInTheDocument();
    });
    expect(screen.getByText("Identity & Provider")).toBeInTheDocument();
    expect(screen.getByText("Meter Readings")).toBeInTheDocument();
    expect(screen.getByText("Electricity Provider / DISCO")).toBeInTheDocument();
    expect(screen.getByText("FESCO")).toBeInTheDocument();
    expect(screen.getByText("Units Billed")).toBeInTheDocument();
  });

  it("confirms a field and reloads updated review state", async () => {
    const getSpy = vi
      .spyOn(reviewClient, "getReview")
      .mockResolvedValueOnce(makeReviewResponse())
      .mockResolvedValueOnce(
        makeReviewResponse({
          version: 2,
          review_fields: {
            provider: { ...PROVIDER_FIELD, review_state: "CONFIRMED" },
            "meter_readings.units_billed": { ...UNITS_FIELD },
          },
        })
      );
    const patchSpy = vi
      .spyOn(reviewClient, "updateReviewFields")
      .mockResolvedValue({
        upload_id: "upl_review123",
        version: 2,
        overall_status: "IN_PROGRESS",
        message: "Review fields updated successfully.",
      });

    render(
      <BillReviewPanel uploadId="upl_review123" uploadToken="tok_secret" />
    );

    await waitFor(() => {
      expect(screen.getByText("Electricity Provider / DISCO")).toBeInTheDocument();
    });

    const confirmButtons = screen.getAllByRole("button", { name: /^Confirm$/i });
    fireEvent.click(confirmButtons[0]!);

    await waitFor(() => {
      expect(patchSpy).toHaveBeenCalledWith(
        "upl_review123",
        "tok_secret",
        [{ field_name: "provider", action: "confirm" }],
        1
      );
      expect(getSpy).toHaveBeenCalledTimes(2);
    });
  });

  it("allows correcting a field while preserving original extraction", async () => {
    vi.spyOn(reviewClient, "getReview")
      .mockResolvedValueOnce(makeReviewResponse())
      .mockResolvedValueOnce(
        makeReviewResponse({
          version: 2,
          review_fields: {
            provider: {
              ...PROVIDER_FIELD,
              current_value: "LESCO",
              review_state: "CORRECTED",
              correction_occurred: true,
              correction_reason: "Printed LESCO",
            },
            "meter_readings.units_billed": { ...UNITS_FIELD },
          },
        })
      );
    const patchSpy = vi
      .spyOn(reviewClient, "updateReviewFields")
      .mockResolvedValue({
        upload_id: "upl_review123",
        version: 2,
        overall_status: "IN_PROGRESS",
        message: "Updated",
      });

    render(
      <BillReviewPanel uploadId="upl_review123" uploadToken="tok_secret" />
    );

    await waitFor(() => {
      expect(screen.getByText("Electricity Provider / DISCO")).toBeInTheDocument();
    });

    const correctButtons = screen.getAllByRole("button", { name: /^Correct$/i });
    fireEvent.click(correctButtons[0]!);

    fireEvent.change(screen.getByPlaceholderText("Corrected value"), {
      target: { value: "LESCO" },
    });
    fireEvent.change(
      screen.getByPlaceholderText("Reason for correction (optional)"),
      { target: { value: "Printed LESCO" } }
    );
    fireEvent.click(screen.getByRole("button", { name: /Apply Correction/i }));

    await waitFor(() => {
      expect(patchSpy).toHaveBeenCalledWith(
        "upl_review123",
        "tok_secret",
        [
          {
            field_name: "provider",
            action: "correct",
            new_value: "LESCO",
            reason: "Printed LESCO",
          },
        ],
        1
      );
    });

    await waitFor(() => {
      expect(screen.getByText("CORRECTED")).toBeInTheDocument();
      expect(screen.getByText("LESCO")).toBeInTheDocument();
      expect(screen.getByText("FESCO")).toBeInTheDocument();
    });
  });

  it("confirms the full review when READY_FOR_AUDIT", async () => {
    const readyReview = makeReviewResponse({
      overall_status: "READY_FOR_AUDIT",
      review_fields: {
        provider: { ...PROVIDER_FIELD, review_state: "CONFIRMED" },
        "meter_readings.units_billed": {
          ...UNITS_FIELD,
          review_state: "CONFIRMED",
        },
      },
    });
    vi.spyOn(reviewClient, "getReview").mockResolvedValue(readyReview);
    const confirmSpy = vi
      .spyOn(reviewClient, "confirmReview")
      .mockResolvedValue({
        upload_id: "upl_review123",
        fields_confirmed_as_extracted: ["provider", "meter_readings.units_billed"],
        fields_corrected: [],
        corrections_applied: 0,
      });

    render(
      <BillReviewPanel uploadId="upl_review123" uploadToken="tok_secret" />
    );

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Confirm & Proceed to Audit/i })
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Confirm & Proceed to Audit/i })
    );

    await waitFor(() => {
      expect(confirmSpy).toHaveBeenCalledWith("upl_review123", "tok_secret");
      expect(screen.getByText("Audit Handoff")).toBeInTheDocument();
    });
  });
});

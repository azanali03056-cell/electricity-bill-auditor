import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { BillUploadPanel } from "@/components/upload/BillUploadPanel";
import * as extractionClient from "@/lib/extraction-client";
import * as uploadClient from "@/lib/upload-client";

function makeFile(name: string, bytes: Uint8Array, type: string): File {
  const copy = new Uint8Array(bytes);
  const file = new File([copy.buffer], name, { type });
  if (typeof file.arrayBuffer !== "function") {
    Object.defineProperty(file, "arrayBuffer", {
      value: async () => copy.buffer,
    });
  }
  return file;
}

const VALID_PDF_BYTES = new TextEncoder().encode("%PDF-1.4\n1 0 obj\n%%EOF");

describe("BillUploadPanel", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("displays supported format and size guidance initially", () => {
    render(<BillUploadPanel />);
    expect(screen.getAllByText("Selecting file").length).toBeGreaterThan(0);
    expect(screen.getByText("Formats: PDF, JPEG, PNG, WebP")).toBeInTheDocument();
    expect(screen.getByText(/Max size: 10 MB/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload Bill/i })).toBeDisabled();
  });

  it("rejects unsupported file types locally", async () => {
    render(<BillUploadPanel />);
    const input = screen.getByLabelText("Electricity bill file input");
    const svgFile = makeFile("bad.svg", new TextEncoder().encode("<svg/>"), "image/svg+xml");

    fireEvent.change(input, { target: { files: [svgFile] } });

    await waitFor(() => {
      expect(screen.getAllByText("Unsupported file type").length).toBeGreaterThan(0);
    });
    expect(screen.getByRole("button", { name: /Upload Bill/i })).toBeDisabled();
  });

  it("rejects empty files locally", async () => {
    render(<BillUploadPanel />);
    const input = screen.getByLabelText("Electricity bill file input");
    const emptyPdf = makeFile("empty.pdf", new Uint8Array([]), "application/pdf");

    fireEvent.change(input, { target: { files: [emptyPdf] } });

    await waitFor(() => {
      expect(screen.getAllByText("Invalid document").length).toBeGreaterThan(0);
    });
  });

  it("validates a valid PDF and completes upload confirmation", async () => {
    vi.spyOn(uploadClient, "uploadBillFile").mockResolvedValue({
      upload_id: "upl_mock1234",
      display_filename: "sample.pdf",
      detected_type: "PDF",
      mime_type: "application/pdf",
      file_size_bytes: VALID_PDF_BYTES.length,
      uploaded_at: "2026-11-26T16:00:00Z",
      expires_at: "2026-11-27T16:00:00Z",
      status: "ACCEPTED",
      upload_token: "secret-cap-token",
      validation_notes: ["PDF header and EOF marker verified."],
      processing_note: "Document accepted and stored privately for future processing.",
    });

    render(<BillUploadPanel />);
    const input = screen.getByLabelText("Electricity bill file input");
    const pdfFile = makeFile("sample.pdf", VALID_PDF_BYTES, "application/pdf");

    fireEvent.change(input, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(screen.getAllByText("Ready to upload").length).toBeGreaterThan(0);
    });

    const uploadBtn = screen.getByRole("button", { name: /Upload Bill/i });
    expect(uploadBtn).toBeEnabled();
    fireEvent.click(uploadBtn);

    await waitFor(() => {
      expect(screen.getByText("Upload Confirmation")).toBeInTheDocument();
      expect(screen.getByText("upl_mock1234")).toBeInTheDocument();
    });
  });

  it("shows Upload failed and allows retry after recoverable failure", async () => {
    const spy = vi
      .spyOn(uploadClient, "uploadBillFile")
      .mockRejectedValueOnce({
        code: "NETWORK_ERROR",
        message: "Network error interrupted the upload.",
      })
      .mockResolvedValueOnce({
        upload_id: "upl_retry_ok",
        display_filename: "sample.pdf",
        detected_type: "PDF",
        mime_type: "application/pdf",
        file_size_bytes: VALID_PDF_BYTES.length,
        uploaded_at: "2026-11-26T16:00:00Z",
        expires_at: "2026-11-27T16:00:00Z",
        status: "ACCEPTED",
        upload_token: "retry-token",
        validation_notes: [],
        processing_note: "Accepted after retry.",
      });

    render(<BillUploadPanel />);
    const input = screen.getByLabelText("Electricity bill file input");
    const pdfFile = makeFile("sample.pdf", VALID_PDF_BYTES, "application/pdf");
    fireEvent.change(input, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Upload Bill/i })).toBeEnabled();
    });

    fireEvent.click(screen.getByRole("button", { name: /Upload Bill/i }));

    await waitFor(() => {
      expect(screen.getAllByText("Upload failed").length).toBeGreaterThan(0);
      expect(screen.getByRole("button", { name: /Retry Upload/i })).toBeEnabled();
    });

    fireEvent.click(screen.getByRole("button", { name: /Retry Upload/i }));

    await waitFor(() => {
      expect(screen.getByText("upl_retry_ok")).toBeInTheDocument();
    });
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("displays Gemini processing disclosure and extracted review fields", async () => {
    vi.spyOn(uploadClient, "uploadBillFile").mockResolvedValue({
      upload_id: "upl_ext_1",
      display_filename: "sample.pdf",
      detected_type: "PDF",
      mime_type: "application/pdf",
      file_size_bytes: VALID_PDF_BYTES.length,
      uploaded_at: "2026-11-26T16:00:00Z",
      expires_at: "2026-11-27T16:00:00Z",
      status: "ACCEPTED",
      upload_token: "cap-token-1",
      validation_notes: [],
      processing_note: "Accepted.",
    });

    vi.spyOn(extractionClient, "extractBillFields").mockResolvedValue({
      upload_id: "upl_ext_1",
      extraction_status: "REQUIRES_REVIEW",
      fields: [
        {
          field_name: "reference_number",
          raw_text: "00123456789012",
          normalized_value: "00123456789012",
          status: "EXTRACTED",
          confidence_score: 0.99,
          evidence_snippet: "REF NO: 00123456789012",
          page_number: 1,
          ambiguity_reason: null,
          requires_user_confirmation: false,
        },
      ],
      missing_fields: ["amounts.arrears"],
      ambiguous_fields: [],
      unreadable_fields: [],
      fields_requiring_review: [],
      provider_metadata: {
        provider: "google-genai-vertexai",
        model_id: "gemini-2.5-flash",
        confidence_disclaimer:
          "Confidence scores are model-assessed signals, not calibrated accuracy.",
      },
      limitations: ["Extraction is not an audit."],
    });

    render(<BillUploadPanel />);
    const input = screen.getByLabelText("Electricity bill file input");
    fireEvent.change(input, {
      target: { files: [makeFile("sample.pdf", VALID_PDF_BYTES, "application/pdf")] },
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Upload Bill/i })).toBeEnabled();
    });
    fireEvent.click(screen.getByRole("button", { name: /Upload Bill/i }));

    await waitFor(() => {
      expect(
        screen.getByText("External Model Processing Disclosure")
      ).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Extract Bill Fields/i })
      ).toBeEnabled();
    });

    fireEvent.click(screen.getByRole("button", { name: /Extract Bill Fields/i }));

    await waitFor(() => {
      expect(screen.getByText("Extracted Fields Review")).toBeInTheDocument();
      expect(screen.getByText("reference_number")).toBeInTheDocument();
      expect(screen.getAllByText("00123456789012", { exact: false }).length).toBeGreaterThan(0);
    });
  });

  it("shows Service not configured when Gemini is disabled on backend", async () => {
    vi.spyOn(uploadClient, "uploadBillFile").mockResolvedValue({
      upload_id: "upl_ext_2",
      display_filename: "sample.pdf",
      detected_type: "PDF",
      mime_type: "application/pdf",
      file_size_bytes: VALID_PDF_BYTES.length,
      uploaded_at: "2026-11-26T16:00:00Z",
      expires_at: "2026-11-27T16:00:00Z",
      status: "ACCEPTED",
      upload_token: "cap-token-2",
      validation_notes: [],
      processing_note: "Accepted.",
    });

    vi.spyOn(extractionClient, "extractBillFields").mockRejectedValue({
      code: "EXTRACTION_SERVICE_NOT_CONFIGURED",
      message: "Gemini extraction is not configured.",
      statusCode: 503,
    });

    render(<BillUploadPanel />);
    fireEvent.change(screen.getByLabelText("Electricity bill file input"), {
      target: { files: [makeFile("sample.pdf", VALID_PDF_BYTES, "application/pdf")] },
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Upload Bill/i })).toBeEnabled();
    });
    fireEvent.click(screen.getByRole("button", { name: /Upload Bill/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Extract Bill Fields/i })
      ).toBeEnabled();
    });
    fireEvent.click(screen.getByRole("button", { name: /Extract Bill Fields/i }));

    await waitFor(() => {
      expect(screen.getAllByText("Service not configured").length).toBeGreaterThan(0);
    });
  });
});

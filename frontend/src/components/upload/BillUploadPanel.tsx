"use client";

import React, { useRef, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Icon,
  StatusIndicator,
} from "@/components/ui";
import { cn } from "@/lib/cn";
import {
  extractBillFields,
  type BillExtractionFailure,
  type BillExtractionSuccess,
} from "@/lib/extraction-client";
import {
  uploadBillFile,
  type BillUploadFailure,
  type BillUploadSuccess,
} from "@/lib/upload-client";
import {
  ACCEPT_ATTRIBUTE,
  MAX_UPLOAD_MB,
  SUPPORTED_FORMAT_LABELS,
  formatFileSize,
  validateSelectedFile,
} from "@/lib/upload-policy";
import { BillReviewPanel } from "@/components/review/BillReviewPanel";

type UploadStage =
  | "Selecting file"
  | "Validating file"
  | "Ready to upload"
  | "Uploading"
  | "Upload successful"
  | "Upload failed"
  | "Unsupported file type"
  | "File too large"
  | "Invalid document";

type ExtractionStage =
  | "Idle"
  | "Ready for extraction"
  | "Submitting document"
  | "Extracting"
  | "Extraction successful"
  | "Extraction requires review"
  | "Extraction failed"
  | "Service not configured";

export function BillUploadPanel() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [stage, setStage] = useState<UploadStage>("Selecting file");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>(
    "Choose a PDF, JPEG, PNG, or WebP electricity bill document to validate."
  );
  const [dragActive, setDragActive] = useState(false);
  const [progressPercent, setProgressPercent] = useState<number | null>(null);
  // Capability token is kept strictly in React memory (never persisted to browser storage).
  const [uploadResult, setUploadResult] = useState<BillUploadSuccess | null>(null);

  const [extractionStage, setExtractionStage] = useState<ExtractionStage>("Idle");
  const [extractionMessage, setExtractionMessage] = useState<string>("");
  const [extractionResult, setExtractionResult] =
    useState<BillExtractionSuccess | null>(null);

  const handleFilePicked = async (file: File | null) => {
    if (!file) return;
    setUploadResult(null);
    setExtractionResult(null);
    setExtractionStage("Idle");
    setExtractionMessage("");
    setProgressPercent(null);
    setSelectedFile(file);
    setStage("Validating file");
    setStatusMessage("Checking file format, size, and document header…");

    const validation = await validateSelectedFile(file);
    setStage(validation.status);
    setStatusMessage(validation.message);
  };

  const handleInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] ?? null;
    void handleFilePicked(file);
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0] ?? null;
    void handleFilePicked(file);
  };

  const handleRemoveFile = () => {
    setSelectedFile(null);
    setUploadResult(null);
    setExtractionResult(null);
    setExtractionStage("Idle");
    setExtractionMessage("");
    setProgressPercent(null);
    setStage("Selecting file");
    setStatusMessage(
      "Choose a PDF, JPEG, PNG, or WebP electricity bill document to validate."
    );
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setStage("Uploading");
    setExtractionResult(null);
    setExtractionStage("Idle");
    setProgressPercent(null);
    setStatusMessage("Uploading document securely to the backend…");

    try {
      const response = await uploadBillFile(selectedFile, (pct) => {
        setProgressPercent(pct);
      });
      setUploadResult(response);
      setStage("Upload successful");
      setStatusMessage(response.processing_note);
      setExtractionStage("Ready for extraction");
      setExtractionMessage(
        "Review the external processing notice below before starting Gemini extraction."
      );
    } catch (err) {
      const failure = err as BillUploadFailure;
      setStage("Upload failed");
      setStatusMessage(
        failure?.message || "Upload failed. Please verify the file and retry."
      );
    }
  };

  const handleExtract = async () => {
    if (!uploadResult) return;
    setExtractionResult(null);
    setExtractionStage("Submitting document");
    setExtractionMessage("Submitting authorized upload to the extraction endpoint…");

    try {
      setExtractionStage("Extracting");
      setExtractionMessage("Extracting visible bill fields via Google Gemini…");
      const result = await extractBillFields(
        uploadResult.upload_id,
        uploadResult.upload_token
      );
      setExtractionResult(result);
      if (result.extraction_status === "EXTRACTION_SUCCESSFUL") {
        setExtractionStage("Extraction successful");
        setExtractionMessage(
          "Bill fields extracted. Note: extraction is not yet a completed bill audit."
        );
      } else {
        setExtractionStage("Extraction requires review");
        setExtractionMessage(
          "Fields extracted, but missing, ambiguous, unreadable, or low-confidence items require your review."
        );
      }
    } catch (err) {
      const failure = err as BillExtractionFailure;
      if (failure?.code === "EXTRACTION_SERVICE_NOT_CONFIGURED") {
        setExtractionStage("Service not configured");
        setExtractionMessage(failure.message);
      } else {
        setExtractionStage("Extraction failed");
        setExtractionMessage(
          failure?.message || "Extraction failed. Please retry."
        );
      }
    }
  };

  const isErrorStage =
    stage === "Upload failed" ||
    stage === "Unsupported file type" ||
    stage === "File too large" ||
    stage === "Invalid document";

  const statusTone =
    stage === "Upload successful"
      ? "verified"
      : isErrorStage
        ? "error"
        : stage === "Ready to upload" || stage === "Uploading"
          ? "warning"
          : "neutral";

  const canUpload =
    selectedFile !== null &&
    (stage === "Ready to upload" || stage === "Upload failed");

  const extractionTone =
    extractionStage === "Extraction successful"
      ? "verified"
      : extractionStage === "Extraction failed"
        ? "error"
        : extractionStage === "Extraction requires review" ||
            extractionStage === "Service not configured" ||
            extractionStage === "Submitting document" ||
            extractionStage === "Extracting"
          ? "warning"
          : "neutral";

  return (
    <div className="space-y-6">
      <Card className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-subtle)] pb-3">
          <StatusIndicator tone={statusTone} label={stage} />
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="neutral">
              Formats: {SUPPORTED_FORMAT_LABELS.join(", ")}
            </Badge>
            <Badge tone="neutral">Max size: {MAX_UPLOAD_MB} MB</Badge>
          </div>
        </div>

        {/* Drag-and-drop & keyboard-accessible file picker */}
        <div
          role="button"
          tabIndex={0}
          aria-label="Select or drop an electricity bill file (PDF, JPEG, PNG, or WebP, max 10 MB)"
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          className={cn(
            "flex flex-col items-center justify-center rounded-[var(--radius-lg)] border-2 border-dashed px-6 py-10 text-center transition-colors cursor-pointer",
            dragActive
              ? "border-[var(--color-accent-primary)] bg-[var(--color-bg-subtle)]"
              : "border-[var(--color-border-strong)] bg-[var(--color-bg-canvas)] hover:bg-[var(--color-bg-subtle)]"
          )}
        >
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPT_ATTRIBUTE}
            onChange={handleInputChange}
            className="sr-only"
            aria-label="Electricity bill file input"
          />
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-[var(--radius-md)] border border-[var(--color-border-default)] bg-[var(--color-bg-surface)] text-[var(--color-ink-primary)]">
            <Icon name="upload" size={20} />
          </div>
          <p className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
            Drop your electricity bill here, or click to browse
          </p>
          <p className="mt-1 text-[var(--text-sm)] text-[var(--color-ink-secondary)]">
            Accepted formats: {SUPPORTED_FORMAT_LABELS.join(", ")} up to{" "}
            {MAX_UPLOAD_MB} MB.
          </p>
        </div>

        {/* Selected file summary */}
        {selectedFile && (
          <div className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-[var(--color-border-default)] bg-[var(--color-bg-subtle)] p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0 space-y-0.5">
              <p className="truncate text-[var(--text-sm)] font-semibold text-[var(--color-ink-primary)]">
                {selectedFile.name}
              </p>
              <p className="font-mono-tabular text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                {formatFileSize(selectedFile.size)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => inputRef.current?.click()}
                disabled={stage === "Uploading"}
              >
                Replace File
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={handleRemoveFile}
                disabled={stage === "Uploading"}
              >
                Remove
              </Button>
            </div>
          </div>
        )}

        {/* Genuine upload progress bar */}
        {stage === "Uploading" && (
          <div className="space-y-1.5" role="status" aria-live="polite">
            <div className="flex items-center justify-between text-[var(--text-xs)] text-[var(--color-ink-secondary)]">
              <span>Uploading document…</span>
              {progressPercent !== null && (
                <span className="font-mono-tabular">{progressPercent}%</span>
              )}
            </div>
            {progressPercent !== null && (
              <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--color-bg-subtle)]">
                <div
                  className="h-full bg-[var(--color-accent-primary)] transition-all"
                  style={{ width: `${progressPercent}%` }}
                />
              </div>
            )}
          </div>
        )}

        <Alert tone={statusTone} title={stage}>
          {statusMessage}
        </Alert>

        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="primary"
            onClick={() => void handleUpload()}
            disabled={!canUpload}
          >
            <Icon name="upload" size={16} />
            <span>{stage === "Upload failed" ? "Retry Upload" : "Upload Bill"}</span>
          </Button>
        </div>
      </Card>

      {/* Upload confirmation + Gemini Extraction Trigger */}
      {uploadResult && (
        <Card className="space-y-5 border-[var(--color-verified-border)]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-subtle)] pb-3">
            <h2 className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
              Upload Confirmation
            </h2>
            <Badge tone="verified">{uploadResult.status}</Badge>
          </div>
          <dl className="grid gap-3 text-[var(--text-sm)] sm:grid-cols-2">
            <div>
              <dt className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Upload ID
              </dt>
              <dd className="font-mono-tabular text-[var(--color-ink-primary)]">
                {uploadResult.upload_id}
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Detected Format &amp; Size
              </dt>
              <dd className="font-mono-tabular text-[var(--color-ink-primary)]">
                {uploadResult.detected_type} ({formatFileSize(uploadResult.file_size_bytes)})
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Safe Display Filename
              </dt>
              <dd className="truncate text-[var(--color-ink-primary)]">
                {uploadResult.display_filename}
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Retention Expiry
              </dt>
              <dd className="font-mono-tabular text-[var(--color-ink-primary)]">
                {new Date(uploadResult.expires_at).toLocaleString()}
              </dd>
            </div>
          </dl>

          <Alert tone="warning" title="External Model Processing Disclosure">
            Starting field extraction sends your uploaded bill document to
            Google&apos;s Gemini service on Google Cloud (Vertex AI) to read
            printed text. Gemini extracts fields only and does not audit your
            bill or determine overcharging.
          </Alert>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <StatusIndicator tone={extractionTone} label={extractionStage} />
            <Button
              variant="primary"
              onClick={() => void handleExtract()}
              disabled={
                extractionStage === "Submitting document" ||
                extractionStage === "Extracting"
              }
            >
              <span>
                {extractionStage === "Extraction failed"
                  ? "Retry Extraction"
                  : "Extract Bill Fields"}
              </span>
              <Icon name="arrow-right" size={16} />
            </Button>
          </div>

          {extractionMessage && (
            <Alert tone={extractionTone} title={extractionStage}>
              {extractionMessage}
            </Alert>
          )}
        </Card>
      )}

      {/* Consumer Review Panel — shown after extraction */}
      {extractionResult && uploadResult && (
        <BillReviewPanel
          uploadId={uploadResult.upload_id}
          uploadToken={uploadResult.upload_token}
        />
      )}

      {/* Extracted Field Review Layout */}
      {extractionResult && (
        <Card className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-subtle)] pb-3">
            <div>
              <h2 className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
                Extracted Fields Review
              </h2>
              <p className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Extraction is not yet an audit. Review all missing, ambiguous,
                and low-confidence values carefully.
              </p>
            </div>
            <Badge tone={extractionTone}>{extractionResult.extraction_status}</Badge>
          </div>

          {(extractionResult.missing_fields.length > 0 ||
            extractionResult.ambiguous_fields.length > 0 ||
            extractionResult.unreadable_fields.length > 0) && (
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-[var(--radius-md)] border border-[var(--color-border-default)] bg-[var(--color-bg-subtle)] p-3">
                <p className="text-[var(--text-xs)] font-semibold text-[var(--color-ink-primary)]">
                  Missing Fields ({extractionResult.missing_fields.length})
                </p>
                <p className="mt-1 text-[var(--text-xs)] text-[var(--color-ink-secondary)]">
                  {extractionResult.missing_fields.join(", ") || "None"}
                </p>
              </div>
              <div className="rounded-[var(--radius-md)] border border-[var(--color-warning-border)] bg-[var(--color-warning-bg)] p-3">
                <p className="text-[var(--text-xs)] font-semibold text-[var(--color-warning-fg)]">
                  Ambiguous Fields ({extractionResult.ambiguous_fields.length})
                </p>
                <p className="mt-1 text-[var(--text-xs)] text-[var(--color-warning-fg)]">
                  {extractionResult.ambiguous_fields.join(", ") || "None"}
                </p>
              </div>
              <div className="rounded-[var(--radius-md)] border border-[var(--color-error-border)] bg-[var(--color-error-bg)] p-3">
                <p className="text-[var(--text-xs)] font-semibold text-[var(--color-error-fg)]">
                  Unreadable Fields ({extractionResult.unreadable_fields.length})
                </p>
                <p className="mt-1 text-[var(--text-xs)] text-[var(--color-error-fg)]">
                  {extractionResult.unreadable_fields.join(", ") || "None"}
                </p>
              </div>
            </div>
          )}

          <div className="space-y-2.5">
            {extractionResult.fields.map((field) => (
              <div
                key={field.field_name}
                className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-[var(--color-border-default)] p-3.5 sm:flex-row sm:items-start sm:justify-between"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono-tabular text-[var(--text-xs)] font-semibold text-[var(--color-ink-primary)]">
                      {field.field_name}
                    </span>
                    <Badge
                      tone={
                        field.status === "EXTRACTED" && !field.requires_user_confirmation
                          ? "verified"
                          : field.status === "UNREADABLE"
                            ? "error"
                            : field.status === "AMBIGUOUS" || field.requires_user_confirmation
                              ? "warning"
                              : "neutral"
                      }
                    >
                      {field.status}
                    </Badge>
                  </div>
                  <p className="text-[var(--text-sm)] text-[var(--color-ink-primary)]">
                    Raw:{" "}
                    <span className="font-mono-tabular">
                      {field.raw_text ?? "null"}
                    </span>{" "}
                    | Normalized:{" "}
                    <span className="font-mono-tabular">
                      {field.normalized_value ?? "null"}
                    </span>
                  </p>
                  {(field.evidence_snippet || field.page_number !== null) && (
                    <p className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                      {field.page_number !== null ? `Page ${field.page_number}` : ""}
                      {field.page_number !== null && field.evidence_snippet ? " — " : ""}
                      {field.evidence_snippet ?? ""}
                    </p>
                  )}
                </div>
                <div className="shrink-0 text-left sm:text-right">
                  <p className="font-mono-tabular text-[var(--text-xs)] text-[var(--color-ink-secondary)]">
                    Signal:{" "}
                    {field.confidence_score !== null
                      ? field.confidence_score.toFixed(2)
                      : "N/A"}
                  </p>
                  {field.requires_user_confirmation && (
                    <p className="text-[var(--text-xs)] font-medium text-[var(--color-warning-fg)]">
                      Review required
                    </p>
                  )}
                </div>
              </div>
            ))}
          </div>

          <p className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
            {extractionResult.provider_metadata.confidence_disclaimer}
          </p>
        </Card>
      )}
    </div>
  );
}

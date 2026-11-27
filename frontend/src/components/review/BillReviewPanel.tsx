"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Icon,
  Input,
  StatusIndicator,
} from "@/components/ui";
import {
  confirmReview,
  getReview,
  resetReview,
  updateReviewFields,
  type BillReviewResponse,
  type ReviewApiError,
  type ReviewFieldView,
  type ReviewUpdateAction,
} from "@/lib/review-client";

/* ---------- Types ---------- */

type ReviewStage =
  | "Loading"
  | "Review in progress"
  | "Ready for audit"
  | "Confirmed"
  | "Error"
  | "No review found";

interface BillReviewPanelProps {
  uploadId: string;
  uploadToken: string;
}

/* ---------- Helpers ---------- */

function reviewStateTone(
  state: ReviewFieldView["review_state"]
): "verified" | "warning" | "error" | "neutral" {
  switch (state) {
    case "CONFIRMED":
    case "CORRECTED":
      return "verified";
    case "NEEDS_CONFIRMATION":
    case "AMBIGUOUS":
    case "NOT_REVIEWED":
      return "warning";
    case "INVALID":
      return "error";
    case "MISSING":
      return "neutral";
  }
}

function overallTone(
  status: BillReviewResponse["overall_status"]
): "verified" | "warning" | "error" | "neutral" {
  switch (status) {
    case "READY_FOR_AUDIT":
    case "CONFIRMED":
      return "verified";
    case "REQUIRES_CORRECTION":
      return "error";
    case "REQUIRES_CONFIRMATION":
    case "IN_PROGRESS":
      return "warning";
    default:
      return "neutral";
  }
}

/* ---------- Field groups ---------- */

const FIELD_GROUPS: { label: string; prefix: string }[] = [
  { label: "Identity & Provider", prefix: "" },
  { label: "Billing Period", prefix: "billing_period." },
  { label: "Meter Readings", prefix: "meter_readings." },
  { label: "Amounts & Charges", prefix: "amounts." },
];

const IDENTITY_FIELDS = new Set([
  "provider",
  "reference_number",
  "consumer_name",
  "consumer_category",
  "meter_number",
  "tariff_category",
  "meter_type",
  "solar_net_metering",
]);

function groupFields(fields: Record<string, ReviewFieldView>) {
  const groups: { label: string; fields: ReviewFieldView[] }[] = [];

  for (const group of FIELD_GROUPS) {
    const items: ReviewFieldView[] = [];
    for (const [key, field] of Object.entries(fields)) {
      if (group.prefix === "") {
        if (IDENTITY_FIELDS.has(key)) items.push(field);
      } else if (key.startsWith(group.prefix)) {
        items.push(field);
      }
    }
    if (items.length > 0) {
      groups.push({ label: group.label, fields: items });
    }
  }

  return groups;
}

/* ---------- Component ---------- */

export function BillReviewPanel({
  uploadId,
  uploadToken,
}: BillReviewPanelProps) {
  const [stage, setStage] = useState<ReviewStage>("Loading");
  const [review, setReview] = useState<BillReviewResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [correctionValues, setCorrectionValues] = useState<
    Record<string, string>
  >({});
  const [correctionReasons, setCorrectionReasons] = useState<
    Record<string, string>
  >({});
  const [submitting, setSubmitting] = useState(false);
  const [confirmResult, setConfirmResult] = useState<Record<
    string,
    unknown
  > | null>(null);

  const loadReview = useCallback(async () => {
    setStage("Loading");
    setErrorMessage("");
    try {
      const data = await getReview(uploadId, uploadToken);
      setReview(data);
      if (data.overall_status === "CONFIRMED") {
        setStage("Confirmed");
      } else if (data.overall_status === "READY_FOR_AUDIT") {
        setStage("Ready for audit");
      } else {
        setStage("Review in progress");
      }
    } catch (err) {
      const apiErr = err as ReviewApiError;
      if (apiErr.code === "REVIEW_NOT_FOUND") {
        setStage("No review found");
        setErrorMessage(
          "No review session exists yet. Extract the bill first to create a review."
        );
      } else {
        setStage("Error");
        setErrorMessage(apiErr.message || "Failed to load review.");
      }
    }
  }, [uploadId, uploadToken]);

  useEffect(() => {
    void loadReview();
  }, [loadReview]);

  const handleFieldAction = async (
    fieldName: string,
    action: ReviewUpdateAction["action"]
  ) => {
    if (!review) return;
    setSubmitting(true);
    try {
      const update: ReviewUpdateAction = {
        field_name: fieldName,
        action,
      };
      if (action === "correct") {
        update.new_value = correctionValues[fieldName] ?? "";
        update.reason = correctionReasons[fieldName] ?? "";
      }
      await updateReviewFields(uploadId, uploadToken, [update], review.version);
      await loadReview();
    } catch (err) {
      const apiErr = err as ReviewApiError;
      setErrorMessage(apiErr.message || "Failed to update field.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmAll = async () => {
    if (!review) return;

    // First, confirm all NOT_REVIEWED fields in one batch
    const unreviewed = Object.values(review.review_fields).filter(
      (f) => f.review_state === "NOT_REVIEWED"
    );
    if (unreviewed.length > 0) {
      setSubmitting(true);
      try {
        const updates: ReviewUpdateAction[] = unreviewed.map((f) => ({
          field_name: f.field_name,
          action: "confirm" as const,
        }));
        await updateReviewFields(
          uploadId,
          uploadToken,
          updates,
          review.version
        );
        await loadReview();
      } catch (err) {
        const apiErr = err as ReviewApiError;
        setErrorMessage(apiErr.message || "Failed to confirm all fields.");
        setSubmitting(false);
        return;
      }
      setSubmitting(false);
    }
  };

  const handleConfirmReview = async () => {
    if (!review) return;
    setSubmitting(true);
    setConfirmResult(null);
    try {
      const result = await confirmReview(uploadId, uploadToken);
      setConfirmResult(result);
      setStage("Confirmed");
      await loadReview();
    } catch (err) {
      const apiErr = err as ReviewApiError;
      setErrorMessage(apiErr.message || "Failed to confirm review.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = async () => {
    if (!review) return;
    setSubmitting(true);
    setConfirmResult(null);
    try {
      await resetReview(uploadId, uploadToken);
      setCorrectionValues({});
      setCorrectionReasons({});
      await loadReview();
    } catch (err) {
      const apiErr = err as ReviewApiError;
      setErrorMessage(apiErr.message || "Failed to reset review.");
    } finally {
      setSubmitting(false);
    }
  };

  if (stage === "Loading") {
    return (
      <Card className="space-y-4">
        <StatusIndicator tone="neutral" label="Loading review…" />
      </Card>
    );
  }

  if (stage === "No review found" || stage === "Error") {
    return (
      <Card className="space-y-4">
        <Alert tone="error" title={stage}>
          {errorMessage}
        </Alert>
      </Card>
    );
  }

  if (!review) return null;

  const groups = groupFields(review.review_fields);
  const statusTone = overallTone(review.overall_status);

  return (
    <div className="space-y-6">
      {/* Review Header */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-subtle)] pb-3">
          <div>
            <h2 className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
              Consumer Bill Review
            </h2>
            <p className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
              Review each extracted field. Confirm, correct, or flag issues
              before the deterministic audit.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Badge tone={statusTone}>{review.overall_status}</Badge>
            <Badge tone="neutral">v{review.version}</Badge>
          </div>
        </div>

        {errorMessage && (
          <Alert tone="error" title="Error">
            {errorMessage}
          </Alert>
        )}

        {/* Quick actions */}
        <div className="flex flex-wrap items-center gap-3">
          {review.overall_status !== "CONFIRMED" && (
            <>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void handleConfirmAll()}
                disabled={submitting}
              >
                Confirm All Unreviewed
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => void handleReset()}
                disabled={submitting}
              >
                Reset Review
              </Button>
            </>
          )}
          {(review.overall_status === "READY_FOR_AUDIT" ||
            review.overall_status === "CONFIRMED") && (
            <Button
              variant="primary"
              onClick={() => void handleConfirmReview()}
              disabled={submitting || review.overall_status === "CONFIRMED"}
            >
              <Icon name="check-circle" size={16} />
              <span>
                {review.overall_status === "CONFIRMED"
                  ? "Review Confirmed"
                  : "Confirm & Proceed to Audit"}
              </span>
            </Button>
          )}
        </div>
      </Card>

      {/* Field groups */}
      {groups.map((group) => (
        <Card key={group.label} className="space-y-4">
          <h3 className="border-b border-[var(--color-border-subtle)] pb-2 text-[var(--text-sm)] font-semibold text-[var(--color-ink-primary)]">
            {group.label}
          </h3>

          <div className="space-y-3">
            {group.fields.map((field) => (
              <ReviewFieldRow
                key={field.field_name}
                field={field}
                correctionValue={correctionValues[field.field_name] ?? ""}
                correctionReason={correctionReasons[field.field_name] ?? ""}
                onCorrectionValueChange={(v) =>
                  setCorrectionValues((prev) => ({
                    ...prev,
                    [field.field_name]: v,
                  }))
                }
                onCorrectionReasonChange={(v) =>
                  setCorrectionReasons((prev) => ({
                    ...prev,
                    [field.field_name]: v,
                  }))
                }
                onAction={(action) =>
                  void handleFieldAction(field.field_name, action)
                }
                disabled={
                  submitting || review.overall_status === "CONFIRMED"
                }
              />
            ))}
          </div>
        </Card>
      ))}

      {/* Confirm Result */}
      {confirmResult && (
        <Card className="space-y-4 border-[var(--color-verified-border)]">
          <div className="flex items-center gap-2 border-b border-[var(--color-border-subtle)] pb-3">
            <h3 className="text-[var(--text-base)] font-semibold text-[var(--color-ink-primary)]">
              Audit Handoff
            </h3>
            <Badge tone="verified">Confirmed</Badge>
          </div>
          <Alert tone="verified" title="Review Confirmed">
            Your confirmed bill data has been prepared for the deterministic
            audit engine. Corrections are recorded and the original extraction
            is preserved.
          </Alert>
          <dl className="grid gap-3 text-[var(--text-sm)] sm:grid-cols-3">
            <div>
              <dt className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Fields Confirmed
              </dt>
              <dd className="font-mono-tabular text-[var(--color-ink-primary)]">
                {Array.isArray(confirmResult.fields_confirmed_as_extracted)
                  ? confirmResult.fields_confirmed_as_extracted.length
                  : 0}
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Fields Corrected
              </dt>
              <dd className="font-mono-tabular text-[var(--color-ink-primary)]">
                {Array.isArray(confirmResult.fields_corrected)
                  ? confirmResult.fields_corrected.length
                  : 0}
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-xs)] text-[var(--color-ink-muted)]">
                Corrections Applied
              </dt>
              <dd className="font-mono-tabular text-[var(--color-ink-primary)]">
                {typeof confirmResult.corrections_applied === "number"
                  ? confirmResult.corrections_applied
                  : 0}
              </dd>
            </div>
          </dl>
        </Card>
      )}
    </div>
  );
}

/* ---------- Field Row ---------- */

interface ReviewFieldRowProps {
  field: ReviewFieldView;
  correctionValue: string;
  correctionReason: string;
  onCorrectionValueChange: (value: string) => void;
  onCorrectionReasonChange: (value: string) => void;
  onAction: (action: ReviewUpdateAction["action"]) => void;
  disabled: boolean;
}

function ReviewFieldRow({
  field,
  correctionValue,
  correctionReason,
  onCorrectionValueChange,
  onCorrectionReasonChange,
  onAction,
  disabled,
}: ReviewFieldRowProps) {
  const [showCorrect, setShowCorrect] = useState(false);
  const tone = reviewStateTone(field.review_state);
  const isTerminal =
    field.review_state === "CONFIRMED" || field.review_state === "CORRECTED";

  return (
    <div className="rounded-[var(--radius-md)] border border-[var(--color-border-default)] p-3.5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[var(--text-xs)] font-semibold text-[var(--color-ink-primary)]">
              {field.field_label || field.field_name}
            </span>
            <Badge tone={tone}>{field.review_state}</Badge>
            {field.correction_occurred && (
              <Badge tone="warning">Corrected</Badge>
            )}
          </div>

          <div className="grid gap-1 text-[var(--text-xs)]">
            <p className="text-[var(--color-ink-secondary)]">
              Extracted:{" "}
              <span className="font-mono-tabular text-[var(--color-ink-primary)]">
                {field.original_extracted_value != null
                  ? String(field.original_extracted_value)
                  : "—"}
              </span>
            </p>
            {field.correction_occurred && (
              <p className="text-[var(--color-ink-secondary)]">
                Current:{" "}
                <span className="font-mono-tabular font-semibold text-[var(--color-ink-primary)]">
                  {field.current_value != null
                    ? String(field.current_value)
                    : "—"}
                </span>
              </p>
            )}
            {field.evidence_snippet && (
              <p className="text-[var(--color-ink-muted)]">
                {field.page_number ? `Page ${field.page_number} — ` : ""}
                {field.evidence_snippet}
              </p>
            )}
          </div>
        </div>

        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <p className="font-mono-tabular text-[var(--text-xs)] text-[var(--color-ink-secondary)]">
            Signal:{" "}
            {field.extraction_confidence != null
              ? field.extraction_confidence.toFixed(2)
              : "N/A"}
          </p>

          {!disabled && !isTerminal && (
            <div className="flex flex-wrap gap-1.5">
              <Button
                variant="primary"
                size="sm"
                onClick={() => onAction("confirm")}
              >
                Confirm
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowCorrect((v) => !v)}
              >
                Correct
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => onAction("mark_missing")}
              >
                Missing
              </Button>
            </div>
          )}
        </div>
      </div>

      {/* Correction input */}
      {showCorrect && !disabled && (
        <div className="mt-3 space-y-2 border-t border-[var(--color-border-subtle)] pt-3">
          <Input
            value={correctionValue}
            onChange={(e) => onCorrectionValueChange(e.target.value)}
            placeholder="Corrected value"
          />
          <Input
            value={correctionReason}
            onChange={(e) => onCorrectionReasonChange(e.target.value)}
            placeholder="Reason for correction (optional)"
          />
          <div className="flex gap-2">
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                onAction("correct");
                setShowCorrect(false);
              }}
              disabled={!correctionValue.trim()}
            >
              Apply Correction
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setShowCorrect(false)}
            >
              Cancel
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

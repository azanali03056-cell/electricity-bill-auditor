/**
 * Client for bill review API endpoints.
 * Uses capability-based X-Upload-Token authorization.
 */

import { getApiBaseUrl } from "./upload-client";

/* ---------- Response types ---------- */

export interface ReviewFieldView {
  field_name: string;
  field_label: string;
  original_extracted_value: unknown;
  original_raw_text: string | null;
  normalized_extracted_value: string | null;
  extraction_confidence: number | null;
  evidence_snippet: string | null;
  page_number: number | null;
  extraction_status: string | null;
  current_value: unknown;
  review_state:
    | "NOT_REVIEWED"
    | "CONFIRMED"
    | "CORRECTED"
    | "NEEDS_CONFIRMATION"
    | "MISSING"
    | "INVALID"
    | "AMBIGUOUS";
  correction_occurred: boolean;
  correction_reason: string | null;
  correction_timestamp: string | null;
}

export interface BillReviewResponse {
  upload_id: string;
  review_fields: Record<string, ReviewFieldView>;
  corrections_history: Array<{
    field_name: string;
    previous_value: unknown;
    new_value: unknown;
    reason: string;
    timestamp: string;
  }>;
  overall_status:
    | "PENDING_REVIEW"
    | "IN_PROGRESS"
    | "REQUIRES_CORRECTION"
    | "REQUIRES_CONFIRMATION"
    | "READY_FOR_AUDIT"
    | "CONFIRMED"
    | "REJECTED"
    | "EXPIRED";
  version: number;
  created_at: string;
  updated_at: string;
  extraction_status: string | null;
  provider_metadata: Record<string, unknown>;
  limitations: string[];
}

export interface CalculationReadinessView {
  calculation_name: string;
  is_ready: boolean;
  eligible_fields: string[];
  missing_required: string[];
  invalid_fields: string[];
  unconfirmed_fields: string[];
  explanation: string;
}

export interface ReviewStatusResponse {
  upload_id: string;
  overall_status: BillReviewResponse["overall_status"];
  version: number;
  total_fields: number;
  reviewed_fields: number;
  confirmed_fields: number;
  corrected_fields: number;
  missing_fields: number;
  unconfirmed_fields: number;
  invalid_fields: number;
  readiness: {
    overall_ready: boolean;
    meter_reconciliation: CalculationReadinessView;
    consumption_reconciliation: CalculationReadinessView;
    bill_arithmetic: CalculationReadinessView;
    blocking_issues: Array<{
      field_name: string;
      issue_type: string;
      message: string;
      blocking: boolean;
    }>;
    summary: string;
  };
}

export interface ReviewUpdateAction {
  field_name: string;
  new_value?: unknown;
  action:
    | "confirm"
    | "correct"
    | "mark_missing"
    | "mark_invalid"
    | "flag_ambiguous";
  reason?: string;
}

export interface ReviewUpdateResponse {
  upload_id: string;
  version: number;
  overall_status: string;
  message: string;
}

export interface ReviewApiError {
  code: string;
  message: string;
  statusCode: number;
}

/* ---------- Helpers ---------- */

async function reviewFetch<T>(
  path: string,
  uploadToken: string,
  options: RequestInit = {}
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        "X-Upload-Token": uploadToken,
        ...(options.headers ?? {}),
      },
    });
  } catch {
    throw {
      code: "NETWORK_ERROR",
      message: "Network error while contacting the review service.",
      statusCode: 0,
    } satisfies ReviewApiError;
  }

  let parsed: unknown = null;
  try {
    parsed = await response.json();
  } catch {
    parsed = null;
  }

  if (response.ok && parsed && typeof parsed === "object") {
    return parsed as T;
  }

  const errObj =
    parsed &&
    typeof parsed === "object" &&
    "error" in parsed &&
    parsed.error &&
    typeof parsed.error === "object"
      ? (parsed.error as { code?: unknown; message?: unknown })
      : null;

  throw {
    code: typeof errObj?.code === "string" ? errObj.code : "REVIEW_ERROR",
    message:
      typeof errObj?.message === "string"
        ? errObj.message
        : `Review request failed with status ${response.status}.`,
    statusCode: response.status,
  } satisfies ReviewApiError;
}

/* ---------- API calls ---------- */

export async function getReview(
  uploadId: string,
  uploadToken: string
): Promise<BillReviewResponse> {
  return reviewFetch<BillReviewResponse>(
    `/api/v1/bills/${encodeURIComponent(uploadId)}/review`,
    uploadToken
  );
}

export async function getReviewStatus(
  uploadId: string,
  uploadToken: string
): Promise<ReviewStatusResponse> {
  return reviewFetch<ReviewStatusResponse>(
    `/api/v1/bills/${encodeURIComponent(uploadId)}/review/status`,
    uploadToken
  );
}

export async function updateReviewFields(
  uploadId: string,
  uploadToken: string,
  updates: ReviewUpdateAction[],
  version: number
): Promise<ReviewUpdateResponse> {
  return reviewFetch<ReviewUpdateResponse>(
    `/api/v1/bills/${encodeURIComponent(uploadId)}/review/fields`,
    uploadToken,
    {
      method: "PATCH",
      body: JSON.stringify({ updates, version }),
    }
  );
}

export async function confirmReview(
  uploadId: string,
  uploadToken: string
): Promise<Record<string, unknown>> {
  return reviewFetch<Record<string, unknown>>(
    `/api/v1/bills/${encodeURIComponent(uploadId)}/review/confirm`,
    uploadToken,
    { method: "POST" }
  );
}

export async function resetReview(
  uploadId: string,
  uploadToken: string
): Promise<ReviewUpdateResponse> {
  return reviewFetch<ReviewUpdateResponse>(
    `/api/v1/bills/${encodeURIComponent(uploadId)}/review/reset`,
    uploadToken,
    { method: "POST" }
  );
}

/**
 * Client for POST /api/v1/bills/{upload_id}/extract using in-memory capability token.
 */

import { getApiBaseUrl } from "./upload-client";

export interface ExtractedItemView {
  field_name: string;
  raw_text: string | null;
  normalized_value: string | null;
  status: "EXTRACTED" | "NOT_FOUND" | "AMBIGUOUS" | "UNREADABLE" | "NOT_APPLICABLE";
  confidence_score: number | null;
  evidence_snippet: string | null;
  page_number: number | null;
  ambiguity_reason: string | null;
  requires_user_confirmation: boolean;
}

export interface BillExtractionSuccess {
  upload_id: string;
  extraction_status:
    | "EXTRACTION_SUCCESSFUL"
    | "REQUIRES_REVIEW"
    | "FAILED"
    | "SERVICE_NOT_CONFIGURED";
  fields: ExtractedItemView[];
  missing_fields: string[];
  ambiguous_fields: string[];
  unreadable_fields: string[];
  fields_requiring_review: string[];
  provider_metadata: {
    provider?: string;
    model_id?: string;
    prompt_version?: string;
    confidence_disclaimer?: string;
  };
  limitations: string[];
}

export interface BillExtractionFailure {
  code: string;
  message: string;
  statusCode: number;
}

export async function extractBillFields(
  uploadId: string,
  uploadToken: string
): Promise<BillExtractionSuccess> {
  let response: Response;
  try {
    response = await fetch(
      `${getApiBaseUrl()}/api/v1/bills/${encodeURIComponent(uploadId)}/extract`,
      {
        method: "POST",
        headers: {
          "X-Upload-Token": uploadToken,
        },
      }
    );
  } catch {
    throw {
      code: "NETWORK_ERROR",
      message: "Network error while contacting the extraction service.",
      statusCode: 0,
    } satisfies BillExtractionFailure;
  }

  let parsed: unknown = null;
  try {
    parsed = await response.json();
  } catch {
    parsed = null;
  }

  if (response.ok && parsed && typeof parsed === "object") {
    return parsed as BillExtractionSuccess;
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
    code: typeof errObj?.code === "string" ? errObj.code : "EXTRACTION_FAILED",
    message:
      typeof errObj?.message === "string"
        ? errObj.message
        : `Extraction failed with status ${response.status}.`,
    statusCode: response.status,
  } satisfies BillExtractionFailure;
}

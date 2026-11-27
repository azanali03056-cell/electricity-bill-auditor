# Review Data Model

## Overview

The review data model sits between AI extraction (`BillExtractionResponse`) and the deterministic audit engine (`ElectricityBill` / `AuditInput`). It guarantees that original AI extractions are preserved immutably while consumer reviews, corrections, and confirmations are tracked with full auditability.

## Core Schemas

Implemented in `backend/app/domain/review_schemas.py`:

### `ReviewFieldState` (Enum)
- `NOT_REVIEWED`: Extracted by Gemini, awaiting consumer review.
- `CONFIRMED`: Consumer verified the extracted value.
- `CORRECTED`: Consumer supplied a corrected value (`correction_occurred=True`).
- `NEEDS_CONFIRMATION`: Low/medium confidence, unreadable, or flagged for explicit review.
- `MISSING`: Not found in document or explicitly marked missing by consumer.
- `INVALID`: Marked invalid by consumer; blocks confirmation until resolved.
- `AMBIGUOUS`: Multiple interpretations exist; requires consumer clarification.

### `OverallReviewStatus` (Enum)
- `PENDING_REVIEW`: Initial state when no fields are present.
- `IN_PROGRESS`: Some fields remain `NOT_REVIEWED`.
- `REQUIRES_CORRECTION`: One or more fields are `INVALID`.
- `REQUIRES_CONFIRMATION`: One or more fields are `NEEDS_CONFIRMATION` or `AMBIGUOUS`.
- `READY_FOR_AUDIT`: All fields are in terminal states (`CONFIRMED`, `CORRECTED`, or `MISSING`).
- `CONFIRMED`: Consumer explicitly confirmed the review and `ConfirmedBillData` was generated.
- `REJECTED` / `EXPIRED`: Lifecycle terminal states.

### `ReviewField`
Each reviewed field preserves:
- `field_name`, `field_label`
- **Immutable original extraction**: `original_extracted_value`, `original_raw_text`, `normalized_extracted_value`, `extraction_confidence`, `evidence_snippet`, `page_number`, `extraction_status`
- **Consumer state**: `current_value`, `review_state`
- **Correction metadata**: `correction_occurred`, `correction_reason`, `correction_timestamp`

### `FieldCorrection`
Append-only correction log entry recording `field_name`, `previous_value`, `new_value`, `reason`, and `timestamp`.

### `BillReview`
Top-level review document keyed by `upload_id` with optimistic concurrency `version`, `review_fields`, `corrections_history`, `overall_status`, `created_at`, `updated_at`, `extraction_status`, `provider_metadata`, and `limitations`.

### `ReviewSubmission` & `ReviewFieldUpdate`
Batch update payload requiring `version` (for optimistic concurrency) and one or more `ReviewFieldUpdate` actions (`confirm`, `correct`, `mark_missing`, `mark_invalid`, `flag_ambiguous`).

### `ConfirmedBillData`
Immutable handoff snapshot produced upon explicit confirmation, containing `confirmed_fields`, `corrections_applied`, `fields_confirmed_as_extracted`, `fields_corrected`, `fields_missing`, and `readiness`.

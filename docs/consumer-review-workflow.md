# Consumer Review Workflow

## Overview

The consumer review workflow sits between AI-powered bill extraction and deterministic bill auditing. It ensures that no extracted information is used for calculations without explicit consumer review and confirmation.

## Workflow

```
Bill Upload → Gemini Extraction → Consumer Review → Audit Engine
```

1. **Upload**: Consumer uploads a bill document (PDF/JPEG/PNG/WebP).
2. **Extraction**: Gemini reads printed text and proposes structured fields.
3. **Review**: Consumer reviews each extracted field — confirming, correcting, or flagging issues.
4. **Confirmation**: Once all fields are reviewed, consumer explicitly confirms the data.
5. **Audit**: Only confirmed/corrected data is passed to the deterministic reconciliation engine.

## Key Principles

- **AI proposes, consumer disposes**: Gemini extraction is a suggestion, not a truth source.
- **Original extraction is immutable**: The AI-extracted values are preserved alongside any corrections.
- **Calculation-specific readiness**: Each audit calculation (meter, consumption, arithmetic) has its own readiness assessment.
- **No silent defaults**: Missing values are never assumed or invented.
- **Optimistic concurrency**: Field updates use version checking to prevent lost updates.

## Review Field States

| State | Meaning |
|-------|---------|
| `NOT_REVIEWED` | Extracted but not yet reviewed by consumer |
| `CONFIRMED` | Consumer verified the extracted value is correct |
| `CORRECTED` | Consumer provided a different value |
| `NEEDS_CONFIRMATION` | Low confidence or ambiguous — requires explicit review |
| `MISSING` | Field not found on bill or explicitly marked missing |
| `INVALID` | Field value is clearly wrong and must be corrected |
| `AMBIGUOUS` | Multiple possible interpretations |

## Overall Review Status

| Status | Condition |
|--------|-----------|
| `PENDING_REVIEW` | No fields reviewed yet |
| `IN_PROGRESS` | Some fields reviewed, some pending |
| `REQUIRES_CORRECTION` | One or more fields marked INVALID |
| `REQUIRES_CONFIRMATION` | Ambiguous or unconfirmed fields remain |
| `READY_FOR_AUDIT` | All fields confirmed, corrected, or missing |
| `CONFIRMED` | Consumer explicitly confirmed the review |

## API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/v1/bills/{upload_id}/review` | Get full review state |
| `GET` | `/api/v1/bills/{upload_id}/review/status` | Get compact status + readiness |
| `PATCH` | `/api/v1/bills/{upload_id}/review/fields` | Submit field updates |
| `POST` | `/api/v1/bills/{upload_id}/review/confirm` | Confirm review for audit |
| `POST` | `/api/v1/bills/{upload_id}/review/reset` | Reset to extraction state |

All endpoints require the `X-Upload-Token` capability header.

## Calculation-Specific Readiness

The audit readiness assessment checks three calculations independently:

### Meter Reconciliation
Required fields: `meter_readings.previous_reading`, `meter_readings.current_reading`, `meter_readings.meter_multiplier`

### Consumption Reconciliation
Required fields: All meter fields + `meter_readings.units_billed`

### Bill Arithmetic
Required fields: `amounts.amount_payable`
Optional contributing fields: `amounts.energy_charges`, `amounts.fixed_charges`, `amounts.taxes`, `amounts.arrears`, `amounts.adjustments`

## Correction Tracking

Every field correction is recorded with:
- Previous value
- New value
- Consumer-provided reason
- Timestamp

The corrections history is preserved in the review and included in the confirmed data for audit trail purposes.

## Security

- All review endpoints require the same `X-Upload-Token` capability used for upload and extraction.
- Review data is stored as JSON sidecar files alongside upload metadata.
- No authentication system is implemented yet — capability tokens provide upload-scoped access control.

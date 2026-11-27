# Audit Readiness Rules

## Overview

Implemented in `backend/app/domain/review_completeness.py` (`assess_audit_readiness`) and `backend/app/domain/audit_handoff.py` (`prepare_audit_handoff`).

Rather than treating audit readiness as a single global boolean, readiness is evaluated **per calculation** so partial audits can proceed transparently when one section is complete and another is missing or unconfirmed.

## Calculation-Specific Requirements

### 1. Meter Reconciliation (`meter_reconciliation`)
Required fields:
- `meter_readings.previous_reading`
- `meter_readings.current_reading`
- `meter_readings.meter_multiplier`

### 2. Consumption Reconciliation (`consumption_reconciliation`)
Required fields:
- `meter_readings.previous_reading`
- `meter_readings.current_reading`
- `meter_readings.meter_multiplier`
- `meter_readings.units_billed`

### 3. Bill Arithmetic (`bill_arithmetic`)
Required fields:
- `amounts.amount_payable`

Optional contributing fields (included in `eligible_fields` when `CONFIRMED` or `CORRECTED` with a non-null value):
- `amounts.energy_charges`
- `amounts.fixed_charges`
- `amounts.taxes`
- `amounts.arrears`
- `amounts.adjustments`

## Eligibility Rules

1. A field is **eligible** only when its `review_state` is `CONFIRMED` or `CORRECTED` and `current_value` is non-null.
2. Any required field in `MISSING` state marks the calculation not ready (`missing_required`).
3. Any required field in `NOT_REVIEWED`, `NEEDS_CONFIRMATION`, or `AMBIGUOUS` state marks the calculation not ready (`unconfirmed_fields`).
4. Any field in `INVALID` state creates a blocking `ReviewIssue` (`INVALID_FIELD`) and prevents `overall_ready`.
5. Missing values are **never** silently defaulted (for example, `meter_multiplier` is never assumed to be `1`).

## Audit Handoff

`confirm_review` requires `overall_status` to be `READY_FOR_AUDIT` (or already `CONFIRMED`). `prepare_audit_handoff` reconstructs an `ElectricityBill` from `ConfirmedBillData.confirmed_fields` (keeping missing fields as `None`), runs deterministic `validate_bill(bill)`, and attaches the `AuditReadinessAssessment`.

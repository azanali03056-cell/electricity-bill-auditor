"""Audit handoff: produce ConfirmedBillData and revalidate via existing domain modules.

This module bridges the confirmed review data back to the existing ElectricityBill
schema so the reconciliation engine can process it. It does not perform tariff
calculations or invent missing values.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from app.domain.bill_schemas import (
    BillAmounts,
    BillingPeriod,
    ElectricityBill,
    ExtractedField,
    MeterReadings,
)
from app.domain.bill_validation import validate_bill
from app.domain.review_completeness import assess_audit_readiness
from app.domain.review_schemas import (
    AuditReadinessAssessment,
    BillReview,
    ConfirmedBillData,
    ReviewFieldState,
)
from app.domain.schemas import FieldStatus


def _safe_decimal(value: Any) -> Decimal | None:
    """Coerce a value to Decimal, returning None if not possible."""
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _safe_int(value: Any) -> int | None:
    """Coerce a value to int, returning None if not possible."""
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _safe_str(value: Any) -> str | None:
    """Coerce to string, returning None for empty."""
    if value is None:
        return None
    s = str(value).strip()
    return s if s else None


def _safe_bool(value: Any) -> bool | None:
    """Coerce to bool, returning None if not applicable."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in {"true", "yes", "1"}:
            return True
        if low in {"false", "no", "0"}:
            return False
    return None


def _get_confirmed_value(confirmed_fields: dict[str, Any], key: str) -> Any:
    """Retrieve a confirmed field value."""
    return confirmed_fields.get(key)


def _build_raw_extracted_fields_from_review(
    review: BillReview,
) -> dict[str, ExtractedField]:
    """Translate consumer review fields into ExtractedField metadata.

    Preserves original extraction confidence, raw text, and evidence while
    propagating authoritative consumer confirmation/correction/missing state.
    """
    extracted_fields: dict[str, ExtractedField] = {}
    for field_name, rf in review.review_fields.items():
        if rf.review_state in {ReviewFieldState.CONFIRMED, ReviewFieldState.CORRECTED}:
            if rf.current_value is not None:
                extracted_fields[field_name] = ExtractedField(
                    field_name=field_name,
                    value=rf.current_value,
                    raw_value=rf.original_raw_text,
                    confidence=rf.extraction_confidence,
                    evidence=rf.evidence_snippet,
                    requires_confirmation=False,
                    confirmed_by_user=True,
                    status=FieldStatus.CONFIRMED,
                )
            else:
                extracted_fields[field_name] = ExtractedField(
                    field_name=field_name,
                    value=None,
                    raw_value=rf.original_raw_text,
                    confidence=rf.extraction_confidence,
                    evidence=rf.evidence_snippet,
                    requires_confirmation=False,
                    confirmed_by_user=False,
                    status=FieldStatus.MISSING,
                )
        elif rf.review_state == ReviewFieldState.MISSING:
            extracted_fields[field_name] = ExtractedField(
                field_name=field_name,
                value=None,
                raw_value=rf.original_raw_text,
                confidence=rf.extraction_confidence,
                evidence=rf.evidence_snippet,
                requires_confirmation=False,
                confirmed_by_user=False,
                status=FieldStatus.MISSING,
            )
        else:
            extracted_fields[field_name] = ExtractedField(
                field_name=field_name,
                value=rf.current_value,
                raw_value=rf.original_raw_text,
                confidence=rf.extraction_confidence,
                evidence=rf.evidence_snippet,
                requires_confirmation=True,
                confirmed_by_user=False,
                status=FieldStatus.NEEDS_CONFIRMATION,
            )
    return extracted_fields


def build_electricity_bill_from_confirmed(
    confirmed: ConfirmedBillData,
    review: BillReview | None = None,
) -> ElectricityBill:
    """Reconstruct an ElectricityBill from confirmed review fields.

    Does not invent missing values — fields that were marked missing
    remain None in the resulting bill. When ``review`` is supplied,
    extraction metadata and consumer confirmation states are preserved on
    ``raw_extracted_fields``.
    """
    cf = confirmed.confirmed_fields

    from datetime import date as _date

    def _safe_date(value: Any) -> _date | None:
        if value is None:
            return None
        if isinstance(value, _date):
            return value
        try:
            return _date.fromisoformat(str(value).strip())
        except (ValueError, TypeError):
            return None

    meter_readings = MeterReadings(
        previous_reading=_safe_decimal(cf.get("meter_readings.previous_reading")),
        current_reading=_safe_decimal(cf.get("meter_readings.current_reading")),
        meter_multiplier=_safe_decimal(cf.get("meter_readings.meter_multiplier")),
        units_billed=_safe_decimal(cf.get("meter_readings.units_billed")),
        previous_reading_date=_safe_date(cf.get("meter_readings.previous_reading_date")),
        current_reading_date=_safe_date(cf.get("meter_readings.current_reading_date")),
    )

    billing_period = BillingPeriod(
        billing_month=_safe_str(cf.get("billing_period.billing_month")),
        start_date=_safe_date(cf.get("billing_period.start_date")),
        end_date=_safe_date(cf.get("billing_period.end_date")),
        billing_days=_safe_int(cf.get("billing_period.billing_days")),
        issue_date=_safe_date(cf.get("billing_period.issue_date")),
        due_date=_safe_date(cf.get("billing_period.due_date")),
    )

    amounts = BillAmounts(
        amount_payable=_safe_decimal(cf.get("amounts.amount_payable")),
        arrears=_safe_decimal(cf.get("amounts.arrears")),
        adjustments=_safe_decimal(cf.get("amounts.adjustments")),
        fuel_adjustments=_safe_decimal(cf.get("amounts.fuel_adjustments")),
        other_adjustments=_safe_decimal(cf.get("amounts.other_adjustments")),
        rebates_or_credits=_safe_decimal(cf.get("amounts.rebates_or_credits")),
        taxes=_safe_decimal(cf.get("amounts.taxes")),
        fixed_charges=_safe_decimal(cf.get("amounts.fixed_charges")),
        energy_charges=_safe_decimal(cf.get("amounts.energy_charges")),
        current_charges=_safe_decimal(cf.get("amounts.current_charges")),
        amount_after_due_date=_safe_decimal(cf.get("amounts.amount_after_due_date")),
        late_payment_surcharge=_safe_decimal(cf.get("amounts.late_payment_surcharge")),
        currency=_safe_str(cf.get("amounts.currency")),
    )

    raw_extracted_fields = (
        _build_raw_extracted_fields_from_review(review)
        if review is not None
        else {}
    )

    return ElectricityBill(
        provider=_safe_str(cf.get("provider")),
        reference_number=_safe_str(cf.get("reference_number")),
        consumer_name=_safe_str(cf.get("consumer_name")),
        consumer_category=_safe_str(cf.get("consumer_category")),
        meter_number=_safe_str(cf.get("meter_number")),
        tariff_category=_safe_str(cf.get("tariff_category")),
        meter_type=_safe_str(cf.get("meter_type")),
        solar_net_metering=_safe_bool(cf.get("solar_net_metering")),
        billing_period=billing_period,
        meter_readings=meter_readings,
        amounts=amounts,
        raw_extracted_fields=raw_extracted_fields,
    )


def prepare_audit_handoff(
    review: BillReview,
    confirmed: ConfirmedBillData,
) -> dict[str, Any]:
    """Build the audit handoff payload from confirmed data.

    Returns a dict containing the reconstructed bill, its validation,
    and the readiness assessment. The caller (API route) serializes it.
    """
    bill = build_electricity_bill_from_confirmed(confirmed, review=review)
    validation = validate_bill(bill)
    readiness = assess_audit_readiness(review)

    confirmed.readiness = readiness

    return {
        "upload_id": confirmed.upload_id,
        "confirmed_at": confirmed.confirmed_at.isoformat(),
        "review_version": confirmed.review_version,
        "bill": bill.model_dump(mode="json"),
        "validation": validation.model_dump(mode="json"),
        "readiness": readiness.model_dump(mode="json"),
        "corrections_applied": len(confirmed.corrections_applied),
        "fields_confirmed_as_extracted": confirmed.fields_confirmed_as_extracted,
        "fields_corrected": confirmed.fields_corrected,
        "fields_missing": confirmed.fields_missing,
    }

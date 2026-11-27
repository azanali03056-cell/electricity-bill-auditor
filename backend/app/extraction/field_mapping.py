"""Deterministic mapping from Gemini extraction output to ElectricityBill & ExtractionResult."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.domain.bill_schemas import (
    LOW_CONFIDENCE_THRESHOLD,
    BillAmounts,
    BillingPeriod,
    ElectricityBill,
    ExtractedField,
    ExtractionResult,
    MeterReadings,
)
from app.domain.schemas import FieldStatus
from app.extraction.schemas import ExtractionFieldStatus, GeminiBillExtractionPayload, RawExtractedItem


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def _parse_decimal_strict(raw: str | None) -> Decimal | None:
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip().replace(",", "")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None
    return dec if dec.is_finite() else None


def _parse_int_strict(raw: str | None) -> int | None:
    if not raw or not raw.strip():
        return None
    try:
        val = int(raw.strip())
        return val
    except ValueError:
        return None


def _parse_bool_strict(raw: str | None) -> bool | None:
    if not raw or not raw.strip():
        return None
    low = raw.strip().lower()
    if low in {"true", "yes", "1"}:
        return True
    if low in {"false", "no", "0"}:
        return False
    return None


def _format_evidence(item: RawExtractedItem) -> str | None:
    parts: list[str] = []
    if item.page_number is not None:
        parts.append(f"page {item.page_number}")
    if item.evidence_snippet:
        parts.append(f"snippet: {item.evidence_snippet.strip()}")
    if item.ambiguity_reason:
        parts.append(f"ambiguity: {item.ambiguity_reason.strip()}")
    return " | ".join(parts) if parts else None


def _to_field_status(item: RawExtractedItem) -> FieldStatus:
    if item.status == ExtractionFieldStatus.UNREADABLE:
        return FieldStatus.UNREADABLE
    if item.status in {ExtractionFieldStatus.NOT_FOUND, ExtractionFieldStatus.NOT_APPLICABLE}:
        return FieldStatus.MISSING
    if item.status == ExtractionFieldStatus.AMBIGUOUS:
        return FieldStatus.NEEDS_CONFIRMATION
    if item.confidence_score is None or item.confidence_score < LOW_CONFIDENCE_THRESHOLD:
        return FieldStatus.NEEDS_CONFIRMATION
    return FieldStatus.NEEDS_CONFIRMATION  # Extracted AI values always await user confirmation or high-confidence review


def map_payload_to_extraction_result(
    payload: GeminiBillExtractionPayload,
    *,
    upload_id: str,
    model_id: str,
    prompt_version: str,
) -> tuple[ExtractionResult, list[RawExtractedItem], list[str], list[str], list[str]]:
    """Map GeminiBillExtractionPayload into authoritative ElectricityBill & ExtractionResult."""
    by_name: dict[str, RawExtractedItem] = {}
    duplicate_names: set[str] = set()
    for item in payload.fields:
        key = item.field_name.strip()
        if key in by_name:
            duplicate_names.add(key)
        else:
            by_name[key] = item

    # If the model emitted duplicate entries for the same field, mark that field ambiguous.
    normalized_items: list[RawExtractedItem] = []
    missing_fields: list[str] = []
    ambiguous_fields: list[str] = []
    unreadable_fields: list[str] = []
    extracted_field_map: dict[str, ExtractedField] = {}

    for key, item in by_name.items():
        if key in duplicate_names and item.status != ExtractionFieldStatus.AMBIGUOUS:
            item = item.model_copy(
                update={
                    "status": ExtractionFieldStatus.AMBIGUOUS,
                    "ambiguity_reason": item.ambiguity_reason or "Multiple entries returned for the same field.",
                    "requires_user_confirmation": True,
                }
            )

        needs_confirm = item.requires_user_confirmation or item.status == ExtractionFieldStatus.AMBIGUOUS or (
            item.status == ExtractionFieldStatus.EXTRACTED
            and (item.confidence_score is None or item.confidence_score < 0.85)
        )
        if item.status == ExtractionFieldStatus.EXTRACTED and item.evidence_snippet is None:
            needs_confirm = True

        item = item.model_copy(update={"requires_user_confirmation": needs_confirm})
        normalized_items.append(item)

        if item.status == ExtractionFieldStatus.NOT_FOUND:
            missing_fields.append(key)
        elif item.status == ExtractionFieldStatus.AMBIGUOUS:
            ambiguous_fields.append(key)
        elif item.status == ExtractionFieldStatus.UNREADABLE:
            unreadable_fields.append(key)

        val_for_schema: Any = None
        if item.status in {ExtractionFieldStatus.EXTRACTED, ExtractionFieldStatus.AMBIGUOUS}:
            val_for_schema = item.normalized_value if item.normalized_value is not None else item.raw_text

        status_for_schema = _to_field_status(item)
        if status_for_schema in {FieldStatus.MISSING, FieldStatus.UNREADABLE}:
            val_for_schema = None

        extracted_field_map[key] = ExtractedField(
            field_name=key,
            value=val_for_schema,
            raw_value=item.raw_text,
            confidence=item.confidence_score,
            evidence=_format_evidence(item),
            requires_confirmation=needs_confirm if val_for_schema is not None else False,
            confirmed_by_user=False,
            status=status_for_schema,
        )

    def _str_val(name: str) -> str | None:
        item = by_name.get(name)
        if not item or item.status in {ExtractionFieldStatus.NOT_FOUND, ExtractionFieldStatus.UNREADABLE, ExtractionFieldStatus.NOT_APPLICABLE}:
            return None
        candidate = item.normalized_value if item.normalized_value is not None else item.raw_text
        return candidate.strip() if candidate and candidate.strip() else None

    def _dec_val(name: str) -> Decimal | None:
        item = by_name.get(name)
        if not item or item.status in {ExtractionFieldStatus.NOT_FOUND, ExtractionFieldStatus.UNREADABLE, ExtractionFieldStatus.NOT_APPLICABLE}:
            return None
        return _parse_decimal_strict(item.normalized_value) or _parse_decimal_strict(item.raw_text)

    def _date_val(name: str) -> date | None:
        item = by_name.get(name)
        if not item or item.status in {ExtractionFieldStatus.NOT_FOUND, ExtractionFieldStatus.UNREADABLE, ExtractionFieldStatus.NOT_APPLICABLE}:
            return None
        # Only accept unambiguous ISO dates in normalized_value
        return _parse_iso_date(item.normalized_value)

    solar_val = payload.solar_net_metering_indicator
    if solar_val is None:
        solar_val = _parse_bool_strict(_str_val("solar_net_metering"))

    bill = ElectricityBill(
        provider=_str_val("provider"),
        reference_number=_str_val("reference_number"),
        consumer_name=_str_val("consumer_name"),
        consumer_category=_str_val("consumer_category"),
        meter_number=_str_val("meter_number"),
        tariff_category=_str_val("tariff_category"),
        meter_type=_str_val("meter_type"),
        solar_net_metering=solar_val,
        billing_period=BillingPeriod(
            billing_month=_str_val("billing_period.billing_month"),
            start_date=_date_val("billing_period.start_date"),
            end_date=_date_val("billing_period.end_date"),
            billing_days=_parse_int_strict(_str_val("billing_period.billing_days")),
            issue_date=_date_val("billing_period.issue_date"),
            due_date=_date_val("billing_period.due_date"),
        ),
        meter_readings=MeterReadings(
            previous_reading=_dec_val("meter_readings.previous_reading"),
            current_reading=_dec_val("meter_readings.current_reading"),
            meter_multiplier=_dec_val("meter_readings.meter_multiplier"),
            units_billed=_dec_val("meter_readings.units_billed"),
            previous_reading_date=_date_val("meter_readings.previous_reading_date"),
            current_reading_date=_date_val("meter_readings.current_reading_date"),
        ),
        amounts=BillAmounts(
            amount_payable=_dec_val("amounts.amount_payable"),
            arrears=_dec_val("amounts.arrears"),
            adjustments=_dec_val("amounts.adjustments"),
            fuel_adjustments=_dec_val("amounts.fuel_adjustments"),
            other_adjustments=_dec_val("amounts.other_adjustments"),
            rebates_or_credits=_dec_val("amounts.rebates_or_credits"),
            energy_charges=_dec_val("amounts.energy_charges"),
            fixed_charges=_dec_val("amounts.fixed_charges"),
            taxes=_dec_val("amounts.taxes"),
            current_charges=_dec_val("amounts.current_charges"),
            amount_after_due_date=_dec_val("amounts.amount_after_due_date"),
            late_payment_surcharge=_dec_val("amounts.late_payment_surcharge"),
        ),
        raw_extracted_fields=extracted_field_map,
    )

    warnings = list(payload.extraction_notes)
    if payload.unreadable_pages:
        warnings.append(f"Unreadable pages detected: {payload.unreadable_pages}")

    extraction_result = ExtractionResult(
        extractor_version=f"{model_id}:{prompt_version}",
        source_document_ref=upload_id,
        bill_format_id=", ".join(payload.document_type_indicators) if payload.document_type_indicators else None,
        bill=bill,
        fields=extracted_field_map,
        unreadable_fields=unreadable_fields,
        extraction_warnings=warnings,
    )

    return (
        extraction_result,
        normalized_items,
        sorted(set(missing_fields)),
        sorted(set(ambiguous_fields)),
        sorted(set(unreadable_fields)),
    )

"""Unit tests for electricity bill Pydantic schemas and data integrity rules."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.bill_schemas import (
    AuditInput,
    BillAmounts,
    BillingPeriod,
    ConfidenceCategory,
    ElectricityBill,
    ExtractedField,
    ExtractionResult,
    IssueSeverity,
    MeterReadings,
    ValidationIssue,
    ValidationStatus,
)
from app.domain.schemas import FieldStatus


def test_reference_number_preserves_leading_zeros():
    bill = ElectricityBill(
        provider="EXAMPLE_DISCO",
        reference_number="00045123001",
        meter_number="000987",
    )

    assert bill.reference_number == "00045123001"
    assert isinstance(bill.reference_number, str)
    assert bill.meter_number == "000987"
    assert isinstance(bill.meter_number, str)


def test_reference_number_rejects_integer_to_protect_leading_zeros():
    with pytest.raises(ValidationError, match="string"):
        ElectricityBill.model_validate({"reference_number": 45123001})


def test_meter_number_rejects_integer_to_protect_leading_zeros():
    with pytest.raises(ValidationError, match="string"):
        ElectricityBill.model_validate({"meter_number": 987654})


def test_extracted_field_confidence_categories_and_confirmation():
    high = ExtractedField(
        field_name="provider",
        value="EXAMPLE_DISCO",
        raw_value="EXAMPLE_DISCO",
        confidence=0.95,
        evidence="Header logo OCR",
    )
    medium = ExtractedField(
        field_name="meter_readings.previous_reading",
        value=Decimal("12540"),
        raw_value="12540",
        confidence=0.72,
        evidence="Meter box row 1",
    )
    low = ExtractedField(
        field_name="meter_readings.current_reading",
        value=Decimal("12968"),
        raw_value="12968",
        confidence=0.45,
        evidence="Blurred digit in OCR",
        requires_confirmation=False,  # Must still be forced True by schema
    )

    assert high.confidence_category == ConfidenceCategory.HIGH
    assert high.requires_confirmation is False

    assert medium.confidence_category == ConfidenceCategory.MEDIUM
    assert medium.requires_confirmation is True

    assert low.confidence_category == ConfidenceCategory.LOW
    assert low.requires_confirmation is True


def test_extracted_field_accepts_source_description_alias():
    field = ExtractedField.model_validate(
        {
            "field_name": "reference_number",
            "value": "001234",
            "confidence": 0.91,
            "source_description": "Page 1 top-left box",
        }
    )

    assert field.evidence == "Page 1 top-left box"


@pytest.mark.parametrize("bad_score", [-0.01, 1.01, float("nan"), float("inf"), True, False, "bad"])
def test_invalid_confidence_score_rejected(bad_score):
    with pytest.raises(ValidationError):
        ExtractedField(field_name="provider", value="X", confidence=bad_score)


@pytest.mark.parametrize("bad_score", [-0.5, 1.2, float("nan"), float("-inf"), True])
def test_extraction_result_rejects_invalid_overall_confidence(bad_score):
    with pytest.raises(ValidationError):
        ExtractionResult(bill=ElectricityBill(), overall_confidence=bad_score)


def test_extracted_field_null_and_status_invariants():
    missing = ExtractedField(field_name="meter_number", value=None, status=FieldStatus.MISSING)
    assert missing.requires_confirmation is False
    assert missing.confidence_category == ConfidenceCategory.UNKNOWN

    with pytest.raises(ValidationError):
        ExtractedField(field_name="meter_number", value="123", status=FieldStatus.MISSING)

    with pytest.raises(ValidationError):
        ExtractedField(field_name="meter_number", value=None, status=FieldStatus.CONFIRMED)


def test_billing_period_rejects_invalid_calendar_date_and_fractional_days():
    with pytest.raises(ValidationError):
        BillingPeriod.model_validate({"issue_date": "2026-02-30"})

    with pytest.raises(ValidationError):
        BillingPeriod.model_validate({"billing_days": 30.5})

    with pytest.raises(ValidationError):
        BillingPeriod.model_validate({"billing_days": True})


def test_meter_readings_and_amounts_reject_non_finite_or_boolean():
    with pytest.raises(ValidationError):
        MeterReadings.model_validate({"previous_reading": True})

    with pytest.raises(ValidationError):
        BillAmounts.model_validate({"amount_payable": "NaN"})


def test_audit_input_prevents_ready_when_blocking_or_unconfirmed():
    bill = ElectricityBill(
        provider="EXAMPLE_DISCO",
        reference_number="001234",
        billing_period=BillingPeriod(
            billing_month="2026-10",
            billing_days=30,
            issue_date=date(2026, 10, 3),
            due_date=date(2026, 10, 18),
        ),
    )

    with pytest.raises(ValidationError):
        AuditInput(
            bill=bill,
            validation_status=ValidationStatus.INVALID,
            is_ready_for_audit=True,
            blocking_issues=[
                ValidationIssue(
                    code="ERR",
                    severity=IssueSeverity.ERROR,
                    field="provider",
                    message="Invalid",
                )
            ],
        )

    with pytest.raises(ValidationError):
        AuditInput(
            bill=bill,
            validation_status=ValidationStatus.VALID,
            is_ready_for_audit=True,
            fields_requiring_confirmation=["meter_readings.current_reading"],
        )

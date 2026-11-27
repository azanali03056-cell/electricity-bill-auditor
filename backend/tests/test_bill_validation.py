"""Comprehensive tests for deterministic electricity bill validation rules."""

from datetime import date
from decimal import Decimal

from app.domain.bill_schemas import (
    BillAmounts,
    BillingPeriod,
    ConfidenceCategory,
    ElectricityBill,
    ExtractedField,
    ExtractionResult,
    MeterReadings,
    ValidationStatus,
)
from app.domain.bill_validation import validate_bill, validate_extraction_result
from app.domain.schemas import FieldStatus


def _valid_bill() -> ElectricityBill:
    return ElectricityBill(
        provider="EXAMPLE_DISCO",
        reference_number="00045123001",
        consumer_name="Redacted Consumer",
        consumer_category="Domestic",
        meter_number="00987654",
        tariff_category="A-1",
        meter_type="Single Phase",
        solar_net_metering=False,
        billing_period=BillingPeriod(
            billing_month="OCT-2026",
            start_date=date(2026, 9, 1),
            end_date=date(2026, 10, 1),
            billing_days=30,
            issue_date=date(2026, 10, 3),
            due_date=date(2026, 10, 18),
        ),
        meter_readings=MeterReadings(
            previous_reading=Decimal("12540"),
            current_reading=Decimal("12968"),
            meter_multiplier=Decimal("1"),
            units_billed=Decimal("428"),
        ),
        amounts=BillAmounts(
            amount_payable=Decimal("12450.00"),
            arrears=Decimal("0.00"),
            adjustments=Decimal("0.00"),
            taxes=Decimal("1200.00"),
            fixed_charges=Decimal("200.00"),
        ),
    )


def test_valid_bill_passes_and_normalizes_while_preserving_original():
    bill = _valid_bill()

    result = validate_bill(bill)

    assert result.status == ValidationStatus.VALID
    assert result.errors == []
    assert result.warnings == []
    assert result.fields_requiring_confirmation == []
    assert result.summary.ready_for_audit is True
    assert result.audit_input.is_ready_for_audit is True
    assert result.normalized_bill.reference_number == "00045123001"
    assert result.normalized_bill.billing_period.billing_month == "2026-10"
    assert result.original_values["billing_period.billing_month"] == "OCT-2026"


def test_missing_optional_fields_still_valid():
    bill = ElectricityBill(
        provider="EXAMPLE_DISCO",
        reference_number="001234567890",
        billing_period=BillingPeriod(
            billing_month="2026-10",
            billing_days=30,
            issue_date=date(2026, 10, 3),
            due_date=date(2026, 10, 18),
        ),
        meter_readings=MeterReadings(
            previous_reading=Decimal("1000"),
            current_reading=Decimal("1150"),
            meter_multiplier=Decimal("1"),
            units_billed=Decimal("150"),
        ),
        amounts=BillAmounts(
            amount_payable=Decimal("3200.00"),
        ),
    )

    result = validate_bill(bill)

    assert result.status == ValidationStatus.VALID
    assert result.errors == []
    assert result.warnings == []
    assert result.normalized_bill.consumer_name is None
    assert result.normalized_bill.meter_number is None
    assert result.normalized_bill.amounts.taxes is None


def test_missing_required_audit_fields_returns_insufficient_data():
    bill = ElectricityBill(
        consumer_name="Redacted",
        billing_period=BillingPeriod(billing_month="2026-10"),
        meter_readings=MeterReadings(
            previous_reading=Decimal("100"),
            current_reading=Decimal("200"),
        ),
    )

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INSUFFICIENT_DATA
    assert result.summary.ready_for_audit is False
    assert result.audit_input.is_ready_for_audit is False
    assert "provider" in result.summary.missing_required_fields
    assert "reference_number" in result.summary.missing_required_fields
    assert "meter_readings.meter_multiplier" in result.summary.missing_required_fields
    assert "meter_readings.units_billed" in result.summary.missing_required_fields
    assert "amounts.amount_payable" in result.summary.missing_required_fields


def test_missing_readings_returns_insufficient_data_without_guessing():
    bill = _valid_bill()
    bill.meter_readings.previous_reading = None
    bill.meter_readings.current_reading = None
    bill.meter_readings.meter_multiplier = None

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INSUFFICIENT_DATA
    assert result.normalized_bill.meter_readings.meter_multiplier is None
    assert "meter_readings.previous_reading" in result.summary.missing_required_fields
    assert "meter_readings.current_reading" in result.summary.missing_required_fields
    assert "meter_readings.meter_multiplier" in result.summary.missing_required_fields


def test_negative_readings_are_rejected_and_original_preserved():
    bill = _valid_bill()
    bill.meter_readings.previous_reading = Decimal("-5")
    bill.meter_readings.current_reading = Decimal("-1")

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    codes = {err.code for err in result.errors}
    assert "NEGATIVE_PREVIOUS_READING" in codes
    assert "NEGATIVE_CURRENT_READING" in codes
    assert result.normalized_bill.meter_readings.previous_reading == Decimal("-5")
    assert result.normalized_bill.meter_readings.current_reading == Decimal("-1")


def test_current_reading_below_previous_is_detected():
    bill = _valid_bill()
    bill.meter_readings.previous_reading = Decimal("12540")
    bill.meter_readings.current_reading = Decimal("12000")
    bill.meter_readings.units_billed = Decimal("100")

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    codes = [err.code for err in result.errors]
    assert "CURRENT_READING_BELOW_PREVIOUS" in codes
    assert "UNITS_MISMATCH" not in codes


def test_invalid_multiplier_zero_or_negative_is_detected():
    for bad_mult in (Decimal("0"), Decimal("-2")):
        bill = _valid_bill()
        bill.meter_readings.meter_multiplier = bad_mult

        result = validate_bill(bill)

        assert result.status == ValidationStatus.INVALID
        assert any(err.code == "INVALID_METER_MULTIPLIER" for err in result.errors)


def test_inconsistent_units_are_detected():
    bill = _valid_bill()
    bill.meter_readings.meter_multiplier = Decimal("2")
    bill.meter_readings.units_billed = Decimal("428")  # Expected 856

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    unit_err = next(err for err in result.errors if err.code == "UNITS_MISMATCH")
    assert unit_err.expected_rule == "856"
    assert unit_err.observed_value == "428"


def test_invalid_date_ordering_is_detected():
    bill = _valid_bill()
    bill.billing_period.due_date = date(2026, 10, 1)
    bill.billing_period.issue_date = date(2026, 10, 5)
    bill.meter_readings.previous_reading_date = date(2026, 10, 2)
    bill.meter_readings.current_reading_date = date(2026, 9, 15)

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    codes = {err.code for err in result.errors}
    assert "DUE_DATE_BEFORE_ISSUE_DATE" in codes
    assert "READING_DATES_OUT_OF_ORDER" in codes


def test_incorrect_billing_period_detected():
    bill = _valid_bill()
    bill.billing_period.start_date = date(2026, 9, 1)
    bill.billing_period.end_date = date(2026, 10, 1)
    bill.billing_period.billing_days = 45  # Neither 30 (exclusive) nor 31 (inclusive)
    bill.billing_period.billing_month = "2026-13"

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    codes = {err.code for err in result.errors}
    assert "BILLING_DAYS_MISMATCH" in codes
    assert "INVALID_BILLING_MONTH" in codes


def test_inclusive_billing_days_convention_is_accepted():
    bill = _valid_bill()
    bill.billing_period.start_date = date(2026, 9, 1)
    bill.billing_period.end_date = date(2026, 9, 30)
    bill.billing_period.billing_days = 30  # Inclusive of both 1st and 30th

    result = validate_bill(bill)

    assert result.status == ValidationStatus.VALID


def test_reversed_billing_period_dates_and_non_positive_days():
    bill = _valid_bill()
    bill.billing_period.start_date = date(2026, 10, 10)
    bill.billing_period.end_date = date(2026, 10, 1)
    bill.billing_period.billing_days = 0

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    codes = {err.code for err in result.errors}
    assert "END_DATE_BEFORE_START_DATE" in codes
    assert "INVALID_BILLING_DAYS" in codes


def test_low_confidence_fields_require_user_confirmation():
    bill = _valid_bill()
    bill.raw_extracted_fields = {
        "meter_readings.current_reading": ExtractedField(
            value=Decimal("12968"),
            raw_value="12968",
            confidence=0.42,
            evidence="Faint digit on page 1",
        ),
        "reference_number": ExtractedField(
            value="00045123001",
            raw_value="00045123001",
            confidence=0.98,
            evidence="Clear barcode text",
        ),
    }

    result = validate_bill(bill)

    assert result.status == ValidationStatus.REQUIRES_USER_CONFIRMATION
    assert result.summary.ready_for_audit is False
    assert len(result.fields_requiring_confirmation) == 1
    flagged = result.fields_requiring_confirmation[0]
    assert flagged.field == "meter_readings.current_reading"
    assert flagged.confidence_category == ConfidenceCategory.LOW
    assert result.original_values["raw_extracted_fields.reference_number"] == "00045123001"


def test_confidence_does_not_mask_validation_errors():
    bill = _valid_bill()
    bill.meter_readings.units_billed = Decimal("999")
    bill.raw_extracted_fields = {
        "meter_readings.units_billed": ExtractedField(
            value=Decimal("999"),
            raw_value="999",
            confidence=0.35,
            evidence="Smudged print",
        )
    }

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    assert any(err.code == "UNITS_MISMATCH" for err in result.errors)
    assert any(
        item.field == "meter_readings.units_billed"
        for item in result.fields_requiring_confirmation
    )


def test_confirmed_low_confidence_field_proceeds_when_valid():
    bill = _valid_bill()
    bill.raw_extracted_fields = {
        "meter_readings.current_reading": ExtractedField(
            value=Decimal("12968"),
            raw_value="12968",
            confidence=0.42,
            evidence="User verified digit",
            confirmed_by_user=True,
        )
    }

    result = validate_bill(bill)

    assert result.status == ValidationStatus.VALID
    assert result.audit_input.confirmed_fields == ["meter_readings.current_reading"]


def test_contradictory_amounts_are_detected():
    bill = _valid_bill()
    bill.amounts = BillAmounts(
        amount_payable=Decimal("1000.00"),
        arrears=Decimal("400.00"),
        adjustments=Decimal("0.00"),
        taxes=Decimal("500.00"),
        fixed_charges=Decimal("300.00"),
        amount_after_due_date=Decimal("950.00"),
    )

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    codes = {err.code for err in result.errors}
    assert "CONTRADICTORY_AMOUNTS" in codes
    assert "AMOUNT_AFTER_DUE_DATE_LESS_THAN_PAYABLE" in codes


def test_negative_payable_and_taxes_are_rejected():
    bill = _valid_bill()
    bill.amounts.amount_payable = Decimal("-50.00")
    bill.amounts.taxes = Decimal("-10.00")

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INVALID
    codes = {err.code for err in result.errors}
    assert "NEGATIVE_AMOUNT_PAYABLE" in codes
    assert "NEGATIVE_TAXES" in codes


def test_warnings_distinguished_from_blocking_errors():
    bill = _valid_bill()
    bill.solar_net_metering = True
    bill.amounts.arrears = Decimal("-100.00")

    result = validate_bill(bill)

    assert result.status == ValidationStatus.VALID_WITH_WARNINGS
    assert result.errors == []
    assert result.summary.ready_for_audit is True
    warning_codes = {w.code for w in result.warnings}
    assert "NET_METERING_UNSUPPORTED_SCOPE" in warning_codes
    assert "NEGATIVE_ARREARS" in warning_codes


def test_negative_arrears_credit_does_not_cause_false_contradictory_amount_error():
    bill = _valid_bill()
    bill.amounts = BillAmounts(
        amount_payable=Decimal("500.00"),
        arrears=Decimal("-200.00"),
        adjustments=Decimal("0.00"),
        taxes=Decimal("500.00"),
        fixed_charges=Decimal("200.00"),
    )

    result = validate_bill(bill)

    assert result.status == ValidationStatus.VALID_WITH_WARNINGS
    assert not any(err.code == "CONTRADICTORY_AMOUNTS" for err in result.errors)
    assert any(w.code == "NEGATIVE_ARREARS" for w in result.warnings)


def test_null_values_are_preserved_without_silently_inventing_defaults():
    bill = ElectricityBill(
        provider=None,
        reference_number=None,
        consumer_name=None,
        consumer_category=None,
        meter_number=None,
        tariff_category=None,
        meter_type=None,
        solar_net_metering=None,
        billing_period=BillingPeriod(),
        meter_readings=MeterReadings(),
        amounts=BillAmounts(),
        raw_extracted_fields={
            "meter_number": ExtractedField(
                value=None,
                raw_value=None,
                status=FieldStatus.MISSING,
            )
        },
    )

    result = validate_bill(bill)

    assert result.status == ValidationStatus.INSUFFICIENT_DATA
    assert result.normalized_bill.meter_readings.meter_multiplier is None
    assert result.normalized_bill.amounts.arrears is None
    assert result.normalized_bill.solar_net_metering is None


def test_validate_extraction_result_handles_unreadable_fields():
    extraction = ExtractionResult(
        extractor_version="test-extractor-v0",
        bill=_valid_bill(),
        fields={
            "meter_readings.current_reading": ExtractedField(
                value=None,
                raw_value=None,
                status=FieldStatus.UNREADABLE,
                evidence="Torn corner",
            )
        },
        unreadable_fields=["meter_readings.current_reading"],
    )

    result = validate_extraction_result(extraction)

    assert result.status == ValidationStatus.INSUFFICIENT_DATA
    assert result.errors[0].code == "UNREADABLE_REQUIRED_FIELD"
    assert result.audit_input.source_extraction is not None

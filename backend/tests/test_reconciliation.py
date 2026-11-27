"""Comprehensive tests for the deterministic bill reconciliation engine."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.bill_schemas import (
    BillAmounts,
    BillingPeriod,
    ElectricityBill,
    ExtractedField,
    MeterReadings,
)
from app.domain.bill_validation import validate_bill
from app.domain.reconciliation import (
    DiscrepancyCategory,
    FindingSeverity,
    OverallAuditStatus,
    ReconciliationRequest,
    ReconciliationStatus,
    reconcile_bill,
)


def _base_reconciled_bill() -> ElectricityBill:
    return ElectricityBill(
        provider="EXAMPLE_DISCO",
        reference_number="00045123001",
        consumer_name="Redacted Consumer",
        meter_number="00987654",
        solar_net_metering=False,
        billing_period=BillingPeriod(
            billing_month="2026-10",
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
            energy_charges=Decimal("5000.00"),
            fixed_charges=Decimal("200.00"),
            taxes=Decimal("800.00"),
            arrears=Decimal("0.00"),
            adjustments=Decimal("0.00"),
            amount_payable=Decimal("6000.00"),
            currency="PKR",
        ),
    )


def test_correct_readings_and_component_arithmetic_reconciles_cleanly():
    bill = _base_reconciled_bill()

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.RECONCILED
    assert result.meter_reconciliation.status == ReconciliationStatus.MATCH
    assert result.consumption_reconciliation.status == ReconciliationStatus.MATCH
    assert result.consumption_reconciliation.expected_value == Decimal("428")
    assert result.consumption_reconciliation.difference == Decimal("0")
    assert result.bill_arithmetic_reconciliation.status == ReconciliationStatus.MATCH
    assert result.bill_arithmetic_reconciliation.expected_value == Decimal("6000.00")
    assert result.bill_arithmetic_reconciliation.difference == Decimal("0.00")
    assert result.summary.checks_performed == 3
    assert result.summary.passed_count == 3
    assert result.summary.failed_count == 0
    assert result.summary.verified_discrepancies == []


def test_incorrect_billed_units_detects_exact_discrepancy():
    bill = _base_reconciled_bill()
    bill.meter_readings.units_billed = Decimal("500")

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.DISCREPANCY_FOUND
    assert result.meter_reconciliation.status == ReconciliationStatus.MATCH
    assert result.consumption_reconciliation.status == ReconciliationStatus.MISMATCH
    assert result.consumption_reconciliation.expected_value == Decimal("428")
    assert result.consumption_reconciliation.original_bill_value == Decimal("500")
    assert result.consumption_reconciliation.difference == Decimal("72")
    assert len(result.summary.verified_discrepancies) == 1
    finding = result.summary.verified_discrepancies[0]
    assert finding.category == DiscrepancyCategory.CONSUMPTION_INCONSISTENCY
    assert finding.severity == FindingSeverity.HIGH
    assert "fraud" not in finding.explanation.lower()


def test_meter_multiplier_applied_accurately():
    bill = _base_reconciled_bill()
    bill.meter_readings.meter_multiplier = Decimal("2")
    bill.meter_readings.units_billed = Decimal("856")

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.RECONCILED
    assert result.consumption_reconciliation.expected_value == Decimal("856")


def test_missing_multiplier_is_never_assumed_to_be_one():
    bill = _base_reconciled_bill()
    bill.meter_readings.meter_multiplier = None

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.INCOMPLETE
    assert result.meter_reconciliation.status == ReconciliationStatus.INCOMPLETE
    assert result.consumption_reconciliation.status == ReconciliationStatus.INCOMPLETE
    assert "meter_readings.meter_multiplier" in result.summary.unverifiable_items


def test_missing_readings_marks_audit_incomplete():
    bill = _base_reconciled_bill()
    bill.meter_readings.previous_reading = None

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.INCOMPLETE
    assert result.meter_reconciliation.status == ReconciliationStatus.INCOMPLETE
    assert result.consumption_reconciliation.status == ReconciliationStatus.INCOMPLETE
    assert "meter_readings.previous_reading" in result.summary.unverifiable_items


def test_zero_consumption_reconciles_when_consistent():
    bill = _base_reconciled_bill()
    bill.meter_readings.current_reading = Decimal("12540")
    bill.meter_readings.units_billed = Decimal("0")
    bill.amounts.energy_charges = Decimal("0.00")
    bill.amounts.taxes = Decimal("50.00")
    bill.amounts.fixed_charges = Decimal("200.00")
    bill.amounts.amount_payable = Decimal("250.00")

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.RECONCILED
    assert result.consumption_reconciliation.expected_value == Decimal("0")


def test_negative_and_invalid_values_flagged_as_discrepancies():
    bill = _base_reconciled_bill()
    bill.meter_readings.previous_reading = Decimal("-10")
    bill.meter_readings.meter_multiplier = Decimal("0")
    bill.amounts.taxes = Decimal("-25.00")

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.DISCREPANCY_FOUND
    assert result.meter_reconciliation.status == ReconciliationStatus.MISMATCH
    assert result.consumption_reconciliation.status == ReconciliationStatus.MISMATCH
    assert result.bill_arithmetic_reconciliation.status == ReconciliationStatus.MISMATCH
    assert result.summary.failed_count == 3


def test_reading_dates_out_of_order_flagged_in_meter_reconciliation():
    bill = _base_reconciled_bill()
    bill.meter_readings.previous_reading_date = date(2026, 10, 1)
    bill.meter_readings.current_reading_date = date(2026, 9, 1)

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.DISCREPANCY_FOUND
    assert result.meter_reconciliation.status == ReconciliationStatus.MISMATCH
    assert any(
        f.code == "READING_DATES_OUT_OF_ORDER"
        for f in result.summary.verified_discrepancies
    )


def test_subtotal_not_double_counted_when_leaf_components_present():
    bill = _base_reconciled_bill()
    bill.amounts.current_charges = Decimal("6000.00")

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.RECONCILED
    assert result.bill_arithmetic_reconciliation.expected_value == Decimal("6000.00")
    assert any(
        "not added twice" in item
        for item in result.bill_arithmetic_reconciliation.evidence
    )


def test_subtotal_mode_reconciles_without_leaf_breakdown():
    bill = _base_reconciled_bill()
    bill.amounts = BillAmounts(
        current_charges=Decimal("6000.00"),
        arrears=Decimal("500.00"),
        adjustments=Decimal("-100.00"),
        amount_payable=Decimal("6400.00"),
        currency="PKR",
    )

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.RECONCILED
    assert result.bill_arithmetic_reconciliation.expected_value == Decimal("6400.00")


def test_incorrect_bill_arithmetic_detects_exact_difference():
    bill = _base_reconciled_bill()
    bill.amounts.amount_payable = Decimal("6500.00")

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.DISCREPANCY_FOUND
    assert result.bill_arithmetic_reconciliation.status == ReconciliationStatus.MISMATCH
    assert result.bill_arithmetic_reconciliation.expected_value == Decimal("6000.00")
    assert result.bill_arithmetic_reconciliation.original_bill_value == Decimal("6500.00")
    assert result.bill_arithmetic_reconciliation.difference == Decimal("500.00")


def test_after_due_date_surcharge_mismatch_detected():
    bill = _base_reconciled_bill()
    bill.amounts.late_payment_surcharge = Decimal("400.00")
    bill.amounts.amount_after_due_date = Decimal("6500.00")  # Expected 6400.00

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.DISCREPANCY_FOUND
    assert result.bill_arithmetic_reconciliation.status == ReconciliationStatus.MISMATCH
    assert any(
        f.code == "LATE_PAYMENT_SURCHARGE_MISMATCH"
        for f in result.summary.verified_discrepancies
    )


def test_missing_components_never_assumed_zero():
    bill = _base_reconciled_bill()
    bill.amounts.arrears = None
    bill.amounts.adjustments = None
    # Sum of energy+fixed+taxes happens to equal 6000, but arrears/adjustments are missing.

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.INCOMPLETE
    assert result.bill_arithmetic_reconciliation.status == ReconciliationStatus.INCOMPLETE
    assert "amounts.arrears" in result.bill_arithmetic_reconciliation.missing_information
    assert "amounts.adjustments" in result.bill_arithmetic_reconciliation.missing_information


def test_credits_rebates_arrears_and_adjustments_reconcile_precisely():
    bill = _base_reconciled_bill()
    bill.amounts = BillAmounts(
        energy_charges=Decimal("5000.00"),
        fixed_charges=Decimal("200.00"),
        taxes=Decimal("800.00"),
        fuel_adjustments=Decimal("150.25"),
        adjustments=Decimal("-50.10"),
        other_adjustments=Decimal("25.00"),
        arrears=Decimal("1000.00"),
        rebates_or_credits=Decimal("125.15"),
        other_charges={"tv_fee": Decimal("35.00"), "nj_surcharge": Decimal("65.00")},
        amount_payable=Decimal("7100.00"),
        currency="PKR",
    )

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.RECONCILED
    assert result.bill_arithmetic_reconciliation.expected_value == Decimal("7100.00")
    assert result.bill_arithmetic_reconciliation.difference == Decimal("0.00")


def test_decimal_precision_and_rounding_tolerance():
    bill = _base_reconciled_bill()
    bill.amounts = BillAmounts(
        energy_charges=Decimal("1000.10"),
        fixed_charges=Decimal("200.20"),
        taxes=Decimal("300.30"),
        arrears=Decimal("0.00"),
        adjustments=Decimal("0.00"),
        amount_payable=Decimal("1501.00"),  # +0.40 rounding difference
    )

    strict_result = reconcile_bill(bill)
    assert strict_result.bill_arithmetic_reconciliation.status == ReconciliationStatus.MISMATCH
    assert strict_result.bill_arithmetic_reconciliation.difference == Decimal("0.40")

    tolerant_result = reconcile_bill(
        ReconciliationRequest(bill=bill, rounding_tolerance=Decimal("0.50"))
    )
    assert tolerant_result.bill_arithmetic_reconciliation.status == ReconciliationStatus.MATCH
    assert tolerant_result.overall_status == OverallAuditStatus.RECONCILED_WITH_LIMITATIONS
    assert any(
        f.code == "ROUNDING_RESIDUAL_WITHIN_TOLERANCE" for f in tolerant_result.findings
    )


def test_rounding_tolerance_rejects_excessive_values():
    with pytest.raises(ValidationError):
        ReconciliationRequest(bill=_base_reconciled_bill(), rounding_tolerance=Decimal("5.00"))


def test_unsupported_calculations_rollover_and_net_metering():
    rollover_bill = _base_reconciled_bill()
    rollover_bill.meter_readings.previous_reading = Decimal("99950")
    rollover_bill.meter_readings.current_reading = Decimal("120")
    rollover_bill.meter_readings.units_billed = Decimal("170")

    rollover_result = reconcile_bill(rollover_bill)
    assert rollover_result.overall_status == OverallAuditStatus.INCOMPLETE
    assert rollover_result.meter_reconciliation.status == ReconciliationStatus.INCOMPLETE
    assert rollover_result.consumption_reconciliation.status == ReconciliationStatus.INCOMPLETE
    assert any(
        f.category == DiscrepancyCategory.UNSUPPORTED_CALCULATION
        for f in rollover_result.findings
    )

    solar_bill = _base_reconciled_bill()
    solar_bill.solar_net_metering = True

    solar_result = reconcile_bill(solar_bill)
    assert solar_result.overall_status == OverallAuditStatus.RECONCILED_WITH_LIMITATIONS
    assert any(
        f.code == "NET_METERING_UNSUPPORTED_SCOPE" for f in solar_result.findings
    )


def test_multiple_discrepancies_reported_together():
    bill = _base_reconciled_bill()
    bill.meter_readings.units_billed = Decimal("500")
    bill.amounts.amount_payable = Decimal("6500.00")

    result = reconcile_bill(bill)

    assert result.overall_status == OverallAuditStatus.DISCREPANCY_FOUND
    assert result.summary.passed_count == 1
    assert result.summary.failed_count == 2
    codes = {f.code for f in result.summary.verified_discrepancies}
    assert codes == {"BILLED_UNITS_MISMATCH", "BILL_TOTAL_MISMATCH"}


def test_needs_confirmation_overall_status_and_audit_input_handoff():
    bill = _base_reconciled_bill()
    bill.raw_extracted_fields = {
        "meter_readings.current_reading": ExtractedField(
            value=Decimal("12968"),
            raw_value="12968",
            confidence=0.45,
            evidence="Faint digit",
        )
    }
    validation = validate_bill(bill)
    result = reconcile_bill(validation.audit_input)

    assert result.overall_status == OverallAuditStatus.NEEDS_CONFIRMATION
    assert result.meter_reconciliation.status == ReconciliationStatus.NEEDS_CONFIRMATION
    assert result.consumption_reconciliation.status == ReconciliationStatus.NEEDS_CONFIRMATION
    assert result.bill_arithmetic_reconciliation.status == ReconciliationStatus.MATCH
    assert result.summary.confirmation_required_count == 2


def test_components_complete_flag_controls_custom_and_partial_bills():
    custom_bill = _base_reconciled_bill()
    custom_bill.amounts = BillAmounts(
        energy_charges=Decimal("5000.00"),
        fixed_charges=Decimal("200.00"),
        taxes=Decimal("800.00"),
        amount_payable=Decimal("6000.00"),
        components_complete=True,
    )
    assert reconcile_bill(custom_bill).overall_status == OverallAuditStatus.RECONCILED

    partial_bill = _base_reconciled_bill()
    partial_bill.amounts.components_complete = False
    partial_res = reconcile_bill(partial_bill)
    assert partial_res.overall_status == OverallAuditStatus.INCOMPLETE
    assert partial_res.bill_arithmetic_reconciliation.status == ReconciliationStatus.INCOMPLETE

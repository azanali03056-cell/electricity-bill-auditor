"""Deterministic validation and normalization for structured electricity bills.

This module validates bill data integrity, arithmetic relationships, billing dates,
required audit fields, and extraction confidence without inventing missing values,
calling external AI APIs, or assuming utility-specific tariff rules.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.domain.bill_schemas import (
    LOW_CONFIDENCE_THRESHOLD,
    AuditInput,
    BillAmounts,
    BillingPeriod,
    BillValidationResponse,
    ConfidenceCategory,
    ConfirmationRequiredField,
    ElectricityBill,
    ExtractedField,
    ExtractionResult,
    IssueSeverity,
    MeterReadings,
    ValidationIssue,
    ValidationStatus,
    ValidationSummary,
)
from app.domain.schemas import FieldStatus

REQUIRED_AUDIT_FIELDS: tuple[tuple[str, str], ...] = (
    ("provider", "Electricity provider / DISCO"),
    ("reference_number", "Consumer reference number"),
    ("billing_period.billing_month", "Billing month"),
    ("billing_period.billing_days", "Billing days"),
    ("billing_period.issue_date", "Issue date"),
    ("billing_period.due_date", "Due date"),
    ("meter_readings.previous_reading", "Previous meter reading"),
    ("meter_readings.current_reading", "Current meter reading"),
    ("meter_readings.meter_multiplier", "Meter multiplier"),
    ("meter_readings.units_billed", "Units billed"),
    ("amounts.amount_payable", "Amount payable"),
)

_MONTH_PATTERNS: tuple[str, ...] = (
    "%Y-%m",
    "%Y/%m",
    "%m-%Y",
    "%m/%Y",
    "%b-%Y",
    "%b %Y",
    "%B-%Y",
    "%B %Y",
    "%b-%y",
    "%b %y",
)


def parse_billing_month(raw_month: str | None) -> tuple[str | None, bool]:
    """Normalize supported month-year representations to YYYY-MM.

    Returns (normalized_month, is_valid). Null returns (None, True).
    Unparseable inputs preserve the original value and return is_valid=False.
    """
    if raw_month is None:
        return None, True
    cleaned = re.sub(r"\s+", " ", raw_month.strip())
    if not cleaned:
        return None, True

    # Handle numeric forms strictly so single-digit or out-of-range months fail predictably.
    if re.fullmatch(r"\d{4}[-/]\d{1,2}", cleaned):
        parts = re.split(r"[-/]", cleaned)
        year, month = int(parts[0]), int(parts[1])
        if 1900 <= year <= 2100 and 1 <= month <= 12:
            return f"{year:04d}-{month:02d}", True
        return raw_month, False

    if re.fullmatch(r"\d{1,2}[-/]\d{4}", cleaned):
        parts = re.split(r"[-/]", cleaned)
        month, year = int(parts[0]), int(parts[1])
        if 1900 <= year <= 2100 and 1 <= month <= 12:
            return f"{year:04d}-{month:02d}", True
        return raw_month, False

    for fmt in _MONTH_PATTERNS[4:]:
        try:
            parsed = datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
        if 1900 <= parsed.year <= 2100:
            return f"{parsed.year:04d}-{parsed.month:02d}", True
    return raw_month, False


def _get_field_value(bill: ElectricityBill, path: str) -> Any:
    """Resolve a dotted field path on an ElectricityBill."""
    current: Any = bill
    for segment in path.split("."):
        current = getattr(current, segment)
    return current


def _merge_extracted_fields(
    bill: ElectricityBill,
    extraction_fields: dict[str, ExtractedField] | None = None,
) -> dict[str, ExtractedField]:
    """Combine bill.raw_extracted_fields and ExtractionResult.fields without mutation."""
    merged: dict[str, ExtractedField] = dict(bill.raw_extracted_fields)
    if extraction_fields:
        for key, field in extraction_fields.items():
            merged.setdefault(key, field)
    return merged


def normalize_bill(bill: ElectricityBill) -> tuple[ElectricityBill, dict[str, Any], bool]:
    """Produce a normalized bill copy while preserving original extracted values."""
    original_values: dict[str, Any] = {}
    normalized = bill.model_copy(deep=True)

    raw_month = normalized.billing_period.billing_month
    normalized_month, month_valid = parse_billing_month(raw_month)
    if raw_month is not None and normalized_month != raw_month:
        original_values["billing_period.billing_month"] = raw_month
        normalized.billing_period.billing_month = normalized_month

    for key, extracted in bill.raw_extracted_fields.items():
        if extracted.raw_value is not None:
            original_values[f"raw_extracted_fields.{key}"] = extracted.raw_value

    return normalized, original_values, month_valid


def _collect_confirmation_requirements(
    extracted_fields: dict[str, ExtractedField],
) -> tuple[list[str], list[ConfirmationRequiredField]]:
    """Inspect extracted fields for confirmed vs low-confidence/unconfirmed entries."""
    confirmed: list[str] = []
    requiring_confirmation: list[ConfirmationRequiredField] = []

    for key in sorted(extracted_fields):
        item = extracted_fields[key]
        field_path = item.field_name or key

        if item.confirmed_by_user or item.status == FieldStatus.CONFIRMED:
            confirmed.append(field_path)
            continue

        if item.status in {FieldStatus.MISSING, FieldStatus.UNREADABLE}:
            continue

        needs_confirmation = bool(
            item.requires_confirmation
            or item.status == FieldStatus.NEEDS_CONFIRMATION
            or item.confidence_category == ConfidenceCategory.LOW
            or (
                item.confidence is not None
                and item.confidence < LOW_CONFIDENCE_THRESHOLD
            )
        )
        if not needs_confirmation:
            continue

        if (
            item.confidence_category == ConfidenceCategory.LOW
            or (item.confidence is not None and item.confidence < LOW_CONFIDENCE_THRESHOLD)
        ):
            reason = "Extracted value has low confidence and requires user confirmation."
        elif item.confidence_category == ConfidenceCategory.MEDIUM:
            reason = "Extracted value has medium confidence and requires user confirmation."
        elif item.status == FieldStatus.NEEDS_CONFIRMATION:
            reason = "Field is marked NEEDS_CONFIRMATION."
        elif item.confidence is None and item.value is not None:
            reason = "Extracted value has no confidence score and requires user confirmation."
        else:
            reason = "Field requires user confirmation."

        requiring_confirmation.append(
            ConfirmationRequiredField(
                field=field_path,
                reason=reason,
                value=item.value,
                raw_value=item.raw_value,
                confidence=item.confidence,
                confidence_category=item.confidence_category or ConfidenceCategory.UNKNOWN,
                evidence=item.evidence,
            )
        )

    return confirmed, requiring_confirmation


def _check_required_fields(
    bill: ElectricityBill,
    extracted_fields: dict[str, ExtractedField],
    unreadable_fields: set[str] | None = None,
) -> tuple[list[ValidationIssue], list[str]]:
    """Check presence of all required audit fields."""
    issues: list[ValidationIssue] = []
    missing_paths: list[str] = []
    unreadable_set = unreadable_fields or set()

    for path, label in REQUIRED_AUDIT_FIELDS:
        value = _get_field_value(bill, path)
        extracted = extracted_fields.get(path)

        if path in unreadable_set or (
            extracted is not None and extracted.status == FieldStatus.UNREADABLE
        ):
            missing_paths.append(path)
            issues.append(
                ValidationIssue(
                    code="UNREADABLE_REQUIRED_FIELD",
                    severity=IssueSeverity.ERROR,
                    field=path,
                    message=f"{label} is marked unreadable and is required for audit.",
                    observed_value=None,
                    expected_rule="Legible non-null value required",
                )
            )
            continue

        if value is None or (
            extracted is not None and extracted.status == FieldStatus.MISSING
        ):
            missing_paths.append(path)
            issues.append(
                ValidationIssue(
                    code="MISSING_REQUIRED_FIELD",
                    severity=IssueSeverity.ERROR,
                    field=path,
                    message=f"{label} is missing and is required for audit.",
                    observed_value=None,
                    expected_rule="Non-null value required",
                )
            )

    return issues, missing_paths


def _check_meter_readings(readings: MeterReadings) -> list[ValidationIssue]:
    """Validate meter readings, multiplier, reading dates, and billed units."""
    issues: list[ValidationIssue] = []

    non_negative_checks = (
        ("meter_readings.previous_reading", readings.previous_reading, "NEGATIVE_PREVIOUS_READING", "Previous meter reading cannot be negative."),
        ("meter_readings.current_reading", readings.current_reading, "NEGATIVE_CURRENT_READING", "Current meter reading cannot be negative."),
        ("meter_readings.units_billed", readings.units_billed, "NEGATIVE_UNITS_BILLED", "Units billed cannot be negative."),
    )
    has_negative_reading = False
    for field_path, val, code, msg in non_negative_checks:
        if val is not None and val < 0:
            has_negative_reading = True
            issues.append(
                ValidationIssue(
                    code=code,
                    severity=IssueSeverity.ERROR,
                    field=field_path,
                    message=msg,
                    observed_value=str(val),
                    expected_rule="Value >= 0",
                )
            )

    if readings.meter_multiplier is not None and readings.meter_multiplier <= 0:
        issues.append(
            ValidationIssue(
                code="INVALID_METER_MULTIPLIER",
                severity=IssueSeverity.ERROR,
                field="meter_readings.meter_multiplier",
                message="Meter multiplier must be greater than zero.",
                observed_value=str(readings.meter_multiplier),
                expected_rule="meter_multiplier > 0",
            )
        )

    if (
        readings.previous_reading_date is not None
        and readings.current_reading_date is not None
        and readings.current_reading_date < readings.previous_reading_date
    ):
        issues.append(
            ValidationIssue(
                code="READING_DATES_OUT_OF_ORDER",
                severity=IssueSeverity.ERROR,
                field="meter_readings.current_reading_date",
                message="Current reading date cannot be earlier than previous reading date.",
                observed_value=readings.current_reading_date.isoformat(),
                expected_rule=f"current_reading_date >= {readings.previous_reading_date.isoformat()}",
            )
        )

    if (
        not has_negative_reading
        and readings.previous_reading is not None
        and readings.current_reading is not None
    ):
        if readings.current_reading < readings.previous_reading:
            issues.append(
                ValidationIssue(
                    code="CURRENT_READING_BELOW_PREVIOUS",
                    severity=IssueSeverity.ERROR,
                    field="meter_readings.current_reading",
                    message=(
                        "Current reading is lower than previous reading. "
                        "Rollover, meter replacement, or reading typo must be verified before consumption calculation."
                    ),
                    observed_value=str(readings.current_reading),
                    expected_rule=f"current_reading >= {readings.previous_reading}",
                )
            )
        elif (
            readings.meter_multiplier is not None
            and readings.meter_multiplier > 0
            and readings.units_billed is not None
            and readings.units_billed >= 0
        ):
            expected_units = (
                readings.current_reading - readings.previous_reading
            ) * readings.meter_multiplier
            if readings.units_billed != expected_units:
                issues.append(
                    ValidationIssue(
                        code="UNITS_MISMATCH",
                        severity=IssueSeverity.ERROR,
                        field="meter_readings.units_billed",
                        message=(
                            f"Units billed ({readings.units_billed}) do not match "
                            f"(current_reading - previous_reading) * meter_multiplier ({expected_units})."
                        ),
                        observed_value=str(readings.units_billed),
                        expected_rule=str(expected_units),
                    )
                )

    return issues


def _check_billing_period(
    period: BillingPeriod,
    billing_month_valid: bool,
) -> list[ValidationIssue]:
    """Validate billing month, date ordering, and billing_days consistency."""
    issues: list[ValidationIssue] = []

    if not billing_month_valid:
        issues.append(
            ValidationIssue(
                code="INVALID_BILLING_MONTH",
                severity=IssueSeverity.ERROR,
                field="billing_period.billing_month",
                message="Billing month could not be parsed as a valid month and year.",
                observed_value=period.billing_month,
                expected_rule="Valid month-year (e.g., YYYY-MM or OCT-2026)",
            )
        )

    if period.billing_days is not None and period.billing_days <= 0:
        issues.append(
            ValidationIssue(
                code="INVALID_BILLING_DAYS",
                severity=IssueSeverity.ERROR,
                field="billing_period.billing_days",
                message="Billing days must be a positive integer.",
                observed_value=period.billing_days,
                expected_rule="billing_days > 0",
            )
        )

    if period.start_date is not None and period.end_date is not None:
        if period.end_date < period.start_date:
            issues.append(
                ValidationIssue(
                    code="END_DATE_BEFORE_START_DATE",
                    severity=IssueSeverity.ERROR,
                    field="billing_period.end_date",
                    message="Billing period end_date cannot be earlier than start_date.",
                    observed_value=period.end_date.isoformat(),
                    expected_rule=f"end_date >= {period.start_date.isoformat()}",
                )
            )
        elif period.billing_days is not None and period.billing_days > 0:
            exclusive_days = (period.end_date - period.start_date).days
            inclusive_days = exclusive_days + 1
            if period.billing_days not in {exclusive_days, inclusive_days}:
                issues.append(
                    ValidationIssue(
                        code="BILLING_DAYS_MISMATCH",
                        severity=IssueSeverity.ERROR,
                        field="billing_period.billing_days",
                        message=(
                            f"Billing days ({period.billing_days}) are inconsistent with billing dates "
                            f"{period.start_date.isoformat()} to {period.end_date.isoformat()}."
                        ),
                        observed_value=period.billing_days,
                        expected_rule=f"{exclusive_days} (exclusive) or {inclusive_days} (inclusive)",
                    )
                )
    elif (period.start_date is None) != (period.end_date is None):
        issues.append(
            ValidationIssue(
                code="INCOMPLETE_BILLING_DATES",
                severity=IssueSeverity.WARNING,
                field="billing_period",
                message="Only one of start_date or end_date was provided; billing_days cannot be cross-checked against dates.",
            )
        )

    if period.billing_days is not None and period.billing_days > 0:
        if period.billing_days > 62 or (
            (period.start_date is None or period.end_date is None)
            and (period.billing_days < 20 or period.billing_days > 45)
        ):
            issues.append(
                ValidationIssue(
                    code="UNUSUAL_BILLING_DAYS",
                    severity=IssueSeverity.WARNING,
                    field="billing_period.billing_days",
                    message=(
                        f"Billing days ({period.billing_days}) fall outside a typical monthly range; "
                        "verify reading dates on the bill."
                    ),
                    observed_value=period.billing_days,
                )
            )

    if period.issue_date is not None and period.due_date is not None:
        if period.due_date < period.issue_date:
            issues.append(
                ValidationIssue(
                    code="DUE_DATE_BEFORE_ISSUE_DATE",
                    severity=IssueSeverity.ERROR,
                    field="billing_period.due_date",
                    message="Due date cannot be earlier than issue date.",
                    observed_value=period.due_date.isoformat(),
                    expected_rule=f"due_date >= {period.issue_date.isoformat()}",
                )
            )
        elif period.due_date == period.issue_date:
            issues.append(
                ValidationIssue(
                    code="ZERO_PAYMENT_WINDOW",
                    severity=IssueSeverity.WARNING,
                    field="billing_period.due_date",
                    message="Due date is identical to issue date (zero payment window).",
                    observed_value=period.due_date.isoformat(),
                )
            )

    if period.issue_date is not None:
        if period.start_date is not None and period.issue_date < period.start_date:
            issues.append(
                ValidationIssue(
                    code="ISSUE_DATE_BEFORE_BILLING_START",
                    severity=IssueSeverity.ERROR,
                    field="billing_period.issue_date",
                    message="Issue date cannot be earlier than billing period start_date.",
                    observed_value=period.issue_date.isoformat(),
                    expected_rule=f"issue_date >= {period.start_date.isoformat()}",
                )
            )
        elif period.end_date is not None and period.issue_date < period.end_date:
            issues.append(
                ValidationIssue(
                    code="ISSUE_DATE_BEFORE_BILLING_END",
                    severity=IssueSeverity.WARNING,
                    field="billing_period.issue_date",
                    message="Issue date is earlier than billing period end_date; verify billing dates.",
                    observed_value=period.issue_date.isoformat(),
                )
            )

    return issues


def _check_amounts(amounts: BillAmounts, readings: MeterReadings) -> list[ValidationIssue]:
    """Validate non-negativity and arithmetic consistency of bill amounts."""
    issues: list[ValidationIssue] = []

    non_negative_fields = (
        ("amounts.amount_payable", amounts.amount_payable, "NEGATIVE_AMOUNT_PAYABLE", "Amount payable cannot be negative."),
        ("amounts.taxes", amounts.taxes, "NEGATIVE_TAXES", "Taxes cannot be negative."),
        ("amounts.fixed_charges", amounts.fixed_charges, "NEGATIVE_FIXED_CHARGES", "Fixed charges cannot be negative."),
        ("amounts.energy_charges", amounts.energy_charges, "NEGATIVE_ENERGY_CHARGES", "Energy charges cannot be negative."),
        ("amounts.current_charges", amounts.current_charges, "NEGATIVE_CURRENT_CHARGES", "Current charges cannot be negative."),
        ("amounts.rebates_or_credits", amounts.rebates_or_credits, "NEGATIVE_REBATE_OR_CREDIT", "Rebates or credits must be expressed as a non-negative deduction."),
        ("amounts.late_payment_surcharge", amounts.late_payment_surcharge, "NEGATIVE_LATE_PAYMENT_SURCHARGE", "Late payment surcharge cannot be negative."),
        ("amounts.amount_after_due_date", amounts.amount_after_due_date, "NEGATIVE_AMOUNT_AFTER_DUE_DATE", "Amount after due date cannot be negative."),
    )
    for path, val, code, msg in non_negative_fields:
        if val is not None and val < 0:
            issues.append(
                ValidationIssue(
                    code=code,
                    severity=IssueSeverity.ERROR,
                    field=path,
                    message=msg,
                    observed_value=str(val),
                    expected_rule="Value >= 0",
                )
            )

    if amounts.other_charges:
        for charge_name, charge_val in amounts.other_charges.items():
            if charge_val < 0:
                issues.append(
                    ValidationIssue(
                        code="NEGATIVE_OTHER_CHARGE",
                        severity=IssueSeverity.ERROR,
                        field=f"amounts.other_charges.{charge_name}",
                        message=f"Other charge '{charge_name}' cannot be negative; use adjustments or rebates_or_credits for deductions.",
                        observed_value=str(charge_val),
                        expected_rule="Value >= 0",
                    )
                )

    if amounts.arrears is not None and amounts.arrears < 0:
        issues.append(
            ValidationIssue(
                code="NEGATIVE_ARREARS",
                severity=IssueSeverity.WARNING,
                field="amounts.arrears",
                message="Negative arrears may represent a credit balance; verify against the prior bill.",
                observed_value=str(amounts.arrears),
            )
        )

    if amounts.amount_payable is not None and amounts.amount_after_due_date is not None:
        if amounts.amount_after_due_date < amounts.amount_payable:
            issues.append(
                ValidationIssue(
                    code="AMOUNT_AFTER_DUE_DATE_LESS_THAN_PAYABLE",
                    severity=IssueSeverity.ERROR,
                    field="amounts.amount_after_due_date",
                    message="Amount after due date cannot be lower than amount payable.",
                    observed_value=str(amounts.amount_after_due_date),
                    expected_rule=f"amount_after_due_date >= {amounts.amount_payable}",
                )
            )
        elif (
            amounts.late_payment_surcharge is not None
            and amounts.late_payment_surcharge >= 0
            and amounts.amount_payable >= 0
            and amounts.amount_payable + amounts.late_payment_surcharge
            != amounts.amount_after_due_date
        ):
            expected_after = amounts.amount_payable + amounts.late_payment_surcharge
            issues.append(
                ValidationIssue(
                    code="LATE_PAYMENT_SURCHARGE_MISMATCH",
                    severity=IssueSeverity.ERROR,
                    field="amounts.amount_after_due_date",
                    message=(
                        f"Amount after due date ({amounts.amount_after_due_date}) does not equal "
                        f"amount_payable + late_payment_surcharge ({expected_after})."
                    ),
                    observed_value=str(amounts.amount_after_due_date),
                    expected_rule=str(expected_after),
                )
            )

    if amounts.current_charges is not None and amounts.current_charges >= 0:
        current_subcomponents = sum(
            (val for val in (amounts.energy_charges, amounts.fixed_charges, amounts.taxes) if val is not None and val >= 0),
            Decimal("0"),
        )
        if current_subcomponents > amounts.current_charges:
            issues.append(
                ValidationIssue(
                    code="CONTRADICTORY_CURRENT_CHARGES",
                    severity=IssueSeverity.ERROR,
                    field="amounts.current_charges",
                    message=(
                        f"Sum of positive current-period components ({current_subcomponents}) "
                        f"exceeds current_charges ({amounts.current_charges})."
                    ),
                    observed_value=str(amounts.current_charges),
                    expected_rule=f"current_charges >= {current_subcomponents}",
                )
            )

    if amounts.amount_payable is not None and amounts.amount_payable >= 0:
        if (
            amounts.current_charges is not None
            and amounts.current_charges >= 0
            and amounts.arrears is not None
            and amounts.adjustments is not None
        ):
            expected_payable = amounts.current_charges + amounts.arrears + amounts.adjustments
            if expected_payable > amounts.amount_payable:
                issues.append(
                    ValidationIssue(
                        code="CONTRADICTORY_AMOUNTS",
                        severity=IssueSeverity.ERROR,
                        field="amounts.amount_payable",
                        message=(
                            f"current_charges + arrears + adjustments ({expected_payable}) "
                            f"exceeds amount_payable ({amounts.amount_payable})."
                        ),
                        observed_value=str(amounts.amount_payable),
                        expected_rule=f"amount_payable >= {expected_payable}",
                    )
                )
            elif expected_payable < amounts.amount_payable:
                issues.append(
                    ValidationIssue(
                        code="UNEXPLAINED_AMOUNT_DIFFERENCE",
                        severity=IssueSeverity.WARNING,
                        field="amounts.amount_payable",
                        message=(
                            f"amount_payable ({amounts.amount_payable}) exceeds current_charges + arrears + adjustments "
                            f"({expected_payable}); additional line items or rounding may exist."
                        ),
                        observed_value=str(amounts.amount_payable),
                    )
                )
        else:
            other_charges_sum = (
                sum(amounts.other_charges.values(), Decimal("0"))
                if amounts.other_charges
                else Decimal("0")
            )
            rebate_deduction = (
                amounts.rebates_or_credits
                if amounts.rebates_or_credits is not None and amounts.rebates_or_credits >= 0
                else Decimal("0")
            )
            known_components = [
                amounts.arrears if amounts.arrears is not None else Decimal("0"),
                amounts.fixed_charges if amounts.fixed_charges is not None and amounts.fixed_charges >= 0 else Decimal("0"),
                amounts.taxes if amounts.taxes is not None and amounts.taxes >= 0 else Decimal("0"),
                amounts.energy_charges if amounts.energy_charges is not None and amounts.energy_charges >= 0 else Decimal("0"),
                amounts.fuel_adjustments if amounts.fuel_adjustments is not None else Decimal("0"),
                amounts.adjustments if amounts.adjustments is not None else Decimal("0"),
                amounts.other_adjustments if amounts.other_adjustments is not None else Decimal("0"),
                other_charges_sum,
                -rebate_deduction,
            ]
            known_floor = sum(known_components, Decimal("0"))
            if known_floor > amounts.amount_payable:
                issues.append(
                    ValidationIssue(
                        code="CONTRADICTORY_AMOUNTS",
                        severity=IssueSeverity.ERROR,
                        field="amounts.amount_payable",
                        message=(
                            f"Sum of known bill components ({known_floor}) exceeds amount_payable ({amounts.amount_payable})."
                        ),
                        observed_value=str(amounts.amount_payable),
                        expected_rule=f"amount_payable >= {known_floor}",
                    )
                )
            elif (
                amounts.energy_charges is not None
                and amounts.fixed_charges is not None
                and amounts.taxes is not None
                and amounts.arrears is not None
                and amounts.adjustments is not None
                and known_floor < amounts.amount_payable
            ):
                issues.append(
                    ValidationIssue(
                        code="UNEXPLAINED_AMOUNT_DIFFERENCE",
                        severity=IssueSeverity.WARNING,
                        field="amounts.amount_payable",
                        message=(
                            f"amount_payable ({amounts.amount_payable}) exceeds the sum of provided line items "
                            f"({known_floor}); additional surcharges or adjustments may exist on the bill."
                        ),
                        observed_value=str(amounts.amount_payable),
                    )
                )

    if (
        readings.units_billed == Decimal("0")
        and amounts.amount_payable is not None
        and amounts.amount_payable > 0
        and (amounts.fixed_charges or Decimal("0")) == 0
        and (amounts.arrears or Decimal("0")) <= 0
        and (amounts.taxes or Decimal("0")) == 0
        and (amounts.adjustments or Decimal("0")) <= 0
    ):
        issues.append(
            ValidationIssue(
                code="ZERO_CONSUMPTION_WITH_PAYABLE_AMOUNT",
                severity=IssueSeverity.WARNING,
                field="amounts.amount_payable",
                message=(
                    "Units billed is 0 while amount_payable is positive and no fixed charges, taxes, or arrears are recorded."
                ),
                observed_value=str(amounts.amount_payable),
            )
        )

    return issues


def _determine_validation_status(
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
    fields_requiring_confirmation: list[ConfirmationRequiredField],
) -> ValidationStatus:
    """Resolve the overall ValidationStatus from errors, confirmation needs, and warnings."""
    missing_codes = {"MISSING_REQUIRED_FIELD", "UNREADABLE_REQUIRED_FIELD"}
    non_missing_errors = [err for err in errors if err.code not in missing_codes]

    if non_missing_errors:
        return ValidationStatus.INVALID
    if errors:
        return ValidationStatus.INSUFFICIENT_DATA
    if fields_requiring_confirmation:
        return ValidationStatus.REQUIRES_USER_CONFIRMATION
    if warnings:
        return ValidationStatus.VALID_WITH_WARNINGS
    return ValidationStatus.VALID


def _build_summary_message(
    status: ValidationStatus,
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
    confirmations: list[ConfirmationRequiredField],
    missing_fields: list[str],
) -> str:
    if status == ValidationStatus.INVALID:
        return (
            f"Bill validation failed with {len(errors)} blocking error(s)"
            + (
                f" and {len(confirmations)} field(s) requiring confirmation."
                if confirmations
                else "."
            )
        )
    if status == ValidationStatus.INSUFFICIENT_DATA:
        return (
            f"Bill lacks {len(missing_fields)} required audit field(s): "
            f"{', '.join(missing_fields)}."
        )
    if status == ValidationStatus.REQUIRES_USER_CONFIRMATION:
        return (
            f"Bill structure and arithmetic passed, but {len(confirmations)} field(s) "
            "require user confirmation before audit."
        )
    if status == ValidationStatus.VALID_WITH_WARNINGS:
        return f"Bill is valid for audit with {len(warnings)} warning(s)."
    return "Bill passed all schema and data-integrity checks."


def build_audit_input(
    validation: BillValidationResponse,
    source_extraction: ExtractionResult | None = None,
    confirmed_fields: list[str] | None = None,
) -> AuditInput:
    """Build an AuditInput handoff object from a validation response."""
    return AuditInput(
        bill=validation.normalized_bill,
        validation_status=validation.status,
        is_ready_for_audit=validation.summary.ready_for_audit,
        confirmed_fields=confirmed_fields or [],
        fields_requiring_confirmation=[
            item.field for item in validation.fields_requiring_confirmation
        ],
        blocking_issues=validation.errors,
        warnings=validation.warnings,
        source_extraction=source_extraction,
    )


def _run_validation(
    bill: ElectricityBill,
    extra_extracted_fields: dict[str, ExtractedField] | None = None,
    unreadable_fields: list[str] | None = None,
    source_extraction: ExtractionResult | None = None,
) -> BillValidationResponse:
    """Core deterministic validation pipeline shared by direct and extraction entrypoints."""
    normalized_bill, original_values, month_valid = normalize_bill(bill)
    merged_extracted = _merge_extracted_fields(normalized_bill, extra_extracted_fields)

    confirmed_fields, fields_requiring_confirmation = _collect_confirmation_requirements(
        merged_extracted
    )

    all_issues: list[ValidationIssue] = []
    required_issues, missing_required_fields = _check_required_fields(
        normalized_bill,
        merged_extracted,
        set(unreadable_fields or []),
    )
    all_issues.extend(required_issues)
    all_issues.extend(_check_meter_readings(normalized_bill.meter_readings))
    all_issues.extend(
        _check_billing_period(normalized_bill.billing_period, month_valid)
    )
    all_issues.extend(
        _check_amounts(normalized_bill.amounts, normalized_bill.meter_readings)
    )

    if normalized_bill.solar_net_metering is True:
        all_issues.append(
            ValidationIssue(
                code="NET_METERING_UNSUPPORTED_SCOPE",
                severity=IssueSeverity.WARNING,
                field="solar_net_metering",
                message=(
                    "Solar/net-metering bills are outside the currently verified audit scope; "
                    "export credits and net-metering rules are not evaluated."
                ),
                observed_value=True,
            )
        )

    errors = [issue for issue in all_issues if issue.severity == IssueSeverity.ERROR]
    warnings = [issue for issue in all_issues if issue.severity == IssueSeverity.WARNING]

    status = _determine_validation_status(
        errors=errors,
        warnings=warnings,
        fields_requiring_confirmation=fields_requiring_confirmation,
    )
    ready_for_audit = status in {
        ValidationStatus.VALID,
        ValidationStatus.VALID_WITH_WARNINGS,
    }
    checks_performed = [
        "required_audit_fields",
        "extraction_confidence_and_confirmation",
        "meter_readings_and_units",
        "billing_period_and_dates",
        "bill_amounts_consistency",
        "supported_scope_checks",
    ]
    summary = ValidationSummary(
        status=status,
        is_valid=ready_for_audit,
        ready_for_audit=ready_for_audit,
        error_count=len(errors),
        warning_count=len(warnings),
        confirmation_required_count=len(fields_requiring_confirmation),
        missing_required_fields=missing_required_fields,
        checks_performed=checks_performed,
        message=_build_summary_message(
            status=status,
            errors=errors,
            warnings=warnings,
            confirmations=fields_requiring_confirmation,
            missing_fields=missing_required_fields,
        ),
    )

    audit_input = AuditInput(
        bill=normalized_bill,
        validation_status=status,
        is_ready_for_audit=ready_for_audit,
        confirmed_fields=confirmed_fields,
        fields_requiring_confirmation=[
            item.field for item in fields_requiring_confirmation
        ],
        blocking_issues=errors,
        warnings=warnings,
        source_extraction=source_extraction,
    )

    return BillValidationResponse(
        normalized_bill=normalized_bill,
        original_values=original_values,
        status=status,
        errors=errors,
        warnings=warnings,
        fields_requiring_confirmation=fields_requiring_confirmation,
        summary=summary,
        audit_input=audit_input,
    )


def validate_bill(bill: ElectricityBill) -> BillValidationResponse:
    """Validate and normalize a structured ElectricityBill deterministically."""
    return _run_validation(bill=bill)


def validate_extraction_result(extraction: ExtractionResult) -> BillValidationResponse:
    """Validate and normalize an ExtractionResult from an upstream extraction pipeline."""
    return _run_validation(
        bill=extraction.bill,
        extra_extracted_fields=extraction.fields,
        unreadable_fields=extraction.unreadable_fields,
        source_extraction=extraction,
    )

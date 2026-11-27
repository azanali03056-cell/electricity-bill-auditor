"""Deterministic electricity bill reconciliation engine.

Independently verifies mathematical consistency between meter readings, billed
units, provided bill components, and payable amounts using Decimal arithmetic.
Reuses existing validation (app.domain.bill_validation) and consumption
calculation (app.domain.consumption) modules without tariff or AI assumptions.
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.bill_schemas import (
    AuditInput,
    BillAmounts,
    BillValidationResponse,
    ElectricityBill,
    ExtractedField,
    _validate_finite_decimal,
)
from app.domain.bill_validation import validate_bill
from app.domain.consumption import calculate_consumption
from app.domain.schemas import (
    CheckStatus,
    ConsumptionRequest,
    FieldStatus,
    MeterMultiplierField,
    NumericBillField,
)

CORE_ARITHMETIC_FIELDS: tuple[str, ...] = (
    "energy_charges",
    "fixed_charges",
    "taxes",
    "arrears",
    "adjustments",
)


class ReconciliationStatus(str, Enum):
    """Explicit outcome state for an individual reconciliation check."""

    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    INCOMPLETE = "INCOMPLETE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"


class DiscrepancyCategory(str, Enum):
    """Deterministic classification for reconciliation findings."""

    ARITHMETIC_INCONSISTENCY = "ARITHMETIC_INCONSISTENCY"
    METER_READING_INCONSISTENCY = "METER_READING_INCONSISTENCY"
    CONSUMPTION_INCONSISTENCY = "CONSUMPTION_INCONSISTENCY"
    AMOUNT_INCONSISTENCY = "AMOUNT_INCONSISTENCY"
    MISSING_INFORMATION = "MISSING_INFORMATION"
    UNSUPPORTED_CALCULATION = "UNSUPPORTED_CALCULATION"
    USER_CONFIRMATION_REQUIRED = "USER_CONFIRMATION_REQUIRED"


class FindingSeverity(str, Enum):
    """Transparent severity levels assigned by deterministic rules."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


class OverallAuditStatus(str, Enum):
    """Overall reconciliation status; incomplete audits never resolve as clean."""

    RECONCILED = "RECONCILED"
    RECONCILED_WITH_LIMITATIONS = "RECONCILED_WITH_LIMITATIONS"
    DISCREPANCY_FOUND = "DISCREPANCY_FOUND"
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"
    INCOMPLETE = "INCOMPLETE"


class ReconciliationCheckResult(BaseModel):
    """Structured result for a single deterministic reconciliation check."""

    model_config = ConfigDict(extra="forbid")

    reconciliation_type: str
    status: ReconciliationStatus
    expected_value: Decimal | str | None = None
    original_bill_value: Decimal | str | None = None
    difference: Decimal | None = None
    unit_or_currency: str | None = None
    formula: str | None = None
    explanation: str
    evidence: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    components_used: dict[str, Decimal | None] = Field(default_factory=dict)


class DiscrepancyFinding(BaseModel):
    """Traceable finding produced during deterministic bill reconciliation."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str
    reconciliation_type: str
    category: DiscrepancyCategory
    severity: FindingSeverity
    code: str
    field: str
    expected_value: Decimal | str | None = None
    observed_value: Decimal | str | None = None
    difference: Decimal | None = None
    explanation: str
    evidence: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AuditSummary(BaseModel):
    """Aggregate summary across all checks, discrepancies, and limitations."""

    model_config = ConfigDict(extra="forbid")

    overall_status: OverallAuditStatus
    checks_performed: int
    passed_count: int
    failed_count: int
    incomplete_count: int
    confirmation_required_count: int
    not_applicable_count: int
    findings: list[DiscrepancyFinding] = Field(default_factory=list)
    verified_discrepancies: list[DiscrepancyFinding] = Field(default_factory=list)
    unverifiable_items: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ReconciliationRequest(BaseModel):
    """Optional wrapper allowing explicit rounding tolerance configuration."""

    model_config = ConfigDict(extra="forbid")

    bill: ElectricityBill | None = None
    audit_input: AuditInput | None = None
    rounding_tolerance: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        le=Decimal("1.00"),
    )

    @field_validator("rounding_tolerance", mode="before")
    @classmethod
    def check_rounding_tolerance(cls, value: Any) -> Decimal:
        parsed = _validate_finite_decimal(value)
        if parsed is None:
            return Decimal("0.00")
        return parsed

    @model_validator(mode="after")
    def verify_single_bill_source(self) -> "ReconciliationRequest":
        if (self.bill is None) == (self.audit_input is None):
            raise ValueError("Provide exactly one of 'bill' or 'audit_input'.")
        return self


class BillReconciliationResponse(BaseModel):
    """Full response returned by the deterministic reconciliation engine and endpoint."""

    model_config = ConfigDict(extra="forbid")

    validation_status: str
    meter_reconciliation: ReconciliationCheckResult
    consumption_reconciliation: ReconciliationCheckResult
    bill_arithmetic_reconciliation: ReconciliationCheckResult
    findings: list[DiscrepancyFinding] = Field(default_factory=list)
    overall_status: OverallAuditStatus
    summary: AuditSummary
    limitations: list[str] = Field(default_factory=list)


def _field_status_for(
    field_path: str,
    value: Decimal | None,
    extracted_fields: dict[str, ExtractedField],
    confirmed_set: set[str],
    unconfirmed_set: set[str],
) -> FieldStatus:
    """Resolve FieldStatus for consumption.py without guessing missing values."""
    extracted = extracted_fields.get(field_path)
    if extracted is not None and extracted.status == FieldStatus.UNREADABLE:
        return FieldStatus.UNREADABLE
    if value is None or (extracted is not None and extracted.status == FieldStatus.MISSING):
        return FieldStatus.MISSING
    if field_path in unconfirmed_set and field_path not in confirmed_set:
        return FieldStatus.NEEDS_CONFIRMATION
    if extracted is not None and extracted.requires_confirmation and not extracted.confirmed_by_user:
        if field_path not in confirmed_set:
            return FieldStatus.NEEDS_CONFIRMATION
    return FieldStatus.CONFIRMED


def _collect_field_confirmation_sets(
    validation: BillValidationResponse,
    audit_input: AuditInput | None,
) -> tuple[set[str], set[str]]:
    confirmed = set(validation.audit_input.confirmed_fields)
    unconfirmed = {item.field for item in validation.fields_requiring_confirmation}
    if audit_input is not None:
        confirmed.update(audit_input.confirmed_fields)
        unconfirmed.update(audit_input.fields_requiring_confirmation)
        unconfirmed.difference_update(confirmed)
    return confirmed, unconfirmed


def reconcile_meter_readings(
    bill: ElectricityBill,
    validation: BillValidationResponse,
    confirmed_set: set[str],
    unconfirmed_set: set[str],
) -> tuple[ReconciliationCheckResult, list[DiscrepancyFinding]]:
    """Verify non-negativity, multiplier validity, reading dates, and progression."""
    readings = bill.meter_readings
    findings: list[DiscrepancyFinding] = []
    components_used: dict[str, Decimal | None] = {
        "previous_reading": readings.previous_reading,
        "current_reading": readings.current_reading,
        "meter_multiplier": readings.meter_multiplier,
    }

    invalid_reasons: list[str] = []
    if readings.previous_reading is not None and readings.previous_reading < 0:
        invalid_reasons.append("Previous reading is negative.")
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-METER-001",
                reconciliation_type="meter_reconciliation",
                category=DiscrepancyCategory.METER_READING_INCONSISTENCY,
                severity=FindingSeverity.HIGH,
                code="NEGATIVE_PREVIOUS_READING",
                field="meter_readings.previous_reading",
                expected_value=">= 0",
                observed_value=readings.previous_reading,
                explanation="Previous meter reading is negative, which is not a valid non-negative meter reading.",
                evidence=[f"previous_reading={readings.previous_reading}"],
            )
        )
    if readings.current_reading is not None and readings.current_reading < 0:
        invalid_reasons.append("Current reading is negative.")
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-METER-002",
                reconciliation_type="meter_reconciliation",
                category=DiscrepancyCategory.METER_READING_INCONSISTENCY,
                severity=FindingSeverity.HIGH,
                code="NEGATIVE_CURRENT_READING",
                field="meter_readings.current_reading",
                expected_value=">= 0",
                observed_value=readings.current_reading,
                explanation="Current meter reading is negative, which is not a valid non-negative meter reading.",
                evidence=[f"current_reading={readings.current_reading}"],
            )
        )
    if readings.meter_multiplier is not None and readings.meter_multiplier <= 0:
        invalid_reasons.append("Meter multiplier must be greater than zero.")
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-METER-003",
                reconciliation_type="meter_reconciliation",
                category=DiscrepancyCategory.METER_READING_INCONSISTENCY,
                severity=FindingSeverity.HIGH,
                code="INVALID_METER_MULTIPLIER",
                field="meter_readings.meter_multiplier",
                expected_value="> 0",
                observed_value=readings.meter_multiplier,
                explanation="Meter multiplier must be strictly positive.",
                evidence=[f"meter_multiplier={readings.meter_multiplier}"],
            )
        )
    if (
        readings.previous_reading_date is not None
        and readings.current_reading_date is not None
        and readings.current_reading_date < readings.previous_reading_date
    ):
        invalid_reasons.append("Current reading date is earlier than previous reading date.")
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-METER-004",
                reconciliation_type="meter_reconciliation",
                category=DiscrepancyCategory.METER_READING_INCONSISTENCY,
                severity=FindingSeverity.HIGH,
                code="READING_DATES_OUT_OF_ORDER",
                field="meter_readings.current_reading_date",
                expected_value=f">= {readings.previous_reading_date.isoformat()}",
                observed_value=readings.current_reading_date.isoformat(),
                explanation="Current meter reading date precedes previous meter reading date.",
                evidence=[
                    f"previous_reading_date={readings.previous_reading_date.isoformat()}",
                    f"current_reading_date={readings.current_reading_date.isoformat()}",
                ],
            )
        )

    if invalid_reasons:
        return (
            ReconciliationCheckResult(
                reconciliation_type="meter_reconciliation",
                status=ReconciliationStatus.MISMATCH,
                expected_value="Valid non-negative readings and positive multiplier",
                original_bill_value=readings.current_reading,
                unit_or_currency="meter_units",
                formula="current_reading >= previous_reading >= 0 and meter_multiplier > 0",
                explanation=" ".join(invalid_reasons),
                evidence=[f"{k}={v}" for k, v in components_used.items()],
                components_used=components_used,
            ),
            findings,
        )

    required_meter_paths = (
        "meter_readings.previous_reading",
        "meter_readings.current_reading",
        "meter_readings.meter_multiplier",
    )
    missing = [
        path
        for path, val in (
            ("meter_readings.previous_reading", readings.previous_reading),
            ("meter_readings.current_reading", readings.current_reading),
            ("meter_readings.meter_multiplier", readings.meter_multiplier),
        )
        if val is None
    ]
    if missing:
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-METER-005",
                reconciliation_type="meter_reconciliation",
                category=DiscrepancyCategory.MISSING_INFORMATION,
                severity=FindingSeverity.MEDIUM,
                code="MISSING_METER_INPUTS",
                field=", ".join(missing),
                explanation=(
                    "Meter readings or multiplier are missing; missing values are never assumed "
                    "(for example, meter_multiplier is not defaulted to 1)."
                ),
                evidence=[f"missing={missing}"],
            )
        )
        return (
            ReconciliationCheckResult(
                reconciliation_type="meter_reconciliation",
                status=ReconciliationStatus.INCOMPLETE,
                unit_or_currency="meter_units",
                formula="current_reading >= previous_reading >= 0 and meter_multiplier > 0",
                explanation="Meter reading verification is incomplete due to missing required inputs.",
                missing_information=missing,
                limitations=["Missing meter inputs cannot be silently defaulted."],
                components_used=components_used,
            ),
            findings,
        )

    needs_confirm = [
        path for path in required_meter_paths if path in unconfirmed_set and path not in confirmed_set
    ]
    if needs_confirm:
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-METER-006",
                reconciliation_type="meter_reconciliation",
                category=DiscrepancyCategory.USER_CONFIRMATION_REQUIRED,
                severity=FindingSeverity.MEDIUM,
                code="UNCONFIRMED_METER_INPUTS",
                field=", ".join(needs_confirm),
                explanation="One or more meter reading fields require user confirmation before verification.",
                evidence=[f"unconfirmed={needs_confirm}"],
            )
        )
        return (
            ReconciliationCheckResult(
                reconciliation_type="meter_reconciliation",
                status=ReconciliationStatus.NEEDS_CONFIRMATION,
                unit_or_currency="meter_units",
                formula="current_reading >= previous_reading >= 0 and meter_multiplier > 0",
                explanation="Meter reconciliation is withheld pending user confirmation of low-confidence fields.",
                limitations=[f"Confirmation required: {', '.join(needs_confirm)}"],
                components_used=components_used,
            ),
            findings,
        )

    assert readings.previous_reading is not None and readings.current_reading is not None
    delta = readings.current_reading - readings.previous_reading
    if delta < 0:
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-METER-007",
                reconciliation_type="meter_reconciliation",
                category=DiscrepancyCategory.UNSUPPORTED_CALCULATION,
                severity=FindingSeverity.MEDIUM,
                code="CURRENT_READING_BELOW_PREVIOUS",
                field="meter_readings.current_reading",
                expected_value=f">= {readings.previous_reading}",
                observed_value=readings.current_reading,
                difference=delta,
                explanation=(
                    f"Current reading ({readings.current_reading}) is lower than previous reading "
                    f"({readings.previous_reading}) by {abs(delta)}. Meter rollover, reset, or replacement "
                    "rules are not assumed without verified meter evidence."
                ),
                evidence=[
                    f"previous_reading={readings.previous_reading}",
                    f"current_reading={readings.current_reading}",
                ],
                limitations=[
                    "Rollover, reset, and meter-replacement calculations are unsupported in this release."
                ],
            )
        )
        return (
            ReconciliationCheckResult(
                reconciliation_type="meter_reconciliation",
                status=ReconciliationStatus.INCOMPLETE,
                expected_value=f">= {readings.previous_reading}",
                original_bill_value=readings.current_reading,
                difference=delta,
                unit_or_currency="meter_units",
                formula="current_reading - previous_reading",
                explanation=(
                    "Current reading is lower than previous reading; cannot verify meter progression "
                    "without verified rollover or meter-replacement documentation."
                ),
                evidence=[
                    f"previous_reading={readings.previous_reading}",
                    f"current_reading={readings.current_reading}",
                ],
                limitations=[
                    "Rollover, reset, and meter-replacement rules are not verified in this release."
                ],
                components_used=components_used,
            ),
            findings,
        )

    return (
        ReconciliationCheckResult(
            reconciliation_type="meter_reconciliation",
            status=ReconciliationStatus.MATCH,
            expected_value=delta,
            original_bill_value=delta,
            difference=Decimal("0"),
            unit_or_currency="meter_units",
            formula="current_reading - previous_reading",
            explanation=(
                f"Meter readings are non-negative and show a valid forward delta of {delta} "
                f"(from {readings.previous_reading} to {readings.current_reading}) with multiplier {readings.meter_multiplier}."
            ),
            evidence=[
                f"previous_reading={readings.previous_reading}",
                f"current_reading={readings.current_reading}",
                f"meter_multiplier={readings.meter_multiplier}",
                f"reading_delta={delta}",
            ],
            components_used=components_used,
        ),
        findings,
    )


def reconcile_consumption(
    bill: ElectricityBill,
    validation: BillValidationResponse,
    confirmed_set: set[str],
    unconfirmed_set: set[str],
) -> tuple[ReconciliationCheckResult, list[DiscrepancyFinding]]:
    """Independently calculate consumption via calculate_consumption and compare with units_billed."""
    readings = bill.meter_readings
    findings: list[DiscrepancyFinding] = []
    extracted = bill.raw_extracted_fields
    components_used: dict[str, Decimal | None] = {
        "previous_reading": readings.previous_reading,
        "current_reading": readings.current_reading,
        "meter_multiplier": readings.meter_multiplier,
        "units_billed": readings.units_billed,
    }

    if (
        (readings.previous_reading is not None and readings.previous_reading < 0)
        or (readings.current_reading is not None and readings.current_reading < 0)
        or (readings.meter_multiplier is not None and readings.meter_multiplier <= 0)
        or (readings.units_billed is not None and readings.units_billed < 0)
    ):
        if readings.units_billed is not None and readings.units_billed < 0:
            findings.append(
                DiscrepancyFinding(
                    finding_id="FND-CONS-001",
                    reconciliation_type="consumption_reconciliation",
                    category=DiscrepancyCategory.CONSUMPTION_INCONSISTENCY,
                    severity=FindingSeverity.HIGH,
                    code="NEGATIVE_UNITS_BILLED",
                    field="meter_readings.units_billed",
                    expected_value=">= 0",
                    observed_value=readings.units_billed,
                    explanation="Units billed on the bill cannot be negative.",
                    evidence=[f"units_billed={readings.units_billed}"],
                )
            )
        return (
            ReconciliationCheckResult(
                reconciliation_type="consumption_reconciliation",
                status=ReconciliationStatus.MISMATCH,
                original_bill_value=readings.units_billed,
                unit_or_currency="units",
                formula="(current_reading - previous_reading) * meter_multiplier",
                explanation="Consumption cannot be reconciled because readings, multiplier, or billed units contain invalid negative/non-positive values.",
                evidence=[f"{k}={v}" for k, v in components_used.items()],
                components_used=components_used,
            ),
            findings,
        )

    prev_status = _field_status_for(
        "meter_readings.previous_reading",
        readings.previous_reading,
        extracted,
        confirmed_set,
        unconfirmed_set,
    )
    curr_status = _field_status_for(
        "meter_readings.current_reading",
        readings.current_reading,
        extracted,
        confirmed_set,
        unconfirmed_set,
    )
    mult_status = _field_status_for(
        "meter_readings.meter_multiplier",
        readings.meter_multiplier,
        extracted,
        confirmed_set,
        unconfirmed_set,
    )
    units_status = _field_status_for(
        "meter_readings.units_billed",
        readings.units_billed,
        extracted,
        confirmed_set,
        unconfirmed_set,
    )

    calc_request = ConsumptionRequest(
        previous_reading=NumericBillField(
            value=None if prev_status in {FieldStatus.MISSING, FieldStatus.UNREADABLE} else readings.previous_reading,
            status=prev_status,
        ),
        current_reading=NumericBillField(
            value=None if curr_status in {FieldStatus.MISSING, FieldStatus.UNREADABLE} else readings.current_reading,
            status=curr_status,
        ),
        meter_multiplier=MeterMultiplierField(
            value=None if mult_status in {FieldStatus.MISSING, FieldStatus.UNREADABLE} else readings.meter_multiplier,
            status=mult_status,
        ),
    )
    calc_result = calculate_consumption(calc_request)

    if calc_result.status == CheckStatus.NEEDS_USER_CONFIRMATION or units_status == FieldStatus.NEEDS_CONFIRMATION:
        unconfirmed_fields = [
            name
            for name, status in (
                ("meter_readings.previous_reading", prev_status),
                ("meter_readings.current_reading", curr_status),
                ("meter_readings.meter_multiplier", mult_status),
                ("meter_readings.units_billed", units_status),
            )
            if status == FieldStatus.NEEDS_CONFIRMATION
        ]
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-CONS-002",
                reconciliation_type="consumption_reconciliation",
                category=DiscrepancyCategory.USER_CONFIRMATION_REQUIRED,
                severity=FindingSeverity.MEDIUM,
                code="UNCONFIRMED_CONSUMPTION_INPUTS",
                field=", ".join(unconfirmed_fields),
                explanation="Consumption reconciliation requires user confirmation of uncertain reading or units fields.",
                evidence=[f"unconfirmed={unconfirmed_fields}"],
            )
        )
        return (
            ReconciliationCheckResult(
                reconciliation_type="consumption_reconciliation",
                status=ReconciliationStatus.NEEDS_CONFIRMATION,
                original_bill_value=readings.units_billed,
                unit_or_currency="units",
                formula=calc_result.formula,
                explanation="Consumption reconciliation is withheld until uncertain meter/units fields are confirmed.",
                limitations=calc_result.limitations or [f"Confirmation required: {', '.join(unconfirmed_fields)}"],
                components_used=components_used,
            ),
            findings,
        )

    if calc_result.status == CheckStatus.UNVERIFIABLE or readings.units_billed is None:
        missing_info = [
            path
            for path, val in (
                ("meter_readings.previous_reading", readings.previous_reading),
                ("meter_readings.current_reading", readings.current_reading),
                ("meter_readings.meter_multiplier", readings.meter_multiplier),
                ("meter_readings.units_billed", readings.units_billed),
            )
            if val is None
        ]
        is_rollover = (
            readings.previous_reading is not None
            and readings.current_reading is not None
            and readings.current_reading < readings.previous_reading
        )
        if not is_rollover and missing_info:
            findings.append(
                DiscrepancyFinding(
                    finding_id="FND-CONS-003",
                    reconciliation_type="consumption_reconciliation",
                    category=DiscrepancyCategory.MISSING_INFORMATION,
                    severity=FindingSeverity.MEDIUM,
                    code="MISSING_CONSUMPTION_INPUTS",
                    field=", ".join(missing_info),
                    explanation="Cannot reconcile billed units because readings, multiplier, or units_billed are missing.",
                    evidence=[f"missing={missing_info}"],
                )
            )
        return (
            ReconciliationCheckResult(
                reconciliation_type="consumption_reconciliation",
                status=ReconciliationStatus.INCOMPLETE,
                original_bill_value=readings.units_billed,
                unit_or_currency="units",
                formula=calc_result.formula,
                explanation=(
                    calc_result.explanation
                    if calc_result.status == CheckStatus.UNVERIFIABLE
                    else "units_billed is missing on the bill; consumption reconciliation is incomplete."
                ),
                missing_information=missing_info,
                limitations=calc_result.limitations or ["Missing units_billed prevents comparison."],
                components_used=components_used,
            ),
            findings,
        )

    assert calc_result.units is not None and readings.units_billed is not None
    expected_units = calc_result.units
    billed_units = readings.units_billed
    difference = billed_units - expected_units
    evidence = [
        f"({readings.current_reading} - {readings.previous_reading}) * {readings.meter_multiplier} = {expected_units}",
        f"units_billed={billed_units}",
    ]

    if difference == Decimal("0"):
        return (
            ReconciliationCheckResult(
                reconciliation_type="consumption_reconciliation",
                status=ReconciliationStatus.MATCH,
                expected_value=expected_units,
                original_bill_value=billed_units,
                difference=Decimal("0"),
                unit_or_currency="units",
                formula=calc_result.formula,
                explanation=(
                    f"Calculated consumption ({expected_units} units) matches billed consumption ({billed_units} units)."
                ),
                evidence=evidence,
                components_used=components_used,
            ),
            findings,
        )

    findings.append(
        DiscrepancyFinding(
            finding_id="FND-CONS-004",
            reconciliation_type="consumption_reconciliation",
            category=DiscrepancyCategory.CONSUMPTION_INCONSISTENCY,
            severity=FindingSeverity.HIGH,
            code="BILLED_UNITS_MISMATCH",
            field="meter_readings.units_billed",
            expected_value=expected_units,
            observed_value=billed_units,
            difference=difference,
            explanation=(
                f"Calculated consumption is {expected_units} units, whereas the bill states {billed_units} units "
                f"(discrepancy of {abs(difference)} units). This indicates a mathematical inconsistency between "
                "readings/multiplier and billed units."
            ),
            evidence=evidence,
        )
    )
    return (
        ReconciliationCheckResult(
            reconciliation_type="consumption_reconciliation",
            status=ReconciliationStatus.MISMATCH,
            expected_value=expected_units,
            original_bill_value=billed_units,
            difference=difference,
            unit_or_currency="units",
            formula=calc_result.formula,
            explanation=(
                f"Calculated consumption ({expected_units} units) does not match billed units ({billed_units} units); "
                f"discrepancy = {abs(difference)} units."
            ),
            evidence=evidence,
            components_used=components_used,
        ),
        findings,
    )


def _gather_amount_components(amounts: BillAmounts) -> tuple[dict[str, Decimal | None], Decimal]:
    """Sum explicitly provided leaf components without double-counting subtotals."""
    used: dict[str, Decimal | None] = {}
    total = Decimal("0")

    additive_fields = (
        ("energy_charges", amounts.energy_charges),
        ("fixed_charges", amounts.fixed_charges),
        ("taxes", amounts.taxes),
        ("fuel_adjustments", amounts.fuel_adjustments),
        ("adjustments", amounts.adjustments),
        ("other_adjustments", amounts.other_adjustments),
        ("arrears", amounts.arrears),
    )
    for name, val in additive_fields:
        if val is not None:
            used[name] = val
            total += val

    if amounts.other_charges:
        for charge_name, charge_val in sorted(amounts.other_charges.items()):
            key = f"other_charges.{charge_name}"
            used[key] = charge_val
            total += charge_val

    if amounts.rebates_or_credits is not None:
        used["rebates_or_credits"] = -amounts.rebates_or_credits
        total -= amounts.rebates_or_credits

    return used, total


def reconcile_bill_amounts(
    bill: ElectricityBill,
    validation: BillValidationResponse,
    confirmed_set: set[str],
    unconfirmed_set: set[str],
    rounding_tolerance: Decimal = Decimal("0.00"),
) -> tuple[ReconciliationCheckResult, list[DiscrepancyFinding]]:
    """Reconcile provided bill components against stated amount_payable using Decimal math."""
    amounts = bill.amounts
    currency = amounts.currency or "currency_units"
    findings: list[DiscrepancyFinding] = []

    # 1. Surface invalid negative amounts first so invalid inputs never pass or hide.
    negative_amount_codes = {
        "NEGATIVE_AMOUNT_PAYABLE",
        "NEGATIVE_TAXES",
        "NEGATIVE_FIXED_CHARGES",
        "NEGATIVE_ENERGY_CHARGES",
        "NEGATIVE_CURRENT_CHARGES",
        "NEGATIVE_REBATE_OR_CREDIT",
        "NEGATIVE_OTHER_CHARGE",
        "NEGATIVE_LATE_PAYMENT_SURCHARGE",
        "NEGATIVE_AMOUNT_AFTER_DUE_DATE",
    }
    negative_errors = [
        err for err in validation.errors if err.code in negative_amount_codes
    ]
    if negative_errors:
        for idx, err in enumerate(negative_errors, start=1):
            findings.append(
                DiscrepancyFinding(
                    finding_id=f"FND-AMT-NEG-{idx:03d}",
                    reconciliation_type="bill_arithmetic_reconciliation",
                    category=DiscrepancyCategory.AMOUNT_INCONSISTENCY,
                    severity=FindingSeverity.HIGH,
                    code=err.code,
                    field=err.field,
                    expected_value=err.expected_rule,
                    observed_value=err.observed_value,
                    explanation=err.message,
                    evidence=[f"{err.field}={err.observed_value}"],
                )
            )
        return (
            ReconciliationCheckResult(
                reconciliation_type="bill_arithmetic_reconciliation",
                status=ReconciliationStatus.MISMATCH,
                original_bill_value=amounts.amount_payable,
                unit_or_currency=currency,
                explanation="Bill arithmetic reconciliation failed due to invalid negative monetary field(s).",
                evidence=[err.message for err in negative_errors],
            ),
            findings,
        )

    # 2. Check confirmation state for any amount fields.
    unconfirmed_amount_fields = sorted(
        path
        for path in unconfirmed_set
        if path.startswith("amounts.") and path not in confirmed_set
    )
    if unconfirmed_amount_fields:
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-AMT-CONF-001",
                reconciliation_type="bill_arithmetic_reconciliation",
                category=DiscrepancyCategory.USER_CONFIRMATION_REQUIRED,
                severity=FindingSeverity.MEDIUM,
                code="UNCONFIRMED_BILL_AMOUNTS",
                field=", ".join(unconfirmed_amount_fields),
                explanation="One or more monetary bill fields require user confirmation before arithmetic reconciliation.",
                evidence=[f"unconfirmed={unconfirmed_amount_fields}"],
            )
        )
        return (
            ReconciliationCheckResult(
                reconciliation_type="bill_arithmetic_reconciliation",
                status=ReconciliationStatus.NEEDS_CONFIRMATION,
                original_bill_value=amounts.amount_payable,
                unit_or_currency=currency,
                explanation="Bill arithmetic reconciliation is withheld pending user confirmation of extracted amounts.",
                limitations=[f"Confirmation required: {', '.join(unconfirmed_amount_fields)}"],
            ),
            findings,
        )

    # 3. Ensure stated amount_payable exists and coverage is not explicitly incomplete.
    if amounts.amount_payable is None:
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-AMT-MISS-001",
                reconciliation_type="bill_arithmetic_reconciliation",
                category=DiscrepancyCategory.MISSING_INFORMATION,
                severity=FindingSeverity.MEDIUM,
                code="MISSING_AMOUNT_PAYABLE",
                field="amounts.amount_payable",
                explanation="amount_payable is missing; bill arithmetic reconciliation cannot be completed.",
                evidence=["amount_payable=None"],
            )
        )
        return (
            ReconciliationCheckResult(
                reconciliation_type="bill_arithmetic_reconciliation",
                status=ReconciliationStatus.INCOMPLETE,
                unit_or_currency=currency,
                explanation="Stated amount_payable is missing.",
                missing_information=["amounts.amount_payable"],
            ),
            findings,
        )

    if amounts.components_complete is False:
        findings.append(
            DiscrepancyFinding(
                finding_id="FND-AMT-INC-001",
                reconciliation_type="bill_arithmetic_reconciliation",
                category=DiscrepancyCategory.MISSING_INFORMATION,
                severity=FindingSeverity.MEDIUM,
                code="INCOMPLETE_COMPONENT_COVERAGE",
                field="amounts.components_complete",
                explanation="Bill component coverage is marked incomplete; partial components cannot be assumed to sum to amount_payable.",
                evidence=["components_complete=False"],
            )
        )
        return (
            ReconciliationCheckResult(
                reconciliation_type="bill_arithmetic_reconciliation",
                status=ReconciliationStatus.INCOMPLETE,
                original_bill_value=amounts.amount_payable,
                unit_or_currency=currency,
                explanation="Full bill arithmetic reconciliation is impossible because component coverage is incomplete.",
                missing_information=["Unspecified bill components (components_complete=False)"],
                limitations=["Partial components are never assumed to be zero."],
            ),
            findings,
        )

    # 4. Select non-double-counting reconciliation mode: Leaf mode vs Subtotal mode.
    has_any_leaf_current = any(
        val is not None
        for val in (
            amounts.energy_charges,
            amounts.fixed_charges,
            amounts.taxes,
            amounts.fuel_adjustments,
            amounts.other_charges,
        )
    )
    subtotal_mode = amounts.current_charges is not None and not has_any_leaf_current

    if subtotal_mode:
        required_subtotal = (
            ("amounts.arrears", amounts.arrears),
            ("amounts.adjustments", amounts.adjustments),
        )
        missing = [name for name, val in required_subtotal if val is None]
        if missing and amounts.components_complete is not True:
            findings.append(
                DiscrepancyFinding(
                    finding_id="FND-AMT-INC-002",
                    reconciliation_type="bill_arithmetic_reconciliation",
                    category=DiscrepancyCategory.MISSING_INFORMATION,
                    severity=FindingSeverity.MEDIUM,
                    code="MISSING_BILL_COMPONENTS",
                    field=", ".join(missing),
                    explanation=(
                        "Cannot complete bill arithmetic reconciliation because arrears or adjustments are missing "
                        "and cannot be assumed zero."
                    ),
                    evidence=[f"missing={missing}"],
                )
            )
            return (
                ReconciliationCheckResult(
                    reconciliation_type="bill_arithmetic_reconciliation",
                    status=ReconciliationStatus.INCOMPLETE,
                    original_bill_value=amounts.amount_payable,
                    unit_or_currency=currency,
                    explanation="Missing arrears or adjustments prevent full subtotal reconciliation.",
                    missing_information=missing,
                    limitations=["Missing components are not treated as zero unless explicitly confirmed."],
                ),
                findings,
            )

        assert amounts.current_charges is not None
        components_used: dict[str, Decimal | None] = {"current_charges": amounts.current_charges}
        calculated_total = amounts.current_charges
        for name, val in (
            ("arrears", amounts.arrears),
            ("adjustments", amounts.adjustments),
            ("other_adjustments", amounts.other_adjustments),
        ):
            if val is not None:
                components_used[name] = val
                calculated_total += val
        if amounts.rebates_or_credits is not None:
            components_used["rebates_or_credits"] = -amounts.rebates_or_credits
            calculated_total -= amounts.rebates_or_credits
        formula = "current_charges + arrears + adjustments (+ other_adjustments - rebates_or_credits)"
    else:
        missing_core = [
            f"amounts.{name}"
            for name in CORE_ARITHMETIC_FIELDS
            if getattr(amounts, name) is None
        ]
        if missing_core and amounts.components_complete is not True:
            findings.append(
                DiscrepancyFinding(
                    finding_id="FND-AMT-INC-003",
                    reconciliation_type="bill_arithmetic_reconciliation",
                    category=DiscrepancyCategory.MISSING_INFORMATION,
                    severity=FindingSeverity.MEDIUM,
                    code="MISSING_BILL_COMPONENTS",
                    field=", ".join(missing_core),
                    explanation=(
                        "Full bill arithmetic reconciliation is impossible because one or more core components "
                        f"({', '.join(missing_core)}) are missing and are not assumed to be zero."
                    ),
                    evidence=[f"missing={missing_core}"],
                )
            )
            return (
                ReconciliationCheckResult(
                    reconciliation_type="bill_arithmetic_reconciliation",
                    status=ReconciliationStatus.INCOMPLETE,
                    original_bill_value=amounts.amount_payable,
                    unit_or_currency=currency,
                    explanation=(
                        "Missing bill components prevent complete arithmetic reconciliation."
                    ),
                    missing_information=missing_core,
                    limitations=["Missing components are never treated as zero unless confirmed."],
                ),
                findings,
            )

        components_used, calculated_total = _gather_amount_components(amounts)
        if not components_used:
            return (
                ReconciliationCheckResult(
                    reconciliation_type="bill_arithmetic_reconciliation",
                    status=ReconciliationStatus.INCOMPLETE,
                    original_bill_value=amounts.amount_payable,
                    unit_or_currency=currency,
                    explanation="No bill line-item components were provided to reconcile against amount_payable.",
                    missing_information=[f"amounts.{name}" for name in CORE_ARITHMETIC_FIELDS],
                ),
                findings,
            )
        formula = "sum(provided leaf components) + arrears + adjustments - rebates_or_credits"

    # 5. Check after-due-date consistency if provided.
    after_due_mismatch: DiscrepancyFinding | None = None
    if amounts.amount_after_due_date is not None:
        if amounts.amount_after_due_date < amounts.amount_payable:
            after_due_mismatch = DiscrepancyFinding(
                finding_id="FND-AMT-DUE-001",
                reconciliation_type="bill_arithmetic_reconciliation",
                category=DiscrepancyCategory.AMOUNT_INCONSISTENCY,
                severity=FindingSeverity.HIGH,
                code="AMOUNT_AFTER_DUE_DATE_LESS_THAN_PAYABLE",
                field="amounts.amount_after_due_date",
                expected_value=f">= {amounts.amount_payable}",
                observed_value=amounts.amount_after_due_date,
                difference=amounts.amount_after_due_date - amounts.amount_payable,
                explanation="Amount after due date is lower than amount payable.",
                evidence=[
                    f"amount_payable={amounts.amount_payable}",
                    f"amount_after_due_date={amounts.amount_after_due_date}",
                ],
            )
        elif amounts.late_payment_surcharge is not None:
            expected_after = amounts.amount_payable + amounts.late_payment_surcharge
            after_diff = amounts.amount_after_due_date - expected_after
            if abs(after_diff) > rounding_tolerance:
                after_due_mismatch = DiscrepancyFinding(
                    finding_id="FND-AMT-DUE-002",
                    reconciliation_type="bill_arithmetic_reconciliation",
                    category=DiscrepancyCategory.ARITHMETIC_INCONSISTENCY,
                    severity=FindingSeverity.HIGH,
                    code="LATE_PAYMENT_SURCHARGE_MISMATCH",
                    field="amounts.amount_after_due_date",
                    expected_value=expected_after,
                    observed_value=amounts.amount_after_due_date,
                    difference=after_diff,
                    explanation=(
                        f"amount_payable ({amounts.amount_payable}) + late_payment_surcharge "
                        f"({amounts.late_payment_surcharge}) = {expected_after}, whereas amount_after_due_date "
                        f"is {amounts.amount_after_due_date}."
                    ),
                    evidence=[
                        f"expected_after_due_date={expected_after}",
                        f"observed_after_due_date={amounts.amount_after_due_date}",
                    ],
                )

    difference = amounts.amount_payable - calculated_total
    evidence = [f"{k}={v}" for k, v in components_used.items()] + [
        f"calculated_total={calculated_total}",
        f"amount_payable={amounts.amount_payable}",
    ]
    if amounts.current_charges is not None and not subtotal_mode:
        evidence.append(
            f"current_charges={amounts.current_charges} (subtotal not added twice to leaf components)"
        )

    if after_due_mismatch is not None:
        findings.append(after_due_mismatch)

    if abs(difference) <= rounding_tolerance:
        limitations: list[str] = []
        if difference != Decimal("0"):
            limitations.append(
                f"Rounding difference of {difference} {currency} fell within configured tolerance ({rounding_tolerance})."
            )
            findings.append(
                DiscrepancyFinding(
                    finding_id="FND-AMT-RND-001",
                    reconciliation_type="bill_arithmetic_reconciliation",
                    category=DiscrepancyCategory.ARITHMETIC_INCONSISTENCY,
                    severity=FindingSeverity.LOW,
                    code="ROUNDING_RESIDUAL_WITHIN_TOLERANCE",
                    field="amounts.amount_payable",
                    expected_value=calculated_total,
                    observed_value=amounts.amount_payable,
                    difference=difference,
                    explanation=(
                        f"Component sum ({calculated_total}) and stated amount_payable ({amounts.amount_payable}) "
                        f"differ by {difference} {currency}, within configured rounding tolerance ({rounding_tolerance})."
                    ),
                    evidence=evidence,
                )
            )
        if after_due_mismatch is not None:
            return (
                ReconciliationCheckResult(
                    reconciliation_type="bill_arithmetic_reconciliation",
                    status=ReconciliationStatus.MISMATCH,
                    expected_value=calculated_total,
                    original_bill_value=amounts.amount_payable,
                    difference=difference,
                    unit_or_currency=currency,
                    formula=formula,
                    explanation="Payable components reconciled, but amount_after_due_date arithmetic is inconsistent.",
                    evidence=evidence,
                    limitations=limitations,
                    components_used=components_used,
                ),
                findings,
            )
        return (
            ReconciliationCheckResult(
                reconciliation_type="bill_arithmetic_reconciliation",
                status=ReconciliationStatus.MATCH,
                expected_value=calculated_total,
                original_bill_value=amounts.amount_payable,
                difference=difference,
                unit_or_currency=currency,
                formula=formula,
                explanation=(
                    f"Provided bill components sum to {calculated_total}, matching stated amount_payable ({amounts.amount_payable})."
                ),
                evidence=evidence,
                limitations=limitations,
                components_used=components_used,
            ),
            findings,
        )

    findings.append(
        DiscrepancyFinding(
            finding_id="FND-AMT-001",
            reconciliation_type="bill_arithmetic_reconciliation",
            category=DiscrepancyCategory.AMOUNT_INCONSISTENCY,
            severity=FindingSeverity.HIGH,
            code="BILL_TOTAL_MISMATCH",
            field="amounts.amount_payable",
            expected_value=calculated_total,
            observed_value=amounts.amount_payable,
            difference=difference,
            explanation=(
                f"Sum of provided components is {calculated_total} {currency}, whereas stated amount_payable is "
                f"{amounts.amount_payable} {currency} (difference = {difference} {currency}). "
                "This indicates an arithmetic inconsistency or an unlisted line item."
            ),
            evidence=evidence,
        )
    )
    return (
        ReconciliationCheckResult(
            reconciliation_type="bill_arithmetic_reconciliation",
            status=ReconciliationStatus.MISMATCH,
            expected_value=calculated_total,
            original_bill_value=amounts.amount_payable,
            difference=difference,
            unit_or_currency=currency,
            formula=formula,
            explanation=(
                f"Sum of provided components ({calculated_total}) does not match stated amount_payable "
                f"({amounts.amount_payable}); difference = {difference}."
            ),
            evidence=evidence,
            components_used=components_used,
        ),
        findings,
    )


def _derive_overall_status(
    checks: list[ReconciliationCheckResult],
    limitations: list[str],
) -> OverallAuditStatus:
    statuses = {check.status for check in checks}
    if ReconciliationStatus.MISMATCH in statuses:
        return OverallAuditStatus.DISCREPANCY_FOUND
    if ReconciliationStatus.NEEDS_CONFIRMATION in statuses:
        return OverallAuditStatus.NEEDS_CONFIRMATION
    if ReconciliationStatus.INCOMPLETE in statuses:
        return OverallAuditStatus.INCOMPLETE
    if limitations:
        return OverallAuditStatus.RECONCILED_WITH_LIMITATIONS
    return OverallAuditStatus.RECONCILED


def reconcile_bill(
    payload: ElectricityBill | AuditInput | ReconciliationRequest,
    rounding_tolerance: Decimal = Decimal("0.00"),
) -> BillReconciliationResponse:
    """Run deterministic meter, consumption, and bill-component reconciliation."""
    audit_input: AuditInput | None = None
    if isinstance(payload, ReconciliationRequest):
        rounding_tolerance = payload.rounding_tolerance
        if payload.audit_input is not None:
            audit_input = payload.audit_input
            bill = audit_input.bill
        else:
            assert payload.bill is not None
            bill = payload.bill
    elif isinstance(payload, AuditInput):
        audit_input = payload
        bill = payload.bill
    else:
        bill = payload

    validation = validate_bill(bill)
    normalized_bill = validation.normalized_bill
    confirmed_set, unconfirmed_set = _collect_field_confirmation_sets(
        validation, audit_input
    )

    meter_res, meter_findings = reconcile_meter_readings(
        normalized_bill, validation, confirmed_set, unconfirmed_set
    )
    consumption_res, consumption_findings = reconcile_consumption(
        normalized_bill, validation, confirmed_set, unconfirmed_set
    )
    amount_res, amount_findings = reconcile_bill_amounts(
        normalized_bill,
        validation,
        confirmed_set,
        unconfirmed_set,
        rounding_tolerance=rounding_tolerance,
    )

    all_findings = [*meter_findings, *consumption_findings, *amount_findings]
    limitations: list[str] = []

    if normalized_bill.solar_net_metering is True:
        limitations.append(
            "Solar/net-metering export credits and bi-directional rules are outside verified audit scope."
        )
        all_findings.append(
            DiscrepancyFinding(
                finding_id="FND-SCOPE-001",
                reconciliation_type="scope",
                category=DiscrepancyCategory.UNSUPPORTED_CALCULATION,
                severity=FindingSeverity.MEDIUM,
                code="NET_METERING_UNSUPPORTED_SCOPE",
                field="solar_net_metering",
                observed_value="true",
                explanation=(
                    "Solar/net-metering bills are outside the currently verified audit scope; "
                    "export credits and net-metering rules are not reconciled."
                ),
            )
        )

    checks = [meter_res, consumption_res, amount_res]
    for check in checks:
        for item in check.limitations:
            if item not in limitations:
                limitations.append(item)

    for warning in validation.warnings:
        if warning.code != "NET_METERING_UNSUPPORTED_SCOPE":
            limitations.append(f"{warning.code}: {warning.message}")

    verified_discrepancies = [
        finding
        for finding in all_findings
        if finding.category
        in {
            DiscrepancyCategory.ARITHMETIC_INCONSISTENCY,
            DiscrepancyCategory.METER_READING_INCONSISTENCY,
            DiscrepancyCategory.CONSUMPTION_INCONSISTENCY,
            DiscrepancyCategory.AMOUNT_INCONSISTENCY,
        }
        and finding.severity == FindingSeverity.HIGH
    ]

    unverifiable_items: list[str] = []
    for check in checks:
        unverifiable_items.extend(check.missing_information)
    for finding in all_findings:
        if finding.category == DiscrepancyCategory.UNSUPPORTED_CALCULATION:
            unverifiable_items.append(f"{finding.code}: {finding.field}")
    # Preserve order while deduplicating
    unverifiable_items = list(dict.fromkeys(unverifiable_items))
    limitations = list(dict.fromkeys(limitations))

    overall_status = _derive_overall_status(checks, limitations)
    summary = AuditSummary(
        overall_status=overall_status,
        checks_performed=len(checks),
        passed_count=sum(1 for c in checks if c.status == ReconciliationStatus.MATCH),
        failed_count=sum(1 for c in checks if c.status == ReconciliationStatus.MISMATCH),
        incomplete_count=sum(1 for c in checks if c.status == ReconciliationStatus.INCOMPLETE),
        confirmation_required_count=sum(
            1 for c in checks if c.status == ReconciliationStatus.NEEDS_CONFIRMATION
        ),
        not_applicable_count=sum(
            1 for c in checks if c.status == ReconciliationStatus.NOT_APPLICABLE
        ),
        findings=all_findings,
        verified_discrepancies=verified_discrepancies,
        unverifiable_items=unverifiable_items,
        limitations=limitations,
    )

    return BillReconciliationResponse(
        validation_status=validation.status.value,
        meter_reconciliation=meter_res,
        consumption_reconciliation=consumption_res,
        bill_arithmetic_reconciliation=amount_res,
        findings=all_findings,
        overall_status=overall_status,
        summary=summary,
        limitations=limitations,
    )

"""Calculation-specific readiness assessment for the bill review engine.

Determines whether individual reconciliation calculations have sufficient
confirmed/corrected fields to proceed. Does not perform the calculations
themselves — only checks field eligibility.
"""

from __future__ import annotations

from app.domain.review_schemas import (
    AuditReadinessAssessment,
    BillReview,
    CalculationReadiness,
    ReviewFieldState,
    ReviewIssue,
)

# Fields required for each calculation type
METER_RECONCILIATION_FIELDS: tuple[str, ...] = (
    "meter_readings.previous_reading",
    "meter_readings.current_reading",
    "meter_readings.meter_multiplier",
)

CONSUMPTION_RECONCILIATION_FIELDS: tuple[str, ...] = (
    "meter_readings.previous_reading",
    "meter_readings.current_reading",
    "meter_readings.meter_multiplier",
    "meter_readings.units_billed",
)

BILL_ARITHMETIC_FIELDS: tuple[str, ...] = (
    "amounts.amount_payable",
)

BILL_ARITHMETIC_COMPONENT_FIELDS: tuple[str, ...] = (
    "amounts.energy_charges",
    "amounts.fixed_charges",
    "amounts.taxes",
    "amounts.arrears",
    "amounts.adjustments",
)

_TERMINAL_STATES = frozenset({
    ReviewFieldState.CONFIRMED,
    ReviewFieldState.CORRECTED,
})


def _assess_calculation(
    calculation_name: str,
    required_fields: tuple[str, ...],
    review: BillReview,
    *,
    optional_fields: tuple[str, ...] = (),
) -> CalculationReadiness:
    """Check whether required fields are confirmed/corrected for a calculation."""
    eligible: list[str] = []
    missing_required: list[str] = []
    invalid_fields: list[str] = []
    unconfirmed: list[str] = []

    for field_name in required_fields:
        rf = review.review_fields.get(field_name)
        if rf is None:
            missing_required.append(field_name)
            continue

        if rf.review_state in _TERMINAL_STATES:
            if rf.current_value is not None:
                eligible.append(field_name)
            else:
                missing_required.append(field_name)
        elif rf.review_state == ReviewFieldState.MISSING:
            missing_required.append(field_name)
        elif rf.review_state == ReviewFieldState.INVALID:
            invalid_fields.append(field_name)
        elif rf.review_state in {
            ReviewFieldState.NOT_REVIEWED,
            ReviewFieldState.NEEDS_CONFIRMATION,
            ReviewFieldState.AMBIGUOUS,
        }:
            unconfirmed.append(field_name)

    # Optional fields contribute if present and confirmed
    for field_name in optional_fields:
        rf = review.review_fields.get(field_name)
        if rf is None:
            continue
        if rf.review_state in _TERMINAL_STATES and rf.current_value is not None:
            eligible.append(field_name)

    is_ready = (
        len(missing_required) == 0
        and len(invalid_fields) == 0
        and len(unconfirmed) == 0
    )

    if is_ready:
        explanation = f"All {len(required_fields)} required field(s) for {calculation_name} are confirmed."
    else:
        parts: list[str] = []
        if missing_required:
            parts.append(f"missing: {', '.join(missing_required)}")
        if invalid_fields:
            parts.append(f"invalid: {', '.join(invalid_fields)}")
        if unconfirmed:
            parts.append(f"unconfirmed: {', '.join(unconfirmed)}")
        explanation = f"{calculation_name} is not ready — {'; '.join(parts)}."

    return CalculationReadiness(
        calculation_name=calculation_name,
        is_ready=is_ready,
        eligible_fields=eligible,
        missing_required=missing_required,
        invalid_fields=invalid_fields,
        unconfirmed_fields=unconfirmed,
        explanation=explanation,
    )


def assess_audit_readiness(review: BillReview) -> AuditReadinessAssessment:
    """Produce a per-calculation readiness assessment from the current review state."""
    meter = _assess_calculation(
        "meter_reconciliation",
        METER_RECONCILIATION_FIELDS,
        review,
    )
    consumption = _assess_calculation(
        "consumption_reconciliation",
        CONSUMPTION_RECONCILIATION_FIELDS,
        review,
    )
    arithmetic = _assess_calculation(
        "bill_arithmetic",
        BILL_ARITHMETIC_FIELDS,
        review,
        optional_fields=BILL_ARITHMETIC_COMPONENT_FIELDS,
    )

    blocking_issues: list[ReviewIssue] = []
    for rf in review.review_fields.values():
        if rf.review_state == ReviewFieldState.INVALID:
            blocking_issues.append(
                ReviewIssue(
                    field_name=rf.field_name,
                    issue_type="INVALID_FIELD",
                    message=f"Field '{rf.field_name}' is marked invalid and must be corrected.",
                    blocking=True,
                )
            )

    any_ready = meter.is_ready or consumption.is_ready or arithmetic.is_ready
    all_ready = meter.is_ready and consumption.is_ready and arithmetic.is_ready

    if all_ready and not blocking_issues:
        summary = "All calculations are ready for audit."
        overall_ready = True
    elif any_ready and not blocking_issues:
        ready_names = [
            c.calculation_name for c in [meter, consumption, arithmetic] if c.is_ready
        ]
        summary = f"Partial readiness: {', '.join(ready_names)} can proceed."
        overall_ready = False
    elif blocking_issues:
        summary = f"{len(blocking_issues)} blocking issue(s) must be resolved before any audit."
        overall_ready = False
    else:
        summary = "No calculations are ready. Review and confirm required fields."
        overall_ready = False

    return AuditReadinessAssessment(
        overall_ready=overall_ready,
        meter_reconciliation=meter,
        consumption_reconciliation=consumption,
        bill_arithmetic=arithmetic,
        blocking_issues=blocking_issues,
        summary=summary,
    )

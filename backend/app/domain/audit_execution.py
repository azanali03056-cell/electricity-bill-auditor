"""Deterministic audit execution from consumer-confirmed bill review data.

This module is the bridge between a confirmed ``BillReview`` and the existing
deterministic reconciliation engine. It reuses ``confirm_review``,
``build_electricity_bill_from_confirmed``, ``reconcile_bill``, and the tariff
look-up schema. It does not perform tariff calculations, invent missing values,
or persist review/audit state.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.audit_handoff import build_electricity_bill_from_confirmed
from app.domain.bill_schemas import ElectricityBill
from app.domain.bill_validation import build_audit_input, validate_bill
from app.domain.reconciliation import (
    AuditSummary,
    BillReconciliationResponse,
    DiscrepancyCategory,
    DiscrepancyFinding,
    OverallAuditStatus,
    ReconciliationCheckResult,
    ReconciliationStatus,
    reconcile_bill,
)
from app.domain.review_engine import confirm_review
from app.domain.review_schemas import (
    BillReview,
    ConfirmedBillData,
    FieldCorrection,
    OverallReviewStatus,
    ReviewFieldState,
)
from app.domain.tariff_schemas import (
    TariffDataset,
    TariffLookupOutcome,
    lookup_tariff,
)

# No verified tariff data is loaded in this release. Keeping the dataset
# explicit ensures tariff-dependent checks are always reported as UNVERIFIABLE.
_EMPTY_TARIFF_DATASET = TariffDataset(dataset_version="empty-no-verified-tariffs")

_TARIFF_DEPENDENT_CHECKS: tuple[tuple[str, str, str, str], ...] = (
    (
        "TARIFF-001",
        "slab_energy_charges",
        "Slab-based energy charges",
        "NEPRA tariff determination with effective-dated slab rates",
    ),
    (
        "TARIFF-002",
        "fixed_charges",
        "Fixed charges",
        "NEPRA fixed-charge schedule",
    ),
    (
        "TARIFF-003",
        "taxes_and_levies",
        "Taxes and levies (GST, E.D., etc.)",
        "FBR / provincial tax notifications",
    ),
    (
        "TARIFF-004",
        "fuel_and_quarterly_adjustments",
        "Fuel price and quarterly tariff adjustments",
        "NEPRA monthly FCA / quarterly QTA determinations",
    ),
)

_DISCREPANCY_CATEGORIES = frozenset(
    {
        DiscrepancyCategory.ARITHMETIC_INCONSISTENCY,
        DiscrepancyCategory.METER_READING_INCONSISTENCY,
        DiscrepancyCategory.CONSUMPTION_INCONSISTENCY,
        DiscrepancyCategory.AMOUNT_INCONSISTENCY,
    }
)

_TERMINAL_STATES = frozenset(
    {
        ReviewFieldState.CONFIRMED,
        ReviewFieldState.CORRECTED,
    }
)


class AuditCheckOutcome(str, Enum):
    """Outcome state for a check that could not be executed deterministically."""

    PASS = "PASS"
    MISMATCH = "MISMATCH"
    INCOMPLETE = "INCOMPLETE"
    UNVERIFIABLE = "UNVERIFIABLE"
    NEEDS_USER_CONFIRMATION = "NEEDS_USER_CONFIRMATION"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AuditRequiresConfirmedReviewError(Exception):
    """Raised when an audit is requested for a review that is not confirmed."""

    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(
            "Audit requires a consumer-confirmed review, but the current status "
            f"is {status}. Review and confirm all fields before running the audit."
        )


class UnverifiableCheck(BaseModel):
    """A check that cannot be executed without verified external source data."""

    model_config = ConfigDict(extra="forbid")

    check_id: str
    component: str
    status: AuditCheckOutcome = AuditCheckOutcome.UNVERIFIABLE
    reason: str
    required_source: str | None = None
    limitations: list[str] = Field(default_factory=list)


class AuditInputField(BaseModel):
    """Provenance for a single review field used by the audit handoff."""

    model_config = ConfigDict(extra="forbid")

    field_name: str
    review_state: str
    current_value: Any = None
    original_extracted_value: Any = None
    original_raw_text: str | None = None
    normalized_extracted_value: str | None = None
    extraction_confidence: float | None = None
    extraction_status: str | None = None
    evidence_snippet: str | None = None
    page_number: int | None = None
    used_in_audit: bool = False


class AuditProvenance(BaseModel):
    """Source and correction provenance for the confirmed audit inputs."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    review_version: int
    review_status_at_confirmation: str
    confirmed_at: datetime
    extraction_status: str | None = None
    provider_metadata: dict[str, Any] = Field(default_factory=dict)
    review_limitations: list[str] = Field(default_factory=list)
    fields_confirmed_as_extracted: list[str] = Field(default_factory=list)
    fields_corrected: list[str] = Field(default_factory=list)
    fields_missing: list[str] = Field(default_factory=list)
    corrections_applied: list[FieldCorrection] = Field(default_factory=list)
    input_fields: dict[str, AuditInputField] = Field(default_factory=dict)
    source: str = "consumer_confirmed_review"


class AuditExecutionResponse(BaseModel):
    """Structured, frontend-consumable deterministic audit result."""

    model_config = ConfigDict(extra="forbid")

    audit_id: str
    upload_id: str
    review_version: int
    confirmed_at: datetime
    overall_status: OverallAuditStatus
    validation_status: str
    verified_calculations: list[ReconciliationCheckResult] = Field(default_factory=list)
    potential_discrepancies: list[DiscrepancyFinding] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    unverifiable_checks: list[UnverifiableCheck] = Field(default_factory=list)
    user_confirmation_requirements: list[DiscrepancyFinding] = Field(
        default_factory=list
    )
    checks: list[ReconciliationCheckResult] = Field(default_factory=list)
    findings: list[DiscrepancyFinding] = Field(default_factory=list)
    summary: AuditSummary
    limitations: list[str] = Field(default_factory=list)
    provenance: AuditProvenance


def _dedupe(items: list[str]) -> list[str]:
    """Preserve order while removing duplicate strings."""
    return list(dict.fromkeys(items))


def _billing_date(bill: ElectricityBill) -> date | None:
    """Choose the most specific available billing date for tariff look-up."""
    period = bill.billing_period
    return period.issue_date or period.end_date or period.start_date


def _tariff_unavailability_reason(bill: ElectricityBill) -> str:
    """Explain why tariff-dependent checks cannot be performed."""
    billing_date = _billing_date(bill)
    if not bill.provider:
        return "Provider is unavailable; tariff data cannot be looked up."
    if not bill.consumer_category:
        return "Consumer category is unavailable; tariff data cannot be looked up."
    if billing_date is None:
        return "Billing date is unavailable; tariff data cannot be looked up."

    lookup = lookup_tariff(
        _EMPTY_TARIFF_DATASET,
        provider=bill.provider,
        consumer_category=bill.consumer_category,
        billing_date=billing_date,
    )
    if lookup.outcome == TariffLookupOutcome.FOUND and lookup.entry is not None:
        if lookup.entry.is_verified_for_calculation():
            return (
                "A verified tariff entry exists, but tariff-dependent calculation "
                "is not implemented in this release."
            )
        return (
            "The matched tariff entry is not verified for calculation; "
            "tariff-dependent checks cannot be performed."
        )
    return lookup.message


def _build_tariff_checks(bill: ElectricityBill) -> list[UnverifiableCheck]:
    """Report every tariff-dependent component as UNVERIFIABLE without guessing."""
    reason = _tariff_unavailability_reason(bill)
    checks: list[UnverifiableCheck] = []
    for check_id, component, label, source in _TARIFF_DEPENDENT_CHECKS:
        checks.append(
            UnverifiableCheck(
                check_id=check_id,
                component=label,
                reason=reason,
                required_source=source,
                limitations=[
                    "No tariff values, tax rates, or billing assumptions are invented.",
                    f"Component '{component}' requires verified tariff data.",
                ],
            )
        )
    return checks


def _build_provenance(
    review: BillReview,
    confirmed: ConfirmedBillData,
    confirmed_at: datetime,
) -> AuditProvenance:
    """Capture the review and extraction provenance behind the audit inputs."""
    input_fields: dict[str, AuditInputField] = {}
    for field_name, review_field in review.review_fields.items():
        input_fields[field_name] = AuditInputField(
            field_name=review_field.field_name,
            review_state=review_field.review_state.value,
            current_value=review_field.current_value,
            original_extracted_value=review_field.original_extracted_value,
            original_raw_text=review_field.original_raw_text,
            normalized_extracted_value=review_field.normalized_extracted_value,
            extraction_confidence=review_field.extraction_confidence,
            extraction_status=review_field.extraction_status,
            evidence_snippet=review_field.evidence_snippet,
            page_number=review_field.page_number,
            used_in_audit=(
                review_field.review_state in _TERMINAL_STATES
                and review_field.current_value is not None
            ),
        )

    return AuditProvenance(
        upload_id=review.upload_id,
        review_version=confirmed.review_version,
        review_status_at_confirmation=review.overall_status.value,
        confirmed_at=confirmed_at,
        extraction_status=review.extraction_status,
        provider_metadata=dict(review.provider_metadata),
        review_limitations=list(review.limitations),
        fields_confirmed_as_extracted=list(confirmed.fields_confirmed_as_extracted),
        fields_corrected=list(confirmed.fields_corrected),
        fields_missing=list(confirmed.fields_missing),
        corrections_applied=list(confirmed.corrections_applied),
        input_fields=input_fields,
    )


def build_audit_execution_response(
    review: BillReview,
    confirmed: ConfirmedBillData,
    reconciliation: BillReconciliationResponse,
    *,
    confirmed_at: datetime | None = None,
    bill: ElectricityBill | None = None,
) -> AuditExecutionResponse:
    """Assemble the structured audit response from existing engine output."""
    if confirmed_at is None:
        confirmed_at = review.updated_at
    if bill is None:
        bill = build_electricity_bill_from_confirmed(confirmed, review=review)

    checks = [
        reconciliation.meter_reconciliation,
        reconciliation.consumption_reconciliation,
        reconciliation.bill_arithmetic_reconciliation,
    ]
    findings = list(reconciliation.findings)

    tariff_checks = _build_tariff_checks(bill)
    unsupported_checks = [
        UnverifiableCheck(
            check_id=finding.finding_id,
            component=finding.field,
            reason=finding.explanation,
            limitations=list(finding.limitations),
        )
        for finding in findings
        if finding.category == DiscrepancyCategory.UNSUPPORTED_CALCULATION
    ]
    unverifiable_checks = [*tariff_checks, *unsupported_checks]

    verified_calculations = [
        check for check in checks if check.status == ReconciliationStatus.MATCH
    ]
    potential_discrepancies = [
        finding
        for finding in findings
        if finding.category in _DISCREPANCY_CATEGORIES
    ]
    user_confirmation_requirements = [
        finding
        for finding in findings
        if finding.category == DiscrepancyCategory.USER_CONFIRMATION_REQUIRED
    ]

    missing_information: list[str] = []
    for field_name in confirmed.fields_missing:
        missing_information.append(
            f"{field_name}: marked missing by the consumer and excluded from "
            "audit calculations."
        )
    validation = validate_bill(bill)
    for field_name in validation.summary.missing_required_fields:
        missing_information.append(
            f"{field_name}: required audit field is missing from the confirmed bill."
        )
    for check in checks:
        missing_information.extend(check.missing_information)
    for finding in findings:
        if finding.category == DiscrepancyCategory.MISSING_INFORMATION:
            missing_information.append(f"{finding.field}: {finding.explanation}")
    missing_information = _dedupe(missing_information)

    limitations = list(reconciliation.limitations)
    if tariff_checks:
        limitations.append(
            "Tariff-dependent checks are UNVERIFIABLE: " + tariff_checks[0].reason
        )
    for check in unsupported_checks:
        limitations.append(f"{check.check_id}: {check.reason}")
    limitations = _dedupe(limitations)

    overall_status = reconciliation.overall_status
    if overall_status == OverallAuditStatus.RECONCILED and (
        unverifiable_checks or missing_information
    ):
        overall_status = OverallAuditStatus.RECONCILED_WITH_LIMITATIONS

    unverifiable_items = _dedupe([check.check_id for check in unverifiable_checks])
    summary = reconciliation.summary.model_copy(
        update={
            "overall_status": overall_status,
            "limitations": limitations,
            "unverifiable_items": unverifiable_items,
        }
    )

    return AuditExecutionResponse(
        audit_id=f"audit_{review.upload_id}_v{review.version}",
        upload_id=review.upload_id,
        review_version=review.version,
        confirmed_at=confirmed_at,
        overall_status=overall_status,
        validation_status=reconciliation.validation_status,
        verified_calculations=verified_calculations,
        potential_discrepancies=potential_discrepancies,
        missing_information=missing_information,
        unverifiable_checks=unverifiable_checks,
        user_confirmation_requirements=user_confirmation_requirements,
        checks=checks,
        findings=findings,
        summary=summary,
        limitations=limitations,
        provenance=_build_provenance(review, confirmed, confirmed_at),
    )


def execute_confirmed_audit(review: BillReview) -> AuditExecutionResponse:
    """Run the deterministic audit against consumer-confirmed review data.

    The review object is never mutated or persisted by this function. A deep
    copy is confirmed in memory so repeated audit requests cannot alter the
    stored review or its correction history.
    """
    if review.overall_status != OverallReviewStatus.CONFIRMED:
        raise AuditRequiresConfirmedReviewError(review.overall_status.value)

    confirmed_at = review.updated_at
    working_review = review.model_copy(deep=True)
    confirmed = confirm_review(working_review)
    bill = build_electricity_bill_from_confirmed(confirmed, review=working_review)
    validation = validate_bill(bill)
    audit_input = build_audit_input(
        validation,
        confirmed_fields=[
            *confirmed.fields_confirmed_as_extracted,
            *confirmed.fields_corrected,
        ],
    )
    reconciliation = reconcile_bill(audit_input)

    return build_audit_execution_response(
        review,
        confirmed,
        reconciliation,
        confirmed_at=confirmed_at,
        bill=bill,
    )

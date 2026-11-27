"""Review engine: creates review sessions from extractions and processes consumer updates.

This module bridges extraction output → review state → confirmed data.
It never performs calculations or audit checks itself.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.domain.review_schemas import (
    BillReview,
    ConfirmedBillData,
    FieldCorrection,
    OverallReviewStatus,
    ReviewField,
    ReviewFieldState,
    ReviewFieldUpdate,
    ReviewSubmission,
)
from app.extraction.schemas import BillExtractionResponse, RawExtractedItem


# Fields to populate in a review from extraction response
_FIELD_LABELS: dict[str, str] = {
    "provider": "Electricity Provider / DISCO",
    "reference_number": "Consumer Reference Number",
    "consumer_name": "Consumer Name",
    "consumer_category": "Consumer Category",
    "meter_number": "Meter Number",
    "tariff_category": "Tariff Category",
    "meter_type": "Meter Type",
    "solar_net_metering": "Solar / Net Metering",
    "billing_period.billing_month": "Billing Month",
    "billing_period.start_date": "Billing Period Start",
    "billing_period.end_date": "Billing Period End",
    "billing_period.billing_days": "Billing Days",
    "billing_period.issue_date": "Issue Date",
    "billing_period.due_date": "Due Date",
    "meter_readings.previous_reading": "Previous Meter Reading",
    "meter_readings.current_reading": "Current Meter Reading",
    "meter_readings.meter_multiplier": "Meter Multiplier",
    "meter_readings.units_billed": "Units Billed",
    "amounts.amount_payable": "Amount Payable",
    "amounts.arrears": "Arrears",
    "amounts.adjustments": "Adjustments",
    "amounts.fuel_adjustments": "Fuel Price Adjustments",
    "amounts.other_adjustments": "Other Adjustments",
    "amounts.rebates_or_credits": "Rebates / Credits",
    "amounts.taxes": "Taxes",
    "amounts.fixed_charges": "Fixed Charges",
    "amounts.energy_charges": "Energy Charges",
    "amounts.current_charges": "Current Charges",
    "amounts.amount_after_due_date": "Amount After Due Date",
    "amounts.late_payment_surcharge": "Late Payment Surcharge",
    "amounts.currency": "Currency",
}


def _initial_review_state(item: RawExtractedItem) -> ReviewFieldState:
    """Determine initial review state from extraction status and confidence."""
    if item.status.value == "NOT_FOUND":
        return ReviewFieldState.MISSING
    if item.status.value == "UNREADABLE":
        return ReviewFieldState.NEEDS_CONFIRMATION
    if item.status.value == "AMBIGUOUS":
        return ReviewFieldState.AMBIGUOUS
    if item.requires_user_confirmation:
        return ReviewFieldState.NEEDS_CONFIRMATION
    if item.confidence_score is not None and item.confidence_score < 0.60:
        return ReviewFieldState.NEEDS_CONFIRMATION
    if item.confidence_score is not None and item.confidence_score < 0.85:
        return ReviewFieldState.NEEDS_CONFIRMATION
    # High confidence extracted fields still start as NOT_REVIEWED
    # so the consumer must explicitly confirm them
    return ReviewFieldState.NOT_REVIEWED


def create_review_from_extraction(
    extraction_response: BillExtractionResponse,
) -> BillReview:
    """Build a BillReview from a BillExtractionResponse.

    Every extracted field gets a ReviewField. The original extraction
    values are preserved immutably.
    """
    now = datetime.now(timezone.utc)
    review_fields: dict[str, ReviewField] = {}

    for item in extraction_response.fields:
        field_name = item.field_name
        review_state = _initial_review_state(item)

        current_value: Any = None
        if item.normalized_value is not None:
            current_value = item.normalized_value
        elif item.raw_text is not None:
            current_value = item.raw_text

        review_fields[field_name] = ReviewField(
            field_name=field_name,
            field_label=_FIELD_LABELS.get(field_name, field_name),
            original_extracted_value=item.normalized_value or item.raw_text,
            original_raw_text=item.raw_text,
            normalized_extracted_value=item.normalized_value,
            extraction_confidence=item.confidence_score,
            evidence_snippet=item.evidence_snippet,
            page_number=item.page_number,
            extraction_status=item.status.value,
            current_value=current_value if review_state != ReviewFieldState.MISSING else None,
            review_state=review_state,
        )

    review = BillReview(
        upload_id=extraction_response.upload_id,
        review_fields=review_fields,
        overall_status=OverallReviewStatus.PENDING_REVIEW,
        version=1,
        created_at=now,
        updated_at=now,
        extraction_status=extraction_response.extraction_status.value,
        provider_metadata=extraction_response.provider_metadata,
        limitations=extraction_response.limitations,
    )

    # Compute initial status from fields
    review.overall_status = review.compute_overall_status()
    return review


class ReviewVersionConflictError(Exception):
    """Raised when submitted version does not match current review version."""

    def __init__(self, expected: int, submitted: int) -> None:
        self.expected = expected
        self.submitted = submitted
        super().__init__(
            f"Version conflict: review is at version {expected}, "
            f"but submission has version {submitted}."
        )


class ReviewFieldNotFoundError(Exception):
    """Raised when a submitted field update references a non-existent field."""

    def __init__(self, field_name: str) -> None:
        self.field_name = field_name
        super().__init__(f"Review field '{field_name}' does not exist.")


class ReviewNotConfirmableError(Exception):
    """Raised when trying to confirm a review that is not ready."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def apply_review_updates(
    review: BillReview,
    submission: ReviewSubmission,
) -> BillReview:
    """Apply a batch of field updates to an existing review.

    Validates version for optimistic concurrency, applies updates,
    records corrections, and recomputes overall status.
    Returns the mutated review (caller is responsible for persistence).
    """
    if submission.version != review.version:
        raise ReviewVersionConflictError(review.version, submission.version)

    now = datetime.now(timezone.utc)

    for update in submission.updates:
        rf = review.review_fields.get(update.field_name)
        if rf is None:
            raise ReviewFieldNotFoundError(update.field_name)

        previous_value = rf.current_value

        if update.action == "confirm":
            # Confirm the current value (extracted or previously corrected)
            if rf.current_value is None and rf.original_extracted_value is not None:
                rf.current_value = rf.original_extracted_value
            rf.review_state = ReviewFieldState.CONFIRMED

        elif update.action == "correct":
            correction = FieldCorrection(
                field_name=update.field_name,
                previous_value=previous_value,
                new_value=update.new_value,
                reason=update.reason,
                timestamp=now,
            )
            review.corrections_history.append(correction)
            rf.current_value = update.new_value
            rf.review_state = ReviewFieldState.CORRECTED
            rf.correction_occurred = True
            rf.correction_reason = update.reason
            rf.correction_timestamp = now

        elif update.action == "mark_missing":
            rf.current_value = None
            rf.review_state = ReviewFieldState.MISSING

        elif update.action == "mark_invalid":
            rf.review_state = ReviewFieldState.INVALID
            if update.reason:
                rf.correction_reason = update.reason

        elif update.action == "flag_ambiguous":
            rf.review_state = ReviewFieldState.AMBIGUOUS
            if update.reason:
                rf.correction_reason = update.reason

    review.version += 1
    review.updated_at = now
    review.overall_status = review.compute_overall_status()

    return review


def reset_review(review: BillReview) -> BillReview:
    """Reset all fields to their original extraction state.

    Corrections history is preserved but all fields revert to initial review state.
    """
    now = datetime.now(timezone.utc)

    for rf in review.review_fields.values():
        rf.current_value = rf.original_extracted_value
        rf.review_state = ReviewFieldState.NOT_REVIEWED
        if rf.extraction_status == "NOT_FOUND":
            rf.review_state = ReviewFieldState.MISSING
            rf.current_value = None
        elif rf.extraction_status == "AMBIGUOUS":
            rf.review_state = ReviewFieldState.AMBIGUOUS
        elif rf.extraction_status == "UNREADABLE":
            rf.review_state = ReviewFieldState.NEEDS_CONFIRMATION
        rf.correction_occurred = False
        rf.correction_reason = None
        rf.correction_timestamp = None

    review.version += 1
    review.updated_at = now
    review.overall_status = review.compute_overall_status()

    return review


def confirm_review(review: BillReview) -> ConfirmedBillData:
    """Produce ConfirmedBillData from a review that is ready for audit.

    Raises ReviewNotConfirmableError if the review status is not READY_FOR_AUDIT.
    """
    review.overall_status = review.compute_overall_status()

    if review.overall_status not in {
        OverallReviewStatus.READY_FOR_AUDIT,
        OverallReviewStatus.CONFIRMED,
    }:
        raise ReviewNotConfirmableError(
            f"Review cannot be confirmed: status is {review.overall_status.value}. "
            "All fields must be confirmed, corrected, or explicitly marked missing."
        )

    now = datetime.now(timezone.utc)
    confirmed_fields: dict[str, Any] = {}
    fields_confirmed_as_extracted: list[str] = []
    fields_corrected: list[str] = []
    fields_missing: list[str] = []

    for field_name, rf in review.review_fields.items():
        if rf.review_state == ReviewFieldState.CONFIRMED:
            confirmed_fields[field_name] = rf.current_value
            fields_confirmed_as_extracted.append(field_name)
        elif rf.review_state == ReviewFieldState.CORRECTED:
            confirmed_fields[field_name] = rf.current_value
            fields_corrected.append(field_name)
        elif rf.review_state == ReviewFieldState.MISSING:
            fields_missing.append(field_name)
        # Other states should not reach here due to status check above

    review.overall_status = OverallReviewStatus.CONFIRMED
    review.updated_at = now

    return ConfirmedBillData(
        upload_id=review.upload_id,
        confirmed_at=now,
        review_version=review.version,
        confirmed_fields=confirmed_fields,
        corrections_applied=review.corrections_history,
        fields_confirmed_as_extracted=fields_confirmed_as_extracted,
        fields_corrected=fields_corrected,
        fields_missing=fields_missing,
    )

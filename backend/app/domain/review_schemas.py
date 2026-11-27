"""Consumer review and confirmation schemas for extracted electricity bill data.

These schemas model the workflow between AI extraction and deterministic auditing.
Consumers must review, correct, and confirm extracted fields before the audit
engine processes them. Original extraction data is preserved immutably alongside
any consumer corrections.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ReviewFieldState(str, Enum):
    """State of a single field during consumer review."""

    NOT_REVIEWED = "NOT_REVIEWED"
    CONFIRMED = "CONFIRMED"
    CORRECTED = "CORRECTED"
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"
    MISSING = "MISSING"
    INVALID = "INVALID"
    AMBIGUOUS = "AMBIGUOUS"


class OverallReviewStatus(str, Enum):
    """Aggregate status of the entire review session."""

    PENDING_REVIEW = "PENDING_REVIEW"
    IN_PROGRESS = "IN_PROGRESS"
    REQUIRES_CORRECTION = "REQUIRES_CORRECTION"
    REQUIRES_CONFIRMATION = "REQUIRES_CONFIRMATION"
    READY_FOR_AUDIT = "READY_FOR_AUDIT"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class ReviewField(BaseModel):
    """Single extracted field presented for consumer review.

    Preserves the original Gemini-extracted value immutably alongside any
    consumer-provided corrections.
    """

    model_config = ConfigDict(extra="forbid")

    field_name: str
    field_label: str = ""

    # Original extraction (immutable after creation)
    original_extracted_value: Any = None
    original_raw_text: str | None = None
    normalized_extracted_value: str | None = None
    extraction_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_snippet: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    extraction_status: str | None = None

    # Current consumer-provided or accepted value
    current_value: Any = None
    review_state: ReviewFieldState = ReviewFieldState.NOT_REVIEWED

    # Correction tracking
    correction_occurred: bool = False
    correction_reason: str | None = None
    correction_timestamp: datetime | None = None

    @model_validator(mode="after")
    def validate_correction_consistency(self) -> "ReviewField":
        if self.review_state == ReviewFieldState.CORRECTED:
            if not self.correction_occurred:
                self.correction_occurred = True
            if self.correction_timestamp is None:
                self.correction_timestamp = datetime.now(timezone.utc)
        if self.review_state == ReviewFieldState.CONFIRMED and self.current_value is None:
            # If confirmed with no current_value, adopt the extracted value
            if self.original_extracted_value is not None:
                self.current_value = self.original_extracted_value
        return self


class FieldCorrection(BaseModel):
    """Record of a single field correction made by the consumer."""

    model_config = ConfigDict(extra="forbid")

    field_name: str
    previous_value: Any = None
    new_value: Any = None
    reason: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ReviewIssue(BaseModel):
    """An issue preventing a field or section from being audit-ready."""

    model_config = ConfigDict(extra="forbid")

    field_name: str
    issue_type: str
    message: str
    blocking: bool = True


class CalculationReadiness(BaseModel):
    """Whether a specific calculation has all required fields confirmed."""

    model_config = ConfigDict(extra="forbid")

    calculation_name: str
    is_ready: bool = False
    eligible_fields: list[str] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    invalid_fields: list[str] = Field(default_factory=list)
    unconfirmed_fields: list[str] = Field(default_factory=list)
    explanation: str = ""


class AuditReadinessAssessment(BaseModel):
    """Per-calculation readiness assessment for the audit engine."""

    model_config = ConfigDict(extra="forbid")

    overall_ready: bool = False
    meter_reconciliation: CalculationReadiness
    consumption_reconciliation: CalculationReadiness
    bill_arithmetic: CalculationReadiness
    blocking_issues: list[ReviewIssue] = Field(default_factory=list)
    summary: str = ""


class BillReview(BaseModel):
    """Complete review state for a single bill upload.

    Tracks original extraction fields, consumer review progress,
    correction history, and overall review status.
    """

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    review_fields: dict[str, ReviewField] = Field(default_factory=dict)
    corrections_history: list[FieldCorrection] = Field(default_factory=list)
    overall_status: OverallReviewStatus = OverallReviewStatus.PENDING_REVIEW
    version: int = 1
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Links back to extraction
    extraction_status: str | None = None
    provider_metadata: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)

    def compute_overall_status(self) -> OverallReviewStatus:
        """Recompute overall_status from current review_fields state."""
        if not self.review_fields:
            return OverallReviewStatus.PENDING_REVIEW

        states = [rf.review_state for rf in self.review_fields.values()]

        if any(s == ReviewFieldState.INVALID for s in states):
            return OverallReviewStatus.REQUIRES_CORRECTION

        if any(s == ReviewFieldState.AMBIGUOUS for s in states):
            return OverallReviewStatus.REQUIRES_CONFIRMATION

        if any(s == ReviewFieldState.NEEDS_CONFIRMATION for s in states):
            return OverallReviewStatus.REQUIRES_CONFIRMATION

        if any(s == ReviewFieldState.NOT_REVIEWED for s in states):
            return OverallReviewStatus.IN_PROGRESS

        all_terminal = all(
            s in {ReviewFieldState.CONFIRMED, ReviewFieldState.CORRECTED, ReviewFieldState.MISSING}
            for s in states
        )
        if all_terminal:
            return OverallReviewStatus.READY_FOR_AUDIT

        return OverallReviewStatus.IN_PROGRESS


class ReviewFieldUpdate(BaseModel):
    """Consumer-submitted update for a single field during review."""

    model_config = ConfigDict(extra="forbid")

    field_name: str
    new_value: Any = None
    action: str  # "confirm", "correct", "mark_missing", "mark_invalid", "flag_ambiguous"
    reason: str = ""

    @field_validator("action")
    @classmethod
    def validate_action(cls, value: str) -> str:
        allowed = {"confirm", "correct", "mark_missing", "mark_invalid", "flag_ambiguous"}
        if value not in allowed:
            raise ValueError(f"action must be one of {sorted(allowed)}")
        return value

    @model_validator(mode="after")
    def validate_correct_has_value(self) -> "ReviewFieldUpdate":
        if self.action == "correct" and self.new_value is None:
            raise ValueError("'correct' action must supply a new_value.")
        return self


class ReviewSubmission(BaseModel):
    """Batch of field updates submitted by the consumer."""

    model_config = ConfigDict(extra="forbid")

    updates: list[ReviewFieldUpdate] = Field(min_length=1)
    version: int  # Optimistic concurrency: must match current BillReview.version


class ConfirmedBillData(BaseModel):
    """Immutable snapshot of consumer-confirmed bill data for the audit engine.

    Contains the confirmed ElectricityBill plus metadata linking back to the
    original extraction and review session.
    """

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    confirmed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    review_version: int
    # Serialized confirmed bill fields (matches ElectricityBill structure)
    confirmed_fields: dict[str, Any] = Field(default_factory=dict)
    corrections_applied: list[FieldCorrection] = Field(default_factory=list)
    fields_confirmed_as_extracted: list[str] = Field(default_factory=list)
    fields_corrected: list[str] = Field(default_factory=list)
    fields_missing: list[str] = Field(default_factory=list)
    readiness: AuditReadinessAssessment | None = None

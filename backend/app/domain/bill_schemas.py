"""Pydantic schemas for structured electricity bill data, extraction, and validation.

These schemas define the canonical data contracts between future bill extraction
pipelines, deterministic bill validation, and the deterministic audit engine.
No AI client calls, tariff assumptions, or complaint submission logic belong here.
"""

from __future__ import annotations

import math
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.domain.schemas import FieldStatus

HIGH_CONFIDENCE_THRESHOLD: float = 0.85
LOW_CONFIDENCE_THRESHOLD: float = 0.60


class ConfidenceCategory(str, Enum):
    """Deterministic confidence band for an extracted bill field."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"


class ValidationStatus(str, Enum):
    """Overall validation outcome for a structured electricity bill."""

    VALID = "VALID"
    VALID_WITH_WARNINGS = "VALID_WITH_WARNINGS"
    REQUIRES_USER_CONFIRMATION = "REQUIRES_USER_CONFIRMATION"
    INVALID = "INVALID"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class IssueSeverity(str, Enum):
    """Distinguishes blocking errors from non-blocking warnings."""

    ERROR = "ERROR"
    WARNING = "WARNING"


def _validate_strict_identifier(value: Any, field_label: str) -> str | None:
    """Ensure bill identifiers remain strings so leading zeros are never lost."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(
            f"{field_label} must be provided as a string to preserve leading zeros."
        )
    cleaned = value.strip()
    return cleaned if cleaned else None


def _validate_optional_text(value: Any) -> str | None:
    """Normalize optional free-text fields without inventing values."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Text field must be a string.")
    cleaned = value.strip()
    return cleaned if cleaned else None


def _validate_finite_decimal(value: Any) -> Decimal | None:
    """Parse finite Decimal values while rejecting booleans and NaN/Inf."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Numeric field must not be a boolean.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Invalid numeric value.") from exc
    if not dec.is_finite():
        raise ValueError("Numeric value must be finite.")
    return dec


def _validate_confidence_score(value: Any) -> float | None:
    """Validate that confidence is a finite float in [0.0, 1.0] or None."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Confidence score must be a number between 0 and 1.")
    try:
        score = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Confidence score must be numeric.") from exc
    if not math.isfinite(score) or score < 0.0 or score > 1.0:
        raise ValueError("Confidence score must be between 0.0 and 1.0.")
    return score


def categorize_confidence(confidence: float | None) -> ConfidenceCategory:
    """Map a numeric confidence score to its deterministic ConfidenceCategory."""
    if confidence is None:
        return ConfidenceCategory.UNKNOWN
    if confidence >= HIGH_CONFIDENCE_THRESHOLD:
        return ConfidenceCategory.HIGH
    if confidence >= LOW_CONFIDENCE_THRESHOLD:
        return ConfidenceCategory.MEDIUM
    return ConfidenceCategory.LOW


class ExtractedField(BaseModel):
    """Single extracted field with confidence, evidence, and confirmation state."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    field_name: str | None = None
    value: Any = None
    raw_value: str | int | float | Decimal | bool | date | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_category: ConfidenceCategory | None = None
    evidence: str | None = Field(
        default=None,
        validation_alias=AliasChoices("evidence", "source_description", "source"),
    )
    requires_confirmation: bool | None = None
    confirmed_by_user: bool = False
    status: FieldStatus | None = None

    @field_validator("confidence", mode="before")
    @classmethod
    def check_confidence(cls, value: Any) -> float | None:
        return _validate_confidence_score(value)

    @field_validator("field_name", "evidence", mode="before")
    @classmethod
    def check_optional_strings(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @model_validator(mode="after")
    def synchronize_confirmation_and_confidence(self) -> "ExtractedField":
        if self.status == FieldStatus.CONFIRMED and self.value is None:
            raise ValueError("A confirmed extracted field must contain a value.")
        if (
            self.status in {FieldStatus.MISSING, FieldStatus.UNREADABLE}
            and self.value is not None
        ):
            raise ValueError("Missing or unreadable extracted fields must not carry a value.")
        if self.confirmed_by_user and self.value is None:
            raise ValueError("Cannot mark a field as confirmed_by_user when value is null.")

        if self.confidence is None and self.confidence_category not in {
            None,
            ConfidenceCategory.UNKNOWN,
        }:
            raise ValueError(
                "confidence_category cannot be HIGH, MEDIUM, or LOW when confidence is null."
            )

        if self.confidence_category is None:
            self.confidence_category = categorize_confidence(self.confidence)

        if self.status == FieldStatus.CONFIRMED:
            self.confirmed_by_user = True

        if self.confirmed_by_user:
            self.requires_confirmation = False
            if self.status is None:
                self.status = FieldStatus.CONFIRMED
            return self

        low_confidence = (
            self.confidence is not None and self.confidence < LOW_CONFIDENCE_THRESHOLD
        ) or self.confidence_category == ConfidenceCategory.LOW

        medium_confidence = (
            self.confidence is not None and self.confidence < HIGH_CONFIDENCE_THRESHOLD
        ) or self.confidence_category == ConfidenceCategory.MEDIUM

        if low_confidence or self.status == FieldStatus.NEEDS_CONFIRMATION:
            self.requires_confirmation = True
        elif self.requires_confirmation is None:
            if self.status in {FieldStatus.MISSING, FieldStatus.UNREADABLE}:
                self.requires_confirmation = False
            elif medium_confidence or (self.confidence is None and self.value is not None):
                self.requires_confirmation = True
            else:
                self.requires_confirmation = False

        return self


class MeterReadings(BaseModel):
    """Meter readings, multiplier, and billed units from an electricity bill."""

    model_config = ConfigDict(extra="forbid")

    previous_reading: Decimal | None = None
    current_reading: Decimal | None = None
    meter_multiplier: Decimal | None = None
    units_billed: Decimal | None = None
    previous_reading_date: date | None = None
    current_reading_date: date | None = None

    @field_validator(
        "previous_reading",
        "current_reading",
        "meter_multiplier",
        "units_billed",
        mode="before",
    )
    @classmethod
    def check_finite_decimals(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)


class BillingPeriod(BaseModel):
    """Billing month, reading/billing period dates, and bill dates."""

    model_config = ConfigDict(extra="forbid")

    billing_month: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    billing_days: int | None = None
    issue_date: date | None = None
    due_date: date | None = None

    @field_validator("billing_month", mode="before")
    @classmethod
    def check_billing_month(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @field_validator("billing_days", mode="before")
    @classmethod
    def check_billing_days(cls, value: Any) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool):
            raise ValueError("billing_days must be an integer, not a boolean.")
        if isinstance(value, float) and not value.is_integer():
            raise ValueError("billing_days must be a whole integer.")
        if isinstance(value, Decimal) and value != value.to_integral_value():
            raise ValueError("billing_days must be a whole integer.")
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("billing_days must be an integer.") from exc


class BillAmounts(BaseModel):
    """Monetary line items and payable totals appearing on an electricity bill."""

    model_config = ConfigDict(extra="forbid")

    amount_payable: Decimal | None = None
    arrears: Decimal | None = None
    adjustments: Decimal | None = None
    fuel_adjustments: Decimal | None = None
    other_adjustments: Decimal | None = None
    rebates_or_credits: Decimal | None = None
    taxes: Decimal | None = None
    fixed_charges: Decimal | None = None
    energy_charges: Decimal | None = None
    current_charges: Decimal | None = None
    other_charges: dict[str, Decimal] | None = None
    amount_after_due_date: Decimal | None = None
    late_payment_surcharge: Decimal | None = None
    currency: str | None = None
    components_complete: bool | None = None

    @field_validator(
        "amount_payable",
        "arrears",
        "adjustments",
        "fuel_adjustments",
        "other_adjustments",
        "rebates_or_credits",
        "taxes",
        "fixed_charges",
        "energy_charges",
        "current_charges",
        "amount_after_due_date",
        "late_payment_surcharge",
        mode="before",
    )
    @classmethod
    def check_finite_decimals(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)

    @field_validator("other_charges", mode="before")
    @classmethod
    def check_other_charges(cls, value: Any) -> dict[str, Decimal] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError("other_charges must be a mapping of charge names to amounts.")
        cleaned: dict[str, Decimal] = {}
        for raw_key, raw_amount in value.items():
            if not isinstance(raw_key, str) or not raw_key.strip():
                raise ValueError("other_charges keys must be non-empty strings.")
            parsed_amount = _validate_finite_decimal(raw_amount)
            if parsed_amount is None:
                raise ValueError(f"other_charges['{raw_key}'] must not be null.")
            cleaned[raw_key.strip()] = parsed_amount
        return cleaned

    @field_validator("currency", mode="before")
    @classmethod
    def check_currency(cls, value: Any) -> str | None:
        return _validate_optional_text(value)


class ElectricityBill(BaseModel):
    """Structured representation of an electricity bill before and after validation."""

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        json_schema_extra={
            "examples": [
                {
                    "provider": "EXAMPLE_DISCO",
                    "reference_number": "00123456789012",
                    "consumer_name": "Redacted Consumer",
                    "consumer_category": "Domestic",
                    "meter_number": "00987654",
                    "tariff_category": "A-1",
                    "meter_type": "Single Phase",
                    "solar_net_metering": False,
                    "billing_period": {
                        "billing_month": "2026-10",
                        "start_date": "2026-09-01",
                        "end_date": "2026-10-01",
                        "billing_days": 30,
                        "issue_date": "2026-10-03",
                        "due_date": "2026-10-18",
                    },
                    "meter_readings": {
                        "previous_reading": "12540",
                        "current_reading": "12968",
                        "meter_multiplier": "1",
                        "units_billed": "428",
                    },
                    "amounts": {
                        "amount_payable": "12450.00",
                        "arrears": "0.00",
                        "adjustments": "0.00",
                        "taxes": "1200.00",
                        "fixed_charges": "200.00",
                    },
                    "raw_extracted_fields": {},
                }
            ]
        },
    )

    provider: str | None = Field(
        default=None,
        validation_alias=AliasChoices("provider", "disco", "utility_name"),
    )
    reference_number: str | None = None
    consumer_name: str | None = None
    consumer_category: str | None = None
    meter_number: str | None = None
    tariff_category: str | None = None
    meter_type: str | None = None
    solar_net_metering: bool | None = None
    billing_period: BillingPeriod = Field(default_factory=BillingPeriod)
    meter_readings: MeterReadings = Field(default_factory=MeterReadings)
    amounts: BillAmounts = Field(default_factory=BillAmounts)
    raw_extracted_fields: dict[str, ExtractedField] = Field(default_factory=dict)

    @field_validator("reference_number", mode="before")
    @classmethod
    def check_reference_number(cls, value: Any) -> str | None:
        return _validate_strict_identifier(value, "reference_number")

    @field_validator("meter_number", mode="before")
    @classmethod
    def check_meter_number(cls, value: Any) -> str | None:
        return _validate_strict_identifier(value, "meter_number")

    @field_validator(
        "provider",
        "consumer_name",
        "consumer_category",
        "tariff_category",
        "meter_type",
        mode="before",
    )
    @classmethod
    def check_text_fields(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @model_validator(mode="after")
    def populate_raw_field_names(self) -> "ElectricityBill":
        for key, extracted in self.raw_extracted_fields.items():
            if extracted.field_name is None:
                extracted.field_name = key
        return self


class ExtractionResult(BaseModel):
    """Output contract for a future AI/OCR extraction pipeline."""

    model_config = ConfigDict(extra="forbid")

    extractor_version: str | None = None
    source_document_ref: str | None = None
    bill_format_id: str | None = None
    bill: ElectricityBill
    fields: dict[str, ExtractedField] = Field(default_factory=dict)
    unreadable_fields: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    overall_confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("overall_confidence", mode="before")
    @classmethod
    def check_overall_confidence(cls, value: Any) -> float | None:
        return _validate_confidence_score(value)

    @field_validator("extractor_version", "source_document_ref", "bill_format_id", mode="before")
    @classmethod
    def check_metadata_strings(cls, value: Any) -> str | None:
        return _validate_optional_text(value)

    @model_validator(mode="after")
    def populate_field_names(self) -> "ExtractionResult":
        for key, extracted in self.fields.items():
            if extracted.field_name is None:
                extracted.field_name = key
        return self


class ValidationIssue(BaseModel):
    """Structured error or warning produced by deterministic bill validation."""

    model_config = ConfigDict(extra="forbid")

    code: str
    severity: IssueSeverity
    field: str
    message: str
    observed_value: Any = None
    expected_rule: str | None = None
    blocking: bool | None = None

    @model_validator(mode="after")
    def derive_blocking(self) -> "ValidationIssue":
        if self.blocking is None:
            self.blocking = self.severity == IssueSeverity.ERROR
        return self


class ConfirmationRequiredField(BaseModel):
    """Details about an extracted field that requires user confirmation."""

    model_config = ConfigDict(extra="forbid")

    field: str
    reason: str
    value: Any = None
    raw_value: Any = None
    confidence: float | None = None
    confidence_category: ConfidenceCategory = ConfidenceCategory.UNKNOWN
    evidence: str | None = None


class ValidationSummary(BaseModel):
    """High-level summary of bill validation results."""

    model_config = ConfigDict(extra="forbid")

    status: ValidationStatus
    is_valid: bool
    ready_for_audit: bool
    error_count: int
    warning_count: int
    confirmation_required_count: int
    missing_required_fields: list[str] = Field(default_factory=list)
    checks_performed: list[str] = Field(default_factory=list)
    message: str


class AuditInput(BaseModel):
    """Validated handoff contract for the deterministic audit engine."""

    model_config = ConfigDict(extra="forbid")

    bill: ElectricityBill
    validation_status: ValidationStatus
    is_ready_for_audit: bool
    confirmed_fields: list[str] = Field(default_factory=list)
    fields_requiring_confirmation: list[str] = Field(default_factory=list)
    blocking_issues: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)
    source_extraction: ExtractionResult | None = None

    @model_validator(mode="after")
    def verify_audit_readiness_consistency(self) -> "AuditInput":
        ready_statuses = {ValidationStatus.VALID, ValidationStatus.VALID_WITH_WARNINGS}
        if self.is_ready_for_audit:
            if self.validation_status not in ready_statuses:
                raise ValueError(
                    "AuditInput cannot be ready_for_audit unless validation_status is VALID or VALID_WITH_WARNINGS."
                )
            if self.blocking_issues:
                raise ValueError(
                    "AuditInput cannot be ready_for_audit while blocking_issues exist."
                )
            if self.fields_requiring_confirmation:
                raise ValueError(
                    "AuditInput cannot be ready_for_audit while fields_requiring_confirmation exist."
                )
        return self


class BillValidationResponse(BaseModel):
    """Response returned by bill validation domain functions and API endpoint."""

    model_config = ConfigDict(extra="forbid")

    normalized_bill: ElectricityBill
    original_values: dict[str, Any] = Field(default_factory=dict)
    status: ValidationStatus
    errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)
    fields_requiring_confirmation: list[ConfirmationRequiredField] = Field(
        default_factory=list
    )
    summary: ValidationSummary
    audit_input: AuditInput

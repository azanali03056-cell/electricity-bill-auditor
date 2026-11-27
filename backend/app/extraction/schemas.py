"""Structured extraction schemas for Gemini multimodal output and API responses."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.bill_schemas import (
    BillValidationResponse,
    ExtractionResult,
    _validate_confidence_score,
)


class ExtractionFieldStatus(str, Enum):
    """Explicit extraction state for each field inspected in a bill document."""

    EXTRACTED = "EXTRACTED"
    NOT_FOUND = "NOT_FOUND"
    AMBIGUOUS = "AMBIGUOUS"
    UNREADABLE = "UNREADABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ExtractionWorkflowStatus(str, Enum):
    """Overall outcome of an extraction request."""

    EXTRACTION_SUCCESSFUL = "EXTRACTION_SUCCESSFUL"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"
    FAILED = "FAILED"
    SERVICE_NOT_CONFIGURED = "SERVICE_NOT_CONFIGURED"


class RawExtractedItem(BaseModel):
    """Single field extracted by the multimodal model with evidence and confidence signal."""

    model_config = ConfigDict(extra="forbid")

    field_name: str
    raw_text: str | None = None
    normalized_value: str | None = None
    status: ExtractionFieldStatus
    confidence_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Model-assessed confidence signal (not a calibrated probability of correctness).",
    )
    evidence_snippet: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    ambiguity_reason: str | None = None
    requires_user_confirmation: bool = False

    @field_validator("confidence_score", mode="before")
    @classmethod
    def check_confidence(cls, value: Any) -> float | None:
        return _validate_confidence_score(value)


class GeminiBillExtractionPayload(BaseModel):
    """Compact JSON response schema requested from Gemini structured output."""

    model_config = ConfigDict(extra="forbid")

    fields: list[RawExtractedItem] = Field(default_factory=list)
    document_type_indicators: list[str] = Field(default_factory=list)
    page_count_observed: int | None = Field(default=None, ge=1)
    unreadable_pages: list[int] = Field(default_factory=list)
    solar_net_metering_indicator: bool | None = None
    extraction_notes: list[str] = Field(default_factory=list)


class BillExtractionResponse(BaseModel):
    """Authorized API response returned by POST /api/v1/bills/{upload_id}/extract."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    extraction_status: ExtractionWorkflowStatus
    extraction_result: ExtractionResult
    validation_summary: BillValidationResponse
    fields: list[RawExtractedItem] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    ambiguous_fields: list[str] = Field(default_factory=list)
    unreadable_fields: list[str] = Field(default_factory=list)
    fields_requiring_review: list[str] = Field(default_factory=list)
    provider_metadata: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)

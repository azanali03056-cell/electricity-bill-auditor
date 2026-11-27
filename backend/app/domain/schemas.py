"""Typed request and response models for deterministic bill checks."""

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FieldStatus(str, Enum):
    """Evidence state of a value extracted from or entered for a bill."""

    CONFIRMED = "CONFIRMED"
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"
    MISSING = "MISSING"
    UNREADABLE = "UNREADABLE"


class CheckStatus(str, Enum):
    """Outcome labels used by the audit engine."""

    PASS = "PASS"
    MISMATCH = "MISMATCH"
    UNVERIFIABLE = "UNVERIFIABLE"
    NEEDS_USER_CONFIRMATION = "NEEDS_USER_CONFIRMATION"


class NumericBillField(BaseModel):
    """A numeric bill field with an explicit evidence/confirmation state."""

    model_config = ConfigDict(extra="forbid")

    value: Decimal | None = None
    status: FieldStatus

    @model_validator(mode="after")
    def validate_value_and_status(self) -> "NumericBillField":
        if self.status == FieldStatus.CONFIRMED and self.value is None:
            raise ValueError("A confirmed field must contain a value.")
        if self.status in {FieldStatus.MISSING, FieldStatus.UNREADABLE} and self.value is not None:
            raise ValueError("Missing or unreadable fields must not contain a value.")
        if self.value is not None and self.value < 0:
            raise ValueError("This field cannot be negative.")
        return self


class MeterMultiplierField(BaseModel):
    """Meter multiplier; it must be explicitly confirmed before use."""

    model_config = ConfigDict(extra="forbid")

    value: Decimal | None = Field(default=None, gt=0)
    status: FieldStatus

    @model_validator(mode="after")
    def validate_value_and_status(self) -> "MeterMultiplierField":
        if self.status == FieldStatus.CONFIRMED and self.value is None:
            raise ValueError("A confirmed meter multiplier must contain a value.")
        if self.status in {FieldStatus.MISSING, FieldStatus.UNREADABLE} and self.value is not None:
            raise ValueError("Missing or unreadable multiplier must not contain a value.")
        return self


class ConsumptionRequest(BaseModel):
    """Inputs for calculating consumption from two meter readings."""

    model_config = ConfigDict(extra="forbid")

    previous_reading: NumericBillField
    current_reading: NumericBillField
    meter_multiplier: MeterMultiplierField


class ConsumptionResult(BaseModel):
    """Auditable outcome; units are null unless every input is confirmed."""

    check_id: str = "meter_consumption"
    status: CheckStatus
    units: Decimal | None = None
    formula: str = "(current_reading - previous_reading) * meter_multiplier"
    inputs_used: dict[str, Decimal | None]
    explanation: str
    limitations: list[str] = Field(default_factory=list)

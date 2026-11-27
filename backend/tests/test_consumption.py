from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.consumption import calculate_consumption
from app.domain.schemas import (
    CheckStatus,
    ConsumptionRequest,
    FieldStatus,
    MeterMultiplierField,
    NumericBillField,
)


def test_calculates_confirmed_reading_difference(confirmed_readings):
    result = calculate_consumption(confirmed_readings)

    assert result.status == CheckStatus.PASS
    assert result.units == Decimal("428")
    assert result.inputs_used["previous_reading"] == Decimal("12540")
    assert result.inputs_used["current_reading"] == Decimal("12968")


def test_applies_confirmed_meter_multiplier(confirmed_readings):
    confirmed_readings.meter_multiplier.value = Decimal("2")

    result = calculate_consumption(confirmed_readings)

    assert result.status == CheckStatus.PASS
    assert result.units == Decimal("856")


def test_withholds_result_when_reading_needs_confirmation(confirmed_readings):
    confirmed_readings.current_reading.status = FieldStatus.NEEDS_CONFIRMATION

    result = calculate_consumption(confirmed_readings)

    assert result.status == CheckStatus.NEEDS_USER_CONFIRMATION
    assert result.units is None
    assert "current_reading" in result.limitations[0]


def test_unconfirmed_value_without_candidate_still_requests_confirmation(confirmed_readings):
    confirmed_readings.current_reading = NumericBillField(
        value=None, status=FieldStatus.NEEDS_CONFIRMATION
    )

    result = calculate_consumption(confirmed_readings)

    assert result.status == CheckStatus.NEEDS_USER_CONFIRMATION
    assert result.units is None
    assert "current_reading" in result.limitations[0]


def test_missing_reading_is_unverifiable(confirmed_readings):
    confirmed_readings.current_reading = NumericBillField(status=FieldStatus.MISSING)

    result = calculate_consumption(confirmed_readings)

    assert result.status == CheckStatus.UNVERIFIABLE
    assert result.units is None


def test_unreadable_multiplier_is_unverifiable(confirmed_readings):
    confirmed_readings.meter_multiplier = MeterMultiplierField(status=FieldStatus.UNREADABLE)

    result = calculate_consumption(confirmed_readings)

    assert result.status == CheckStatus.UNVERIFIABLE
    assert result.units is None


def test_lower_current_reading_is_not_assumed_to_be_rollover(confirmed_readings):
    confirmed_readings.current_reading.value = Decimal("12000")

    result = calculate_consumption(confirmed_readings)

    assert result.status == CheckStatus.UNVERIFIABLE
    assert result.units is None
    assert "rollover" in result.explanation


def test_rejects_negative_reading():
    with pytest.raises(ValidationError):
        NumericBillField(value=Decimal("-1"), status=FieldStatus.CONFIRMED)


def test_rejects_zero_or_negative_multiplier():
    with pytest.raises(ValidationError):
        MeterMultiplierField(value=Decimal("0"), status=FieldStatus.CONFIRMED)


def test_confirmed_field_requires_a_value():
    with pytest.raises(ValidationError):
        NumericBillField(value=None, status=FieldStatus.CONFIRMED)


def test_missing_field_cannot_carry_a_value():
    with pytest.raises(ValidationError):
        NumericBillField(value=Decimal("100"), status=FieldStatus.MISSING)


def test_rejects_unexpected_request_fields():
    with pytest.raises(ValidationError):
        ConsumptionRequest.model_validate(
            {
                "previous_reading": {"value": 1, "status": "CONFIRMED"},
                "current_reading": {"value": 2, "status": "CONFIRMED"},
                "meter_multiplier": {"value": 1, "status": "CONFIRMED"},
                "tariff_rate": 99,
            }
        )

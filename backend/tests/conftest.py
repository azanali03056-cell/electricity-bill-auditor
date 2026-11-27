from decimal import Decimal

import pytest

from app.domain.schemas import (
    ConsumptionRequest,
    FieldStatus,
    MeterMultiplierField,
    NumericBillField,
)


@pytest.fixture
def confirmed_readings() -> ConsumptionRequest:
    return ConsumptionRequest(
        previous_reading=NumericBillField(value=Decimal("12540"), status=FieldStatus.CONFIRMED),
        current_reading=NumericBillField(value=Decimal("12968"), status=FieldStatus.CONFIRMED),
        meter_multiplier=MeterMultiplierField(value=Decimal("1"), status=FieldStatus.CONFIRMED),
    )

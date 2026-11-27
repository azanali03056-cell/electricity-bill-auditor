"""Deterministic meter-consumption calculation. No tariff assumptions live here."""

from decimal import Decimal

from app.domain.schemas import (
    CheckStatus,
    ConsumptionRequest,
    ConsumptionResult,
    FieldStatus,
)


def calculate_consumption(request: ConsumptionRequest) -> ConsumptionResult:
    """Calculate units only when both readings and the multiplier are confirmed.

    A current reading below the previous reading is not automatically treated as
    rollover or meter replacement. Those cases require a separately verified rule.
    """
    fields = {
        "previous_reading": request.previous_reading,
        "current_reading": request.current_reading,
        "meter_multiplier": request.meter_multiplier,
    }
    inputs_used = {name: field.value for name, field in fields.items()}

    unavailable = [
        name
        for name, field in fields.items()
        if field.status in {FieldStatus.MISSING, FieldStatus.UNREADABLE}
    ]
    if unavailable:
        return ConsumptionResult(
            status=CheckStatus.UNVERIFIABLE,
            inputs_used=inputs_used,
            explanation="Consumption cannot be calculated because one or more required values are missing or unreadable.",
            limitations=[f"Unavailable required field: {name}" for name in unavailable],
        )

    unconfirmed = [
        name for name, field in fields.items() if field.status != FieldStatus.CONFIRMED
    ]
    if unconfirmed:
        return ConsumptionResult(
            status=CheckStatus.NEEDS_USER_CONFIRMATION,
            inputs_used=inputs_used,
            explanation="A calculation is withheld until every required value is confirmed by the user.",
            limitations=[f"Confirmation required: {name}" for name in unconfirmed],
        )

    previous = request.previous_reading.value
    current = request.current_reading.value
    multiplier = request.meter_multiplier.value

    # The schema and checks above guarantee these values are present.
    assert previous is not None and current is not None and multiplier is not None

    if current < previous:
        return ConsumptionResult(
            status=CheckStatus.UNVERIFIABLE,
            inputs_used=inputs_used,
            explanation="The current reading is lower than the previous reading. This version does not assume meter rollover, replacement, or reset rules.",
            limitations=[
                "Check meter replacement, rollover, reset, or reading-entry history before calculating consumption."
            ],
        )

    units = (current - previous) * multiplier
    return ConsumptionResult(
        status=CheckStatus.PASS,
        units=units,
        inputs_used=inputs_used,
        explanation="Consumption was calculated from confirmed readings and a confirmed meter multiplier.",
        limitations=[],
    )

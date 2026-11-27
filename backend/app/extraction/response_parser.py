"""Independent validation and parsing of raw JSON returned by Gemini."""

from __future__ import annotations

import json
import math
from typing import Any

from pydantic import ValidationError

from app.extraction.provider import ExtractionInvalidResponseError
from app.extraction.schemas import GeminiBillExtractionPayload


def _reject_non_finite_constants(raw_val: str) -> Any:
    raise ValueError(f"Non-finite JSON constant '{raw_val}' is not allowed.")


def parse_gemini_json(
    raw_text: str | None,
    *,
    max_bytes: int = 512_000,
) -> GeminiBillExtractionPayload:
    """Parse and schema-validate raw JSON text from the extraction provider.

    JSON validity is never treated as proof of factual correctness.
    """
    if raw_text is None or not raw_text.strip():
        raise ExtractionInvalidResponseError(
            "Extraction provider returned an empty response."
        )

    encoded_size = len(raw_text.encode("utf-8"))
    if encoded_size > max_bytes:
        raise ExtractionInvalidResponseError(
            f"Extraction response exceeded maximum allowed size ({max_bytes} bytes)."
        )

    try:
        parsed_obj = json.loads(
            raw_text,
            parse_constant=_reject_non_finite_constants,
        )
    except (json.JSONDecodeError, ValueError) as exc:
        raise ExtractionInvalidResponseError(
            "Extraction provider returned malformed JSON."
        ) from exc

    if not isinstance(parsed_obj, dict):
        raise ExtractionInvalidResponseError(
            "Extraction provider JSON root must be an object."
        )

    try:
        payload = GeminiBillExtractionPayload.model_validate(parsed_obj)
    except ValidationError as exc:
        raise ExtractionInvalidResponseError(
            "Extraction provider JSON did not match the expected extraction schema."
        ) from exc

    # Extra guard against non-finite confidence scores if constructed programmatically.
    for item in payload.fields:
        if item.confidence_score is not None and not math.isfinite(item.confidence_score):
            raise ExtractionInvalidResponseError(
                "Extraction provider returned a non-finite confidence score."
            )

    return payload

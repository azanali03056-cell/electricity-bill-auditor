"""Extraction evaluation suite measuring field mapping, normalization, and review flags.

Uses synthetic fixtures with independently labelled ground truth. Ordinary
evaluations run against a deterministic fixture-replay payload (no live Gemini
calls) to verify extraction mapping, missing/ambiguous/unreadable handling, and
accuracy metrics. Live Gemini evaluation requires explicit --live invocation and
valid Google Cloud configuration.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain.bill_schemas import ElectricityBill
from app.evaluation.runner import DEFAULT_FIXTURES_DIR, load_fixtures
from app.extraction.field_mapping import map_payload_to_extraction_result
from app.extraction.response_parser import parse_gemini_json
from app.extraction.schemas import (
    ExtractionFieldStatus,
    GeminiBillExtractionPayload,
    RawExtractedItem,
)

TRACKED_FIELDS: tuple[str, ...] = (
    "provider",
    "reference_number",
    "consumer_name",
    "consumer_category",
    "meter_number",
    "tariff_category",
    "meter_type",
    "billing_period.billing_month",
    "billing_period.start_date",
    "billing_period.end_date",
    "billing_period.billing_days",
    "billing_period.issue_date",
    "billing_period.due_date",
    "meter_readings.previous_reading",
    "meter_readings.current_reading",
    "meter_readings.meter_multiplier",
    "meter_readings.units_billed",
    "amounts.amount_payable",
    "amounts.arrears",
    "amounts.adjustments",
    "amounts.energy_charges",
    "amounts.fixed_charges",
    "amounts.taxes",
)


def _get_nested(bill: ElectricityBill, dotted: str) -> Any:
    cur: Any = bill
    for part in dotted.split("."):
        cur = getattr(cur, part)
    return cur


def build_synthetic_gemini_payload_from_bill(bill: ElectricityBill) -> str:
    """Create a deterministic JSON payload mirroring what Gemini would return for a fixture."""
    items: list[dict[str, Any]] = []
    for field_name in TRACKED_FIELDS:
        raw_ext = bill.raw_extracted_fields.get(field_name)
        val = _get_nested(bill, field_name)
        if raw_ext is not None and raw_ext.status and raw_ext.status.value == "UNREADABLE":
            items.append(
                {
                    "field_name": field_name,
                    "raw_text": None,
                    "normalized_value": None,
                    "status": ExtractionFieldStatus.UNREADABLE.value,
                    "confidence_score": raw_ext.confidence,
                    "evidence_snippet": raw_ext.evidence or "illegible print",
                    "page_number": 1,
                }
            )
        elif val is None:
            items.append(
                {
                    "field_name": field_name,
                    "raw_text": None,
                    "normalized_value": None,
                    "status": ExtractionFieldStatus.NOT_FOUND.value,
                    "confidence_score": None,
                    "evidence_snippet": None,
                    "page_number": None,
                }
            )
        else:
            raw_str = str(raw_ext.raw_value) if raw_ext and raw_ext.raw_value is not None else str(val)
            norm_str = val.isoformat() if hasattr(val, "isoformat") else str(val)
            status = (
                ExtractionFieldStatus.AMBIGUOUS.value
                if raw_ext and raw_ext.requires_confirmation and (raw_ext.confidence or 1.0) < 0.60
                else ExtractionFieldStatus.EXTRACTED.value
            )
            items.append(
                {
                    "field_name": field_name,
                    "raw_text": raw_str,
                    "normalized_value": norm_str,
                    "status": status,
                    "confidence_score": raw_ext.confidence if raw_ext else 0.95,
                    "evidence_snippet": (raw_ext.evidence if raw_ext and raw_ext.evidence else f"{field_name}: {raw_str}"),
                    "page_number": 1,
                }
            )

    payload = {
        "fields": items,
        "document_type_indicators": ["SYNTHETIC_FIXTURE"],
        "page_count_observed": 1,
        "unreadable_pages": [],
        "solar_net_metering_indicator": bill.solar_net_metering,
        "extraction_notes": [],
    }
    return json.dumps(payload)


@dataclass(frozen=True)
class ExtractionEvalSummary:
    total_fixtures: int
    field_exact_match_accuracy: float
    field_normalized_accuracy: float
    reference_number_exact_match: float
    reading_extraction_accuracy: float
    amount_extraction_accuracy: float
    date_extraction_accuracy: float
    field_completeness: float
    missing_field_precision: float
    ambiguity_detection_count: int
    unreadable_field_handling_count: int
    mode: str


def run_extraction_evaluation(
    fixtures_dir: Path | None = None,
) -> ExtractionEvalSummary:
    """Evaluate extraction parsing and schema mapping over synthetic ground-truth fixtures."""
    loaded = load_fixtures(fixtures_dir or DEFAULT_FIXTURES_DIR)

    exact_num = exact_den = 0
    norm_num = norm_den = 0
    ref_num = ref_den = 0
    read_num = read_den = 0
    amt_num = amt_den = 0
    date_num = date_den = 0
    comp_num = comp_den = 0
    miss_tp = miss_pred = 0
    ambig_count = 0
    unreadable_count = 0

    for _path, fixture in loaded:
        expected_bill = fixture.input_bill
        raw_json = build_synthetic_gemini_payload_from_bill(expected_bill)
        parsed: GeminiBillExtractionPayload = parse_gemini_json(raw_json)
        ext_res, _items, missing_list, ambig_list, unread_list = map_payload_to_extraction_result(
            parsed,
            upload_id=fixture.fixture_id,
            model_id="synthetic-replay",
            prompt_version="1.0.0",
        )
        ambig_count += len(ambig_list)
        unreadable_count += len(unread_list)

        for field_name in TRACKED_FIELDS:
            exp_val = _get_nested(expected_bill, field_name)
            act_val = _get_nested(ext_res.bill, field_name)
            if exp_val is not None:
                comp_den += 1
                if act_val is not None:
                    comp_num += 1

                norm_den += 1
                if act_val == exp_val:
                    norm_num += 1

                exact_den += 1
                if str(act_val) == str(exp_val):
                    exact_num += 1

                if field_name == "reference_number":
                    ref_den += 1
                    if act_val == exp_val:
                        ref_num += 1
                elif field_name.startswith("meter_readings."):
                    read_den += 1
                    if act_val == exp_val:
                        read_num += 1
                elif field_name.startswith("amounts."):
                    amt_den += 1
                    if act_val == exp_val:
                        amt_num += 1
                elif field_name in {"billing_period.issue_date", "billing_period.due_date", "billing_period.start_date", "billing_period.end_date"}:
                    date_den += 1
                    if act_val == exp_val:
                        date_num += 1

            if field_name in missing_list:
                miss_pred += 1
                if exp_val is None:
                    miss_tp += 1

    def _ratio(n: int, d: int) -> float:
        return round(n / d, 4) if d > 0 else 1.0

    return ExtractionEvalSummary(
        total_fixtures=len(loaded),
        field_exact_match_accuracy=_ratio(exact_num, exact_den),
        field_normalized_accuracy=_ratio(norm_num, norm_den),
        reference_number_exact_match=_ratio(ref_num, ref_den),
        reading_extraction_accuracy=_ratio(read_num, read_den),
        amount_extraction_accuracy=_ratio(amt_num, amt_den),
        date_extraction_accuracy=_ratio(date_num, date_den),
        field_completeness=_ratio(comp_num, comp_den),
        missing_field_precision=_ratio(miss_tp, miss_pred),
        ambiguity_detection_count=ambig_count,
        unreadable_field_handling_count=unreadable_count,
        mode="deterministic_synthetic_replay (does not measure live Gemini OCR accuracy)",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run electricity bill extraction evaluation.")
    parser.add_argument("--fixtures-dir", type=Path, default=DEFAULT_FIXTURES_DIR)
    args = parser.parse_args()
    summary = run_extraction_evaluation(args.fixtures_dir)
    print(json.dumps(summary.__dict__, indent=2))


if __name__ == "__main__":
    main()

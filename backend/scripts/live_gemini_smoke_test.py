"""Explicitly invoked live smoke-test for Google Cloud Gemini bill extraction.

This script is NEVER run by pytest. It exercises the actual application
GeminiExtractionProvider, response parser, field mapper, structural validator,
and Module 10 review initialization against a synthetic PDF fixture using
Application Default Credentials (ADC).

Usage (example):
    GOOGLE_GENAI_ENABLED=true \\
    GOOGLE_CLOUD_PROJECT=electricity-bill-auditor \\
    GOOGLE_CLOUD_LOCATION=global \\
    GOOGLE_GENAI_MODEL=gemini-3.8-flash \\
    GOOGLE_GENAI_ENTERPRISE_MODE=true \\
    GOOGLE_GENAI_API_VERSION=v1 \\
    GEMINI_THINKING_LEVEL=LOW \\
    python scripts/live_gemini_smoke_test.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.core.gemini_config import GeminiSettings
from app.domain.bill_validation import validate_extraction_result
from app.domain.review_engine import create_review_from_extraction
from app.extraction.field_mapping import map_payload_to_extraction_result
from app.extraction.gemini_provider import GeminiExtractionProvider
from app.extraction.prompts import EXTRACTION_SYSTEM_INSTRUCTION, build_extraction_prompt
from app.extraction.provider import ExtractionError
from app.extraction.response_parser import parse_gemini_json
from app.extraction.schemas import BillExtractionResponse, ExtractionWorkflowStatus


def build_synthetic_bill_pdf() -> bytes:
    """Build a minimal valid synthetic PDF containing redacted test bill text."""
    lines = [
        "EXAMPLE_DISCO ELECTRICITY BILL (SYNTHETIC TEST FIXTURE)",
        "Reference No: 00123456789012",
        "Meter No: 00987654",
        "Billing Month: OCT 2026",
        "Billing Days: 30",
        "Issue Date: 2026-10-03",
        "Due Date: 2026-10-18",
        "Previous Reading: 12540",
        "Current Reading: 12968",
        "Meter Multiplier: 1",
        "Units Billed: 428",
        "Energy Charges: 11050.00",
        "Fixed Charges: 200.00",
        "Taxes: 1200.00",
        "Amount Payable: 12450.00",
    ]
    text_ops = ["BT", "/F1 11 Tf", "50 750 Td", "14 TL"]
    for idx, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx == 0:
            text_ops.append(f"({escaped}) Tj")
        else:
            text_ops.append(f"T* ({escaped}) Tj")
    text_ops.append("ET")
    stream = "\n".join(text_ops).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)


async def run_smoke_test() -> int:
    settings = GeminiSettings.from_env()
    print(
        "Gemini config:",
        f"enabled={settings.enabled}",
        f"project={settings.project}",
        f"location={settings.location}",
        f"model={settings.model}",
        f"enterprise_mode={settings.enterprise_mode}",
        f"api_version={settings.api_version}",
        f"thinking_level={settings.thinking_level}",
    )

    try:
        provider = GeminiExtractionProvider(settings)
    except ExtractionError as exc:
        print(f"Configuration check failed [{exc.code}]: {exc.message}", file=sys.stderr)
        return 2

    pdf_bytes = build_synthetic_bill_pdf()
    prompt = build_extraction_prompt("application/pdf")

    try:
        provider_result = await provider.extract_bill(
            content=pdf_bytes,
            mime_type="application/pdf",
            prompt=prompt,
            system_instruction=EXTRACTION_SYSTEM_INSTRUCTION,
        )
        payload = parse_gemini_json(
            provider_result.raw_json_text,
            max_bytes=settings.max_response_bytes,
        )
    except ExtractionError as exc:
        print(f"Live extraction failed [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1

    (
        extraction_result,
        raw_items,
        missing_fields,
        ambiguous_fields,
        unreadable_fields,
    ) = map_payload_to_extraction_result(
        payload,
        upload_id="smoke_synthetic_001",
        model_id=provider_result.model_id,
        prompt_version=provider_result.prompt_version,
    )
    validation = validate_extraction_result(extraction_result)
    response = BillExtractionResponse(
        upload_id="smoke_synthetic_001",
        extraction_status=(
            ExtractionWorkflowStatus.REQUIRES_REVIEW
            if (validation.fields_requiring_confirmation or missing_fields or validation.errors)
            else ExtractionWorkflowStatus.EXTRACTION_SUCCESSFUL
        ),
        extraction_result=extraction_result,
        validation_summary=validation,
        fields=raw_items,
        missing_fields=missing_fields,
        ambiguous_fields=ambiguous_fields,
        unreadable_fields=unreadable_fields,
        fields_requiring_review=sorted(
            {f.field for f in validation.fields_requiring_confirmation}
            | set(ambiguous_fields)
            | set(unreadable_fields)
        ),
        provider_metadata={
            "provider": provider_result.provider_name,
            "model_id": provider_result.model_id,
            "prompt_version": provider_result.prompt_version,
        },
        limitations=extraction_result.extraction_warnings,
    )
    review = create_review_from_extraction(response)

    print(
        "Smoke test succeeded:",
        f"fields_extracted={len(raw_items)}",
        f"missing={len(missing_fields)}",
        f"ambiguous={len(ambiguous_fields)}",
        f"unreadable={len(unreadable_fields)}",
        f"validation_status={validation.status.value}",
        f"review_status={review.overall_status.value}",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_smoke_test()))

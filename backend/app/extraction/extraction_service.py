"""Application-level extraction service orchestrating authorized retrieval, Gemini extraction, and validation."""

from __future__ import annotations

from app.core.upload_config import CANONICAL_MIME_BY_TYPE, SupportedDocumentType
from app.domain.bill_validation import validate_extraction_result
from app.domain.upload_access import verify_upload_token
from app.extraction.field_mapping import map_payload_to_extraction_result
from app.extraction.prompts import EXTRACTION_SYSTEM_INSTRUCTION, build_extraction_prompt
from app.extraction.provider import ExtractionError, ExtractionProvider
from app.extraction.response_parser import parse_gemini_json
from app.extraction.schemas import BillExtractionResponse, ExtractionWorkflowStatus
from app.storage.base import DocumentStorage, StoredObjectMetadata

_SUPPORTED_MIMES = frozenset(CANONICAL_MIME_BY_TYPE.values())


class UploadAccessError(Exception):
    """Raised when an upload does not exist or its capability token is invalid/expired."""

    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class UnsupportedExtractionMediaError(ExtractionError):
    """Raised when the stored upload MIME type is not eligible for extraction."""

    def __init__(self, mime_type: str) -> None:
        super().__init__(
            "UNSUPPORTED_EXTRACTION_MEDIA_TYPE",
            f"MIME type '{mime_type}' is not supported for bill extraction.",
            status_code=415,
        )


def authorize_upload_for_extraction(
    *,
    storage: DocumentStorage,
    upload_id: str,
    presented_token: str | None,
) -> StoredObjectMetadata:
    """Verify upload existence and capability token before reading any bytes."""
    metadata = storage.get_metadata(upload_id)
    if metadata is None:
        raise UploadAccessError("UPLOAD_NOT_FOUND", "Upload record not found.", 404)

    valid, error_code = verify_upload_token(
        expected_hash=metadata.token_hash,
        presented_token=presented_token,
        expires_at=metadata.expires_at,
    )
    if not valid:
        status = 410 if error_code == "UPLOAD_CAPABILITY_EXPIRED" else 403
        msg = (
            "This upload capability has expired; please re-upload the document."
            if error_code == "UPLOAD_CAPABILITY_EXPIRED"
            else "Valid X-Upload-Token header is required to extract this upload."
        )
        raise UploadAccessError(error_code or "UPLOAD_CAPABILITY_INVALID", msg, status)

    if metadata.mime_type not in _SUPPORTED_MIMES:
        raise UnsupportedExtractionMediaError(metadata.mime_type)

    return metadata


async def extract_bill_for_upload(
    *,
    storage: DocumentStorage,
    provider: ExtractionProvider,
    upload_id: str,
    presented_token: str | None,
    max_response_bytes: int = 512_000,
) -> BillExtractionResponse:
    """Authorize, retrieve document bytes privately, extract fields, and validate structurally."""
    metadata = authorize_upload_for_extraction(
        storage=storage,
        upload_id=upload_id,
        presented_token=presented_token,
    )

    doc_bytes = storage.read_document(metadata)
    prompt = build_extraction_prompt(metadata.mime_type)

    provider_result = await provider.extract_bill(
        content=doc_bytes,
        mime_type=metadata.mime_type,
        prompt=prompt,
        system_instruction=EXTRACTION_SYSTEM_INSTRUCTION,
    )

    payload = parse_gemini_json(
        provider_result.raw_json_text,
        max_bytes=max_response_bytes,
    )

    (
        extraction_result,
        raw_items,
        missing_fields,
        ambiguous_fields,
        unreadable_fields,
    ) = map_payload_to_extraction_result(
        payload,
        upload_id=upload_id,
        model_id=provider_result.model_id,
        prompt_version=provider_result.prompt_version,
    )

    validation_summary = validate_extraction_result(extraction_result)
    review_fields = sorted(
        {f.field for f in validation_summary.fields_requiring_confirmation}
        | set(ambiguous_fields)
        | set(unreadable_fields)
    )

    overall_status = (
        ExtractionWorkflowStatus.REQUIRES_REVIEW
        if (review_fields or missing_fields or validation_summary.errors)
        else ExtractionWorkflowStatus.EXTRACTION_SUCCESSFUL
    )

    return BillExtractionResponse(
        upload_id=upload_id,
        extraction_status=overall_status,
        extraction_result=extraction_result,
        validation_summary=validation_summary,
        fields=raw_items,
        missing_fields=missing_fields,
        ambiguous_fields=ambiguous_fields,
        unreadable_fields=unreadable_fields,
        fields_requiring_review=review_fields,
        provider_metadata={
            "provider": provider_result.provider_name,
            "model_id": provider_result.model_id,
            "prompt_version": provider_result.prompt_version,
            "confidence_disclaimer": (
                "Confidence scores are model-assessed signals, not calibrated accuracy."
            ),
        },
        limitations=[
            "Extraction reads printed fields only and does not perform an electricity bill audit or tariff calculation.",
            *extraction_result.extraction_warnings,
        ],
    )

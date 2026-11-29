"""Authorized API endpoint for multimodal electricity bill extraction."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from app.core.gemini_config import GeminiSettings
from app.core.upload_config import UploadSettings
from app.domain.review_engine import create_review_from_extraction
from app.extraction.extraction_service import (
    UploadAccessError,
    extract_bill_for_upload,
)
from app.extraction.gemini_provider import GeminiExtractionProvider
from app.extraction.provider import ExtractionError, ExtractionProvider
from app.extraction.schemas import BillExtractionResponse
from app.storage.base import StorageError
from app.storage.factory import get_document_storage
from app.storage.review_store import LocalReviewStore, ReviewStoreError

logger = logging.getLogger(__name__)

extraction_router = APIRouter(prefix="/api/v1/bills", tags=["bills"])


def get_gemini_settings() -> GeminiSettings:
    return GeminiSettings.from_env()


def get_extraction_provider(
    settings: GeminiSettings = Depends(get_gemini_settings),
) -> ExtractionProvider:
    return GeminiExtractionProvider(settings)


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


@extraction_router.post(
    "/{upload_id}/extract",
    response_model=BillExtractionResponse,
)
async def extract_bill_endpoint(
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
    provider: ExtractionProvider = Depends(get_extraction_provider),
) -> BillExtractionResponse | JSONResponse:
    """Extract structured bill fields from an authorized, privately stored upload."""
    try:
        upload_settings = UploadSettings.from_env()
        gemini_settings = get_gemini_settings()
        storage = get_document_storage(upload_settings)
        result = await extract_bill_for_upload(
            storage=storage,
            provider=provider,
            upload_id=upload_id,
            presented_token=x_upload_token,
            max_response_bytes=gemini_settings.max_response_bytes,
        )
    except UploadAccessError as exc:
        return _error_response(exc.status_code, exc.code, exc.message)
    except ExtractionError as exc:
        return _error_response(exc.status_code, exc.code, exc.message)
    except StorageError as exc:
        logger.error("Storage error during extraction: %s", exc.code)
        return _error_response(503, exc.code, exc.message)
    except Exception:
        logger.exception("Unexpected error during bill extraction.")
        return _error_response(
            500,
            "INTERNAL_EXTRACTION_ERROR",
            "An unexpected error occurred while extracting bill fields.",
        )

    if result.upload_id != upload_id:
        logger.error(
            "Extraction response upload_id mismatch: requested %s, received %s",
            upload_id,
            result.upload_id,
        )
        return _error_response(
            500,
            "EXTRACTION_UPLOAD_ID_MISMATCH",
            "The extraction result did not match the requested upload. "
            "No review session was created.",
        )

    if not result.fields:
        logger.warning("Extraction returned no usable fields for upload %s", upload_id)
        return _error_response(
            502,
            "EXTRACTION_NO_USABLE_FIELDS",
            "Bill fields could not be extracted, so no review session was created. "
            "Please retry with a clearer document.",
        )

    # Create the consumer review before returning so the frontend can immediately
    # retrieve it. Preserve an existing review so retries cannot erase corrections.
    try:
        review_store = LocalReviewStore(upload_settings.local_upload_dir)
        if review_store.review_exists(upload_id):
            logger.info(
                "Review session already exists for upload %s; preserving it.", upload_id
            )
        else:
            review = create_review_from_extraction(result)
            review_store.save_review(review)
            logger.info(
                "Created review session for upload %s (v%d)",
                upload_id,
                review.version,
            )
    except ReviewStoreError as exc:
        logger.error(
            "Failed to persist review session for upload %s: %s", upload_id, exc.code
        )
        return _error_response(
            503,
            "REVIEW_PERSISTENCE_FAILED",
            "Bill fields were extracted, but the consumer review session could not be "
            "saved. No review is available; please retry.",
        )
    except Exception:
        logger.exception(
            "Unexpected error creating review session for upload %s", upload_id
        )
        return _error_response(
            500,
            "REVIEW_CREATION_FAILED",
            "Bill fields were extracted, but the consumer review session could not be "
            "created. Please retry.",
        )

    return result

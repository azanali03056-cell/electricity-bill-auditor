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
from app.storage.review_store import LocalReviewStore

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
        return await extract_bill_for_upload(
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

    # Auto-create a review session from the extraction response
    try:
        upload_settings = UploadSettings.from_env()
        review_store = LocalReviewStore(upload_settings.local_upload_dir)
        review = create_review_from_extraction(result)
        review_store.save_review(review)
        logger.info("Created review session for upload %s (v%d)", upload_id, review.version)
    except Exception:
        # Non-fatal: review can be created later via GET if this fails
        logger.warning("Failed to auto-create review session for upload %s", upload_id, exc_info=True)

    return result

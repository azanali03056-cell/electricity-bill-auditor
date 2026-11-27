"""Consumer review API endpoints for bill extraction review and confirmation.

These endpoints bridge Gemini extraction → consumer review → deterministic audit.
All endpoints require the X-Upload-Token capability header.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core.upload_config import UploadSettings
from app.domain.audit_handoff import prepare_audit_handoff
from app.domain.review_completeness import assess_audit_readiness
from app.domain.review_engine import (
    ReviewNotConfirmableError,
    ReviewVersionConflictError,
    ReviewFieldNotFoundError,
    apply_review_updates,
    confirm_review,
    reset_review,
)
from app.domain.review_schemas import (
    AuditReadinessAssessment,
    BillReview,
    OverallReviewStatus,
    ReviewSubmission,
)
from app.domain.upload_access import verify_upload_token
from app.storage.base import StoredObjectMetadata
from app.storage.factory import get_document_storage
from app.storage.review_store import (
    LocalReviewStore,
    ReviewNotFoundError,
    ReviewStoreError,
)

logger = logging.getLogger(__name__)

review_router = APIRouter(prefix="/api/v1/bills", tags=["review"])


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def _get_review_store() -> LocalReviewStore:
    """Get the review store backed by the local upload directory."""
    settings = UploadSettings.from_env()
    return LocalReviewStore(settings.local_upload_dir)


def _authorize(
    upload_id: str,
    x_upload_token: str | None,
) -> StoredObjectMetadata | JSONResponse:
    """Verify upload existence and capability token."""
    settings = UploadSettings.from_env()
    storage = get_document_storage(settings)
    metadata = storage.get_metadata(upload_id)
    if metadata is None:
        return _error(404, "UPLOAD_NOT_FOUND", "Upload record not found.")

    valid, error_code = verify_upload_token(
        expected_hash=metadata.token_hash,
        presented_token=x_upload_token,
        expires_at=metadata.expires_at,
    )
    if not valid:
        status = 410 if error_code == "UPLOAD_CAPABILITY_EXPIRED" else 403
        msg = (
            "This upload capability has expired; please re-upload the document."
            if error_code == "UPLOAD_CAPABILITY_EXPIRED"
            else "Valid X-Upload-Token header is required."
        )
        return _error(status, error_code or "UPLOAD_CAPABILITY_INVALID", msg)

    return metadata


@review_router.get("/{upload_id}/review")
async def get_review(
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
) -> JSONResponse:
    """Return the current BillReview for an upload."""
    auth_result = _authorize(upload_id, x_upload_token)
    if isinstance(auth_result, JSONResponse):
        return auth_result

    store = _get_review_store()
    try:
        review = store.load_review(upload_id)
    except ReviewNotFoundError:
        return _error(404, "REVIEW_NOT_FOUND", f"No review session for upload '{upload_id}'.")
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    return JSONResponse(
        status_code=200,
        content=review.model_dump(mode="json"),
    )


class ReviewStatusResponse(BaseModel):
    """Compact review status response."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    overall_status: OverallReviewStatus
    version: int
    total_fields: int
    reviewed_fields: int
    confirmed_fields: int
    corrected_fields: int
    missing_fields: int
    unconfirmed_fields: int
    invalid_fields: int
    readiness: AuditReadinessAssessment


@review_router.get("/{upload_id}/review/status")
async def get_review_status(
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
) -> JSONResponse:
    """Return compact review status and readiness assessment."""
    auth_result = _authorize(upload_id, x_upload_token)
    if isinstance(auth_result, JSONResponse):
        return auth_result

    store = _get_review_store()
    try:
        review = store.load_review(upload_id)
    except ReviewNotFoundError:
        return _error(404, "REVIEW_NOT_FOUND", f"No review session for upload '{upload_id}'.")
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    readiness = assess_audit_readiness(review)

    from app.domain.review_schemas import ReviewFieldState

    fields = review.review_fields.values()
    total = len(review.review_fields)
    confirmed = sum(1 for f in fields if f.review_state == ReviewFieldState.CONFIRMED)
    corrected = sum(1 for f in fields if f.review_state == ReviewFieldState.CORRECTED)
    missing = sum(1 for f in fields if f.review_state == ReviewFieldState.MISSING)
    invalid = sum(1 for f in fields if f.review_state == ReviewFieldState.INVALID)
    unconfirmed = sum(
        1
        for f in fields
        if f.review_state
        in {
            ReviewFieldState.NOT_REVIEWED,
            ReviewFieldState.NEEDS_CONFIRMATION,
            ReviewFieldState.AMBIGUOUS,
        }
    )
    reviewed = confirmed + corrected + missing

    status_response = ReviewStatusResponse(
        upload_id=upload_id,
        overall_status=review.overall_status,
        version=review.version,
        total_fields=total,
        reviewed_fields=reviewed,
        confirmed_fields=confirmed,
        corrected_fields=corrected,
        missing_fields=missing,
        unconfirmed_fields=unconfirmed,
        invalid_fields=invalid,
        readiness=readiness,
    )

    return JSONResponse(
        status_code=200,
        content=status_response.model_dump(mode="json"),
    )


@review_router.patch("/{upload_id}/review/fields")
async def update_review_fields(
    upload_id: str,
    submission: ReviewSubmission,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
) -> JSONResponse:
    """Apply consumer field updates to the review (with optimistic concurrency)."""
    auth_result = _authorize(upload_id, x_upload_token)
    if isinstance(auth_result, JSONResponse):
        return auth_result

    store = _get_review_store()
    try:
        review = store.load_review(upload_id)
    except ReviewNotFoundError:
        return _error(404, "REVIEW_NOT_FOUND", f"No review session for upload '{upload_id}'.")
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    try:
        updated = apply_review_updates(review, submission)
    except ReviewVersionConflictError as exc:
        return _error(
            409,
            "REVIEW_VERSION_CONFLICT",
            str(exc),
        )
    except ReviewFieldNotFoundError as exc:
        return _error(
            400,
            "REVIEW_FIELD_NOT_FOUND",
            str(exc),
        )

    try:
        store.save_review(updated)
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    return JSONResponse(
        status_code=200,
        content={
            "upload_id": upload_id,
            "version": updated.version,
            "overall_status": updated.overall_status.value,
            "message": "Review fields updated successfully.",
        },
    )


@review_router.post("/{upload_id}/review/confirm")
async def confirm_review_endpoint(
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
) -> JSONResponse:
    """Confirm the review and produce ConfirmedBillData for the audit engine."""
    auth_result = _authorize(upload_id, x_upload_token)
    if isinstance(auth_result, JSONResponse):
        return auth_result

    store = _get_review_store()
    try:
        review = store.load_review(upload_id)
    except ReviewNotFoundError:
        return _error(404, "REVIEW_NOT_FOUND", f"No review session for upload '{upload_id}'.")
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    try:
        confirmed = confirm_review(review)
    except ReviewNotConfirmableError as exc:
        return _error(
            400,
            "REVIEW_NOT_CONFIRMABLE",
            exc.reason,
        )

    # Build audit handoff
    handoff = prepare_audit_handoff(review, confirmed)

    # Persist updated review state (now CONFIRMED)
    try:
        store.save_review(review)
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    return JSONResponse(
        status_code=200,
        content=handoff,
    )


@review_router.post("/{upload_id}/review/reset")
async def reset_review_endpoint(
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
) -> JSONResponse:
    """Reset the review to its original extraction state."""
    auth_result = _authorize(upload_id, x_upload_token)
    if isinstance(auth_result, JSONResponse):
        return auth_result

    store = _get_review_store()
    try:
        review = store.load_review(upload_id)
    except ReviewNotFoundError:
        return _error(404, "REVIEW_NOT_FOUND", f"No review session for upload '{upload_id}'.")
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    updated = reset_review(review)

    try:
        store.save_review(updated)
    except ReviewStoreError as exc:
        return _error(500, exc.code, exc.message)

    return JSONResponse(
        status_code=200,
        content={
            "upload_id": upload_id,
            "version": updated.version,
            "overall_status": updated.overall_status.value,
            "message": "Review has been reset to original extraction state.",
        },
    )

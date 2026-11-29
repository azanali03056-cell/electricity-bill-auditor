"""Deterministic audit API endpoint for consumer-confirmed bill reviews.

The endpoint executes the existing deterministic reconciliation engine against
a confirmed review session. It never persists audit output or mutates the stored
review, and it reuses the same capability-token authorization as the review API.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse

from app.api.review_routes import _authorize, _get_review_store
from app.domain.audit_execution import (
    AuditExecutionResponse,
    AuditRequiresConfirmedReviewError,
    execute_confirmed_audit,
)
from app.domain.review_completeness import assess_audit_readiness
from app.domain.review_engine import ReviewNotConfirmableError
from app.storage.review_store import ReviewNotFoundError, ReviewStoreError

logger = logging.getLogger(__name__)

audit_router = APIRouter(prefix="/api/v1/bills", tags=["audit"])


def _audit_error(
    status_code: int,
    code: str,
    message: str,
    *,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    content: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        content["details"] = details
    return JSONResponse(status_code=status_code, content=content)


@audit_router.post("/{upload_id}/audit", response_model=AuditExecutionResponse)
async def execute_audit(
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
) -> AuditExecutionResponse | JSONResponse:
    """Execute a deterministic audit against a consumer-confirmed review."""
    auth_result = _authorize(upload_id, x_upload_token)
    if isinstance(auth_result, JSONResponse):
        return auth_result

    store = _get_review_store()
    try:
        review = store.load_review(upload_id)
    except ReviewNotFoundError:
        return _audit_error(
            404,
            "REVIEW_NOT_FOUND",
            f"No review session for upload '{upload_id}'.",
        )
    except ReviewStoreError as exc:
        return _audit_error(500, exc.code, exc.message)

    try:
        return execute_confirmed_audit(review)
    except AuditRequiresConfirmedReviewError as exc:
        readiness = assess_audit_readiness(review)
        return _audit_error(
            409,
            "REVIEW_NOT_CONFIRMED",
            str(exc),
            details={
                "review_status": review.overall_status.value,
                "review_version": review.version,
                "readiness": readiness.model_dump(mode="json"),
            },
        )
    except ReviewNotConfirmableError as exc:
        readiness = assess_audit_readiness(review)
        return _audit_error(
            409,
            "REVIEW_NOT_CONFIRMABLE",
            exc.reason,
            details={
                "review_status": review.overall_status.value,
                "review_version": review.version,
                "readiness": readiness.model_dump(mode="json"),
            },
        )
    except Exception:
        logger.exception("Audit execution failed for upload %s", upload_id)
        return _audit_error(
            500,
            "AUDIT_EXECUTION_FAILED",
            "The deterministic audit could not be completed. "
            "No audit results were stored.",
        )

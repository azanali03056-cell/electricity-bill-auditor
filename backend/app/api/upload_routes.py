"""Secure bill upload endpoint and capability-gated metadata status route."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Header, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.core.upload_config import UploadSettings
from app.domain.file_validation import FileValidationError, validate_uploaded_bytes
from app.domain.upload_access import generate_upload_token, hash_upload_token, verify_upload_token
from app.storage.base import (
    DocumentStorage,
    StorageConfigurationError,
    StorageUnavailableError,
    StoredObjectMetadata,
)
from app.storage.factory import get_document_storage

logger = logging.getLogger(__name__)

upload_router = APIRouter(prefix="/api/v1/bills", tags=["bills"])

_READ_CHUNK_BYTES = 64 * 1024  # 64 KiB streaming chunks


class BillUploadResponse(BaseModel):
    """Safe structured confirmation returned after a bill document is accepted."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    display_filename: str
    detected_type: str
    mime_type: str
    file_size_bytes: int
    uploaded_at: datetime
    expires_at: datetime
    status: Literal["ACCEPTED"] = "ACCEPTED"
    upload_token: str
    validation_notes: list[str]
    processing_note: str


class UploadStatusResponse(BaseModel):
    """Safe metadata returned to a holder of the upload capability token."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    display_filename: str
    detected_type: str
    file_size_bytes: int
    uploaded_at: datetime
    expires_at: datetime
    status: Literal["ACCEPTED"] = "ACCEPTED"


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def get_upload_settings() -> UploadSettings:
    return UploadSettings.from_env()


def get_storage_dependency(
    settings: UploadSettings = Depends(get_upload_settings),
) -> DocumentStorage:
    return get_document_storage(settings)


async def _read_bounded_upload(upload_file: UploadFile, max_bytes: int) -> bytes:
    """Read an UploadFile incrementally and abort immediately if it exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload_file.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max_bytes // (1024 * 1024)
            raise FileValidationError(
                code="FILE_TOO_LARGE",
                message=f"File exceeds the maximum allowed size of {max_mb} MB.",
                status_code=413,
            )
        chunks.append(chunk)
    return b"".join(chunks)


@upload_router.post(
    "/upload",
    response_model=BillUploadResponse,
    status_code=201,
)
async def upload_bill_document(
    file: UploadFile = File(...),
    settings: UploadSettings = Depends(get_upload_settings),
) -> BillUploadResponse | JSONResponse:
    """Validate and privately store an uploaded electricity bill document."""
    try:
        storage = get_document_storage(settings)
        content = await _read_bounded_upload(file, settings.max_upload_bytes)
        validated = validate_uploaded_bytes(
            raw_filename=file.filename,
            declared_mime_type=file.content_type,
            content=content,
            max_upload_bytes=settings.max_upload_bytes,
        )

        upload_id = f"upl_{secrets.token_urlsafe(16)}"
        raw_token = generate_upload_token()
        token_hash = hash_upload_token(raw_token)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(hours=settings.retention_hours)

        random_object_name = f"{secrets.token_hex(24)}.{validated.canonical_extension}"
        object_key = (
            f"{settings.gcs_prefix}/objects/{random_object_name}"
            if settings.storage_backend == "gcs"
            else random_object_name
        )

        metadata = StoredObjectMetadata(
            upload_id=upload_id,
            object_key=object_key,
            display_filename=validated.display_filename,
            detected_type=validated.detected_type.value,
            mime_type=validated.canonical_mime_type,
            size_bytes=validated.size_bytes,
            uploaded_at=now,
            expires_at=expires_at,
            token_hash=token_hash,
            storage_backend="gcs" if settings.storage_backend == "gcs" else "local",
        )
        storage.save_document(content=content, metadata=metadata)

        return BillUploadResponse(
            upload_id=upload_id,
            display_filename=validated.display_filename,
            detected_type=validated.detected_type.value,
            mime_type=validated.canonical_mime_type,
            file_size_bytes=validated.size_bytes,
            uploaded_at=now,
            expires_at=expires_at,
            upload_token=raw_token,
            validation_notes=list(validated.validation_notes),
            processing_note=(
                "Document accepted and stored privately for future processing. "
                "Bill extraction and auditing have not been performed yet."
            ),
        )
    except FileValidationError as exc:
        return _error_response(exc.status_code, exc.code, exc.message)
    except StorageConfigurationError:
        logger.error("Upload storage configuration error.")
        return _error_response(
            500,
            "STORAGE_CONFIGURATION_ERROR",
            "Document storage is not properly configured on the server.",
        )
    except StorageUnavailableError:
        logger.error("Upload storage unavailable.")
        return _error_response(
            503,
            "STORAGE_UNAVAILABLE",
            "Document storage is temporarily unavailable. Please retry.",
        )
    except Exception:
        logger.exception("Unexpected error during bill upload.")
        return _error_response(
            500,
            "INTERNAL_UPLOAD_ERROR",
            "An unexpected error occurred while processing your upload.",
        )
    finally:
        await file.close()


@upload_router.get(
    "/uploads/{upload_id}/status",
    response_model=UploadStatusResponse,
)
def get_upload_status(
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
    settings: UploadSettings = Depends(get_upload_settings),
) -> UploadStatusResponse | JSONResponse:
    """Return safe upload metadata only when a valid, unexpired capability token is presented."""
    try:
        storage = get_document_storage(settings)
        metadata = storage.get_metadata(upload_id)
    except StorageConfigurationError:
        return _error_response(
            500,
            "STORAGE_CONFIGURATION_ERROR",
            "Document storage is not properly configured on the server.",
        )
    except StorageUnavailableError:
        return _error_response(
            503,
            "STORAGE_UNAVAILABLE",
            "Document storage is temporarily unavailable.",
        )

    if metadata is None:
        return _error_response(404, "UPLOAD_NOT_FOUND", "Upload record not found.")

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
            else "Valid X-Upload-Token header is required to access this upload."
        )
        return _error_response(status, error_code or "UPLOAD_CAPABILITY_INVALID", msg)

    return UploadStatusResponse(
        upload_id=metadata.upload_id,
        display_filename=metadata.display_filename,
        detected_type=metadata.detected_type,
        file_size_bytes=metadata.size_bytes,
        uploaded_at=metadata.uploaded_at,
        expires_at=metadata.expires_at,
    )

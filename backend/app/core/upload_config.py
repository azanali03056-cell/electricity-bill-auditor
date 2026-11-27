"""Centralized configuration and file-support policy for bill uploads."""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class SupportedDocumentType(str, Enum):
    """Document formats explicitly permitted by the upload policy."""

    PDF = "PDF"
    JPEG = "JPEG"
    PNG = "PNG"
    WEBP = "WEBP"


SUPPORTED_EXTENSIONS: dict[str, SupportedDocumentType] = {
    ".pdf": SupportedDocumentType.PDF,
    ".jpg": SupportedDocumentType.JPEG,
    ".jpeg": SupportedDocumentType.JPEG,
    ".png": SupportedDocumentType.PNG,
    ".webp": SupportedDocumentType.WEBP,
}

CANONICAL_EXTENSION_BY_TYPE: dict[SupportedDocumentType, str] = {
    SupportedDocumentType.PDF: "pdf",
    SupportedDocumentType.JPEG: "jpg",
    SupportedDocumentType.PNG: "png",
    SupportedDocumentType.WEBP: "webp",
}

CANONICAL_MIME_BY_TYPE: dict[SupportedDocumentType, str] = {
    SupportedDocumentType.PDF: "application/pdf",
    SupportedDocumentType.JPEG: "image/jpeg",
    SupportedDocumentType.PNG: "image/png",
    SupportedDocumentType.WEBP: "image/webp",
}

ACCEPTED_MIME_TYPES_BY_TYPE: dict[SupportedDocumentType, frozenset[str]] = {
    SupportedDocumentType.PDF: frozenset({"application/pdf"}),
    SupportedDocumentType.JPEG: frozenset({"image/jpeg", "image/pjpeg"}),
    SupportedDocumentType.PNG: frozenset({"image/png"}),
    SupportedDocumentType.WEBP: frozenset({"image/webp"}),
}

DEFAULT_MAX_UPLOAD_MB = 10
DEFAULT_RETENTION_HOURS = 24
_BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOCAL_UPLOAD_DIR = _BACKEND_ROOT / "uploads"


def _parse_positive_int(raw: str | None, default: int, name: str) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be greater than zero.")
    return parsed


@dataclass(frozen=True)
class UploadSettings:
    """Immutable runtime settings for bill upload handling and storage."""

    app_env: str
    storage_backend: str
    max_upload_mb: int
    max_upload_bytes: int
    retention_hours: int
    local_upload_dir: Path
    gcs_bucket: str | None
    gcs_prefix: str
    cors_allowed_origins: tuple[str, ...]

    @classmethod
    def from_env(cls) -> "UploadSettings":
        app_env = (os.getenv("APP_ENV") or "development").strip().lower()
        default_backend = "gcs" if app_env == "production" else "local"
        storage_backend = (
            os.getenv("UPLOAD_STORAGE_BACKEND") or default_backend
        ).strip().lower()

        max_upload_mb = _parse_positive_int(
            os.getenv("MAX_UPLOAD_MB"), DEFAULT_MAX_UPLOAD_MB, "MAX_UPLOAD_MB"
        )
        retention_hours = _parse_positive_int(
            os.getenv("UPLOAD_RETENTION_HOURS"),
            DEFAULT_RETENTION_HOURS,
            "UPLOAD_RETENTION_HOURS",
        )

        local_dir_raw = os.getenv("LOCAL_UPLOAD_DIR")
        local_upload_dir = (
            Path(local_dir_raw.strip())
            if local_dir_raw and local_dir_raw.strip()
            else DEFAULT_LOCAL_UPLOAD_DIR
        )

        gcs_bucket_raw = os.getenv("GCS_UPLOAD_BUCKET") or os.getenv(
            "FIREBASE_STORAGE_BUCKET"
        )
        gcs_bucket = (
            gcs_bucket_raw.strip()
            if gcs_bucket_raw and gcs_bucket_raw.strip()
            else None
        )
        gcs_prefix = (os.getenv("GCS_UPLOAD_PREFIX") or "bill-uploads").strip().strip("/")

        cors_raw = os.getenv("CORS_ALLOWED_ORIGINS") or (
            "http://localhost:3000,http://127.0.0.1:3000"
        )
        cors_allowed_origins = tuple(
            origin.strip() for origin in cors_raw.split(",") if origin.strip()
        )

        return cls(
            app_env=app_env,
            storage_backend=storage_backend,
            max_upload_mb=max_upload_mb,
            max_upload_bytes=max_upload_mb * 1024 * 1024,
            retention_hours=retention_hours,
            local_upload_dir=local_upload_dir,
            gcs_bucket=gcs_bucket,
            gcs_prefix=gcs_prefix or "bill-uploads",
            cors_allowed_origins=cors_allowed_origins,
        )

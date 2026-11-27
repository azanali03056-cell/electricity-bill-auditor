"""Storage backend selection with strict production safety rules."""

from __future__ import annotations

from app.core.upload_config import UploadSettings
from app.storage.base import DocumentStorage, StorageConfigurationError
from app.storage.gcs import GcsDocumentStorage
from app.storage.local import LocalDocumentStorage


def get_document_storage(settings: UploadSettings) -> DocumentStorage:
    """Build the configured DocumentStorage adapter.

    In production (``APP_ENV=production``), GCS storage is mandatory and missing
    bucket configuration raises an explicit ``StorageConfigurationError`` rather
    than silently falling back to local filesystem storage.
    """
    if settings.app_env == "production":
        if settings.storage_backend != "gcs":
            raise StorageConfigurationError(
                "Production environment requires UPLOAD_STORAGE_BACKEND=gcs; "
                "local filesystem fallback is prohibited in production."
            )
        if not settings.gcs_bucket:
            raise StorageConfigurationError(
                "Production environment requires GCS_UPLOAD_BUCKET (or FIREBASE_STORAGE_BUCKET)."
            )
        return GcsDocumentStorage(
            bucket_name=settings.gcs_bucket,
            prefix=settings.gcs_prefix,
        )

    if settings.storage_backend == "gcs":
        if not settings.gcs_bucket:
            raise StorageConfigurationError(
                "UPLOAD_STORAGE_BACKEND=gcs requires GCS_UPLOAD_BUCKET to be set."
            )
        return GcsDocumentStorage(
            bucket_name=settings.gcs_bucket,
            prefix=settings.gcs_prefix,
        )

    if settings.storage_backend == "local":
        return LocalDocumentStorage(settings.local_upload_dir)

    raise StorageConfigurationError(
        f"Unsupported UPLOAD_STORAGE_BACKEND '{settings.storage_backend}'."
    )

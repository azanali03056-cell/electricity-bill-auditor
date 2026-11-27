"""Private Google Cloud Storage adapter for production deployments.

This adapter uses server-side credentials (Application Default Credentials or
an injected google.cloud.storage client). It never creates public URLs or embeds
credentials in source files.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.storage.base import (
    DocumentStorage,
    StorageConfigurationError,
    StorageUnavailableError,
    StoredObjectMetadata,
)


class GcsDocumentStorage(DocumentStorage):
    """Stores bill documents and metadata privately in Google Cloud Storage."""

    def __init__(
        self,
        *,
        bucket_name: str,
        prefix: str = "bill-uploads",
        client: Any | None = None,
    ) -> None:
        if not bucket_name or not bucket_name.strip():
            raise StorageConfigurationError(
                "GCS_UPLOAD_BUCKET (or FIREBASE_STORAGE_BUCKET) must be configured for GCS storage."
            )
        self.bucket_name = bucket_name.strip()
        self.prefix = prefix.strip().strip("/") or "bill-uploads"
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            from google.cloud import storage  # type: ignore[import-not-found]
        except ImportError as exc:
            raise StorageConfigurationError(
                "google-cloud-storage package is not installed in this environment."
            ) from exc
        try:
            self._client = storage.Client()
        except Exception as exc:  # pragma: no cover - depends on external GCP ADC
            raise StorageConfigurationError(
                "Google Cloud Storage credentials are not configured."
            ) from exc
        return self._client

    def _metadata_blob_name(self, upload_id: str) -> str:
        return f"{self.prefix}/metadata/{upload_id}.json"

    def save_document(
        self,
        *,
        content: bytes,
        metadata: StoredObjectMetadata,
    ) -> StoredObjectMetadata:
        client = self._get_client()
        try:
            bucket = client.bucket(self.bucket_name)
            object_blob = bucket.blob(metadata.object_key)
            object_blob.upload_from_string(content, content_type=metadata.mime_type)

            meta_blob = bucket.blob(self._metadata_blob_name(metadata.upload_id))
            meta_blob.upload_from_string(
                metadata.model_dump_json(indent=2),
                content_type="application/json",
            )
        except StorageConfigurationError:
            raise
        except Exception as exc:
            raise StorageUnavailableError(
                "Failed to persist uploaded document to Google Cloud Storage."
            ) from exc
        return metadata

    def get_metadata(self, upload_id: str) -> StoredObjectMetadata | None:
        client = self._get_client()
        try:
            bucket = client.bucket(self.bucket_name)
            meta_blob = bucket.blob(self._metadata_blob_name(upload_id))
            if not meta_blob.exists():
                return None
            raw_text = meta_blob.download_as_text(encoding="utf-8")
            return StoredObjectMetadata.model_validate(json.loads(raw_text))
        except StorageConfigurationError:
            raise
        except Exception as exc:
            raise StorageUnavailableError(
                "Failed to read upload metadata from Google Cloud Storage."
            ) from exc

    def read_document(self, metadata: StoredObjectMetadata) -> bytes:
        client = self._get_client()
        try:
            bucket = client.bucket(self.bucket_name)
            object_blob = bucket.blob(metadata.object_key)
            if not object_blob.exists():
                raise StorageUnavailableError(
                    "Uploaded document bytes are missing from Google Cloud Storage."
                )
            return object_blob.download_as_bytes()
        except StorageConfigurationError:
            raise
        except StorageUnavailableError:
            raise
        except Exception as exc:
            raise StorageUnavailableError(
                "Failed to read uploaded document from Google Cloud Storage."
            ) from exc

    def cleanup_expired(self, now: datetime | None = None) -> int:
        """Delete expired GCS metadata/object pairs not marked processing_active.

        In production, GCS Object Lifecycle Management rules should also be
        configured on the bucket prefix as defense in depth.
        """
        client = self._get_client()
        current_time = now or datetime.now(timezone.utc)
        deleted_count = 0
        try:
            bucket = client.bucket(self.bucket_name)
            for meta_blob in client.list_blobs(
                self.bucket_name, prefix=f"{self.prefix}/metadata/"
            ):
                raw_text = meta_blob.download_as_text(encoding="utf-8")
                meta = StoredObjectMetadata.model_validate(json.loads(raw_text))
                if meta.processing_active:
                    continue
                if meta.expires_at <= current_time:
                    bucket.blob(meta.object_key).delete()
                    meta_blob.delete()
                    deleted_count += 1
        except StorageConfigurationError:
            raise
        except Exception as exc:
            raise StorageUnavailableError(
                "Failed to clean up expired objects in Google Cloud Storage."
            ) from exc
        return deleted_count

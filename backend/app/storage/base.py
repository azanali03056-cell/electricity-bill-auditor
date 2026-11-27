"""Abstract storage interface and metadata models for private bill documents."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class StorageError(Exception):
    """Base error for document storage failures."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class StorageConfigurationError(StorageError):
    """Raised when required storage configuration is missing or invalid."""

    def __init__(self, message: str) -> None:
        super().__init__("STORAGE_CONFIGURATION_ERROR", message)


class StorageUnavailableError(StorageError):
    """Raised when the storage backend cannot complete a read/write operation."""

    def __init__(self, message: str = "Document storage is currently unavailable.") -> None:
        super().__init__("STORAGE_UNAVAILABLE", message)


class StoredObjectMetadata(BaseModel):
    """Safe metadata stored alongside a private uploaded document."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str
    object_key: str
    display_filename: str
    detected_type: str
    mime_type: str
    size_bytes: int
    uploaded_at: datetime
    expires_at: datetime
    token_hash: str
    storage_backend: Literal["local", "gcs"]
    processing_active: bool = False


class DocumentStorage(ABC):
    """Private object-storage abstraction shared by local dev and GCS."""

    @abstractmethod
    def save_document(
        self,
        *,
        content: bytes,
        metadata: StoredObjectMetadata,
    ) -> StoredObjectMetadata:
        """Persist document bytes and metadata privately."""

    @abstractmethod
    def get_metadata(self, upload_id: str) -> StoredObjectMetadata | None:
        """Fetch stored metadata by upload_id without returning document bytes."""

    @abstractmethod
    def read_document(self, metadata: StoredObjectMetadata) -> bytes:
        """Read private document bytes for authorized server-side processing."""

    @abstractmethod
    def cleanup_expired(self, now: datetime | None = None) -> int:
        """Delete expired documents that are not actively being processed."""

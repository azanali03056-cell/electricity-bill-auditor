"""Private local-filesystem storage adapter for development and testing."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from app.storage.base import (
    DocumentStorage,
    StorageUnavailableError,
    StoredObjectMetadata,
)

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class LocalDocumentStorage(DocumentStorage):
    """Stores uploaded documents in a private, non-public local directory."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.objects_dir = (self.base_dir / "objects").resolve()
        self.meta_dir = (self.base_dir / "metadata").resolve()

    def _ensure_dirs(self) -> None:
        try:
            self.objects_dir.mkdir(parents=True, exist_ok=True)
            self.meta_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageUnavailableError(
                "Local upload storage directory is not writable."
            ) from exc

    def _assert_contained(self, candidate: Path, parent: Path) -> Path:
        resolved = candidate.resolve()
        if parent not in resolved.parents:
            raise StorageUnavailableError("Invalid storage path resolution.")
        return resolved

    def _validate_upload_id(self, upload_id: str) -> None:
        if not _SAFE_ID_RE.match(upload_id):
            raise StorageUnavailableError("Invalid upload identifier.")

    def save_document(
        self,
        *,
        content: bytes,
        metadata: StoredObjectMetadata,
    ) -> StoredObjectMetadata:
        self._validate_upload_id(metadata.upload_id)
        self._ensure_dirs()

        object_filename = os.path.basename(metadata.object_key)
        object_path = self._assert_contained(
            self.objects_dir / object_filename, self.objects_dir
        )
        meta_path = self._assert_contained(
            self.meta_dir / f"{metadata.upload_id}.json", self.meta_dir
        )

        try:
            # Write bytes exclusively so collisions never overwrite silently.
            with open(object_path, "xb") as fh:
                fh.write(content)
            meta_path.write_text(metadata.model_dump_json(indent=2), encoding="utf-8")
        except OSError as exc:
            # Clean up partial object file if metadata write failed.
            if object_path.exists():
                object_path.unlink(missing_ok=True)
            raise StorageUnavailableError(
                "Failed to persist uploaded document to local storage."
            ) from exc

        return metadata

    def get_metadata(self, upload_id: str) -> StoredObjectMetadata | None:
        if not _SAFE_ID_RE.match(upload_id):
            return None
        meta_path = self._assert_contained(
            self.meta_dir / f"{upload_id}.json", self.meta_dir
        )
        if not meta_path.exists():
            return None
        try:
            raw = json.loads(meta_path.read_text(encoding="utf-8"))
            return StoredObjectMetadata.model_validate(raw)
        except (OSError, ValueError) as exc:
            raise StorageUnavailableError("Failed to read upload metadata.") from exc

    def read_document(self, metadata: StoredObjectMetadata) -> bytes:
        self._validate_upload_id(metadata.upload_id)
        object_filename = os.path.basename(metadata.object_key)
        object_path = self._assert_contained(
            self.objects_dir / object_filename, self.objects_dir
        )
        if not object_path.exists():
            raise StorageUnavailableError("Uploaded document bytes are missing from storage.")
        try:
            return object_path.read_bytes()
        except OSError as exc:
            raise StorageUnavailableError("Failed to read uploaded document bytes.") from exc

    def cleanup_expired(self, now: datetime | None = None) -> int:
        if not self.meta_dir.exists():
            return 0
        current_time = now or datetime.now(timezone.utc)
        deleted_count = 0

        for meta_path in self.meta_dir.glob("*.json"):
            try:
                raw = json.loads(meta_path.read_text(encoding="utf-8"))
                meta = StoredObjectMetadata.model_validate(raw)
            except (OSError, ValueError):
                continue

            if meta.processing_active:
                continue
            if meta.expires_at <= current_time:
                object_filename = os.path.basename(meta.object_key)
                object_path = self._assert_contained(
                    self.objects_dir / object_filename, self.objects_dir
                )
                object_path.unlink(missing_ok=True)
                meta_path.unlink(missing_ok=True)
                deleted_count += 1

        return deleted_count

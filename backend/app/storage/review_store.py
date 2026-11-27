"""JSON sidecar persistence for bill review state.

Stores BillReview objects as JSON files alongside upload metadata,
compatible with the existing local/GCS storage architecture.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from app.domain.review_schemas import BillReview

logger = logging.getLogger(__name__)

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class ReviewStoreError(Exception):
    """Base error for review persistence failures."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ReviewNotFoundError(ReviewStoreError):
    """Raised when no review exists for the given upload_id."""

    def __init__(self, upload_id: str) -> None:
        super().__init__(
            "REVIEW_NOT_FOUND",
            f"No review session found for upload '{upload_id}'.",
        )


class LocalReviewStore:
    """Stores review JSON sidecars in a local directory.

    Uses the same base directory as LocalDocumentStorage,
    under a 'reviews' subdirectory.
    """

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.reviews_dir = (self.base_dir / "reviews").resolve()

    def _ensure_dir(self) -> None:
        try:
            self.reviews_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ReviewStoreError(
                "REVIEW_STORE_UNAVAILABLE",
                "Review storage directory is not writable.",
            ) from exc

    def _validate_id(self, upload_id: str) -> None:
        if not _SAFE_ID_RE.match(upload_id):
            raise ReviewStoreError(
                "INVALID_UPLOAD_ID",
                "Invalid upload identifier for review lookup.",
            )

    def _review_path(self, upload_id: str) -> Path:
        return (self.reviews_dir / f"{upload_id}_review.json").resolve()

    def save_review(self, review: BillReview) -> None:
        """Persist a BillReview as a JSON sidecar file."""
        self._validate_id(review.upload_id)
        self._ensure_dir()
        path = self._review_path(review.upload_id)

        # Verify path is contained within reviews_dir
        if self.reviews_dir not in path.parents:
            raise ReviewStoreError(
                "REVIEW_STORE_PATH_VIOLATION",
                "Invalid review storage path.",
            )

        try:
            path.write_text(
                review.model_dump_json(indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            raise ReviewStoreError(
                "REVIEW_STORE_WRITE_FAILED",
                "Failed to persist review state.",
            ) from exc

    def load_review(self, upload_id: str) -> BillReview:
        """Load a BillReview from its JSON sidecar file."""
        self._validate_id(upload_id)
        path = self._review_path(upload_id)

        if not path.exists():
            raise ReviewNotFoundError(upload_id)

        # Verify path containment
        if self.reviews_dir not in path.parents:
            raise ReviewStoreError(
                "REVIEW_STORE_PATH_VIOLATION",
                "Invalid review storage path.",
            )

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return BillReview.model_validate(raw)
        except (OSError, ValueError) as exc:
            raise ReviewStoreError(
                "REVIEW_STORE_READ_FAILED",
                "Failed to read review state from storage.",
            ) from exc

    def review_exists(self, upload_id: str) -> bool:
        """Check if a review sidecar exists for the given upload."""
        if not _SAFE_ID_RE.match(upload_id):
            return False
        path = self._review_path(upload_id)
        return path.exists()

    def delete_review(self, upload_id: str) -> bool:
        """Delete a review sidecar if it exists. Returns True if deleted."""
        self._validate_id(upload_id)
        path = self._review_path(upload_id)
        if path.exists():
            path.unlink(missing_ok=True)
            return True
        return False

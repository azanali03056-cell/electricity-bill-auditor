"""Untrusted document validation: signatures, extensions, MIME types, and filenames."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.upload_config import (
    ACCEPTED_MIME_TYPES_BY_TYPE,
    CANONICAL_EXTENSION_BY_TYPE,
    CANONICAL_MIME_BY_TYPE,
    SUPPORTED_EXTENSIONS,
    SupportedDocumentType,
)


class FileValidationError(Exception):
    """Structured validation failure for an uploaded document."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedDocument:
    """Result of validating an untrusted uploaded bill document."""

    display_filename: str
    detected_type: SupportedDocumentType
    canonical_extension: str
    canonical_mime_type: str
    size_bytes: int
    validation_notes: tuple[str, ...]


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def sanitize_display_filename(raw_filename: str | None) -> str:
    """Sanitize a client-supplied filename for safe display only.

    Never use the returned string as a filesystem or object-storage path.
    """
    if not raw_filename:
        return "uploaded-bill"

    # Strip both POSIX and Windows directory separators to defeat traversal.
    normalized = raw_filename.replace("\\", "/")
    base = os.path.basename(normalized)
    cleaned = _CONTROL_CHARS_RE.sub("", base).strip()
    cleaned = _UNSAFE_FILENAME_RE.sub("_", cleaned)
    cleaned = cleaned.lstrip(".")
    if not cleaned:
        return "uploaded-bill"
    if len(cleaned) > 120:
        stem, ext = os.path.splitext(cleaned)
        cleaned = f"{stem[: 120 - len(ext)]}{ext}"
    return cleaned


def _detect_signature(content: bytes) -> SupportedDocumentType | None:
    """Inspect magic bytes to determine actual document type."""
    if content.startswith(b"%PDF-"):
        return SupportedDocumentType.PDF
    if content.startswith(b"\xff\xd8\xff"):
        return SupportedDocumentType.JPEG
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return SupportedDocumentType.PNG
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return SupportedDocumentType.WEBP
    return None


def _validate_structure(doc_type: SupportedDocumentType, content: bytes) -> list[str]:
    """Perform basic structural sanity checks beyond the leading magic bytes."""
    notes: list[str] = []
    if doc_type == SupportedDocumentType.PDF:
        if len(content) < 32 or b"%%EOF" not in content[-1024:]:
            raise FileValidationError(
                code="INVALID_DOCUMENT",
                message="The uploaded PDF appears incomplete or structurally invalid.",
            )
        notes.append(
            "PDF header and EOF marker verified; full malware/active-content scanning is not enabled."
        )
    elif doc_type == SupportedDocumentType.JPEG:
        if len(content) < 32 or not content.rstrip(b"\x00").endswith(b"\xff\xd9"):
            raise FileValidationError(
                code="INVALID_DOCUMENT",
                message="The uploaded JPEG image appears truncated or corrupt.",
            )
        notes.append("JPEG SOI and EOI markers verified.")
    elif doc_type == SupportedDocumentType.PNG:
        if len(content) < 24 or content[12:16] != b"IHDR" or b"IEND" not in content[-32:]:
            raise FileValidationError(
                code="INVALID_DOCUMENT",
                message="The uploaded PNG image appears truncated or corrupt.",
            )
        notes.append("PNG signature, IHDR header, and IEND trailer verified.")
    elif doc_type == SupportedDocumentType.WEBP:
        if len(content) < 20:
            raise FileValidationError(
                code="INVALID_DOCUMENT",
                message="The uploaded WebP image appears truncated or corrupt.",
            )
        notes.append("WebP RIFF/WEBP container header verified.")
    return notes


def validate_uploaded_bytes(
    *,
    raw_filename: str | None,
    declared_mime_type: str | None,
    content: bytes,
    max_upload_bytes: int,
) -> ValidatedDocument:
    """Validate an uploaded file's size, extension, signature, and MIME type."""
    if not content:
        raise FileValidationError(
            code="EMPTY_FILE",
            message="The uploaded file is empty.",
        )

    if len(content) > max_upload_bytes:
        max_mb = max_upload_bytes // (1024 * 1024)
        raise FileValidationError(
            code="FILE_TOO_LARGE",
            message=f"File exceeds the maximum allowed size of {max_mb} MB.",
            status_code=413,
        )

    display_name = sanitize_display_filename(raw_filename)
    ext = Path(display_name).suffix.lower()
    expected_type_from_ext = SUPPORTED_EXTENSIONS.get(ext)
    if expected_type_from_ext is None:
        raise FileValidationError(
            code="UNSUPPORTED_FILE_TYPE",
            message="Unsupported file extension. Allowed formats: PDF, JPEG, PNG, and WebP.",
            status_code=415,
        )

    detected_type = _detect_signature(content)
    if detected_type is None:
        raise FileValidationError(
            code="INVALID_FILE_SIGNATURE",
            message="File content does not match a supported PDF, JPEG, PNG, or WebP signature.",
            status_code=415,
        )

    if detected_type != expected_type_from_ext:
        raise FileValidationError(
            code="FILE_SIGNATURE_MISMATCH",
            message=(
                f"File extension '{ext}' does not match the actual detected "
                f"document format ({detected_type.value})."
            ),
            status_code=415,
        )

    if declared_mime_type:
        normalized_mime = declared_mime_type.split(";")[0].strip().lower()
        if (
            normalized_mime
            and normalized_mime != "application/octet-stream"
            and normalized_mime not in ACCEPTED_MIME_TYPES_BY_TYPE[detected_type]
        ):
            raise FileValidationError(
                code="MIME_TYPE_MISMATCH",
                message=(
                    f"Declared Content-Type '{normalized_mime}' does not match "
                    f"detected format ({detected_type.value})."
                ),
                status_code=415,
            )

    notes = _validate_structure(detected_type, content)

    return ValidatedDocument(
        display_filename=display_name,
        detected_type=detected_type,
        canonical_extension=CANONICAL_EXTENSION_BY_TYPE[detected_type],
        canonical_mime_type=CANONICAL_MIME_BY_TYPE[detected_type],
        size_bytes=len(content),
        validation_notes=tuple(notes),
    )

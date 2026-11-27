"""Temporary capability-based upload ownership tokens.

Until user authentication is implemented, each upload receives an unpredictable
cryptographically random capability token. Only the SHA-256 hash of the token
is persisted in metadata; the plaintext token is returned once on upload.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timezone


def generate_upload_token() -> str:
    """Generate a 256-bit URL-safe capability token."""
    return secrets.token_urlsafe(32)


def hash_upload_token(token: str) -> str:
    """Return the SHA-256 hex digest of an upload capability token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_upload_token(
    *,
    expected_hash: str,
    presented_token: str | None,
    expires_at: datetime,
    now: datetime | None = None,
) -> tuple[bool, str | None]:
    """Verify a presented capability token against stored hash and expiry.

    Returns ``(True, None)`` if valid, or ``(False, error_code)`` otherwise.
    """
    current_time = now or datetime.now(timezone.utc)
    if expires_at <= current_time:
        return False, "UPLOAD_CAPABILITY_EXPIRED"
    if not presented_token or not presented_token.strip():
        return False, "UPLOAD_CAPABILITY_REQUIRED"
    presented_hash = hash_upload_token(presented_token.strip())
    if not hmac.compare_digest(expected_hash, presented_hash):
        return False, "UPLOAD_CAPABILITY_INVALID"
    return True, None

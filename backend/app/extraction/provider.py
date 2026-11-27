"""Abstract provider interface and categorized error types for bill extraction."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class ExtractionError(Exception):
    """Base categorized error for multimodal bill extraction."""

    def __init__(self, code: str, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class ExtractionConfigurationError(ExtractionError):
    """Raised when Gemini / Vertex AI is disabled or missing required settings."""

    def __init__(self, message: str) -> None:
        super().__init__("EXTRACTION_SERVICE_NOT_CONFIGURED", message, status_code=503)


class ExtractionTimeoutError(ExtractionError):
    """Raised when the extraction provider call exceeds the configured timeout."""

    def __init__(self, message: str = "Document extraction timed out.") -> None:
        super().__init__("EXTRACTION_TIMEOUT", message, status_code=504)


class ExtractionAuthError(ExtractionError):
    """Raised when Google Cloud credentials or permissions are invalid/missing."""

    def __init__(
        self,
        message: str = "Extraction provider authentication failed. Check server credentials.",
    ) -> None:
        super().__init__("EXTRACTION_AUTH_FAILED", message, status_code=503)


class ExtractionRateLimitError(ExtractionError):
    """Raised when the extraction provider rejects requests due to quota/rate limits."""

    def __init__(
        self,
        message: str = "Extraction service is temporarily rate-limited. Please retry shortly.",
    ) -> None:
        super().__init__("EXTRACTION_RATE_LIMITED", message, status_code=429)


class ExtractionTransientError(ExtractionError):
    """Raised on transient upstream errors after bounded retries."""

    def __init__(
        self,
        message: str = "Extraction service is temporarily unavailable. Please retry.",
    ) -> None:
        super().__init__("EXTRACTION_TRANSIENT_FAILURE", message, status_code=503)


class ExtractionInvalidResponseError(ExtractionError):
    """Raised when the model returns malformed, oversized, or schema-invalid output."""

    def __init__(self, message: str) -> None:
        super().__init__("EXTRACTION_INVALID_RESPONSE", message, status_code=502)


@dataclass(frozen=True)
class ProviderResult:
    """Raw structured response returned by an ExtractionProvider."""

    raw_json_text: str
    provider_name: str
    model_id: str
    prompt_version: str


class ExtractionProvider(ABC):
    """Abstract interface decoupling application logic from google-genai SDK objects."""

    @abstractmethod
    async def extract_bill(
        self,
        *,
        content: bytes,
        mime_type: str,
        prompt: str,
        system_instruction: str,
    ) -> ProviderResult:
        """Send document bytes and return structured JSON text."""

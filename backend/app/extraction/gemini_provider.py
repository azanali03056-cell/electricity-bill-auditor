"""Official Google Gen AI SDK (google-genai) provider for Vertex AI Gemini."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable

from app.core.gemini_config import GeminiSettings
from app.extraction.prompts import EXTRACTION_PROMPT_VERSION
from app.extraction.provider import (
    ExtractionAuthError,
    ExtractionConfigurationError,
    ExtractionInvalidResponseError,
    ExtractionProvider,
    ExtractionRateLimitError,
    ExtractionTimeoutError,
    ExtractionTransientError,
    ProviderResult,
)
from app.extraction.schemas import GeminiBillExtractionPayload

logger = logging.getLogger(__name__)


def _classify_sdk_exception(exc: Exception) -> Exception:
    """Map google-genai / auth exceptions to categorized ExtractionError subclasses."""
    name = type(exc).__name__.lower()
    msg = str(exc).lower()

    if isinstance(
        exc,
        (
            ExtractionConfigurationError,
            ExtractionTimeoutError,
            ExtractionAuthError,
            ExtractionRateLimitError,
            ExtractionTransientError,
            ExtractionInvalidResponseError,
        ),
    ):
        return exc

    if "defaultcredentialserror" in name or "credentials" in msg or "unauthenticated" in msg or "401" in msg or "403" in msg or "permission" in msg:
        return ExtractionAuthError()

    if "429" in msg or "resource_exhausted" in msg or "quota" in msg or "rate limit" in msg:
        return ExtractionRateLimitError()

    if "timeout" in name or "deadline" in msg or isinstance(exc, asyncio.TimeoutError):
        return ExtractionTimeoutError()

    if "400" in msg or "invalid_argument" in msg:
        return ExtractionInvalidResponseError(
            "Extraction request was rejected by the model service as invalid."
        )

    if any(code in msg for code in ("500", "502", "503", "504", "unavailable", "internal")):
        return ExtractionTransientError()

    return ExtractionTransientError(
        "Extraction provider encountered an unexpected upstream error."
    )


class GeminiExtractionProvider(ExtractionProvider):
    """Vertex AI Gemini multimodal extractor using the official google-genai SDK."""

    def __init__(
        self,
        settings: GeminiSettings,
        *,
        client_factory: Callable[[GeminiSettings], Any] | None = None,
    ) -> None:
        missing = settings.missing_configuration_items()
        if missing:
            raise ExtractionConfigurationError(
                "Gemini extraction is not configured. Missing: "
                + ", ".join(missing)
            )
        self.settings = settings
        self._client_factory = client_factory
        self._client: Any | None = None
        self._semaphore = asyncio.Semaphore(settings.max_concurrency)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if self._client_factory is not None:
            self._client = self._client_factory(self.settings)
            return self._client

        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ExtractionConfigurationError(
                "google-genai SDK is not installed."
            ) from exc

        try:
            client_kwargs: dict[str, Any] = {
                "vertexai": self.settings.enterprise_mode,
                "project": self.settings.project,
                "location": self.settings.location,
            }
            if self.settings.api_version and hasattr(types, "HttpOptions"):
                client_kwargs["http_options"] = types.HttpOptions(
                    api_version=self.settings.api_version
                )
            self._client = genai.Client(**client_kwargs)
        except Exception as exc:
            raise _classify_sdk_exception(exc) from exc
        return self._client

    async def extract_bill(
        self,
        *,
        content: bytes,
        mime_type: str,
        prompt: str,
        system_instruction: str,
    ) -> ProviderResult:
        from google.genai import types

        assert self.settings.model is not None
        client = self._get_client()

        doc_part = types.Part.from_bytes(data=content, mime_type=mime_type)
        config_kwargs: dict[str, Any] = {
            "response_mime_type": "application/json",
            "response_schema": GeminiBillExtractionPayload,
            "system_instruction": system_instruction,
            "temperature": 0.0,
        }
        if self.settings.thinking_level and hasattr(types, "ThinkingConfig"):
            config_kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_level=self.settings.thinking_level
            )
        config = types.GenerateContentConfig(**config_kwargs)

        attempts = self.settings.max_retries + 1
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                async with self._semaphore:
                    response = await asyncio.wait_for(
                        client.aio.models.generate_content(
                            model=self.settings.model,
                            contents=[prompt, doc_part],
                            config=config,
                        ),
                        timeout=self.settings.timeout_seconds,
                    )
                raw_text = getattr(response, "text", None) or ""
                if (
                    len(raw_text.encode("utf-8"))
                    > self.settings.max_response_bytes
                ):
                    raise ExtractionInvalidResponseError(
                        "Extraction response exceeded maximum allowed size."
                    )
                return ProviderResult(
                    raw_json_text=raw_text,
                    provider_name="google-genai-vertexai",
                    model_id=self.settings.model,
                    prompt_version=EXTRACTION_PROMPT_VERSION,
                )
            except asyncio.TimeoutError as exc:
                last_error = ExtractionTimeoutError(
                    f"Gemini extraction timed out after {self.settings.timeout_seconds}s."
                )
                logger.warning("Gemini extraction timeout on attempt %d/%d", attempt + 1, attempts)
                if attempt + 1 >= attempts:
                    raise last_error from exc
            except Exception as exc:
                classified = _classify_sdk_exception(exc)
                last_error = classified
                # Never retry auth, config, or invalid-argument errors.
                if isinstance(
                    classified,
                    (
                        ExtractionConfigurationError,
                        ExtractionAuthError,
                        ExtractionInvalidResponseError,
                    ),
                ):
                    raise classified from exc
                logger.warning(
                    "Transient Gemini extraction error (%s) on attempt %d/%d",
                    type(classified).__name__,
                    attempt + 1,
                    attempts,
                )
                if attempt + 1 >= attempts:
                    raise classified from exc
                await asyncio.sleep(min(2.0, 0.5 * (attempt + 1)))

        assert last_error is not None
        raise last_error

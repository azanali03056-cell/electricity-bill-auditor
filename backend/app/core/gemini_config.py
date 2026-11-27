"""Configuration for Google Gen AI (Gemini on Vertex AI) extraction."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_GEMINI_LOCATION = "global"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_GEMINI_API_VERSION = "v1"
DEFAULT_GEMINI_THINKING_LEVEL = "LOW"
DEFAULT_GEMINI_TIMEOUT_SECONDS = 30.0
DEFAULT_GEMINI_MAX_RETRIES = 2
DEFAULT_GEMINI_MAX_CONCURRENCY = 4
DEFAULT_GEMINI_MAX_RESPONSE_BYTES = 512_000


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_positive_float(raw: str | None, default: float, name: str) -> float:
    if raw is None or not raw.strip():
        return default
    try:
        val = float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive number.") from exc
    if val <= 0:
        raise ValueError(f"{name} must be greater than zero.")
    return val


def _parse_non_negative_int(raw: str | None, default: int, name: str) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if val < 0:
        raise ValueError(f"{name} must be zero or greater.")
    return val


@dataclass(frozen=True)
class GeminiSettings:
    """Immutable settings for Gemini multimodal bill extraction."""

    enabled: bool
    project: str | None
    location: str | None
    model: str | None
    timeout_seconds: float
    max_retries: int
    max_concurrency: int
    max_response_bytes: int
    enterprise_mode: bool = True
    api_version: str = DEFAULT_GEMINI_API_VERSION
    thinking_level: str | None = DEFAULT_GEMINI_THINKING_LEVEL

    @classmethod
    def from_env(cls) -> "GeminiSettings":
        enabled = _parse_bool(os.getenv("GOOGLE_GENAI_ENABLED"), default=False)
        project_raw = os.getenv("GOOGLE_CLOUD_PROJECT")
        location_raw = os.getenv("GOOGLE_CLOUD_LOCATION")
        model_raw = os.getenv("GOOGLE_GENAI_MODEL") or os.getenv("GEMINI_MODEL")
        enterprise_mode = _parse_bool(
            os.getenv("GOOGLE_GENAI_ENTERPRISE_MODE")
            or os.getenv("GOOGLE_GENAI_USE_VERTEXAI"),
            default=True,
        )
        api_version_raw = os.getenv("GOOGLE_GENAI_API_VERSION")
        thinking_level_raw = os.getenv("GEMINI_THINKING_LEVEL")

        return cls(
            enabled=enabled,
            project=project_raw.strip() if project_raw and project_raw.strip() else None,
            location=(
                location_raw.strip()
                if location_raw and location_raw.strip()
                else DEFAULT_GEMINI_LOCATION
            ),
            model=(
                model_raw.strip()
                if model_raw and model_raw.strip()
                else DEFAULT_GEMINI_MODEL
            ),
            timeout_seconds=_parse_positive_float(
                os.getenv("GEMINI_TIMEOUT_SECONDS"),
                DEFAULT_GEMINI_TIMEOUT_SECONDS,
                "GEMINI_TIMEOUT_SECONDS",
            ),
            max_retries=_parse_non_negative_int(
                os.getenv("GEMINI_MAX_RETRIES"),
                DEFAULT_GEMINI_MAX_RETRIES,
                "GEMINI_MAX_RETRIES",
            ),
            max_concurrency=max(
                1,
                _parse_non_negative_int(
                    os.getenv("GEMINI_MAX_CONCURRENCY"),
                    DEFAULT_GEMINI_MAX_CONCURRENCY,
                    "GEMINI_MAX_CONCURRENCY",
                ),
            ),
            max_response_bytes=max(
                4096,
                _parse_non_negative_int(
                    os.getenv("GEMINI_MAX_RESPONSE_BYTES"),
                    DEFAULT_GEMINI_MAX_RESPONSE_BYTES,
                    "GEMINI_MAX_RESPONSE_BYTES",
                ),
            ),
            enterprise_mode=enterprise_mode,
            api_version=(
                api_version_raw.strip()
                if api_version_raw and api_version_raw.strip()
                else DEFAULT_GEMINI_API_VERSION
            ),
            thinking_level=(
                thinking_level_raw.strip().upper()
                if thinking_level_raw and thinking_level_raw.strip()
                else DEFAULT_GEMINI_THINKING_LEVEL
            ),
        )

    def missing_configuration_items(self) -> list[str]:
        """Return missing required items for live Vertex AI Gemini execution."""
        missing: list[str] = []
        if not self.enabled:
            missing.append("GOOGLE_GENAI_ENABLED=true")
        if not self.project:
            missing.append("GOOGLE_CLOUD_PROJECT")
        if not self.location:
            missing.append("GOOGLE_CLOUD_LOCATION")
        if not self.model:
            missing.append("GOOGLE_GENAI_MODEL")
        return missing

    @property
    def is_configured(self) -> bool:
        return len(self.missing_configuration_items()) == 0

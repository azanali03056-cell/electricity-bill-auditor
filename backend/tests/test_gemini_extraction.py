"""Automated tests for Gemini extraction provider, parser, mapper, endpoint, and evaluation.

All tests run without real Google Cloud credentials or live Gemini API calls.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.extraction_routes import get_extraction_provider
from app.core.gemini_config import GeminiSettings
from app.evaluation.extraction_eval import run_extraction_evaluation
from app.extraction.gemini_provider import GeminiExtractionProvider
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
from app.extraction.response_parser import parse_gemini_json
from app.main import app
from app.storage.base import StorageUnavailableError, StoredObjectMetadata
from app.storage.local import LocalDocumentStorage
from app.storage.review_store import LocalReviewStore, ReviewStoreError

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + (b"\x00" * 16) + b"\xff\xd9"
VALID_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (b"\x00" * 16) + b"\x00\x00\x00\x00IEND\xaeB`\x82"
VALID_WEBP = b"RIFF\x24\x00\x00\x00WEBP" + b"VP8 " + (b"\x00" * 16)


def _sample_extraction_json(
    *,
    reference_number: str = "00123456789012",
    previous_status: str = "EXTRACTED",
    previous_val: str | None = "12540",
    current_val: str | None = "12968",
    confidence: float | None = 0.95,
    include_evidence: bool = True,
    page_number: int | None = 1,
    unreadable_pages: list[int] | None = None,
) -> str:
    return json.dumps(
        {
            "fields": [
                {
                    "field_name": "provider",
                    "raw_text": "EXAMPLE_DISCO",
                    "normalized_value": "EXAMPLE_DISCO",
                    "status": "EXTRACTED",
                    "confidence_score": 0.98,
                    "evidence_snippet": "EXAMPLE_DISCO" if include_evidence else None,
                    "page_number": page_number,
                },
                {
                    "field_name": "reference_number",
                    "raw_text": reference_number,
                    "normalized_value": reference_number,
                    "status": "EXTRACTED",
                    "confidence_score": 0.99,
                    "evidence_snippet": f"REF NO: {reference_number}" if include_evidence else None,
                    "page_number": page_number,
                },
                {
                    "field_name": "billing_period.billing_month",
                    "raw_text": "OCT 2026",
                    "normalized_value": "2026-10",
                    "status": "EXTRACTED",
                    "confidence_score": 0.95,
                    "evidence_snippet": "BILL MONTH OCT 2026",
                    "page_number": page_number,
                },
                {
                    "field_name": "billing_period.billing_days",
                    "raw_text": "30",
                    "normalized_value": "30",
                    "status": "EXTRACTED",
                    "confidence_score": 0.95,
                    "evidence_snippet": "DAYS 30",
                    "page_number": page_number,
                },
                {
                    "field_name": "billing_period.issue_date",
                    "raw_text": "03-10-2026",
                    "normalized_value": "2026-10-03",
                    "status": "EXTRACTED",
                    "confidence_score": 0.95,
                    "evidence_snippet": "ISSUE DATE 03-10-2026",
                    "page_number": page_number,
                },
                {
                    "field_name": "billing_period.due_date",
                    "raw_text": "18-10-2026",
                    "normalized_value": "2026-10-18",
                    "status": "EXTRACTED",
                    "confidence_score": 0.95,
                    "evidence_snippet": "DUE DATE 18-10-2026",
                    "page_number": page_number,
                },
                {
                    "field_name": "meter_readings.previous_reading",
                    "raw_text": previous_val,
                    "normalized_value": previous_val,
                    "status": previous_status,
                    "confidence_score": confidence,
                    "evidence_snippet": f"PREV {previous_val}" if previous_val else None,
                    "page_number": page_number,
                },
                {
                    "field_name": "meter_readings.current_reading",
                    "raw_text": current_val,
                    "normalized_value": current_val,
                    "status": "EXTRACTED" if current_val else "NOT_FOUND",
                    "confidence_score": 0.95 if current_val else None,
                    "evidence_snippet": f"CURR {current_val}" if current_val else None,
                    "page_number": page_number,
                },
                {
                    "field_name": "meter_readings.meter_multiplier",
                    "raw_text": "1",
                    "normalized_value": "1",
                    "status": "EXTRACTED",
                    "confidence_score": 0.95,
                    "evidence_snippet": "MF 1",
                    "page_number": page_number,
                },
                {
                    "field_name": "meter_readings.units_billed",
                    "raw_text": "428",
                    "normalized_value": "428",
                    "status": "EXTRACTED",
                    "confidence_score": 0.95,
                    "evidence_snippet": "UNITS 428",
                    "page_number": page_number,
                },
                {
                    "field_name": "amounts.amount_payable",
                    "raw_text": "12,450.50",
                    "normalized_value": "12450.50",
                    "status": "EXTRACTED",
                    "confidence_score": 0.96,
                    "evidence_snippet": "PAYABLE 12,450.50",
                    "page_number": page_number,
                },
            ],
            "document_type_indicators": ["PITC_LAYOUT"],
            "page_count_observed": 2 if page_number == 2 else 1,
            "unreadable_pages": unreadable_pages or [],
            "solar_net_metering_indicator": False,
            "extraction_notes": [],
        }
    )


class _StubExtractionProvider(ExtractionProvider):
    def __init__(self, raw_json: str | None = None, exc: Exception | None = None) -> None:
        self.raw_json = raw_json
        self.exc = exc
        self.seen_mimes: list[str] = []

    async def extract_bill(
        self,
        *,
        content: bytes,
        mime_type: str,
        prompt: str,
        system_instruction: str,
    ) -> ProviderResult:
        self.seen_mimes.append(mime_type)
        if self.exc is not None:
            raise self.exc
        assert self.raw_json is not None
        return ProviderResult(
            raw_json_text=self.raw_json,
            provider_name="stub-provider",
            model_id="gemini-test",
            prompt_version="1.0.0",
        )


@pytest.fixture()
def upload_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    upload_dir = tmp_path / "private_uploads"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    monkeypatch.setenv("GOOGLE_GENAI_ENABLED", "false")
    yield upload_dir
    app.dependency_overrides.clear()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


class TestGeminiProvider:
    """Tests for GeminiExtractionProvider initialization, retries, and error classification."""

    def test_from_env_defaults_match_proven_vertex_config(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("GOOGLE_GENAI_ENABLED", raising=False)
        monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
        monkeypatch.delenv("GOOGLE_CLOUD_LOCATION", raising=False)
        monkeypatch.delenv("GOOGLE_GENAI_MODEL", raising=False)
        monkeypatch.delenv("GEMINI_MODEL", raising=False)
        monkeypatch.delenv("GOOGLE_GENAI_ENTERPRISE_MODE", raising=False)
        monkeypatch.delenv("GOOGLE_GENAI_API_VERSION", raising=False)
        monkeypatch.delenv("GEMINI_THINKING_LEVEL", raising=False)

        settings = GeminiSettings.from_env()
        assert settings.enabled is False
        assert settings.location == "global"
        assert settings.model == "gemini-3.8-flash"
        assert settings.enterprise_mode is True
        assert settings.api_version == "v1"
        assert settings.thinking_level == "LOW"

    def test_missing_configuration_raises_explicit_error(self) -> None:
        disabled = GeminiSettings(
            enabled=False,
            project=None,
            location=None,
            model=None,
            timeout_seconds=10.0,
            max_retries=1,
            max_concurrency=2,
            max_response_bytes=100_000,
        )
        with pytest.raises(ExtractionConfigurationError, match="GOOGLE_GENAI_ENABLED=true"):
            GeminiExtractionProvider(disabled)

        missing_model = GeminiSettings(
            enabled=True,
            project="proj-1",
            location="us-central1",
            model=None,
            timeout_seconds=10.0,
            max_retries=1,
            max_concurrency=2,
            max_response_bytes=100_000,
        )
        with pytest.raises(ExtractionConfigurationError, match="GOOGLE_GENAI_MODEL"):
            GeminiExtractionProvider(missing_model)

    def test_provider_success_and_error_modes_with_mocked_sdk(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import sys
        import types as py_types

        try:
            import google.genai.types  # noqa: F401
        except ImportError:
            fake_google = py_types.ModuleType("google")
            fake_genai = py_types.ModuleType("google.genai")
            fake_types = MagicMock()
            fake_genai.types = fake_types  # type: ignore[attr-defined]
            fake_google.genai = fake_genai  # type: ignore[attr-defined]
            monkeypatch.setitem(sys.modules, "google", fake_google)
            monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
            monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

        settings = GeminiSettings(
            enabled=True,
            project="test-proj",
            location="us-central1",
            model="gemini-2.5-flash",
            timeout_seconds=1.0,
            max_retries=1,
            max_concurrency=2,
            max_response_bytes=100_000,
        )

        # 1. Success
        mock_client = MagicMock()
        async def ok_gen(**kwargs: Any) -> Any:
            return MagicMock(text=_sample_extraction_json())
        mock_client.aio.models.generate_content = ok_gen
        provider = GeminiExtractionProvider(settings, client_factory=lambda _s: mock_client)
        res = asyncio.run(
            provider.extract_bill(
                content=VALID_PDF,
                mime_type="application/pdf",
                prompt="Extract",
                system_instruction="Sys",
            )
        )
        assert res.model_id == "gemini-2.5-flash"
        assert "EXAMPLE_DISCO" in res.raw_json_text

        # 2. Timeout
        async def slow_gen(**kwargs: Any) -> Any:
            await asyncio.sleep(2.0)
        mock_client.aio.models.generate_content = slow_gen
        fast_timeout = GeminiSettings(
            enabled=True,
            project="test-proj",
            location="us-central1",
            model="gemini-2.5-flash",
            timeout_seconds=0.05,
            max_retries=0,
            max_concurrency=2,
            max_response_bytes=100_000,
        )
        timeout_provider = GeminiExtractionProvider(fast_timeout, client_factory=lambda _s: mock_client)
        with pytest.raises(ExtractionTimeoutError):
            asyncio.run(
                timeout_provider.extract_bill(
                    content=VALID_PDF,
                    mime_type="application/pdf",
                    prompt="Extract",
                    system_instruction="Sys",
                )
            )

        # 3. Auth failure (not retried)
        calls = 0
        async def auth_fail(**kwargs: Any) -> Any:
            nonlocal calls
            calls += 1
            raise RuntimeError("401 UNAUTHENTICATED: DefaultCredentialsError")
        mock_client.aio.models.generate_content = auth_fail
        with pytest.raises(ExtractionAuthError):
            asyncio.run(
                provider.extract_bill(
                    content=VALID_PDF,
                    mime_type="application/pdf",
                    prompt="Extract",
                    system_instruction="Sys",
                )
            )
        assert calls == 1

        # 4. Rate limit (retried up to max_retries)
        rl_calls = 0
        async def rate_fail(**kwargs: Any) -> Any:
            nonlocal rl_calls
            rl_calls += 1
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        mock_client.aio.models.generate_content = rate_fail
        with pytest.raises(ExtractionRateLimitError):
            asyncio.run(
                provider.extract_bill(
                    content=VALID_PDF,
                    mime_type="application/pdf",
                    prompt="Extract",
                    system_instruction="Sys",
                )
            )
        assert rl_calls == 2

        # 5. Transient 503 failure
        async def transient_fail(**kwargs: Any) -> Any:
            raise RuntimeError("503 Service Unavailable")
        mock_client.aio.models.generate_content = transient_fail
        with pytest.raises(ExtractionTransientError):
            asyncio.run(
                provider.extract_bill(
                    content=VALID_PDF,
                    mime_type="application/pdf",
                    prompt="Extract",
                    system_instruction="Sys",
                )
            )


class TestResponseParser:
    """Tests for strict JSON and schema parsing."""

    def test_invalid_json_and_schema_mismatch_rejected(self) -> None:
        with pytest.raises(ExtractionInvalidResponseError, match="malformed JSON"):
            parse_gemini_json("{not-json")
        with pytest.raises(ExtractionInvalidResponseError, match="schema"):
            parse_gemini_json(json.dumps({"unexpected": 123}))
        with pytest.raises(ExtractionInvalidResponseError, match="empty"):
            parse_gemini_json("   ")
        with pytest.raises(ExtractionInvalidResponseError, match="schema"):
            parse_gemini_json(
                json.dumps(
                    {
                        "fields": [
                            {
                                "field_name": "provider",
                                "status": "EXTRACTED",
                                "confidence_score": 1.5,
                            }
                        ]
                    }
                )
            )


class TestExtractionEndpoint:
    """Integration tests for POST /api/v1/bills/{upload_id}/extract."""

    def _upload_sample(
        self, client: TestClient, filename: str, payload: bytes, mime: str
    ) -> tuple[str, str]:
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": (filename, payload, mime)},
        )
        assert resp.status_code == 201
        body = resp.json()
        return body["upload_id"], body["upload_token"]

    def test_extraction_disabled_returns_503_no_fake_success(
        self, client: TestClient, upload_env: Path
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": token},
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "EXTRACTION_SERVICE_NOT_CONFIGURED"

    @pytest.mark.parametrize(
        ("filename", "payload", "mime"),
        [
            ("bill.pdf", VALID_PDF, "application/pdf"),
            ("bill.jpg", VALID_JPEG, "image/jpeg"),
            ("bill.png", VALID_PNG, "image/png"),
            ("bill.webp", VALID_WEBP, "image/webp"),
        ],
    )
    def test_authorized_extraction_for_all_supported_types(
        self,
        client: TestClient,
        upload_env: Path,
        filename: str,
        payload: bytes,
        mime: str,
    ) -> None:
        upload_id, token = self._upload_sample(client, filename, payload, mime)
        stub = _StubExtractionProvider(raw_json=_sample_extraction_json())
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["upload_id"] == upload_id
        assert stub.seen_mimes == [mime]
        bill = data["extraction_result"]["bill"]
        # Leading zero preserved
        assert bill["reference_number"] == "00123456789012"
        # Decimal precision preserved
        assert Decimal(str(bill["amounts"]["amount_payable"])) == Decimal("12450.50")

    def test_ambiguous_unreadable_missing_and_multipage_flags(
        self, client: TestClient, upload_env: Path
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(
            raw_json=_sample_extraction_json(
                previous_status="AMBIGUOUS",
                previous_val="12540",
                current_val=None,
                confidence=0.45,
                include_evidence=False,
                page_number=2,
                unreadable_pages=[2],
            )
        )
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["extraction_status"] == "REQUIRES_REVIEW"
        assert "meter_readings.previous_reading" in data["ambiguous_fields"]
        assert "meter_readings.current_reading" in data["missing_fields"]
        assert any("Unreadable pages" in w for w in data["limitations"])

    def test_extraction_creates_review_and_get_review_succeeds(
        self, client: TestClient, upload_env: Path
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(raw_json=_sample_extraction_json())
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": token},
        )
        assert resp.status_code == 200
        extraction = resp.json()

        review_file = upload_env / "reviews" / f"{upload_id}_review.json"
        assert review_file.exists()

        review_resp = client.get(
            f"/api/v1/bills/{upload_id}/review",
            headers={"X-Upload-Token": token},
        )
        assert review_resp.status_code == 200
        review = review_resp.json()

        assert review["upload_id"] == upload_id
        assert review["version"] == 1
        assert review["extraction_status"] == extraction["extraction_status"]
        assert review["provider_metadata"] == extraction["provider_metadata"]
        assert review["limitations"] == extraction["limitations"]

        provider_field = review["review_fields"]["provider"]
        assert provider_field["original_extracted_value"] == "EXAMPLE_DISCO"
        assert provider_field["original_raw_text"] == "EXAMPLE_DISCO"
        assert provider_field["normalized_extracted_value"] == "EXAMPLE_DISCO"
        assert provider_field["extraction_confidence"] == 0.98
        assert provider_field["evidence_snippet"] == "EXAMPLE_DISCO"
        assert provider_field["page_number"] == 1
        assert provider_field["extraction_status"] == "EXTRACTED"
        assert provider_field["current_value"] == "EXAMPLE_DISCO"
        assert provider_field["review_state"] == "NOT_REVIEWED"

        payable_field = review["review_fields"]["amounts.amount_payable"]
        assert payable_field["original_raw_text"] == "12,450.50"
        assert payable_field["normalized_extracted_value"] == "12450.50"
        assert payable_field["current_value"] == "12450.50"

    def test_invalid_token_rejected_and_no_review_created(
        self, client: TestClient, upload_env: Path
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(raw_json=_sample_extraction_json())
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": "wrong-token"},
        )
        assert resp.status_code == 403
        assert not (upload_env / "reviews" / f"{upload_id}_review.json").exists()

        review_resp = client.get(
            f"/api/v1/bills/{upload_id}/review",
            headers={"X-Upload-Token": token},
        )
        assert review_resp.status_code == 404
        assert review_resp.json()["error"]["code"] == "REVIEW_NOT_FOUND"

    def test_empty_extraction_does_not_create_review(
        self, client: TestClient, upload_env: Path
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(raw_json=json.dumps({"fields": []}))
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": token},
        )
        assert resp.status_code == 502
        assert resp.json()["error"]["code"] == "EXTRACTION_NO_USABLE_FIELDS"
        assert not (upload_env / "reviews" / f"{upload_id}_review.json").exists()

    def test_review_persistence_failure_returns_explicit_error(
        self,
        client: TestClient,
        upload_env: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(raw_json=_sample_extraction_json())
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        def fail_to_persist(self, review) -> None:
            raise ReviewStoreError(
                "REVIEW_STORE_WRITE_FAILED",
                "Simulated review persistence failure.",
            )

        monkeypatch.setattr(
            LocalReviewStore,
            "save_review",
            fail_to_persist,
        )

        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": token},
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "REVIEW_PERSISTENCE_FAILED"
        assert "No review is available" in resp.json()["error"]["message"]
        assert not (upload_env / "reviews" / f"{upload_id}_review.json").exists()

    def test_repeated_extraction_preserves_review_and_corrections(
        self, client: TestClient, upload_env: Path
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(raw_json=_sample_extraction_json())
        app.dependency_overrides[get_extraction_provider] = lambda: stub
        headers = {"X-Upload-Token": token}

        first = client.post(f"/api/v1/bills/{upload_id}/extract", headers=headers)
        assert first.status_code == 200

        initial = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers)
        assert initial.status_code == 200
        initial_version = initial.json()["version"]

        patch = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=headers,
            json={
                "updates": [
                    {
                        "field_name": "provider",
                        "action": "correct",
                        "new_value": "LESCO",
                        "reason": "Consumer correction",
                    }
                ],
                "version": initial_version,
            },
        )
        assert patch.status_code == 200

        corrected = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers)
        assert corrected.status_code == 200
        corrected_data = corrected.json()
        corrected_version = corrected_data["version"]
        assert corrected_data["review_fields"]["provider"]["current_value"] == "LESCO"
        assert corrected_data["review_fields"]["provider"]["review_state"] == "CORRECTED"

        second = client.post(f"/api/v1/bills/{upload_id}/extract", headers=headers)
        assert second.status_code == 200

        after = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers)
        assert after.status_code == 200
        after_data = after.json()
        assert after_data["version"] == corrected_version
        assert after_data["review_fields"]["provider"]["current_value"] == "LESCO"
        assert after_data["review_fields"]["provider"]["review_state"] == "CORRECTED"
        assert len(after_data["corrections_history"]) == 1

    def test_auth_missing_expired_and_storage_failure(
        self,
        client: TestClient,
        upload_env: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(raw_json=_sample_extraction_json())
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        # Missing upload
        assert (
            client.post(
                "/api/v1/bills/upl_does_not_exist/extract",
                headers={"X-Upload-Token": token},
            ).status_code
            == 404
        )
        # Missing/wrong token
        assert client.post(f"/api/v1/bills/{upload_id}/extract").status_code == 403
        assert (
            client.post(
                f"/api/v1/bills/{upload_id}/extract",
                headers={"X-Upload-Token": "bad"},
            ).status_code
            == 403
        )

        # Unsupported media type stored directly in metadata
        meta_file = upload_env / "metadata" / f"{upload_id}.json"
        meta = StoredObjectMetadata.model_validate_json(meta_file.read_text(encoding="utf-8"))
        meta_file.write_text(
            meta.model_copy(update={"mime_type": "image/svg+xml"}).model_dump_json(indent=2),
            encoding="utf-8",
        )
        assert (
            client.post(
                f"/api/v1/bills/{upload_id}/extract",
                headers={"X-Upload-Token": token},
            ).status_code
            == 415
        )

        # Restore mime & expire capability
        meta_file.write_text(
            meta.model_copy(
                update={"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}
            ).model_dump_json(indent=2),
            encoding="utf-8",
        )
        assert (
            client.post(
                f"/api/v1/bills/{upload_id}/extract",
                headers={"X-Upload-Token": token},
            ).status_code
            == 410
        )

        # Storage read failure
        meta_file.write_text(meta.model_dump_json(indent=2), encoding="utf-8")
        monkeypatch.setattr(
            LocalDocumentStorage,
            "read_document",
            lambda self, m: (_ for _ in ()).throw(StorageUnavailableError("Read error")),
        )
        assert (
            client.post(
                f"/api/v1/bills/{upload_id}/extract",
                headers={"X-Upload-Token": token},
            ).status_code
            == 503
        )

    def test_provider_failure_returns_error_not_fake_success(
        self, client: TestClient, upload_env: Path
    ) -> None:
        upload_id, token = self._upload_sample(
            client, "bill.pdf", VALID_PDF, "application/pdf"
        )
        stub = _StubExtractionProvider(exc=ExtractionTimeoutError("Timed out"))
        app.dependency_overrides[get_extraction_provider] = lambda: stub

        resp = client.post(
            f"/api/v1/bills/{upload_id}/extract",
            headers={"X-Upload-Token": token},
        )
        assert resp.status_code == 504
        assert resp.json()["error"]["code"] == "EXTRACTION_TIMEOUT"


class TestExtractionEvaluationSuite:
    """Verify extraction evaluation runs cleanly over synthetic fixtures."""

    def test_extraction_evaluation_on_synthetic_fixtures(self) -> None:
        summary = run_extraction_evaluation()
        assert summary.total_fixtures == 17
        assert summary.reference_number_exact_match == 1.0
        assert summary.field_normalized_accuracy == 1.0
        assert summary.ambiguity_detection_count >= 1

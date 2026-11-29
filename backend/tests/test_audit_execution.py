"""Integration tests for Module 10.8: confirmed review → deterministic audit.

All fixtures are synthetic. No live Gemini calls, real consumer bills, or
external tariff data are used.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.domain.bill_schemas import ElectricityBill, ExtractionResult
from app.domain.bill_validation import validate_bill
from app.domain.review_engine import create_review_from_extraction
from app.domain.upload_access import generate_upload_token, hash_upload_token
from app.extraction.schemas import (
    BillExtractionResponse,
    ExtractionFieldStatus,
    ExtractionWorkflowStatus,
    RawExtractedItem,
)
from app.main import app
from app.storage.base import StoredObjectMetadata
from app.storage.local import LocalDocumentStorage
from app.storage.review_store import LocalReviewStore


def _make_extracted_item(
    field_name: str,
    raw_text: str,
    normalized_value: str | None = None,
    *,
    confidence: float | None = 0.92,
    status: ExtractionFieldStatus = ExtractionFieldStatus.EXTRACTED,
) -> RawExtractedItem:
    return RawExtractedItem(
        field_name=field_name,
        raw_text=raw_text,
        normalized_value=raw_text if normalized_value is None else normalized_value,
        status=status,
        confidence_score=confidence,
        evidence_snippet=f"Synthetic bill text for {field_name}: {raw_text}",
        page_number=1,
        requires_user_confirmation=False,
    )


def _make_extraction_response(upload_id: str) -> BillExtractionResponse:
    fields = [
        _make_extracted_item("provider", "FESCO"),
        _make_extracted_item("reference_number", "00123456789012"),
        _make_extracted_item("consumer_category", "DOMESTIC"),
        _make_extracted_item("billing_period.billing_month", "2026-10"),
        _make_extracted_item("billing_period.billing_days", "30"),
        _make_extracted_item("billing_period.issue_date", "2026-10-03"),
        _make_extracted_item("billing_period.due_date", "2026-10-18"),
        _make_extracted_item("meter_readings.previous_reading", "12540"),
        _make_extracted_item("meter_readings.current_reading", "12968"),
        _make_extracted_item("meter_readings.meter_multiplier", "1"),
        _make_extracted_item("meter_readings.units_billed", "428"),
        _make_extracted_item("amounts.amount_payable", "12450.00"),
        _make_extracted_item("amounts.energy_charges", "11050.00"),
        _make_extracted_item("amounts.fixed_charges", "200.00"),
        _make_extracted_item("amounts.taxes", "1200.00"),
        _make_extracted_item("amounts.arrears", "0.00"),
        _make_extracted_item("amounts.adjustments", "0.00"),
    ]

    bill = ElectricityBill()
    extraction_result = ExtractionResult(bill=bill, extractor_version="synthetic-test")
    validation_summary = validate_bill(bill)

    return BillExtractionResponse(
        upload_id=upload_id,
        extraction_status=ExtractionWorkflowStatus.EXTRACTION_SUCCESSFUL,
        extraction_result=extraction_result,
        validation_summary=validation_summary,
        fields=fields,
        missing_fields=[],
        ambiguous_fields=[],
        unreadable_fields=[],
        fields_requiring_review=[],
        provider_metadata={"provider": "test", "model_id": "synthetic-model"},
        limitations=["Synthetic test extraction; not a real bill."],
    )


@pytest.fixture()
def audit_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, str, str, Path]:
    upload_dir = tmp_path / "private_uploads"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("GOOGLE_GENAI_ENABLED", "false")

    upload_id = "upl_audittest01"
    token = generate_upload_token()
    now = datetime.now(timezone.utc)

    storage = LocalDocumentStorage(upload_dir)
    metadata = StoredObjectMetadata(
        upload_id=upload_id,
        object_key=f"{upload_id}.pdf",
        display_filename="synthetic-bill.pdf",
        detected_type="PDF",
        mime_type="application/pdf",
        size_bytes=20,
        uploaded_at=now,
        expires_at=now + timedelta(hours=24),
        token_hash=hash_upload_token(token),
        storage_backend="local",
    )
    storage.save_document(content=b"%PDF-1.4\n%%EOF\n", metadata=metadata)

    review = create_review_from_extraction(_make_extraction_response(upload_id))
    LocalReviewStore(upload_dir).save_review(review)

    return TestClient(app), upload_id, token, upload_dir


def _headers(token: str) -> dict[str, str]:
    return {"X-Upload-Token": token}


def _confirm_all(
    client: TestClient,
    upload_id: str,
    token: str,
    corrections: dict[str, str] | None = None,
) -> dict:
    """Confirm every review field, optionally correcting selected fields."""
    corrections = corrections or {}
    review = client.get(
        f"/api/v1/bills/{upload_id}/review", headers=_headers(token)
    ).json()

    updates = []
    for field_name in review["review_fields"]:
        if field_name in corrections:
            updates.append(
                {
                    "field_name": field_name,
                    "action": "correct",
                    "new_value": corrections[field_name],
                    "reason": "Synthetic consumer correction",
                }
            )
        else:
            updates.append({"field_name": field_name, "action": "confirm"})

    patch = client.patch(
        f"/api/v1/bills/{upload_id}/review/fields",
        headers=_headers(token),
        json={"updates": updates, "version": review["version"]},
    )
    assert patch.status_code == 200, patch.text

    confirm = client.post(
        f"/api/v1/bills/{upload_id}/review/confirm", headers=_headers(token)
    )
    assert confirm.status_code == 200, confirm.text
    return confirm.json()


class TestAuditExecutionApi:
    def test_successful_audit_from_confirmed_review(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env
        _confirm_all(client, upload_id, token)

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200, response.text
        data = response.json()

        assert data["upload_id"] == upload_id
        assert data["audit_id"] == f"audit_{upload_id}_v2"
        assert data["overall_status"] == "RECONCILED_WITH_LIMITATIONS"
        assert data["validation_status"] == "VALID"

        assert len(data["checks"]) == 3
        assert len(data["verified_calculations"]) == 3
        assert all(
            check["status"] == "MATCH" for check in data["verified_calculations"]
        )
        assert data["potential_discrepancies"] == []
        assert data["missing_information"] == []
        assert data["user_confirmation_requirements"] == []

        assert len(data["unverifiable_checks"]) == 4
        assert all(
            check["status"] == "UNVERIFIABLE"
            for check in data["unverifiable_checks"]
        )
        assert data["summary"]["overall_status"] == "RECONCILED_WITH_LIMITATIONS"

        provenance = data["provenance"]
        assert provenance["source"] == "consumer_confirmed_review"
        assert provenance["review_status_at_confirmation"] == "CONFIRMED"
        assert provenance["review_version"] == 2
        assert "provider" in provenance["fields_confirmed_as_extracted"]
        assert provenance["fields_corrected"] == []
        assert provenance["fields_missing"] == []
        assert provenance["input_fields"]["provider"]["used_in_audit"] is True

    def test_audit_uses_corrected_values_not_original_extraction(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env
        _confirm_all(
            client,
            upload_id,
            token,
            corrections={"amounts.energy_charges": "10000.00"},
        )

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200, response.text
        data = response.json()

        field = data["provenance"]["input_fields"]["amounts.energy_charges"]
        assert field["original_extracted_value"] == "11050.00"
        assert field["current_value"] == "10000.00"
        assert field["review_state"] == "CORRECTED"
        assert field["used_in_audit"] is True

        discrepancy = next(
            finding
            for finding in data["potential_discrepancies"]
            if finding["code"] == "BILL_TOTAL_MISMATCH"
        )
        assert discrepancy["expected_value"] == "11400.00"
        assert discrepancy["observed_value"] == "12450.00"
        assert data["overall_status"] == "DISCREPANCY_FOUND"

    def test_unconfirmed_review_cannot_be_audited(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env

        initial = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert initial.status_code == 409
        body = initial.json()
        assert body["error"]["code"] == "REVIEW_NOT_CONFIRMED"
        assert body["details"]["review_status"] == "IN_PROGRESS"
        assert body["details"]["readiness"]["overall_ready"] is False

        review = client.get(
            f"/api/v1/bills/{upload_id}/review", headers=_headers(token)
        ).json()
        updates = [
            {"field_name": field_name, "action": "confirm"}
            for field_name in review["review_fields"]
        ]
        patch = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=_headers(token),
            json={"updates": updates, "version": review["version"]},
        )
        assert patch.status_code == 200
        assert patch.json()["overall_status"] == "READY_FOR_AUDIT"

        not_confirmed = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert not_confirmed.status_code == 409
        assert not_confirmed.json()["error"]["code"] == "REVIEW_NOT_CONFIRMED"
        assert (
            not_confirmed.json()["details"]["review_status"] == "READY_FOR_AUDIT"
        )

    def test_incomplete_review_rejected_with_structured_error(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env
        review = client.get(
            f"/api/v1/bills/{upload_id}/review", headers=_headers(token)
        ).json()

        patch = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=_headers(token),
            json={
                "updates": [{"field_name": "provider", "action": "confirm"}],
                "version": review["version"],
            },
        )
        assert patch.status_code == 200

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 409
        body = response.json()
        assert body["error"]["code"] == "REVIEW_NOT_CONFIRMED"
        assert body["details"]["review_status"] == "IN_PROGRESS"
        assert body["details"]["readiness"]["overall_ready"] is False
        assert body["details"]["readiness"]["summary"]

    def test_invalid_capability_tokens_rejected(self, audit_env):
        client, upload_id, _token, _upload_dir = audit_env

        missing = client.post(f"/api/v1/bills/{upload_id}/audit")
        assert missing.status_code == 403
        assert missing.json()["error"]["code"] == "UPLOAD_CAPABILITY_REQUIRED"

        invalid = client.post(
            f"/api/v1/bills/{upload_id}/audit",
            headers={"X-Upload-Token": "not-a-valid-token"},
        )
        assert invalid.status_code == 403
        assert invalid.json()["error"]["code"] == "UPLOAD_CAPABILITY_INVALID"

    def test_confirmed_review_with_missing_required_field_is_transparent(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env
        review = client.get(
            f"/api/v1/bills/{upload_id}/review", headers=_headers(token)
        ).json()

        updates = []
        for field_name in review["review_fields"]:
            if field_name == "reference_number":
                updates.append(
                    {"field_name": field_name, "action": "mark_missing"}
                )
            else:
                updates.append({"field_name": field_name, "action": "confirm"})

        patch = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=_headers(token),
            json={"updates": updates, "version": review["version"]},
        )
        assert patch.status_code == 200
        confirm = client.post(
            f"/api/v1/bills/{upload_id}/review/confirm", headers=_headers(token)
        )
        assert confirm.status_code == 200

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200
        data = response.json()

        assert data["validation_status"] == "INSUFFICIENT_DATA"
        assert any(
            item.startswith("reference_number:")
            for item in data["missing_information"]
        )
        assert data["overall_status"] == "RECONCILED_WITH_LIMITATIONS"
        assert data["provenance"]["fields_missing"] == ["reference_number"]
        reference_field = data["provenance"]["input_fields"]["reference_number"]
        assert reference_field["used_in_audit"] is False

    def test_missing_tariff_data_produces_unverifiable_checks(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env
        _confirm_all(client, upload_id, token)

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200
        data = response.json()

        assert len(data["unverifiable_checks"]) == 4
        for check in data["unverifiable_checks"]:
            assert check["status"] == "UNVERIFIABLE"
            assert "No tariff entry found" in check["reason"]
            assert check["required_source"]
            assert check["limitations"]

        assert any(
            "Tariff-dependent checks are UNVERIFIABLE" in limitation
            for limitation in data["limitations"]
        )
        assert "TARIFF-001" in data["summary"]["unverifiable_items"]
        assert data["overall_status"] == "RECONCILED_WITH_LIMITATIONS"

    def test_audit_results_are_reproducible_for_identical_inputs(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env
        _confirm_all(client, upload_id, token)

        first = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        second = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )

        assert first.status_code == 200
        assert second.status_code == 200
        assert first.json() == second.json()

    def test_audit_engine_failure_is_handled_safely(
        self, audit_env, monkeypatch: pytest.MonkeyPatch
    ):
        client, upload_id, token, upload_dir = audit_env
        _confirm_all(client, upload_id, token)
        review_path = upload_dir / "reviews" / f"{upload_id}_review.json"
        before = review_path.read_text(encoding="utf-8")

        def _explode(*_args, **_kwargs):
            raise RuntimeError("sensitive internal engine detail")

        monkeypatch.setattr(
            "app.domain.audit_execution.reconcile_bill",
            _explode,
        )

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 500
        body = response.json()
        assert body["error"]["code"] == "AUDIT_EXECUTION_FAILED"
        assert "sensitive internal engine detail" not in body["error"]["message"]
        assert "Traceback" not in body["error"]["message"]
        assert review_path.read_text(encoding="utf-8") == before

    def test_repeated_audit_does_not_corrupt_review(self, audit_env):
        client, upload_id, token, upload_dir = audit_env
        _confirm_all(client, upload_id, token)
        review_path = upload_dir / "reviews" / f"{upload_id}_review.json"
        before = review_path.read_bytes()

        for _ in range(2):
            response = client.post(
                f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
            )
            assert response.status_code == 200

        assert review_path.read_bytes() == before
        review = client.get(
            f"/api/v1/bills/{upload_id}/review", headers=_headers(token)
        ).json()
        assert review["overall_status"] == "CONFIRMED"
        assert review["version"] == 2

    def test_existing_corrections_and_provenance_remain_intact(self, audit_env):
        client, upload_id, token, _upload_dir = audit_env
        _confirm_all(
            client,
            upload_id,
            token,
            corrections={"provider": "LESCO"},
        )

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200
        provenance = response.json()["provenance"]

        assert provenance["fields_corrected"] == ["provider"]
        assert len(provenance["corrections_applied"]) == 1
        correction = provenance["corrections_applied"][0]
        assert correction["field_name"] == "provider"
        assert correction["previous_value"] == "FESCO"
        assert correction["new_value"] == "LESCO"

        provider = provenance["input_fields"]["provider"]
        assert provider["original_extracted_value"] == "FESCO"
        assert provider["current_value"] == "LESCO"
        assert provider["review_state"] == "CORRECTED"
        assert provider["used_in_audit"] is True

        review = client.get(
            f"/api/v1/bills/{upload_id}/review", headers=_headers(token)
        ).json()
        assert review["review_fields"]["provider"]["original_extracted_value"] == "FESCO"
        assert review["review_fields"]["provider"]["current_value"] == "LESCO"
        assert len(review["corrections_history"]) == 1


class TestConfirmationPropagation:
    """Regression tests for consumer confirmation propagation into reconciliation."""

    def _setup_low_confidence_review(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        *,
        low_confidence_fields: dict[str, float],
    ) -> tuple[TestClient, str, str, Path]:
        upload_dir = tmp_path / "private_uploads_low_conf"
        monkeypatch.setenv("APP_ENV", "test")
        monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "local")
        monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(upload_dir))
        monkeypatch.setenv("GOOGLE_GENAI_ENABLED", "false")

        upload_id = "upl_lowconf01"
        token = generate_upload_token()
        now = datetime.now(timezone.utc)

        storage = LocalDocumentStorage(upload_dir)
        metadata = StoredObjectMetadata(
            upload_id=upload_id,
            object_key=f"{upload_id}.pdf",
            display_filename="synthetic-lowconf-bill.pdf",
            detected_type="PDF",
            mime_type="application/pdf",
            size_bytes=20,
            uploaded_at=now,
            expires_at=now + timedelta(hours=24),
            token_hash=hash_upload_token(token),
            storage_backend="local",
        )
        storage.save_document(content=b"%PDF-1.4\n%%EOF\n", metadata=metadata)

        base = _make_extraction_response(upload_id)
        updated_fields = []
        for item in base.fields:
            if item.field_name in low_confidence_fields:
                updated_fields.append(
                    item.model_copy(
                        update={
                            "confidence_score": low_confidence_fields[item.field_name],
                            "requires_user_confirmation": True,
                        }
                    )
                )
            else:
                updated_fields.append(item)

        extraction = base.model_copy(update={"fields": updated_fields})
        review = create_review_from_extraction(extraction)
        LocalReviewStore(upload_dir).save_review(review)

        return TestClient(app), upload_id, token, upload_dir

    def test_low_confidence_confirmed_field_not_flagged_needs_confirmation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        client, upload_id, token, _upload_dir = self._setup_low_confidence_review(
            tmp_path,
            monkeypatch,
            low_confidence_fields={
                "meter_readings.current_reading": 0.42,
                "amounts.energy_charges": 0.50,
            },
        )
        _confirm_all(client, upload_id, token)

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200, response.text
        data = response.json()

        assert data["validation_status"] == "VALID"
        assert data["user_confirmation_requirements"] == []
        assert all(
            check["status"] == "MATCH" for check in data["verified_calculations"]
        )
        assert len(data["verified_calculations"]) == 3
        assert data["overall_status"] == "RECONCILED_WITH_LIMITATIONS"

        # Original low extraction confidence is preserved in provenance
        curr = data["provenance"]["input_fields"]["meter_readings.current_reading"]
        assert curr["extraction_confidence"] == pytest.approx(0.42)
        assert curr["review_state"] == "CONFIRMED"
        assert curr["used_in_audit"] is True

    def test_low_confidence_corrected_field_uses_corrected_value_without_needs_confirmation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        client, upload_id, token, _upload_dir = self._setup_low_confidence_review(
            tmp_path,
            monkeypatch,
            low_confidence_fields={
                "meter_readings.current_reading": 0.35,
                "amounts.energy_charges": 0.40,
            },
        )
        _confirm_all(
            client,
            upload_id,
            token,
            corrections={"amounts.energy_charges": "10000.00"},
        )

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200, response.text
        data = response.json()

        assert data["validation_status"] == "VALID_WITH_WARNINGS"
        assert data["user_confirmation_requirements"] == []
        assert data["overall_status"] == "DISCREPANCY_FOUND"

        discrepancy = next(
            f
            for f in data["potential_discrepancies"]
            if f["code"] == "BILL_TOTAL_MISMATCH"
        )
        assert discrepancy["expected_value"] == "11400.00"
        assert discrepancy["observed_value"] == "12450.00"

        energy = data["provenance"]["input_fields"]["amounts.energy_charges"]
        assert energy["extraction_confidence"] == pytest.approx(0.40)
        assert energy["original_extracted_value"] == "11050.00"
        assert energy["current_value"] == "10000.00"
        assert energy["review_state"] == "CORRECTED"
        assert energy["used_in_audit"] is True

    def test_missing_field_remains_missing_and_not_confirmed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        client, upload_id, token, _upload_dir = self._setup_low_confidence_review(
            tmp_path,
            monkeypatch,
            low_confidence_fields={"meter_readings.meter_multiplier": 0.45},
        )
        review = client.get(
            f"/api/v1/bills/{upload_id}/review", headers=_headers(token)
        ).json()

        updates = [
            {"field_name": fn, "action": "mark_missing"}
            if fn == "meter_readings.meter_multiplier"
            else {"field_name": fn, "action": "confirm"}
            for fn in review["review_fields"]
        ]
        patch = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=_headers(token),
            json={"updates": updates, "version": review["version"]},
        )
        assert patch.status_code == 200
        confirm = client.post(
            f"/api/v1/bills/{upload_id}/review/confirm", headers=_headers(token)
        )
        assert confirm.status_code == 200

        response = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert response.status_code == 200, response.text
        data = response.json()

        assert data["validation_status"] == "INSUFFICIENT_DATA"
        assert data["overall_status"] == "INCOMPLETE"
        assert data["provenance"]["fields_missing"] == ["meter_readings.meter_multiplier"]
        assert "meter_readings.meter_multiplier" not in data["provenance"]["fields_confirmed_as_extracted"]
        mult = data["provenance"]["input_fields"]["meter_readings.meter_multiplier"]
        assert mult["review_state"] == "MISSING"
        assert mult["used_in_audit"] is False
        assert any(
            "meter_readings.meter_multiplier" in item
            for item in data["missing_information"]
        )

    def test_unconfirmed_field_retains_confirmation_requirement(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        from app.domain.audit_handoff import build_electricity_bill_from_confirmed
        from app.domain.reconciliation import ReconciliationStatus, reconcile_bill
        from app.domain.review_schemas import ConfirmedBillData

        _client, upload_id, _token, upload_dir = self._setup_low_confidence_review(
            tmp_path,
            monkeypatch,
            low_confidence_fields={"meter_readings.current_reading": 0.42},
        )
        review = LocalReviewStore(upload_dir).load_review(upload_id)
        # Build a ConfirmedBillData snapshot without confirming current_reading
        confirmed = ConfirmedBillData(
            upload_id=upload_id,
            review_version=review.version,
            confirmed_fields={
                fn: rf.current_value
                for fn, rf in review.review_fields.items()
                if rf.current_value is not None
            },
            fields_confirmed_as_extracted=[
                fn for fn in review.review_fields if fn != "meter_readings.current_reading"
            ],
            fields_corrected=[],
            fields_missing=[],
        )
        bill = build_electricity_bill_from_confirmed(confirmed, review=review)
        reconciliation = reconcile_bill(bill)

        assert reconciliation.validation_status == "REQUIRES_USER_CONFIRMATION"
        assert (
            reconciliation.meter_reconciliation.status
            == ReconciliationStatus.NEEDS_CONFIRMATION
        )
        assert (
            reconciliation.consumption_reconciliation.status
            == ReconciliationStatus.NEEDS_CONFIRMATION
        )

    def test_repeated_audits_preserve_review_and_auth_on_low_confidence_bill(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        client, upload_id, token, upload_dir = self._setup_low_confidence_review(
            tmp_path,
            monkeypatch,
            low_confidence_fields={"meter_readings.current_reading": 0.42},
        )
        _confirm_all(client, upload_id, token)
        review_path = upload_dir / "reviews" / f"{upload_id}_review.json"
        before = review_path.read_bytes()

        unauth = client.post(f"/api/v1/bills/{upload_id}/audit")
        assert unauth.status_code == 403

        first = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        second = client.post(
            f"/api/v1/bills/{upload_id}/audit", headers=_headers(token)
        )
        assert first.status_code == 200
        assert second.status_code == 200
        assert first.json() == second.json()
        assert review_path.read_bytes() == before

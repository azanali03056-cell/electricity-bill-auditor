"""Comprehensive tests for Module 10: consumer bill review and confirmation workflow."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from app.domain.review_completeness import (
    BILL_ARITHMETIC_FIELDS,
    CONSUMPTION_RECONCILIATION_FIELDS,
    METER_RECONCILIATION_FIELDS,
    assess_audit_readiness,
)
from app.domain.review_engine import (
    ReviewNotConfirmableError,
    ReviewVersionConflictError,
    ReviewFieldNotFoundError,
    apply_review_updates,
    confirm_review,
    create_review_from_extraction,
    reset_review,
)
from app.domain.review_schemas import (
    BillReview,
    CalculationReadiness,
    ConfirmedBillData,
    FieldCorrection,
    OverallReviewStatus,
    ReviewField,
    ReviewFieldState,
    ReviewFieldUpdate,
    ReviewSubmission,
)
from app.domain.audit_handoff import (
    build_electricity_bill_from_confirmed,
    prepare_audit_handoff,
)
from app.extraction.schemas import (
    BillExtractionResponse,
    ExtractionFieldStatus,
    ExtractionWorkflowStatus,
    GeminiBillExtractionPayload,
    RawExtractedItem,
)
from app.domain.bill_schemas import (
    BillValidationResponse,
    ElectricityBill,
    ExtractionResult,
)
from app.domain.bill_validation import validate_bill
from app.storage.review_store import LocalReviewStore, ReviewNotFoundError


# ─── Helpers ───

def _make_extracted_item(
    field_name: str,
    raw_text: str = "12345",
    normalized_value: str | None = "12345",
    status: ExtractionFieldStatus = ExtractionFieldStatus.EXTRACTED,
    confidence: float | None = 0.92,
    requires_confirmation: bool = False,
) -> RawExtractedItem:
    return RawExtractedItem(
        field_name=field_name,
        raw_text=raw_text,
        normalized_value=normalized_value,
        status=status,
        confidence_score=confidence,
        evidence_snippet=f"Extracted from bill: {raw_text}",
        page_number=1,
        requires_user_confirmation=requires_confirmation,
    )


def _make_extraction_response(
    upload_id: str = "test-upload-001",
    fields: list[RawExtractedItem] | None = None,
) -> BillExtractionResponse:
    """Create a minimal BillExtractionResponse for testing."""
    if fields is None:
        fields = [
            _make_extracted_item("provider", "FESCO", "FESCO"),
            _make_extracted_item("reference_number", "00123456789012", "00123456789012"),
            _make_extracted_item("meter_readings.previous_reading", "12540", "12540"),
            _make_extracted_item("meter_readings.current_reading", "12968", "12968"),
            _make_extracted_item("meter_readings.meter_multiplier", "1", "1"),
            _make_extracted_item("meter_readings.units_billed", "428", "428"),
            _make_extracted_item("amounts.amount_payable", "12450.00", "12450.00"),
            _make_extracted_item("amounts.energy_charges", "8500.00", "8500.00"),
            _make_extracted_item("amounts.taxes", "1200.00", "1200.00"),
            _make_extracted_item("amounts.fixed_charges", "200.00", "200.00"),
            _make_extracted_item("billing_period.billing_month", "2026-10", "2026-10"),
            _make_extracted_item("billing_period.billing_days", "30", "30"),
            _make_extracted_item("billing_period.issue_date", "2026-10-03", "2026-10-03"),
            _make_extracted_item("billing_period.due_date", "2026-10-18", "2026-10-18"),
        ]

    # Build a minimal extraction result for the validation summary
    bill = ElectricityBill()
    extraction_result = ExtractionResult(bill=bill, extractor_version="test")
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
        provider_metadata={"provider": "test", "model_id": "test-model"},
        limitations=["Test limitation"],
    )


def _make_review_with_all_confirmed(upload_id: str = "test-upload-001") -> BillReview:
    """Create a review where all fields are CONFIRMED."""
    response = _make_extraction_response(upload_id=upload_id)
    review = create_review_from_extraction(response)
    # Confirm all fields
    updates = [
        ReviewFieldUpdate(field_name=f.field_name, action="confirm")
        for f in response.fields
    ]
    submission = ReviewSubmission(updates=updates, version=review.version)
    apply_review_updates(review, submission)
    return review


# ─── Test: Review Schema Construction ───

class TestReviewSchemas:
    def test_review_field_default_state(self):
        rf = ReviewField(field_name="test")
        assert rf.review_state == ReviewFieldState.NOT_REVIEWED
        assert rf.correction_occurred is False
        assert rf.current_value is None

    def test_review_field_confirmed_adopts_extraction(self):
        rf = ReviewField(
            field_name="test",
            original_extracted_value="12540",
            review_state=ReviewFieldState.CONFIRMED,
        )
        assert rf.current_value == "12540"

    def test_review_field_corrected_sets_timestamp(self):
        rf = ReviewField(
            field_name="test",
            review_state=ReviewFieldState.CORRECTED,
            current_value="new_value",
        )
        assert rf.correction_occurred is True
        assert rf.correction_timestamp is not None

    def test_overall_review_status_computation(self):
        review = BillReview(upload_id="test")
        assert review.compute_overall_status() == OverallReviewStatus.PENDING_REVIEW

    def test_review_field_update_validate_action(self):
        with pytest.raises(ValueError, match="action must be one of"):
            ReviewFieldUpdate(field_name="test", action="invalid_action")

    def test_review_field_update_correct_requires_value(self):
        with pytest.raises(ValueError, match="new_value"):
            ReviewFieldUpdate(field_name="test", action="correct")

    def test_review_submission_requires_updates(self):
        with pytest.raises(Exception):
            ReviewSubmission(updates=[], version=1)


# ─── Test: Review Creation from Extraction ───

class TestReviewCreation:
    def test_creates_review_from_extraction(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        assert review.upload_id == "test-upload-001"
        assert len(review.review_fields) == len(response.fields)
        assert review.version == 1
        assert review.overall_status in {
            OverallReviewStatus.PENDING_REVIEW,
            OverallReviewStatus.IN_PROGRESS,
            OverallReviewStatus.REQUIRES_CONFIRMATION,
        }

    def test_preserves_original_extraction_values(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        rf = review.review_fields["provider"]
        assert rf.original_extracted_value == "FESCO"
        assert rf.original_raw_text == "FESCO"
        assert rf.normalized_extracted_value == "FESCO"
        assert rf.extraction_confidence == 0.92

    def test_low_confidence_field_needs_confirmation(self):
        fields = [
            _make_extracted_item("provider", "FESCO", "FESCO", confidence=0.45),
        ]
        response = _make_extraction_response(fields=fields)
        review = create_review_from_extraction(response)

        rf = review.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.NEEDS_CONFIRMATION

    def test_ambiguous_field_marked_ambiguous(self):
        fields = [
            _make_extracted_item(
                "provider", "FESCO", "FESCO",
                status=ExtractionFieldStatus.AMBIGUOUS,
            ),
        ]
        response = _make_extraction_response(fields=fields)
        review = create_review_from_extraction(response)

        rf = review.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.AMBIGUOUS

    def test_not_found_field_marked_missing(self):
        fields = [
            _make_extracted_item(
                "provider", "", None,
                status=ExtractionFieldStatus.NOT_FOUND,
            ),
        ]
        response = _make_extraction_response(fields=fields)
        review = create_review_from_extraction(response)

        rf = review.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.MISSING


# ─── Test: Review Updates ───

class TestReviewUpdates:
    def test_confirm_field(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        submission = ReviewSubmission(
            updates=[ReviewFieldUpdate(field_name="provider", action="confirm")],
            version=review.version,
        )
        updated = apply_review_updates(review, submission)

        rf = updated.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.CONFIRMED
        assert updated.version == 2

    def test_correct_field(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        submission = ReviewSubmission(
            updates=[
                ReviewFieldUpdate(
                    field_name="provider",
                    action="correct",
                    new_value="LESCO",
                    reason="Wrong provider detected",
                )
            ],
            version=review.version,
        )
        updated = apply_review_updates(review, submission)

        rf = updated.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.CORRECTED
        assert rf.current_value == "LESCO"
        assert rf.correction_occurred is True
        assert rf.original_extracted_value == "FESCO"  # Preserved immutably
        assert len(updated.corrections_history) == 1

    def test_mark_field_missing(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        submission = ReviewSubmission(
            updates=[ReviewFieldUpdate(field_name="provider", action="mark_missing")],
            version=review.version,
        )
        updated = apply_review_updates(review, submission)

        rf = updated.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.MISSING
        assert rf.current_value is None

    def test_mark_field_invalid(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        submission = ReviewSubmission(
            updates=[
                ReviewFieldUpdate(
                    field_name="provider",
                    action="mark_invalid",
                    reason="Clearly wrong value",
                )
            ],
            version=review.version,
        )
        updated = apply_review_updates(review, submission)

        rf = updated.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.INVALID

    def test_version_conflict_rejected(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        submission = ReviewSubmission(
            updates=[ReviewFieldUpdate(field_name="provider", action="confirm")],
            version=999,
        )
        with pytest.raises(ReviewVersionConflictError):
            apply_review_updates(review, submission)

    def test_nonexistent_field_rejected(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        submission = ReviewSubmission(
            updates=[ReviewFieldUpdate(field_name="nonexistent_field", action="confirm")],
            version=review.version,
        )
        with pytest.raises(ReviewFieldNotFoundError):
            apply_review_updates(review, submission)

    def test_batch_updates(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        submission = ReviewSubmission(
            updates=[
                ReviewFieldUpdate(field_name="provider", action="confirm"),
                ReviewFieldUpdate(
                    field_name="reference_number",
                    action="correct",
                    new_value="99999999999999",
                    reason="Typo fix",
                ),
            ],
            version=review.version,
        )
        updated = apply_review_updates(review, submission)

        assert updated.review_fields["provider"].review_state == ReviewFieldState.CONFIRMED
        assert updated.review_fields["reference_number"].review_state == ReviewFieldState.CORRECTED
        assert updated.review_fields["reference_number"].current_value == "99999999999999"

    def test_original_extraction_preserved_after_correction(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        # Correct a field
        submission = ReviewSubmission(
            updates=[
                ReviewFieldUpdate(
                    field_name="meter_readings.units_billed",
                    action="correct",
                    new_value="430",
                    reason="Misread",
                )
            ],
            version=review.version,
        )
        updated = apply_review_updates(review, submission)

        rf = updated.review_fields["meter_readings.units_billed"]
        assert rf.original_extracted_value == "428"
        assert rf.current_value == "430"
        assert rf.correction_occurred is True


# ─── Test: Review Reset ───

class TestReviewReset:
    def test_reset_reverts_to_extraction(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        # Confirm some fields
        submission = ReviewSubmission(
            updates=[ReviewFieldUpdate(field_name="provider", action="confirm")],
            version=review.version,
        )
        apply_review_updates(review, submission)

        # Reset
        reset = reset_review(review)

        # Provider should be back to NOT_REVIEWED
        rf = reset.review_fields["provider"]
        assert rf.review_state == ReviewFieldState.NOT_REVIEWED
        assert rf.correction_occurred is False
        assert reset.version == 3  # +1 from update, +1 from reset


# ─── Test: Review Completeness / Readiness ───

class TestReviewCompleteness:
    def test_all_confirmed_ready(self):
        review = _make_review_with_all_confirmed()
        readiness = assess_audit_readiness(review)

        assert readiness.meter_reconciliation.is_ready is True
        assert readiness.consumption_reconciliation.is_ready is True
        assert readiness.bill_arithmetic.is_ready is True
        assert len(readiness.blocking_issues) == 0

    def test_missing_meter_field_not_ready(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        # Confirm all fields except meter_readings.previous_reading
        updates = [
            ReviewFieldUpdate(field_name=f.field_name, action="confirm")
            for f in response.fields
            if f.field_name != "meter_readings.previous_reading"
        ]
        updates.append(
            ReviewFieldUpdate(field_name="meter_readings.previous_reading", action="mark_missing")
        )
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        readiness = assess_audit_readiness(review)
        assert readiness.meter_reconciliation.is_ready is False
        assert "meter_readings.previous_reading" in readiness.meter_reconciliation.missing_required

    def test_invalid_field_blocks_audit(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        updates = [
            ReviewFieldUpdate(field_name=f.field_name, action="confirm")
            for f in response.fields
            if f.field_name != "amounts.amount_payable"
        ]
        updates.append(
            ReviewFieldUpdate(
                field_name="amounts.amount_payable",
                action="mark_invalid",
                reason="Cannot read amount",
            )
        )
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        readiness = assess_audit_readiness(review)
        assert len(readiness.blocking_issues) == 1
        assert readiness.bill_arithmetic.is_ready is False

    def test_unconfirmed_field_not_ready(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        # Only confirm some fields (leave meter readings unconfirmed)
        updates = [
            ReviewFieldUpdate(field_name=f.field_name, action="confirm")
            for f in response.fields
            if not f.field_name.startswith("meter_readings.")
        ]
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        readiness = assess_audit_readiness(review)
        assert readiness.meter_reconciliation.is_ready is False
        assert readiness.consumption_reconciliation.is_ready is False


# ─── Test: Review Confirmation ───

class TestReviewConfirmation:
    def test_confirm_ready_review(self):
        review = _make_review_with_all_confirmed()
        confirmed = confirm_review(review)

        assert isinstance(confirmed, ConfirmedBillData)
        assert confirmed.upload_id == review.upload_id
        assert len(confirmed.fields_confirmed_as_extracted) > 0
        assert review.overall_status == OverallReviewStatus.CONFIRMED

    def test_cannot_confirm_unready_review(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)
        # Don't confirm any fields

        with pytest.raises(ReviewNotConfirmableError):
            confirm_review(review)

    def test_confirmed_data_includes_corrections(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        # Correct one field, confirm the rest
        updates = [
            ReviewFieldUpdate(field_name=f.field_name, action="confirm")
            for f in response.fields
            if f.field_name != "provider"
        ]
        updates.append(
            ReviewFieldUpdate(
                field_name="provider",
                action="correct",
                new_value="LESCO",
                reason="Wrong provider",
            )
        )
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        confirmed = confirm_review(review)
        assert "provider" in confirmed.fields_corrected
        assert confirmed.confirmed_fields["provider"] == "LESCO"
        assert len(confirmed.corrections_applied) == 1


# ─── Test: Audit Handoff ───

class TestAuditHandoff:
    def test_build_electricity_bill_from_confirmed(self):
        review = _make_review_with_all_confirmed()
        confirmed = confirm_review(review)
        bill = build_electricity_bill_from_confirmed(confirmed)

        assert isinstance(bill, ElectricityBill)
        assert bill.provider == "FESCO"
        assert bill.meter_readings.units_billed == Decimal("428")
        assert bill.amounts.amount_payable == Decimal("12450.00")

    def test_prepare_audit_handoff(self):
        review = _make_review_with_all_confirmed()
        confirmed = confirm_review(review)
        handoff = prepare_audit_handoff(review, confirmed)

        assert handoff["upload_id"] == review.upload_id
        assert "bill" in handoff
        assert "validation" in handoff
        assert "readiness" in handoff

    def test_missing_fields_remain_none_in_bill(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        # Mark provider missing, confirm everything else
        updates = [
            ReviewFieldUpdate(field_name=f.field_name, action="confirm")
            for f in response.fields
            if f.field_name != "provider"
        ]
        updates.append(
            ReviewFieldUpdate(field_name="provider", action="mark_missing")
        )
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        confirmed = confirm_review(review)
        bill = build_electricity_bill_from_confirmed(confirmed)
        assert bill.provider is None


# ─── Test: Review Persistence ───

class TestReviewStore:
    def test_save_and_load(self, tmp_path: Path):
        store = LocalReviewStore(tmp_path)
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        store.save_review(review)
        loaded = store.load_review("test-upload-001")

        assert loaded.upload_id == review.upload_id
        assert loaded.version == review.version
        assert len(loaded.review_fields) == len(review.review_fields)

    def test_load_nonexistent_raises(self, tmp_path: Path):
        store = LocalReviewStore(tmp_path)
        with pytest.raises(ReviewNotFoundError):
            store.load_review("nonexistent-upload")

    def test_review_exists(self, tmp_path: Path):
        store = LocalReviewStore(tmp_path)
        assert store.review_exists("test-upload-001") is False

        response = _make_extraction_response()
        review = create_review_from_extraction(response)
        store.save_review(review)

        assert store.review_exists("test-upload-001") is True

    def test_delete_review(self, tmp_path: Path):
        store = LocalReviewStore(tmp_path)
        response = _make_extraction_response()
        review = create_review_from_extraction(response)
        store.save_review(review)

        assert store.delete_review("test-upload-001") is True
        assert store.review_exists("test-upload-001") is False
        assert store.delete_review("test-upload-001") is False


# ─── Test: Overall Status Computation ───

class TestOverallStatusComputation:
    def test_all_confirmed_is_ready(self):
        review = _make_review_with_all_confirmed()
        assert review.overall_status == OverallReviewStatus.READY_FOR_AUDIT


# ─── Test: Review API Endpoints ───


class TestReviewApiEndpoints:
    """Integration tests for /api/v1/bills/{upload_id}/review endpoints."""

    @pytest.fixture()
    def review_api_env(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        from fastapi.testclient import TestClient
        from app.domain.upload_access import generate_upload_token, hash_upload_token
        from app.main import app
        from app.storage.base import StoredObjectMetadata
        from app.storage.local import LocalDocumentStorage

        upload_dir = tmp_path / "private_uploads"
        monkeypatch.setenv("APP_ENV", "test")
        monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "local")
        monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(upload_dir))

        upload_id = "upl_reviewtest01"
        token = generate_upload_token()
        now = datetime.now(timezone.utc)
        storage = LocalDocumentStorage(upload_dir)
        meta = StoredObjectMetadata(
            upload_id=upload_id,
            object_key=f"{upload_id}.pdf",
            display_filename="sample.pdf",
            detected_type="PDF",
            mime_type="application/pdf",
            size_bytes=20,
            uploaded_at=now,
            expires_at=now + timedelta(hours=24),
            token_hash=hash_upload_token(token),
            storage_backend="local",
        )
        storage.save_document(content=b"%PDF-1.4\n%%EOF\n", metadata=meta)

        response = _make_extraction_response(upload_id=upload_id)
        review = create_review_from_extraction(response)
        store = LocalReviewStore(upload_dir)
        store.save_review(review)

        return TestClient(app), upload_id, token, upload_dir

    def test_requires_upload_token(self, review_api_env):
        client, upload_id, _token, _dir = review_api_env
        resp = client.get(f"/api/v1/bills/{upload_id}/review")
        assert resp.status_code == 403

        resp_bad = client.get(
            f"/api/v1/bills/{upload_id}/review",
            headers={"X-Upload-Token": "wrong-token"},
        )
        assert resp_bad.status_code == 403

    def test_get_review_and_status(self, review_api_env):
        client, upload_id, token, _dir = review_api_env
        headers = {"X-Upload-Token": token}

        resp = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["upload_id"] == upload_id
        assert data["version"] == 1

        status_resp = client.get(f"/api/v1/bills/{upload_id}/review/status", headers=headers)
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["total_fields"] == len(data["review_fields"])
        assert status_data["readiness"]["overall_ready"] is False

    def test_patch_confirm_and_reset_flow(self, review_api_env):
        client, upload_id, token, _dir = review_api_env
        headers = {"X-Upload-Token": token}

        review_data = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers).json()
        field_names = list(review_data["review_fields"].keys())

        # Stale version conflict -> 409
        conflict = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=headers,
            json={"updates": [{"field_name": "provider", "action": "confirm"}], "version": 99},
        )
        assert conflict.status_code == 409

        # Cannot confirm before all fields reviewed -> 400
        not_ready = client.post(f"/api/v1/bills/{upload_id}/review/confirm", headers=headers)
        assert not_ready.status_code == 400

        # Correct one field, confirm all others
        updates = [
            {"field_name": name, "action": "confirm"}
            for name in field_names
            if name != "provider"
        ]
        updates.append(
            {
                "field_name": "provider",
                "action": "correct",
                "new_value": "LESCO",
                "reason": "Corrected by user",
            }
        )
        patch_resp = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=headers,
            json={"updates": updates, "version": 1},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["overall_status"] == "READY_FOR_AUDIT"

        # Confirm review -> 200 handoff
        confirm_resp = client.post(f"/api/v1/bills/{upload_id}/review/confirm", headers=headers)
        assert confirm_resp.status_code == 200
        handoff = confirm_resp.json()
        assert handoff["bill"]["provider"] == "LESCO"
        assert handoff["readiness"]["overall_ready"] is True

        # Reset review -> 200
        reset_resp = client.post(f"/api/v1/bills/{upload_id}/review/reset", headers=headers)
        assert reset_resp.status_code == 200
        after_reset = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers).json()
        assert after_reset["review_fields"]["provider"]["original_extracted_value"] == "FESCO"
        assert after_reset["review_fields"]["provider"]["review_state"] == "NOT_REVIEWED"

    def test_has_invalid_requires_correction(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        updates = [
            ReviewFieldUpdate(field_name="provider", action="mark_invalid", reason="Bad"),
        ]
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        assert review.overall_status == OverallReviewStatus.REQUIRES_CORRECTION

    def test_has_ambiguous_requires_confirmation(self):
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        # Confirm all except one which is ambiguous
        updates = [
            ReviewFieldUpdate(field_name=f.field_name, action="confirm")
            for f in response.fields
            if f.field_name != "provider"
        ]
        updates.append(
            ReviewFieldUpdate(field_name="provider", action="flag_ambiguous", reason="Unclear"),
        )
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        assert review.overall_status == OverallReviewStatus.REQUIRES_CONFIRMATION

    def test_mixed_missing_and_confirmed_is_ready(self):
        """Fields marked MISSING + CONFIRMED = READY_FOR_AUDIT."""
        response = _make_extraction_response()
        review = create_review_from_extraction(response)

        updates = [
            ReviewFieldUpdate(field_name=f.field_name, action="confirm")
            for f in response.fields
            if f.field_name != "amounts.fixed_charges"
        ]
        updates.append(
            ReviewFieldUpdate(field_name="amounts.fixed_charges", action="mark_missing")
        )
        submission = ReviewSubmission(updates=updates, version=review.version)
        apply_review_updates(review, submission)

        assert review.overall_status == OverallReviewStatus.READY_FOR_AUDIT


# ─── Test: Review API Endpoints ───


class TestReviewApiEndpoints:
    """Integration tests for /api/v1/bills/{upload_id}/review endpoints."""

    @pytest.fixture()
    def review_api_env(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        from fastapi.testclient import TestClient
        from app.domain.upload_access import generate_upload_token, hash_upload_token
        from app.main import app
        from app.storage.base import StoredObjectMetadata
        from app.storage.local import LocalDocumentStorage

        upload_dir = tmp_path / "private_uploads"
        monkeypatch.setenv("APP_ENV", "test")
        monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "local")
        monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(upload_dir))

        upload_id = "upl_reviewtest01"
        token = generate_upload_token()
        now = datetime.now(timezone.utc)
        storage = LocalDocumentStorage(upload_dir)
        meta = StoredObjectMetadata(
            upload_id=upload_id,
            object_key=f"{upload_id}.pdf",
            display_filename="sample.pdf",
            detected_type="PDF",
            mime_type="application/pdf",
            size_bytes=20,
            uploaded_at=now,
            expires_at=now + timedelta(hours=24),
            token_hash=hash_upload_token(token),
            storage_backend="local",
        )
        storage.save_document(content=b"%PDF-1.4\n%%EOF\n", metadata=meta)

        response = _make_extraction_response(upload_id=upload_id)
        review = create_review_from_extraction(response)
        store = LocalReviewStore(upload_dir)
        store.save_review(review)

        return TestClient(app), upload_id, token, upload_dir

    def test_requires_upload_token(self, review_api_env):
        client, upload_id, _token, _dir = review_api_env
        resp = client.get(f"/api/v1/bills/{upload_id}/review")
        assert resp.status_code == 403

        resp_bad = client.get(
            f"/api/v1/bills/{upload_id}/review",
            headers={"X-Upload-Token": "wrong-token"},
        )
        assert resp_bad.status_code == 403

    def test_get_review_and_status(self, review_api_env):
        client, upload_id, token, _dir = review_api_env
        headers = {"X-Upload-Token": token}

        resp = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["upload_id"] == upload_id
        assert data["version"] == 1

        status_resp = client.get(f"/api/v1/bills/{upload_id}/review/status", headers=headers)
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["total_fields"] == len(data["review_fields"])
        assert status_data["readiness"]["overall_ready"] is False

    def test_patch_confirm_and_reset_flow(self, review_api_env):
        client, upload_id, token, _dir = review_api_env
        headers = {"X-Upload-Token": token}

        review_data = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers).json()
        field_names = list(review_data["review_fields"].keys())

        # Stale version conflict -> 409
        conflict = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=headers,
            json={"updates": [{"field_name": "provider", "action": "confirm"}], "version": 99},
        )
        assert conflict.status_code == 409

        # Cannot confirm before all fields reviewed -> 400
        not_ready = client.post(f"/api/v1/bills/{upload_id}/review/confirm", headers=headers)
        assert not_ready.status_code == 400

        # Correct one field, confirm all others
        updates = [
            {"field_name": name, "action": "confirm"}
            for name in field_names
            if name != "provider"
        ]
        updates.append(
            {
                "field_name": "provider",
                "action": "correct",
                "new_value": "LESCO",
                "reason": "Corrected by user",
            }
        )
        patch_resp = client.patch(
            f"/api/v1/bills/{upload_id}/review/fields",
            headers=headers,
            json={"updates": updates, "version": 1},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["overall_status"] == "READY_FOR_AUDIT"

        # Confirm review -> 200 handoff
        confirm_resp = client.post(f"/api/v1/bills/{upload_id}/review/confirm", headers=headers)
        assert confirm_resp.status_code == 200
        handoff = confirm_resp.json()
        assert handoff["bill"]["provider"] == "LESCO"
        assert handoff["readiness"]["overall_ready"] is True

        # Reset review -> 200
        reset_resp = client.post(f"/api/v1/bills/{upload_id}/review/reset", headers=headers)
        assert reset_resp.status_code == 200
        after_reset = client.get(f"/api/v1/bills/{upload_id}/review", headers=headers).json()
        assert after_reset["review_fields"]["provider"]["original_extracted_value"] == "FESCO"
        assert after_reset["review_fields"]["provider"]["review_state"] == "NOT_REVIEWED"

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_consumption_endpoint_returns_auditable_result():
    response = client.post(
        "/api/v1/audits/consumption",
        json={
            "previous_reading": {"value": "12540", "status": "CONFIRMED"},
            "current_reading": {"value": "12968", "status": "CONFIRMED"},
            "meter_multiplier": {"value": "1", "status": "CONFIRMED"},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "PASS"
    assert body["units"] == "428"
    assert body["check_id"] == "meter_consumption"
    assert body["formula"] == "(current_reading - previous_reading) * meter_multiplier"


def test_consumption_endpoint_does_not_calculate_unconfirmed_values():
    response = client.post(
        "/api/v1/audits/consumption",
        json={
            "previous_reading": {"value": "12540", "status": "CONFIRMED"},
            "current_reading": {"value": "12968", "status": "NEEDS_CONFIRMATION"},
            "meter_multiplier": {"value": "1", "status": "CONFIRMED"},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "NEEDS_USER_CONFIRMATION"
    assert body["units"] is None


def test_consumption_endpoint_rejects_malformed_payload():
    response = client.post("/api/v1/audits/consumption", json={"current_reading": "not-a-number"})

    assert response.status_code == 422


def _valid_bill_payload() -> dict:
    return {
        "provider": "EXAMPLE_DISCO",
        "reference_number": "00045123001",
        "consumer_name": "Redacted Consumer",
        "meter_number": "00987654",
        "billing_period": {
            "billing_month": "OCT-2026",
            "start_date": "2026-09-01",
            "end_date": "2026-10-01",
            "billing_days": 30,
            "issue_date": "2026-10-03",
            "due_date": "2026-10-18",
        },
        "meter_readings": {
            "previous_reading": "12540",
            "current_reading": "12968",
            "meter_multiplier": "1",
            "units_billed": "428",
        },
        "amounts": {
            "amount_payable": "12450.00",
            "arrears": "0.00",
            "adjustments": "0.00",
            "taxes": "1200.00",
            "fixed_charges": "200.00",
        },
    }


def test_validate_bill_endpoint_accepts_valid_bill():
    response = client.post("/api/v1/bills/validate", json=_valid_bill_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "VALID"
    assert body["errors"] == []
    assert body["warnings"] == []
    assert body["fields_requiring_confirmation"] == []
    assert body["normalized_bill"]["reference_number"] == "00045123001"
    assert body["normalized_bill"]["billing_period"]["billing_month"] == "2026-10"
    assert body["summary"]["ready_for_audit"] is True


def test_validate_bill_endpoint_returns_structured_errors_for_invalid_bill():
    payload = _valid_bill_payload()
    payload["meter_readings"]["units_billed"] = "999"
    payload["meter_readings"]["meter_multiplier"] = "0"

    response = client.post("/api/v1/bills/validate", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "INVALID"
    assert body["summary"]["ready_for_audit"] is False
    codes = {err["code"] for err in body["errors"]}
    assert "INVALID_METER_MULTIPLIER" in codes


def test_validate_bill_endpoint_flags_low_confidence_fields():
    payload = _valid_bill_payload()
    payload["raw_extracted_fields"] = {
        "meter_readings.current_reading": {
            "value": "12968",
            "raw_value": "12968",
            "confidence": 0.48,
            "evidence": "Low-contrast scan region",
        }
    }

    response = client.post("/api/v1/bills/validate", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "REQUIRES_USER_CONFIRMATION"
    assert len(body["fields_requiring_confirmation"]) == 1
    assert body["fields_requiring_confirmation"][0]["field"] == "meter_readings.current_reading"


def test_validate_bill_endpoint_accepts_extraction_result_payload():
    response = client.post(
        "/api/v1/bills/validate",
        json={
            "extractor_version": "future-pipeline-contract",
            "bill": _valid_bill_payload(),
            "fields": {},
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "VALID"


def test_validate_bill_endpoint_rejects_integer_reference_number_and_bad_confidence():
    bad_ref = _valid_bill_payload()
    bad_ref["reference_number"] = 45123001
    assert client.post("/api/v1/bills/validate", json=bad_ref).status_code == 422

    bad_conf = _valid_bill_payload()
    bad_conf["raw_extracted_fields"] = {
        "provider": {"value": "EXAMPLE_DISCO", "confidence": 1.5}
    }
    assert client.post("/api/v1/bills/validate", json=bad_conf).status_code == 422


def _reconcilable_bill_payload() -> dict:
    payload = _valid_bill_payload()
    payload["amounts"] = {
        "energy_charges": "11050.00",
        "fixed_charges": "200.00",
        "taxes": "1200.00",
        "arrears": "0.00",
        "adjustments": "0.00",
        "amount_payable": "12450.00",
        "currency": "PKR",
    }
    return payload


def test_reconcile_endpoint_returns_clean_reconciliation():
    response = client.post("/api/v1/audits/reconcile", json=_reconcilable_bill_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "RECONCILED"
    assert body["meter_reconciliation"]["status"] == "MATCH"
    assert body["consumption_reconciliation"]["status"] == "MATCH"
    assert body["consumption_reconciliation"]["expected_value"] == "428"
    assert body["bill_arithmetic_reconciliation"]["status"] == "MATCH"
    assert body["bill_arithmetic_reconciliation"]["expected_value"] == "12450.00"
    assert body["findings"] == []


def test_reconcile_endpoint_accepts_audit_input_from_validate_endpoint():
    val_resp = client.post("/api/v1/bills/validate", json=_reconcilable_bill_payload())
    assert val_resp.status_code == 200
    audit_input = val_resp.json()["audit_input"]

    rec_resp = client.post("/api/v1/audits/reconcile", json=audit_input)
    assert rec_resp.status_code == 200
    assert rec_resp.json()["overall_status"] == "RECONCILED"


def test_reconcile_endpoint_detects_discrepancies_and_incomplete_bills():
    mismatch_payload = _reconcilable_bill_payload()
    mismatch_payload["meter_readings"]["units_billed"] = "500"

    mismatch_resp = client.post("/api/v1/audits/reconcile", json=mismatch_payload)
    assert mismatch_resp.status_code == 200
    mismatch_body = mismatch_resp.json()
    assert mismatch_body["overall_status"] == "DISCREPANCY_FOUND"
    assert mismatch_body["consumption_reconciliation"]["difference"] == "72"

    incomplete_payload = _reconcilable_bill_payload()
    incomplete_payload["amounts"]["energy_charges"] = None
    incomplete_resp = client.post("/api/v1/audits/reconcile", json=incomplete_payload)
    assert incomplete_resp.status_code == 200
    assert incomplete_resp.json()["overall_status"] == "INCOMPLETE"

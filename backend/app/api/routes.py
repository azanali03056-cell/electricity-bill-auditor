"""Versioned API routes."""

from fastapi import APIRouter

from app.domain.bill_schemas import (
    AuditInput,
    BillValidationResponse,
    ElectricityBill,
    ExtractionResult,
)
from app.domain.bill_validation import validate_bill, validate_extraction_result
from app.domain.consumption import calculate_consumption
from app.domain.reconciliation import (
    BillReconciliationResponse,
    ReconciliationRequest,
    reconcile_bill,
)
from app.domain.schemas import ConsumptionRequest, ConsumptionResult

router = APIRouter(prefix="/api/v1", tags=["audits"])


@router.post("/audits/consumption", response_model=ConsumptionResult)
def audit_consumption(payload: ConsumptionRequest) -> ConsumptionResult:
    """Calculate meter consumption from explicitly confirmed values."""
    return calculate_consumption(payload)


@router.post("/audits/reconcile", response_model=BillReconciliationResponse)
def audit_reconcile(
    payload: AuditInput | ElectricityBill | ReconciliationRequest,
) -> BillReconciliationResponse:
    """Run deterministic meter, consumption, and bill-arithmetic reconciliation."""
    return reconcile_bill(payload)


@router.post("/bills/validate", response_model=BillValidationResponse, tags=["bills"])
def validate_bill_endpoint(
    payload: ElectricityBill | ExtractionResult,
) -> BillValidationResponse:
    """Validate and normalize structured bill data or an extraction result."""
    if isinstance(payload, ExtractionResult):
        return validate_extraction_result(payload)
    return validate_bill(payload)

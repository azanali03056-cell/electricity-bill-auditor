"""Pydantic schemas for ground-truth fixtures, evaluation results, and metrics."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.bill_schemas import ElectricityBill, ValidationStatus, _validate_finite_decimal
from app.domain.reconciliation import (
    DiscrepancyCategory,
    OverallAuditStatus,
    ReconciliationStatus,
)


class ExpectedValidation(BaseModel):
    """Independently verified schema/validation expectations for a fixture."""

    model_config = ConfigDict(extra="forbid")

    status: ValidationStatus
    error_codes: list[str] = Field(default_factory=list)
    warning_codes: list[str] = Field(default_factory=list)
    missing_required_fields: list[str] = Field(default_factory=list)
    confirmation_fields: list[str] = Field(default_factory=list)


class ExpectedReconciliation(BaseModel):
    """Independently calculated ground-truth reconciliation expectations."""

    model_config = ConfigDict(extra="forbid")

    overall_status: OverallAuditStatus
    meter_status: ReconciliationStatus
    consumption_status: ReconciliationStatus
    bill_arithmetic_status: ReconciliationStatus
    calculated_consumption: Decimal | None = None
    consumption_discrepancy: Decimal | None = None
    expected_bill_total: Decimal | None = None
    bill_total_discrepancy: Decimal | None = None
    discrepancy_categories: list[DiscrepancyCategory] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    unverifiable_items: list[str] = Field(default_factory=list)
    has_verified_discrepancy: bool

    @field_validator(
        "calculated_consumption",
        "consumption_discrepancy",
        "expected_bill_total",
        "bill_total_discrepancy",
        mode="before",
    )
    @classmethod
    def check_finite_decimals(cls, value: Any) -> Decimal | None:
        return _validate_finite_decimal(value)


class BillFixture(BaseModel):
    """Annotated synthetic or anonymized bill fixture with ground-truth labels."""

    model_config = ConfigDict(extra="forbid")

    fixture_id: str
    category: str
    scenario_description: str
    is_synthetic: bool = True
    verification_methodology: str
    rounding_tolerance: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    input_bill: ElectricityBill
    expected_validation: ExpectedValidation
    expected_reconciliation: ExpectedReconciliation

    @field_validator("rounding_tolerance", mode="before")
    @classmethod
    def check_rounding_tolerance(cls, value: Any) -> Decimal:
        parsed = _validate_finite_decimal(value)
        return Decimal("0.00") if parsed is None else parsed


class FixtureComparisonMismatch(BaseModel):
    """Specific discrepancy between expected ground truth and engine output."""

    model_config = ConfigDict(extra="forbid")

    check_name: str
    expected: Any
    actual: Any


class FixtureEvaluationResult(BaseModel):
    """Evaluation outcome for a single fixture."""

    model_config = ConfigDict(extra="forbid")

    fixture_id: str
    category: str
    fixture_path: str
    scenario_description: str
    evaluated_successfully: bool
    passed: bool
    expected_overall_status: OverallAuditStatus
    actual_overall_status: OverallAuditStatus | None = None
    expected_validation_status: ValidationStatus
    actual_validation_status: ValidationStatus | None = None
    expected_has_discrepancy: bool
    actual_has_discrepancy: bool | None = None
    mismatches: list[FixtureComparisonMismatch] = Field(default_factory=list)
    error_message: str | None = None


class MetricValue(BaseModel):
    """Transparent accuracy metric showing exact numerator, denominator, and notes."""

    model_config = ConfigDict(extra="forbid")

    numerator: int
    denominator: int
    value: float | None = None
    applicable: bool = True
    note: str | None = None


class EvaluationMetrics(BaseModel):
    """Measured evaluation metrics across the fixture dataset."""

    model_config = ConfigDict(extra="forbid")

    total_fixtures: int
    successfully_evaluated: int
    passed_fixtures: int
    test_failures: int
    consumption_calculation_accuracy: MetricValue
    consumption_discrepancy_detection_accuracy: MetricValue
    arithmetic_reconciliation_accuracy: MetricValue
    classification_accuracy: MetricValue
    overall_status_accuracy: MetricValue
    validation_status_accuracy: MetricValue
    incomplete_data_handling_accuracy: MetricValue
    unsupported_calculation_handling_accuracy: MetricValue
    true_positive_count: int
    false_positive_count: int
    false_negative_count: int
    true_negative_count: int
    precision: float | None = None
    recall: float | None = None
    f1_score: float | None = None
    discrepancy_metrics_note: str


class EvaluationReport(BaseModel):
    """Complete reproducible evaluation report (JSON & Markdown source)."""

    model_config = ConfigDict(extra="forbid")

    evaluation_date: str
    git_commit: str | None = None
    dataset_type: str
    dataset_scope: str
    dataset_size: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    metrics: EvaluationMetrics
    results: list[FixtureEvaluationResult] = Field(default_factory=list)
    failing_cases: list[FixtureEvaluationResult] = Field(default_factory=list)
    known_limitations: list[str] = Field(default_factory=list)
    synthetic_vs_real_world_disclaimer: str

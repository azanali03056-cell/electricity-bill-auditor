"""Deterministic fixture evaluation framework for the Electricity Bill Auditor."""

from app.evaluation.reporting import format_markdown_report, write_evaluation_reports
from app.evaluation.runner import evaluate_fixture, load_fixtures, run_evaluation
from app.evaluation.schemas import (
    BillFixture,
    EvaluationMetrics,
    EvaluationReport,
    ExpectedReconciliation,
    ExpectedValidation,
    FixtureEvaluationResult,
)

__all__ = [
    "BillFixture",
    "EvaluationMetrics",
    "EvaluationReport",
    "ExpectedReconciliation",
    "ExpectedValidation",
    "FixtureEvaluationResult",
    "evaluate_fixture",
    "format_markdown_report",
    "load_fixtures",
    "run_evaluation",
    "write_evaluation_reports",
]

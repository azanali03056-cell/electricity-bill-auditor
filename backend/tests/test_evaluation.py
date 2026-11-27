"""Regression and evaluation tests for the deterministic fixture evaluation suite."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.domain.reconciliation import OverallAuditStatus, ReconciliationStatus
from app.evaluation.runner import (
    DEFAULT_FIXTURES_DIR,
    evaluate_fixture,
    load_fixtures,
    run_evaluation,
)
from app.evaluation.reporting import format_markdown_report, write_evaluation_reports
from app.evaluation.schemas import (
    BillFixture,
    EvaluationReport,
)


FIXTURES_DIR = DEFAULT_FIXTURES_DIR


@pytest.fixture(scope="module")
def all_fixtures() -> list[tuple[Path, BillFixture]]:
    return load_fixtures(FIXTURES_DIR)


@pytest.fixture(scope="module")
def evaluation_report() -> EvaluationReport:
    return run_evaluation(FIXTURES_DIR)


class TestFixtureLoading:
    """Ensure every fixture can be loaded and has complete expected labels."""

    def test_fixtures_directory_exists(self):
        assert FIXTURES_DIR.exists(), f"Fixtures directory missing: {FIXTURES_DIR}"

    def test_at_least_one_fixture_per_category(self, all_fixtures):
        categories = {fix.category for _, fix in all_fixtures}
        expected_categories = {
            "valid_bill",
            "consumption_mismatch",
            "arithmetic_mismatch",
            "incomplete_bill",
            "invalid_bill",
            "edge_cases",
        }
        assert expected_categories.issubset(categories), (
            f"Missing categories: {expected_categories - categories}"
        )

    def test_every_fixture_has_unique_id(self, all_fixtures):
        ids = [fix.fixture_id for _, fix in all_fixtures]
        assert len(ids) == len(set(ids)), f"Duplicate fixture IDs: {[i for i in ids if ids.count(i) > 1]}"

    def test_every_fixture_has_expected_validation_and_reconciliation(self, all_fixtures):
        for path, fix in all_fixtures:
            assert fix.expected_validation is not None, f"{fix.fixture_id}: missing expected_validation"
            assert fix.expected_reconciliation is not None, f"{fix.fixture_id}: missing expected_reconciliation"
            assert fix.verification_methodology, f"{fix.fixture_id}: empty verification_methodology"

    def test_every_fixture_is_marked_synthetic(self, all_fixtures):
        for _, fix in all_fixtures:
            assert fix.is_synthetic is True, f"{fix.fixture_id}: not marked synthetic"


class TestFixtureEvaluation:
    """Every fixture must produce exactly the expected ground-truth results."""

    def test_all_fixtures_pass_evaluation(self, evaluation_report):
        failing = [
            f"{r.fixture_id}: {[m.check_name for m in r.mismatches]}"
            for r in evaluation_report.results
            if not r.passed
        ]
        assert not failing, f"Fixtures failed evaluation: {failing}"

    def test_all_fixtures_evaluated_successfully(self, evaluation_report):
        errors = [
            f"{r.fixture_id}: {r.error_message}"
            for r in evaluation_report.results
            if not r.evaluated_successfully
        ]
        assert not errors, f"Fixtures errored during evaluation: {errors}"

    def test_zero_false_positives(self, evaluation_report):
        assert evaluation_report.metrics.false_positive_count == 0, (
            "False positives detected: engine claimed discrepancy where none expected."
        )

    def test_zero_false_negatives(self, evaluation_report):
        assert evaluation_report.metrics.false_negative_count == 0, (
            "False negatives detected: engine missed expected discrepancy."
        )


class TestIncompleteDataHandling:
    """Incomplete bills must never be classified as fully verified."""

    @pytest.mark.parametrize(
        "fixture_id",
        ["INC-001", "INC-002", "INC-003"],
    )
    def test_incomplete_bill_not_classified_as_reconciled(
        self, all_fixtures, fixture_id
    ):
        fixture = next(fix for _, fix in all_fixtures if fix.fixture_id == fixture_id)
        result, _ = evaluate_fixture(fixture)
        assert result.actual_overall_status not in {
            OverallAuditStatus.RECONCILED,
            OverallAuditStatus.RECONCILED_WITH_LIMITATIONS,
        }, f"{fixture_id} should not be RECONCILED when data is incomplete"

    def test_rollover_unsupported_not_reconciled(self, all_fixtures):
        fixture = next(fix for _, fix in all_fixtures if fix.fixture_id == "EDGE-002")
        result, _ = evaluate_fixture(fixture)
        assert result.actual_overall_status == OverallAuditStatus.INCOMPLETE

    def test_low_confidence_not_reconciled_without_confirmation(self, all_fixtures):
        fixture = next(fix for _, fix in all_fixtures if fix.fixture_id == "EDGE-003")
        result, _ = evaluate_fixture(fixture)
        assert result.actual_overall_status == OverallAuditStatus.NEEDS_CONFIRMATION


class TestDiscrepancyConsistency:
    """Discrepancies are traceable and never silently ignored."""

    @pytest.mark.parametrize(
        "fixture_id",
        ["CONS-001", "CONS-002", "ARITH-001", "ARITH-002", "INV-001"],
    )
    def test_expected_discrepancy_detected(self, all_fixtures, fixture_id):
        fixture = next(fix for _, fix in all_fixtures if fix.fixture_id == fixture_id)
        result, _ = evaluate_fixture(fixture)
        assert result.actual_has_discrepancy is True, (
            f"{fixture_id} expected DISCREPANCY_FOUND but got {result.actual_overall_status}"
        )

    @pytest.mark.parametrize(
        "fixture_id",
        ["VAL-001", "VAL-002", "VAL-003", "EDGE-001"],
    )
    def test_valid_bill_has_no_discrepancy(self, all_fixtures, fixture_id):
        fixture = next(fix for _, fix in all_fixtures if fix.fixture_id == fixture_id)
        result, _ = evaluate_fixture(fixture)
        assert result.actual_has_discrepancy is False, (
            f"{fixture_id} should not report discrepancy"
        )


class TestUnsupportedCalculations:
    """Unsupported cases must not produce invented calculations."""

    def test_rollover_produces_no_fabricated_consumption(self, all_fixtures):
        fixture = next(fix for _, fix in all_fixtures if fix.fixture_id == "EDGE-002")
        result, flags = evaluate_fixture(fixture)
        assert result.passed, f"EDGE-002 fixture mismatch: {[m.check_name for m in result.mismatches]}"
        assert flags["unsupported_correct"]

    def test_net_metering_flagged_as_unsupported_scope(self, all_fixtures):
        fixture = next(fix for _, fix in all_fixtures if fix.fixture_id == "EDGE-004")
        result, flags = evaluate_fixture(fixture)
        assert result.passed, f"EDGE-004 fixture mismatch: {[m.check_name for m in result.mismatches]}"
        assert flags["unsupported_correct"]


class TestReportGeneration:
    """Reports are generated and contain required metadata."""

    def test_markdown_report_contains_disclaimer(self, evaluation_report):
        md = format_markdown_report(evaluation_report)
        assert "synthetic" in md.lower()
        assert "real-world" in md.lower() or "real customer" in md.lower()

    def test_json_and_markdown_reports_can_be_written(
        self, evaluation_report, tmp_path
    ):
        json_path, md_path = write_evaluation_reports(
            evaluation_report,
            json_path=tmp_path / "report.json",
            markdown_path=tmp_path / "report.md",
        )
        assert json_path.exists()
        assert md_path.exists()
        assert json_path.stat().st_size > 100
        assert md_path.stat().st_size > 100

    def test_report_has_valid_evaluation_date(self, evaluation_report):
        dt = datetime.fromisoformat(
            evaluation_report.evaluation_date.replace("Z", "+00:00")
        )
        assert dt.year >= 2026

    def test_category_counts_match_fixture_count(self, evaluation_report):
        total_from_categories = sum(evaluation_report.category_counts.values())
        assert total_from_categories == evaluation_report.dataset_size

    def test_metrics_counts_are_consistent(self, evaluation_report):
        m = evaluation_report.metrics
        assert m.passed_fixtures + m.test_failures == m.total_fixtures
        assert m.successfully_evaluated <= m.total_fixtures
        assert m.true_positive_count + m.false_positive_count + m.false_negative_count + m.true_negative_count == m.successfully_evaluated

"""Reusable evaluation runner that tests validation and reconciliation against ground truth."""

from __future__ import annotations

import argparse
import subprocess
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Callable

from app.domain.bill_validation import validate_bill
from app.domain.reconciliation import (
    BillReconciliationResponse,
    DiscrepancyCategory,
    OverallAuditStatus,
    ReconciliationRequest,
    ReconciliationStatus,
    reconcile_bill,
)
from app.evaluation.reporting import write_evaluation_reports
from app.evaluation.schemas import (
    BillFixture,
    EvaluationMetrics,
    EvaluationReport,
    FixtureComparisonMismatch,
    FixtureEvaluationResult,
    MetricValue,
)

DEFAULT_FIXTURES_DIR = (
    Path(__file__).resolve().parents[2] / "tests" / "fixtures"
)
DEFAULT_REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports"
MIN_CLASSIFICATION_SAMPLE_FOR_PRF = 3


def _detect_git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).resolve().parents[3],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        commit = completed.stdout.strip()
        return commit or None
    except Exception:
        return None


def load_fixtures(fixtures_dir: Path | None = None) -> list[tuple[Path, BillFixture]]:
    """Load and schema-validate all JSON fixtures deterministically sorted by path."""
    root = fixtures_dir or DEFAULT_FIXTURES_DIR
    if not root.exists():
        raise FileNotFoundError(f"Fixtures directory does not exist: {root}")

    loaded: list[tuple[Path, BillFixture]] = []
    for path in sorted(root.rglob("*.json")):
        raw = path.read_text(encoding="utf-8")
        fixture = BillFixture.model_validate_json(raw)
        loaded.append((path, fixture))

    if not loaded:
        raise ValueError(f"No JSON fixtures found under {root}")
    return loaded


def _make_metric(
    numerator: int,
    denominator: int,
    note: str | None = None,
) -> MetricValue:
    if denominator == 0:
        return MetricValue(
            numerator=0,
            denominator=0,
            value=None,
            applicable=False,
            note=note or "No applicable examples in dataset.",
        )
    return MetricValue(
        numerator=numerator,
        denominator=denominator,
        value=round(numerator / denominator, 4),
        applicable=True,
        note=note,
    )


def _compare_decimal(expected: Decimal | None, actual: Decimal | str | None) -> bool:
    if expected is None and actual is None:
        return True
    if expected is None or actual is None:
        return False
    actual_dec = actual if isinstance(actual, Decimal) else Decimal(str(actual))
    return expected == actual_dec


def evaluate_fixture(
    fixture: BillFixture,
    fixture_path: str = "<in-memory>",
    reconcile_fn: Callable[[ReconciliationRequest], BillReconciliationResponse] = reconcile_bill,
) -> tuple[FixtureEvaluationResult, dict[str, bool]]:
    """Run validation + reconciliation on a single fixture and compare against ground truth."""
    mismatches: list[FixtureComparisonMismatch] = []
    checks_flags = {
        "consumption_calc_applicable": fixture.expected_reconciliation.calculated_consumption is not None,
        "consumption_calc_correct": False,
        "consumption_disc_correct": False,
        "arithmetic_correct": False,
        "classification_correct": False,
        "overall_status_correct": False,
        "validation_status_correct": False,
        "incomplete_applicable": fixture.expected_reconciliation.overall_status
        in {OverallAuditStatus.INCOMPLETE, OverallAuditStatus.NEEDS_CONFIRMATION},
        "incomplete_correct": False,
        "unsupported_applicable": DiscrepancyCategory.UNSUPPORTED_CALCULATION
        in fixture.expected_reconciliation.discrepancy_categories,
        "unsupported_correct": False,
    }

    try:
        val_res = validate_bill(fixture.input_bill)
        rec_res = reconcile_fn(
            ReconciliationRequest(
                bill=fixture.input_bill,
                rounding_tolerance=fixture.rounding_tolerance,
            )
        )
    except Exception as exc:
        return (
            FixtureEvaluationResult(
                fixture_id=fixture.fixture_id,
                category=fixture.category,
                fixture_path=fixture_path,
                scenario_description=fixture.scenario_description,
                evaluated_successfully=False,
                passed=False,
                expected_overall_status=fixture.expected_reconciliation.overall_status,
                expected_validation_status=fixture.expected_validation.status,
                expected_has_discrepancy=fixture.expected_reconciliation.has_verified_discrepancy,
                error_message=str(exc),
            ),
            checks_flags,
        )

    exp_val = fixture.expected_validation
    exp_rec = fixture.expected_reconciliation

    # 1. Validation checks
    checks_flags["validation_status_correct"] = val_res.status == exp_val.status
    if val_res.status != exp_val.status:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="validation.status",
                expected=exp_val.status.value,
                actual=val_res.status.value,
            )
        )

    actual_err_codes = {err.code for err in val_res.errors}
    expected_err_codes = set(exp_val.error_codes)
    if expected_err_codes != actual_err_codes:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="validation.error_codes",
                expected=sorted(expected_err_codes),
                actual=sorted(actual_err_codes),
            )
        )

    actual_warn_codes = {w.code for w in val_res.warnings}
    expected_warn_codes = set(exp_val.warning_codes)
    if expected_warn_codes != actual_warn_codes:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="validation.warning_codes",
                expected=sorted(expected_warn_codes),
                actual=sorted(actual_warn_codes),
            )
        )

    actual_missing_req = set(val_res.summary.missing_required_fields)
    expected_missing_req = set(exp_val.missing_required_fields)
    if expected_missing_req != actual_missing_req:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="validation.missing_required_fields",
                expected=sorted(expected_missing_req),
                actual=sorted(actual_missing_req),
            )
        )

    actual_conf_fields = {item.field for item in val_res.fields_requiring_confirmation}
    expected_conf_fields = set(exp_val.confirmation_fields)
    if expected_conf_fields != actual_conf_fields:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="validation.confirmation_fields",
                expected=sorted(expected_conf_fields),
                actual=sorted(actual_conf_fields),
            )
        )

    # 2. Reconciliation status checks
    checks_flags["overall_status_correct"] = rec_res.overall_status == exp_rec.overall_status
    if rec_res.overall_status != exp_rec.overall_status:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.overall_status",
                expected=exp_rec.overall_status.value,
                actual=rec_res.overall_status.value,
            )
        )

    if rec_res.meter_reconciliation.status != exp_rec.meter_status:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.meter_status",
                expected=exp_rec.meter_status.value,
                actual=rec_res.meter_reconciliation.status.value,
            )
        )

    cons_status_match = rec_res.consumption_reconciliation.status == exp_rec.consumption_status
    if not cons_status_match:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.consumption_status",
                expected=exp_rec.consumption_status.value,
                actual=rec_res.consumption_reconciliation.status.value,
            )
        )

    arith_status_match = (
        rec_res.bill_arithmetic_reconciliation.status == exp_rec.bill_arithmetic_status
    )
    if not arith_status_match:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.bill_arithmetic_status",
                expected=exp_rec.bill_arithmetic_status.value,
                actual=rec_res.bill_arithmetic_reconciliation.status.value,
            )
        )

    # 3. Numeric ground truth checks
    calc_cons_ok = _compare_decimal(
        exp_rec.calculated_consumption,
        rec_res.consumption_reconciliation.expected_value,
    )
    if checks_flags["consumption_calc_applicable"]:
        checks_flags["consumption_calc_correct"] = calc_cons_ok
    if not calc_cons_ok:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.calculated_consumption",
                expected=str(exp_rec.calculated_consumption),
                actual=str(rec_res.consumption_reconciliation.expected_value),
            )
        )

    cons_diff_ok = _compare_decimal(
        exp_rec.consumption_discrepancy,
        rec_res.consumption_reconciliation.difference,
    )
    if not cons_diff_ok:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.consumption_discrepancy",
                expected=str(exp_rec.consumption_discrepancy),
                actual=str(rec_res.consumption_reconciliation.difference),
            )
        )
    checks_flags["consumption_disc_correct"] = cons_status_match and cons_diff_ok

    bill_total_ok = _compare_decimal(
        exp_rec.expected_bill_total,
        rec_res.bill_arithmetic_reconciliation.expected_value,
    )
    if not bill_total_ok:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.expected_bill_total",
                expected=str(exp_rec.expected_bill_total),
                actual=str(rec_res.bill_arithmetic_reconciliation.expected_value),
            )
        )

    bill_diff_ok = _compare_decimal(
        exp_rec.bill_total_discrepancy,
        rec_res.bill_arithmetic_reconciliation.difference,
    )
    if not bill_diff_ok:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.bill_total_discrepancy",
                expected=str(exp_rec.bill_total_discrepancy),
                actual=str(rec_res.bill_arithmetic_reconciliation.difference),
            )
        )
    checks_flags["arithmetic_correct"] = arith_status_match and bill_total_ok and bill_diff_ok

    # 4. Discrepancy classification & missing/unverifiable checks
    actual_categories = {f.category for f in rec_res.findings}
    expected_categories = set(exp_rec.discrepancy_categories)
    checks_flags["classification_correct"] = actual_categories == expected_categories
    if actual_categories != expected_categories:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.discrepancy_categories",
                expected=sorted(c.value for c in expected_categories),
                actual=sorted(c.value for c in actual_categories),
            )
        )

    actual_missing_info: set[str] = set()
    for check in (
        rec_res.meter_reconciliation,
        rec_res.consumption_reconciliation,
        rec_res.bill_arithmetic_reconciliation,
    ):
        actual_missing_info.update(check.missing_information)
    expected_missing_info = set(exp_rec.missing_information)
    if expected_missing_info != actual_missing_info:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.missing_information",
                expected=sorted(expected_missing_info),
                actual=sorted(actual_missing_info),
            )
        )

    actual_unverifiable = set(rec_res.summary.unverifiable_items)
    expected_unverifiable = set(exp_rec.unverifiable_items)
    if expected_unverifiable != actual_unverifiable:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.unverifiable_items",
                expected=sorted(expected_unverifiable),
                actual=sorted(actual_unverifiable),
            )
        )

    actual_has_discrepancy = rec_res.overall_status == OverallAuditStatus.DISCREPANCY_FOUND
    if actual_has_discrepancy != exp_rec.has_verified_discrepancy:
        mismatches.append(
            FixtureComparisonMismatch(
                check_name="reconciliation.has_verified_discrepancy",
                expected=exp_rec.has_verified_discrepancy,
                actual=actual_has_discrepancy,
            )
        )

    if checks_flags["incomplete_applicable"]:
        checks_flags["incomplete_correct"] = (
            rec_res.overall_status == exp_rec.overall_status
            and rec_res.overall_status
            not in {OverallAuditStatus.RECONCILED, OverallAuditStatus.RECONCILED_WITH_LIMITATIONS}
            and expected_missing_info == actual_missing_info
        )

    if checks_flags["unsupported_applicable"]:
        checks_flags["unsupported_correct"] = (
            DiscrepancyCategory.UNSUPPORTED_CALCULATION in actual_categories
            and rec_res.overall_status == exp_rec.overall_status
            and rec_res.overall_status != OverallAuditStatus.RECONCILED
        )

    return (
        FixtureEvaluationResult(
            fixture_id=fixture.fixture_id,
            category=fixture.category,
            fixture_path=fixture_path,
            scenario_description=fixture.scenario_description,
            evaluated_successfully=True,
            passed=len(mismatches) == 0,
            expected_overall_status=exp_rec.overall_status,
            actual_overall_status=rec_res.overall_status,
            expected_validation_status=exp_val.status,
            actual_validation_status=val_res.status,
            expected_has_discrepancy=exp_rec.has_verified_discrepancy,
            actual_has_discrepancy=actual_has_discrepancy,
            mismatches=mismatches,
        ),
        checks_flags,
    )


def run_evaluation(
    fixtures_dir: Path | None = None,
    reconcile_fn: Callable[[ReconciliationRequest], BillReconciliationResponse] = reconcile_bill,
) -> EvaluationReport:
    """Execute the full deterministic fixture evaluation suite and compute metrics."""
    loaded = load_fixtures(fixtures_dir)
    category_counts: Counter[str] = Counter()
    results: list[FixtureEvaluationResult] = []
    flag_rows: list[dict[str, bool]] = []

    for path, fixture in loaded:
        category_counts[fixture.category] += 1
        rel_path = (
            str(path.relative_to(fixtures_dir or DEFAULT_FIXTURES_DIR))
            if path.is_relative_to(fixtures_dir or DEFAULT_FIXTURES_DIR)
            else str(path)
        )
        res, flags = evaluate_fixture(
            fixture,
            fixture_path=rel_path.replace("\\", "/"),
            reconcile_fn=reconcile_fn,
        )
        results.append(res)
        flag_rows.append(flags)

    total = len(results)
    evaluated_ok = sum(1 for r in results if r.evaluated_successfully)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed

    cons_calc_den = sum(1 for f in flag_rows if f["consumption_calc_applicable"])
    cons_calc_num = sum(
        1 for f in flag_rows if f["consumption_calc_applicable"] and f["consumption_calc_correct"]
    )
    cons_disc_num = sum(1 for f in flag_rows if f["consumption_disc_correct"])
    arith_num = sum(1 for f in flag_rows if f["arithmetic_correct"])
    class_num = sum(1 for f in flag_rows if f["classification_correct"])
    overall_num = sum(1 for f in flag_rows if f["overall_status_correct"])
    val_num = sum(1 for f in flag_rows if f["validation_status_correct"])

    inc_den = sum(1 for f in flag_rows if f["incomplete_applicable"])
    inc_num = sum(
        1 for f in flag_rows if f["incomplete_applicable"] and f["incomplete_correct"]
    )
    unsup_den = sum(1 for f in flag_rows if f["unsupported_applicable"])
    unsup_num = sum(
        1 for f in flag_rows if f["unsupported_applicable"] and f["unsupported_correct"]
    )

    tp = sum(
        1
        for r in results
        if r.evaluated_successfully
        and r.expected_has_discrepancy
        and r.actual_has_discrepancy is True
    )
    fp = sum(
        1
        for r in results
        if r.evaluated_successfully
        and not r.expected_has_discrepancy
        and r.actual_has_discrepancy is True
    )
    fn = sum(
        1
        for r in results
        if r.evaluated_successfully
        and r.expected_has_discrepancy
        and r.actual_has_discrepancy is False
    )
    tn = sum(
        1
        for r in results
        if r.evaluated_successfully
        and not r.expected_has_discrepancy
        and r.actual_has_discrepancy is False
    )

    if tp + fp >= MIN_CLASSIFICATION_SAMPLE_FOR_PRF and tp + fn >= MIN_CLASSIFICATION_SAMPLE_FOR_PRF:
        precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
        recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
        f1 = (
            round(2 * precision * recall / (precision + recall), 4)
            if precision is not None and recall is not None and (precision + recall) > 0
            else None
        )
        disc_note = (
            f"Computed over {evaluated_ok} synthetic fixtures (positive class = overall_status == DISCREPANCY_FOUND)."
        )
    else:
        precision = None
        recall = None
        f1 = None
        disc_note = (
            "Precision/Recall/F1 omitted because positive or predicted-positive sample count "
            f"is below minimum threshold ({MIN_CLASSIFICATION_SAMPLE_FOR_PRF})."
        )

    metrics = EvaluationMetrics(
        total_fixtures=total,
        successfully_evaluated=evaluated_ok,
        passed_fixtures=passed,
        test_failures=failed,
        consumption_calculation_accuracy=_make_metric(
            cons_calc_num,
            cons_calc_den,
            "Fixtures with independently verifiable expected consumption.",
        ),
        consumption_discrepancy_detection_accuracy=_make_metric(
            cons_disc_num, evaluated_ok
        ),
        arithmetic_reconciliation_accuracy=_make_metric(arith_num, evaluated_ok),
        classification_accuracy=_make_metric(class_num, evaluated_ok),
        overall_status_accuracy=_make_metric(overall_num, evaluated_ok),
        validation_status_accuracy=_make_metric(val_num, evaluated_ok),
        incomplete_data_handling_accuracy=_make_metric(
            inc_num,
            inc_den,
            "Fixtures expected to remain INCOMPLETE or NEEDS_CONFIRMATION.",
        ),
        unsupported_calculation_handling_accuracy=_make_metric(
            unsup_num,
            unsup_den,
            "Fixtures testing unsupported rollover or net-metering scope.",
        ),
        true_positive_count=tp,
        false_positive_count=fp,
        false_negative_count=fn,
        true_negative_count=tn,
        precision=precision,
        recall=recall,
        f1_score=f1,
        discrepancy_metrics_note=disc_note,
    )

    known_limitations = [
        "All fixtures in this dataset are synthetic and do not measure OCR/Gemini extraction accuracy or real-world utility layout coverage.",
        "No official utility tariff slabs, taxes, or fixed-charge schedules are loaded or evaluated.",
        "Meter rollover, meter replacement, and solar/net-metering export rules remain outside verified scope.",
        "Dataset size is intentionally compact for deterministic unit/regression verification and must not be cited as statistical real-world accuracy.",
    ]

    return EvaluationReport(
        evaluation_date=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        git_commit=_detect_git_commit(),
        dataset_type="Synthetic anonymized structured bill fixtures (no real customer bills or PII)",
        dataset_scope=(
            "Deterministic schema validation (Module 02) and deterministic meter, consumption, "
            "and bill-component arithmetic reconciliation (Module 03)."
        ),
        dataset_size=total,
        category_counts=dict(sorted(category_counts.items())),
        metrics=metrics,
        results=results,
        failing_cases=[r for r in results if not r.passed],
        known_limitations=known_limitations,
        synthetic_vs_real_world_disclaimer=(
            "This evaluation ran exclusively on synthetic structured fixtures. "
            "Results verify deterministic validation and arithmetic logic only and do NOT represent "
            "real-world extraction accuracy or real customer bill coverage."
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run deterministic electricity bill audit evaluation suite."
    )
    parser.add_argument("--fixtures-dir", type=Path, default=DEFAULT_FIXTURES_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    args = parser.parse_args()

    report = run_evaluation(fixtures_dir=args.fixtures_dir)
    json_path, md_path = write_evaluation_reports(
        report,
        json_path=args.output_dir / "evaluation_report.json",
        markdown_path=args.output_dir / "evaluation_report.md",
    )
    print(
        f"Evaluated {report.metrics.total_fixtures} fixtures: "
        f"{report.metrics.passed_fixtures} passed, {report.metrics.test_failures} failed."
    )
    print(f"Reports written to {json_path} and {md_path}")


if __name__ == "__main__":
    main()

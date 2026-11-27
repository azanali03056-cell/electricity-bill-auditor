"""JSON and Markdown report generation for deterministic audit evaluations."""

from __future__ import annotations

from pathlib import Path

from app.evaluation.schemas import EvaluationReport, MetricValue


def _fmt_metric(metric: MetricValue) -> str:
    if not metric.applicable or metric.value is None:
        return f"N/A ({metric.numerator}/{metric.denominator}) — {metric.note or 'not applicable'}"
    pct = metric.value * 100.0
    return f"{pct:.2f}% ({metric.numerator}/{metric.denominator})"


def _fmt_opt_float(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100.0:.2f}%"


def format_markdown_report(report: EvaluationReport) -> str:
    """Render an EvaluationReport as a clear, honest Markdown document."""
    m = report.metrics
    lines: list[str] = [
        "# Electricity Bill Auditor — Evaluation Report",
        "",
        f"- **Evaluation date:** {report.evaluation_date}",
        f"- **Git commit:** {report.git_commit or 'unavailable'}",
        f"- **Dataset type:** {report.dataset_type}",
        f"- **Dataset size:** {report.dataset_size} fixtures",
        f"- **Scope:** {report.dataset_scope}",
        "",
        "> **Important notice:** " + report.synthetic_vs_real_world_disclaimer,
        "",
        "## Pass / Fail Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Total fixtures evaluated | {m.total_fixtures} |",
        f"| Successfully evaluated | {m.successfully_evaluated} |",
        f"| Passed fixtures | {m.passed_fixtures} |",
        f"| Failed fixtures | {m.test_failures} |",
        "",
        "## Dataset Breakdown by Category",
        "",
        "| Category | Fixture Count |",
        "|---|---|",
    ]
    for category, count in sorted(report.category_counts.items()):
        lines.append(f"| `{category}` | {count} |")

    lines.extend(
        [
            "",
            "## Deterministic Accuracy & Detection Metrics",
            "",
            "| Metric | Result |",
            "|---|---|",
            f"| Consumption calculation accuracy | {_fmt_metric(m.consumption_calculation_accuracy)} |",
            f"| Consumption discrepancy detection accuracy | {_fmt_metric(m.consumption_discrepancy_detection_accuracy)} |",
            f"| Arithmetic reconciliation accuracy | {_fmt_metric(m.arithmetic_reconciliation_accuracy)} |",
            f"| Discrepancy classification accuracy | {_fmt_metric(m.classification_accuracy)} |",
            f"| Overall audit status accuracy | {_fmt_metric(m.overall_status_accuracy)} |",
            f"| Schema validation status accuracy | {_fmt_metric(m.validation_status_accuracy)} |",
            f"| Incomplete-data handling accuracy | {_fmt_metric(m.incomplete_data_handling_accuracy)} |",
            f"| Unsupported-calculation handling accuracy | {_fmt_metric(m.unsupported_calculation_handling_accuracy)} |",
            "",
            "### Discrepancy Detection Confusion Matrix",
            "",
            f"{m.discrepancy_metrics_note}",
            "",
            "| Outcome | Count |",
            "|---|---|",
            f"| True Positives (TP) | {m.true_positive_count} |",
            f"| False Positives (FP) | {m.false_positive_count} |",
            f"| False Negatives (FN) | {m.false_negative_count} |",
            f"| True Negatives (TN) | {m.true_negative_count} |",
            f"| Precision | {_fmt_opt_float(m.precision)} |",
            f"| Recall | {_fmt_opt_float(m.recall)} |",
            f"| F1 Score | {_fmt_opt_float(m.f1_score)} |",
            "",
            "## Individual Fixture Results",
            "",
            "| Fixture ID | Category | Result | Expected Overall | Actual Overall |",
            "|---|---|---|---|---|",
        ]
    )

    for res in report.results:
        status_label = "PASS" if res.passed else "FAIL"
        actual_overall = res.actual_overall_status.value if res.actual_overall_status else "ERROR"
        lines.append(
            f"| `{res.fixture_id}` | `{res.category}` | {status_label} | "
            f"`{res.expected_overall_status.value}` | `{actual_overall}` |"
        )

    lines.extend(["", "## Failing Cases", ""])
    if not report.failing_cases:
        lines.append("None (0 failing fixtures in this run).")
    else:
        for fail in report.failing_cases:
            lines.append(f"### `{fail.fixture_id}` ({fail.category})")
            if fail.error_message:
                lines.append(f"- Execution error: {fail.error_message}")
            for mismatch in fail.mismatches:
                lines.append(
                    f"- `{mismatch.check_name}`: expected `{mismatch.expected}`, got `{mismatch.actual}`"
                )

    lines.extend(["", "## Known Limitations", ""])
    for item in report.known_limitations:
        lines.append(f"- {item}")

    lines.append("")
    return "\n".join(lines)


def write_evaluation_reports(
    report: EvaluationReport,
    json_path: Path,
    markdown_path: Path,
) -> tuple[Path, Path]:
    """Write machine-readable JSON and human-readable Markdown reports."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)

    json_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(format_markdown_report(report), encoding="utf-8")
    return json_path, markdown_path

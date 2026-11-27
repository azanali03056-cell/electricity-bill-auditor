# Electricity Bill Auditor — Evaluation Report

- **Evaluation date:** 2026-11-26T15:06:34Z
- **Git commit:** 2410599
- **Dataset type:** Synthetic anonymized structured bill fixtures (no real customer bills or PII)
- **Dataset size:** 17 fixtures
- **Scope:** Deterministic schema validation (Module 02) and deterministic meter, consumption, and bill-component arithmetic reconciliation (Module 03).

> **Important notice:** This evaluation ran exclusively on synthetic structured fixtures. Results verify deterministic validation and arithmetic logic only and do NOT represent real-world extraction accuracy or real customer bill coverage.

## Pass / Fail Summary

| Metric | Value |
|---|---|
| Total fixtures evaluated | 17 |
| Successfully evaluated | 17 |
| Passed fixtures | 17 |
| Failed fixtures | 0 |

## Dataset Breakdown by Category

| Category | Fixture Count |
|---|---|
| `arithmetic_mismatch` | 2 |
| `consumption_mismatch` | 2 |
| `edge_cases` | 5 |
| `incomplete_bill` | 3 |
| `invalid_bill` | 2 |
| `valid_bill` | 3 |

## Deterministic Accuracy & Detection Metrics

| Metric | Result |
|---|---|
| Consumption calculation accuracy | 100.00% (12/12) |
| Consumption discrepancy detection accuracy | 100.00% (17/17) |
| Arithmetic reconciliation accuracy | 100.00% (17/17) |
| Discrepancy classification accuracy | 100.00% (17/17) |
| Overall audit status accuracy | 100.00% (17/17) |
| Schema validation status accuracy | 100.00% (17/17) |
| Incomplete-data handling accuracy | 100.00% (5/5) |
| Unsupported-calculation handling accuracy | 100.00% (2/2) |

### Discrepancy Detection Confusion Matrix

Computed over 17 synthetic fixtures (positive class = overall_status == DISCREPANCY_FOUND).

| Outcome | Count |
|---|---|
| True Positives (TP) | 5 |
| False Positives (FP) | 0 |
| False Negatives (FN) | 0 |
| True Negatives (TN) | 12 |
| Precision | 100.00% |
| Recall | 100.00% |
| F1 Score | 100.00% |

## Individual Fixture Results

| Fixture ID | Category | Result | Expected Overall | Actual Overall |
|---|---|---|---|---|
| `ARITH-001` | `arithmetic_mismatch` | PASS | `DISCREPANCY_FOUND` | `DISCREPANCY_FOUND` |
| `ARITH-002` | `arithmetic_mismatch` | PASS | `DISCREPANCY_FOUND` | `DISCREPANCY_FOUND` |
| `CONS-001` | `consumption_mismatch` | PASS | `DISCREPANCY_FOUND` | `DISCREPANCY_FOUND` |
| `CONS-002` | `consumption_mismatch` | PASS | `DISCREPANCY_FOUND` | `DISCREPANCY_FOUND` |
| `EDGE-001` | `edge_cases` | PASS | `RECONCILED` | `RECONCILED` |
| `EDGE-002` | `edge_cases` | PASS | `INCOMPLETE` | `INCOMPLETE` |
| `EDGE-003` | `edge_cases` | PASS | `NEEDS_CONFIRMATION` | `NEEDS_CONFIRMATION` |
| `EDGE-004` | `edge_cases` | PASS | `RECONCILED_WITH_LIMITATIONS` | `RECONCILED_WITH_LIMITATIONS` |
| `EDGE-005` | `edge_cases` | PASS | `RECONCILED_WITH_LIMITATIONS` | `RECONCILED_WITH_LIMITATIONS` |
| `INC-001` | `incomplete_bill` | PASS | `INCOMPLETE` | `INCOMPLETE` |
| `INC-002` | `incomplete_bill` | PASS | `INCOMPLETE` | `INCOMPLETE` |
| `INC-003` | `incomplete_bill` | PASS | `INCOMPLETE` | `INCOMPLETE` |
| `INV-001` | `invalid_bill` | PASS | `DISCREPANCY_FOUND` | `DISCREPANCY_FOUND` |
| `INV-002` | `invalid_bill` | PASS | `RECONCILED` | `RECONCILED` |
| `VAL-001` | `valid_bill` | PASS | `RECONCILED` | `RECONCILED` |
| `VAL-002` | `valid_bill` | PASS | `RECONCILED` | `RECONCILED` |
| `VAL-003` | `valid_bill` | PASS | `RECONCILED` | `RECONCILED` |

## Failing Cases

None (0 failing fixtures in this run).

## Known Limitations

- All fixtures in this dataset are synthetic and do not measure OCR/Gemini extraction accuracy or real-world utility layout coverage.
- No official utility tariff slabs, taxes, or fixed-charge schedules are loaded or evaluated.
- Meter rollover, meter replacement, and solar/net-metering export rules remain outside verified scope.
- Dataset size is intentionally compact for deterministic unit/regression verification and must not be cited as statistical real-world accuracy.

# Test Fixtures — Electricity Bill Auditor Evaluation Suite

> **All fixtures in this directory are synthetic. No real customer bills, personal identifiers, addresses, phone numbers, barcodes, or account numbers are included.**

## Directory Structure

```
fixtures/
├── valid_bill/          # Correct bills that should fully reconcile
├── consumption_mismatch/ # Billed units inconsistent with readings × multiplier
├── arithmetic_mismatch/  # Component sums inconsistent with stated amount_payable
├── incomplete_bill/      # Missing readings, multiplier, or amount components
├── invalid_bill/         # Negative readings, invalid dates, zero multipliers
├── edge_cases/           # Zero consumption, rollover, low-confidence, net-metering, rounding
└── README.md             # This file
```

## Fixture Format

Each `.json` file is a `BillFixture` Pydantic model containing:

| Field | Purpose |
|---|---|
| `fixture_id` | Unique identifier (e.g., `VAL-001`) |
| `category` | Subdirectory category name |
| `scenario_description` | Human-readable description of the test scenario |
| `is_synthetic` | Always `true` for this dataset |
| `verification_methodology` | How expected values were independently calculated |
| `rounding_tolerance` | Decimal tolerance for arithmetic reconciliation (default `0.00`) |
| `input_bill` | `ElectricityBill` JSON to feed into validation and reconciliation |
| `expected_validation` | Ground-truth validation status, error codes, warning codes, missing fields, confirmation fields |
| `expected_reconciliation` | Ground-truth overall status, per-check statuses, calculated consumption, discrepancies, categories, missing info |

## Fixture Inventory

### valid_bill (3 fixtures)
| ID | Scenario |
|---|---|
| VAL-001 | Standard domestic bill with consistent readings, billing dates, and amounts |
| VAL-002 | Meter multiplier = 2 with correct multiplied units and subtotal present (no double-counting) |
| VAL-003 | Full line-item bill with arrears, fuel adjustments, negative adjustments, rebates/credits, and named other_charges |

### consumption_mismatch (2 fixtures)
| ID | Scenario |
|---|---|
| CONS-001 | Billed units (500) exceed calculated (428) by 72 units |
| CONS-002 | Billed units (200) ignore meter multiplier 3 — expected 600, discrepancy −400 |

### arithmetic_mismatch (2 fixtures)
| ID | Scenario |
|---|---|
| ARITH-001 | Readings/units match but amount_payable exceeds component sum by 500.00 |
| ARITH-002 | Simultaneous consumption mismatch (72 units) and payable total mismatch (450.00) |

### incomplete_bill (3 fixtures)
| ID | Scenario |
|---|---|
| INC-001 | Missing meter multiplier (null) — meter and consumption checks incomplete |
| INC-002 | Missing previous reading (null) — meter and consumption checks incomplete |
| INC-003 | Missing arrears and adjustments — bill arithmetic incomplete, consumption OK |

### invalid_bill (2 fixtures)
| ID | Scenario |
|---|---|
| INV-001 | Negative previous reading, zero multiplier, negative taxes |
| INV-002 | Invalid billing month (13), reversed billing dates, reversed due/issue dates |

### edge_cases (5 fixtures)
| ID | Scenario |
|---|---|
| EDGE-001 | Zero consumption (same previous and current reading) |
| EDGE-002 | Current reading below previous (rollover/reset unsupported) |
| EDGE-003 | Low-confidence extracted current_reading requires user confirmation |
| EDGE-004 | Solar/net-metering bill — reconciles with unsupported-scope limitation |
| EDGE-005 | Rounding residual (0.40) within configured tolerance (0.50) |

## Ground-Truth Methodology

Every `expected_validation` and `expected_reconciliation` was hand-calculated from the `input_bill` data independently of the engine implementation. The `verification_methodology` field in each fixture documents the exact arithmetic.

**These fixtures do not represent real-world extraction accuracy or real customer bills.** They test only the deterministic validation and reconciliation logic.

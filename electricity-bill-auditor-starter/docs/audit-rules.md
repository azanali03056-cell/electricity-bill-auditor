# Audit rules and coverage matrix

No tariff assumptions are approved in this document yet. Add one row per check and include its evidence, exact logic, expected inputs, result states, and tests.

| Check ID | Component | Required inputs | Rule/formula | Source/version | Supported? | Result states | Test fixture |
|---|---|---|---|---|---|---|---|
| CONS-001 | Meter consumption | Confirmed previous/current readings; multiplier if applicable | Difference × verified multiplier, with rollover/reset handling explicitly defined | Bill + verified meter rules | TBD | PASS / MISMATCH / UNVERIFIABLE / NEEDS_USER_CONFIRMATION | TBD |
| DATE-001 | Billing period | Confirmed start/end dates | Calendar-day difference using an explicitly documented inclusive/exclusive convention | Bill field definition | TBD | PASS / MISMATCH / UNVERIFIABLE / NEEDS_USER_CONFIRMATION | TBD |
| SUM-001 | Bill arithmetic | Confirmed line items | Sum only the components actually shown and define rounding | Bill line items | TBD | PASS / MISMATCH / UNVERIFIABLE / NEEDS_USER_CONFIRMATION | TBD |
| TARIFF-001 | Tariff/slabs | Category, units, billing period, effective tariff version | Only implement after official effective-dated source verified | Official notification required | NO | UNVERIFIABLE until source added | TBD |

Every new rule must have: source provenance where applicable, edge cases, rounding policy, unit tests, and at least one independent expected-value fixture. Do not extrapolate a missing tax or charge rule.

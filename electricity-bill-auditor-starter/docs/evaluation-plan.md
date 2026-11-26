# Evaluation plan

Build an annotated fixture set for each supported bill format. Each fixture needs redacted source input, expected field-level extraction, expected validation states, independent calculation results, and expected finding labels.

Measure at minimum:
- Field-level extraction accuracy, especially critical numeric/date fields
- Critical-field completeness
- Percentage of uncertain fields correctly sent for user confirmation
- Deterministic calculation pass rate against independent expected outputs
- False-positive and false-negative findings on the fixture set
- Unsupported-claim count (target: zero)
- End-to-end successful completion rate
- Authorization/privacy test results

Separate extraction errors from audit-rule errors. Never report a model's confidence score as accuracy. Publish only measured results and explain the fixture-set size and limitations.

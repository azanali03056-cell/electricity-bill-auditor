# Decision log

| ID | Date | Decision | Rationale/evidence | Status |
|---|---|---|---|---|
| D-001 | 2026-11-26 | Audit and evidence preparation comes before complaint submission | Differentiates the product from existing complaint portals; reduces unsupported integration claims | Accepted |
| D-002 | 2026-11-26 | Deterministic calculations precede AI explanations | Numeric bill checks must be reproducible and testable | Accepted |
| D-003 | 2026-11-26 | Start with two verified layouts, not broad multi-utility coverage | Keeps extraction/testing scope feasible; exact layouts await sample review | Accepted |
| D-004 | 2026-11-26 | Vertex AI use is conditional on verifying buildathon credit coverage | Credits do not automatically imply all services/regions are covered | Accepted |
| D-005 | 2026-11-26 | Implement the deterministic backend baseline before extraction/AI | Establishes testable domain logic without waiting for cloud credits or assuming tariff rules | Accepted |
| D-006 | 2026-11-26 | Require explicit confirmation for both meter readings and the meter multiplier before calculating consumption | Avoids silently assuming that extracted or default values are correct | Accepted |
| D-007 | 2026-11-26 | Treat a lower current reading as `UNVERIFIABLE` in v0.1 | Rollover, reset, or meter-replacement rules are not yet verified | Accepted |

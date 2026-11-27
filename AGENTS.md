# Antigravity / AI Agent Working Rules

Before making any change, read `SPEC.md` and the relevant documents in `docs/`. Inspect the current repository; do not assume the project is empty or that earlier generated code is correct.

## Non-negotiable rules
1. Work on only the task explicitly assigned in the current Antigravity conversation.
2. Do not expand the supported utility, consumer categories, or bill formats without evidence and an updated `SPEC.md` decision.
3. Never invent tariff values, taxes, fixed charges, complaint routes, legal rules, deadlines, citations, API capabilities, test results, or deployment status.
4. AI may extract, classify, investigate, and explain. Deterministic code must validate inputs and perform arithmetic/tariff calculations.
5. Unknown or unsupported data must remain unknown. Use `UNVERIFIABLE` or `NEEDS_USER_CONFIRMATION` rather than guessing.
6. Do not label a discrepancy as fraud or claim that a complaint was submitted.
7. Keep secrets out of source files, browser code, logs, and Git. Update `.env.example` with variable names only.
8. Do not modify unrelated modules, generated files, dependencies, or architecture without explaining why and obtaining approval in the task.
9. Add or update tests for every behavior change. Run the relevant tests and report exact commands and actual results.
10. Preserve privacy: use redacted fixtures, private storage, authorization checks, and minimal personal data.

## Required workflow for every task
1. Read `SPEC.md`, this file, and relevant docs.
2. Inspect the existing implementation and tests.
3. State the files you intend to change and the implementation plan.
4. Implement only the stated task.
5. Add tests and run them. Fix failures caused by the change.
6. Review for regressions, unsupported assumptions, and secret leakage.
7. Report: files changed, behavior implemented, tests run/results, limitations, decisions needing human input, and the single recommended next task.
8. Stop. Do not start the next module automatically.

## Task prompt template

```text
Read SPEC.md and AGENTS.md before doing any work. Read the relevant docs and inspect the current codebase.

TASK:
[One tightly scoped task]

CONTEXT:
[Completed modules and dependencies]

REQUIREMENTS:
- Implement only this task.
- Follow the approved architecture and source policy.
- Do not invent values, sources, results, or capabilities.
- Preserve explicit unknown/unsupported states.
- Add validation, error handling, and tests.
- Do not hardcode secrets or modify unrelated modules.
- Stop and explain if a required fact or decision is missing.

ACCEPTANCE CRITERIA:
[Measurable conditions]

TESTING:
Run the relevant tests. Report exact commands and actual results; never claim tests passed without running them.

FINAL REPORT:
- Files created/modified
- Implementation summary
- Tests run and actual results
- Limitations/unknowns
- Decisions requiring approval
- Recommended next task

Do not begin another task automatically.
```

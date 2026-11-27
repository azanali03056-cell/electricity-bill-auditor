# Architecture

## Intended end-state

```text
Browser (Next.js)
    |
    v
FastAPI backend
    |-- Upload validation / private storage
    |-- Gemini extraction adapter (Vertex AI only after credit coverage check)
    |-- Pydantic validation + user confirmation
    |-- Deterministic audit/calculation engine
    |-- Agent orchestrator calling approved tools
    |-- Bilingual explanation + complaint/report builder
    |
    +-- Firestore (minimal audit metadata/results)
    +-- Cloud Storage (private source files and generated reports)
```

The agent orchestrator may use a bounded state machine plus Gemini function/tool calling. It must call deterministic functions for arithmetic, preserve their outputs, and cite official source versions for tariff/process claims. Avoid multi-agent complexity unless one orchestrator demonstrably cannot satisfy the workflow.

## Implemented baseline (v0.1)

The first backend slice lives in `backend/`:

- `app/domain/schemas.py`: typed numeric fields, explicit confirmation states, and audit result statuses.
- `app/domain/consumption.py`: deterministic calculation from confirmed meter readings and a confirmed multiplier.
- `app/api/routes.py`: versioned consumption endpoint.
- `app/main.py`: FastAPI application and health endpoint.
- `tests/`: unit tests and API tests.

This module intentionally does not parse bills, infer a multiplier, apply tariff slabs, estimate taxes, reconcile the full bill, or use Gemini. A lower current reading returns `UNVERIFIABLE` because rollover/reset/replacement rules have not been researched and implemented.

## Dependency direction

HTTP routes call domain functions. Domain functions do not depend on FastAPI, external services, a database, or an LLM. Future extraction, storage, tariff, and agent modules must preserve this separation.

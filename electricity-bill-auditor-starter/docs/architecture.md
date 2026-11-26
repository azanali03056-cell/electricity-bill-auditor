# Proposed architecture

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

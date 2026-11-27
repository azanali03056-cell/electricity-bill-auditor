# Electricity Bill Auditor & Complaint Agent

An AI-assisted electricity bill auditing project for DevFest Pakistan 2026 — Agents of Change.

**Current state:** project specification is established and the first deterministic backend slice is implemented. This is not yet a complete bill auditor: PDF/image extraction, supported bill layouts, tariff reconciliation, AI investigation, complaint drafting, persistence, authentication, and deployment are not implemented.

## Start here
1. Read `SPEC.md` and `AGENTS.md`.
2. Review the verified-scope decisions in `docs/bill-formats.md` and `docs/tariff-sources.md` before implementing provider- or tariff-specific behavior.
3. Run the backend tests using the commands below.
4. Resolve the open decisions in Section 14 of `SPEC.md` using authorized bill samples and official documents.
5. Complete `docs/setup-checklist.md` when Google Cloud credits are redeemed and service coverage is verified.

## Implemented backend slice
The FastAPI backend currently provides:
- `GET /health` — process health check.
- `POST /api/v1/audits/consumption` — calculate consumption from confirmed previous/current meter readings and a confirmed meter multiplier.
- Explicit `PASS`, `NEEDS_USER_CONFIRMATION`, and `UNVERIFIABLE` outcomes.
- Decimal arithmetic and validation; no tariff assumptions.

### Run locally (Windows PowerShell)
From the repository root:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m pytest
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the local API documentation and `http://127.0.0.1:8000/health` for the health check.

### Example consumption request

```json
{
  "previous_reading": {"value": "12540", "status": "CONFIRMED"},
  "current_reading": {"value": "12968", "status": "CONFIRMED"},
  "meter_multiplier": {"value": "1", "status": "CONFIRMED"}
}
```

The expected consumption for these example values is 428 units. This is a calculation example, not a tariff or bill-total estimate.

## Proposed stack
Next.js + TypeScript, FastAPI + Python, Gemini through Vertex AI (only after credit coverage is verified), Firestore, Firebase Auth/Storage where required, and Cloud Run.

## Current limitations
No pilot utility, bill layout, consumer category, or tariff has been approved or loaded. A lower current reading is marked unverifiable; meter rollover/replacement logic is not implemented. The repository must not be represented as a working end-to-end auditor until the acceptance tests in `SPEC.md` are complete.

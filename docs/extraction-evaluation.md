# Extraction Evaluation

## Purpose
`backend/app/evaluation/extraction_eval.py` evaluates extraction schema parsing, field mapping, leading-zero preservation, ambiguity detection, and unreadable-field handling across the 17 synthetic fixtures in `backend/tests/fixtures/`.

## Running Locally (No Cloud Credentials Required)
```powershell
cd backend
.\.venv\Scripts\python.exe -m app.evaluation.extraction_eval
```

## Important Scope & Accuracy Note
- Ordinary `pytest` and CLI runs use `deterministic_synthetic_replay` over the 17 synthetic JSON fixtures.
- These runs verify **schema mapping, normalization, and review-flag logic** — they do **not** measure real-world OCR/Gemini accuracy on scanned PDFs or photos.
- Live Gemini evaluation requires `GOOGLE_GENAI_ENABLED=true`, valid `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `GOOGLE_GENAI_MODEL`, and Application Default Credentials, and is never triggered automatically during `pytest`.

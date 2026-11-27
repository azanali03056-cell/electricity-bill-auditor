# Gemini Multimodal Electricity Bill Extraction

## Provider Architecture
- Uses the official **`google-genai`** Python SDK configured for Google Cloud Vertex AI:
  - `genai.Client(vertexai=True, project=GOOGLE_CLOUD_PROJECT, location=GOOGLE_CLOUD_LOCATION)`
  - Asynchronous inference via `client.aio.models.generate_content(...)`
  - Inline private document bytes via `types.Part.from_bytes(data=..., mime_type=...)`
  - Structured JSON output via `types.GenerateContentConfig(response_mime_type="application/json", response_schema=GeminiBillExtractionPayload, temperature=0.0)`
- Application code depends only on `ExtractionProvider` (`backend/app/extraction/provider.py`), decoupled from SDK internals.

## Configuration (`.env.example`)
- `GOOGLE_GENAI_ENABLED` (`false` by default — must be `true` to enable live calls)
- `GOOGLE_CLOUD_PROJECT`
- `GOOGLE_CLOUD_LOCATION`
- `GOOGLE_GENAI_MODEL` (e.g. `gemini-2.5-flash`)
- `GEMINI_TIMEOUT_SECONDS` (default `30.0`), `GEMINI_MAX_RETRIES` (default `2`), `GEMINI_MAX_CONCURRENCY` (default `4`), `GEMINI_MAX_RESPONSE_BYTES` (default `512000`)
- Authentication uses server-side Application Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS` or `gcloud auth application-default login`). No API keys or service accounts are stored in source control or frontend code.

## Supported Document Types
`application/pdf`, `image/jpeg`, `image/png`, and `image/webp` — retrieved exclusively through the authorized `DocumentStorage.read_document()` interface.

## API Endpoint
- **`POST /api/v1/bills/{upload_id}/extract`**
  - Requires `X-Upload-Token` header matching the upload's hashed capability token.
  - Returns `503 EXTRACTION_SERVICE_NOT_CONFIGURED` when Gemini is disabled or missing required settings (never returns fake extraction results).
  - Maps extracted items into `ElectricityBill` and `ExtractionResult` and runs deterministic `validate_extraction_result()`.

## Confidence & Evidence Limitations
- `confidence_score` is a **model-assessed signal**, not a calibrated probability of correctness.
- High confidence never overrides missing values, ambiguity, or deterministic validation errors.
- Multi-page PDFs record 1-based `page_number` and `unreadable_pages` where visible.

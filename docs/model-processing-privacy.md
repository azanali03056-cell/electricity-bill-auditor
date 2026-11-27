# Model Processing & Privacy Safeguards

## Server-Side & Browser Guarantees
- All Gemini / Vertex AI credentials remain strictly server-side.
- Documents are never exposed via public URLs; bytes are read privately from `DocumentStorage` and sent inline via `Part.from_bytes`.
- Upload capability tokens (`X-Upload-Token`) are held only in React component memory in the browser and never written to `localStorage`, `sessionStorage`, or URLs.
- Application logs never record raw document bytes, extracted personal identifiers, or capability tokens.

## User Disclosure
Before invoking `POST /api/v1/bills/{upload_id}/extract`, the frontend explicitly discloses that the uploaded bill will be sent to Google's Gemini service on Google Cloud (Vertex AI) for field extraction, and that extraction does not constitute an audit.

## Remaining Limitations
- Google Cloud Vertex AI data-processing and regional residency depend on the configured `GOOGLE_CLOUD_LOCATION` and GCP project terms once credentials and credits are enabled.
- Automated tests use synthetic fixtures only; real consumer bills must not be committed or sent in automated test suites.

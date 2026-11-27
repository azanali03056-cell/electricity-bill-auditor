# Secure Bill Upload Policy & Endpoint

## Supported Document Types
Central policy is defined in `backend/app/core/upload_config.py` and mirrored in `frontend/src/lib/upload-policy.ts`:

| Format | Extensions | Canonical MIME Type | Magic-Byte Check |
|---|---|---|---|
| PDF | `.pdf` | `application/pdf` | `%PDF-` + `%%EOF` trailer |
| JPEG | `.jpg`, `.jpeg` | `image/jpeg` | `\xff\xd8\xff` + `\xff\xd9` EOI |
| PNG | `.png` | `image/png` | `\x89PNG\r\n\x1a\n` + `IHDR` + `IEND` |
| WebP | `.webp` | `image/webp` | `RIFF....WEBP` |

Unsupported formats (including SVG, HTML, executables, archives, and arbitrary files) are rejected both client-side and server-side.

## Size Limit
- Default maximum upload size: **10 MB** (`MAX_UPLOAD_MB=10`, `NEXT_PUBLIC_MAX_UPLOAD_MB=10`).
- Server-side streaming reads abort immediately if the payload exceeds `MAX_UPLOAD_BYTES`.

## API Endpoints
- **`POST /api/v1/bills/upload`** — Accepts `multipart/form-data` (`file`), validates extension, declared MIME type, magic-byte signature, and basic structure, stores the file privately, and returns:
  - `upload_id`, `display_filename` (sanitized), `detected_type`, `mime_type`, `file_size_bytes`, `uploaded_at`, `expires_at`, `status="ACCEPTED"`, `upload_token` (returned once), `validation_notes`, `processing_note`.
- **`GET /api/v1/bills/uploads/{upload_id}/status`** — Requires `X-Upload-Token` header; returns safe metadata only (never document bytes or extracted bill contents).

## Security & Authentication Limitations
- **No user authentication yet:** Temporary capability-based ownership is enforced using a 256-bit `upload_token`. Only its SHA-256 hash is persisted. The frontend holds the token in React memory only (not `localStorage` or URLs), so refreshing the browser clears the session token.
- **No malware/AV scanning:** Signature and basic container checks do not replace dedicated antivirus or active-content sanitization for PDFs.
- **No extraction/auditing on upload:** Accepting a file does not extract bill fields or run an audit.

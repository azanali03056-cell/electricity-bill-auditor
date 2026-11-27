# Document Storage Architecture

## Abstraction
All upload routes interact with `DocumentStorage` (`backend/app/storage/base.py`), selected by `get_document_storage(settings)` (`backend/app/storage/factory.py`).

## Local Development Storage (`LocalDocumentStorage`)
- Enabled when `APP_ENV` is `development` or `test` and `UPLOAD_STORAGE_BACKEND=local`.
- Stores bytes in `backend/uploads/objects/<random_hex>.<ext>` and metadata in `backend/uploads/metadata/<upload_id>.json` (configurable via `LOCAL_UPLOAD_DIR`).
- `uploads/` is excluded from Git via `.gitignore`.
- Original filenames are never used as storage paths; `Path.resolve()` containment checks prevent path traversal.
- No static file route or public download URL is exposed.

## Google Cloud Storage Adapter (`GcsDocumentStorage`)
- Prepared in `backend/app/storage/gcs.py` for production use (`UPLOAD_STORAGE_BACKEND=gcs`).
- Uses server-side Application Default Credentials (`google.cloud.storage.Client()`), never frontend or embedded credentials.
- Bucket must remain private (no public ACLs or signed public read URLs).
- Required environment variables in production:
  - `APP_ENV=production`
  - `UPLOAD_STORAGE_BACKEND=gcs`
  - `GCS_UPLOAD_BUCKET=<your-private-bucket>` (or `FIREBASE_STORAGE_BUCKET`)
  - `GCS_UPLOAD_PREFIX=bill-uploads` (optional)

## Production Safety Rule
In `APP_ENV=production`, missing GCS configuration or setting `UPLOAD_STORAGE_BACKEND=local` raises `StorageConfigurationError`. The application **never** silently falls back to local filesystem storage in production.

## Current Cloud Verification Status
`GcsDocumentStorage` has been unit-tested with a mocked client; live Google Cloud Storage uploads have **not** been executed in this module.

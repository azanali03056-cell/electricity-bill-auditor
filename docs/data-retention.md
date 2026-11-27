# Temporary Data Retention Policy

## Default Retention Window
- Uploaded bill documents are temporary by default and expire after **24 hours** (`UPLOAD_RETENTION_HOURS=24`).
- Each upload records `uploaded_at` and `expires_at` in `StoredObjectMetadata`.

## Local Development Cleanup
- `LocalDocumentStorage.cleanup_expired()` deletes expired object files and their metadata sidecars when `expires_at <= now` **and** `processing_active` is `False`.
- Documents actively undergoing processing (`processing_active=True`) are never deleted during cleanup.

## Google Cloud Storage Retention (Post-Deployment)
- `GcsDocumentStorage.cleanup_expired()` implements the same application-level expiration check.
- After deployment to GCP, configure a **GCS Object Lifecycle Management** rule on the private bucket (matching `GCS_UPLOAD_PREFIX`, e.g., `bill-uploads/`) to automatically delete objects older than 1 day as defense in depth.

## Limitations
- Local cleanup is currently invoked explicitly/programmatically rather than by a background daemon.
- Automated processing locks (`processing_active`) will be wired when the extraction pipeline is implemented in a later module.

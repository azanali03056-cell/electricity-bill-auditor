"""Tests for secure bill upload, file validation, private storage, capability tokens, and retention."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.upload_config import UploadSettings
from app.domain.upload_access import hash_upload_token
from app.main import app
from app.storage.base import (
    StorageConfigurationError,
    StorageUnavailableError,
    StoredObjectMetadata,
)
from app.storage.factory import get_document_storage
from app.storage.gcs import GcsDocumentStorage
from app.storage.local import LocalDocumentStorage

# Minimal synthetic fixtures (no personal bill information)
VALID_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + (b"\x00" * 16) + b"\xff\xd9"
VALID_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (b"\x00" * 16) + b"\x00\x00\x00\x00IEND\xaeB`\x82"
VALID_WEBP = b"RIFF\x24\x00\x00\x00WEBP" + b"VP8 " + (b"\x00" * 16)


@pytest.fixture()
def upload_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    upload_dir = tmp_path / "private_uploads"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    monkeypatch.setenv("UPLOAD_RETENTION_HOURS", "24")
    return upload_dir


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


class TestBillUploadEndpoint:
    """Integration tests for POST /api/v1/bills/upload and status capability checks."""

    @pytest.mark.parametrize(
        ("filename", "mime", "payload", "expected_type"),
        [
            ("sample_bill.pdf", "application/pdf", VALID_PDF, "PDF"),
            ("sample_bill.jpg", "image/jpeg", VALID_JPEG, "JPEG"),
            ("sample_bill.jpeg", "image/jpeg", VALID_JPEG, "JPEG"),
            ("sample_bill.png", "image/png", VALID_PNG, "PNG"),
            ("sample_bill.webp", "image/webp", VALID_WEBP, "WEBP"),
        ],
    )
    def test_valid_uploads_accepted_and_stored_privately(
        self,
        client: TestClient,
        upload_env: Path,
        filename: str,
        mime: str,
        payload: bytes,
        expected_type: str,
    ) -> None:
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": (filename, payload, mime)},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "ACCEPTED"
        assert data["detected_type"] == expected_type
        assert data["file_size_bytes"] == len(payload)
        assert data["display_filename"] == filename
        assert data["upload_id"].startswith("upl_")
        assert len(data["upload_token"]) >= 32
        # Never expose internal filesystem paths
        assert str(upload_env) not in resp.text

        # Verify stored object uses randomized filename and token is hashed
        objects = list((upload_env / "objects").iterdir())
        assert len(objects) == 1
        assert objects[0].name != filename
        assert objects[0].read_bytes() == payload

        storage = LocalDocumentStorage(upload_env)
        meta = storage.get_metadata(data["upload_id"])
        assert meta is not None
        assert meta.token_hash == hash_upload_token(data["upload_token"])
        assert data["upload_token"] not in (upload_env / "metadata" / f"{data['upload_id']}.json").read_text(encoding="utf-8")

    def test_extension_content_mismatch_rejected(
        self, client: TestClient, upload_env: Path
    ) -> None:
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("fake.jpg", VALID_PNG, "image/jpeg")},
        )
        assert resp.status_code == 415
        assert resp.json()["error"]["code"] == "FILE_SIGNATURE_MISMATCH"

    def test_spoofed_mime_type_rejected(
        self, client: TestClient, upload_env: Path
    ) -> None:
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("bill.pdf", VALID_PDF, "image/png")},
        )
        assert resp.status_code == 415
        assert resp.json()["error"]["code"] == "MIME_TYPE_MISMATCH"

    def test_svg_and_executable_rejected(
        self, client: TestClient, upload_env: Path
    ) -> None:
        svg_resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("bill.svg", b"<svg></svg>", "image/svg+xml")},
        )
        assert svg_resp.status_code == 415
        assert svg_resp.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

        exe_resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("malware.pdf", b"MZ\x90\x00" + b"0" * 40, "application/pdf")},
        )
        assert exe_resp.status_code == 415
        assert exe_resp.json()["error"]["code"] == "INVALID_FILE_SIGNATURE"

    def test_empty_upload_rejected(
        self, client: TestClient, upload_env: Path
    ) -> None:
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("empty.pdf", b"", "application/pdf")},
        )
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "EMPTY_FILE"

    def test_oversized_upload_rejected(
        self, client: TestClient, upload_env: Path
    ) -> None:
        # MAX_UPLOAD_MB=1 in upload_env fixture
        oversized = VALID_PDF + (b"0" * (1024 * 1024 + 100))
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("huge.pdf", oversized, "application/pdf")},
        )
        assert resp.status_code == 413
        assert resp.json()["error"]["code"] == "FILE_TOO_LARGE"

    def test_corrupt_truncated_documents_rejected(
        self, client: TestClient, upload_env: Path
    ) -> None:
        # Truncated PDF without %%EOF
        bad_pdf = client.post(
            "/api/v1/bills/upload",
            files={"file": ("broken.pdf", b"%PDF-1.4\n" + b"a" * 40, "application/pdf")},
        )
        assert bad_pdf.status_code == 400
        assert bad_pdf.json()["error"]["code"] == "INVALID_DOCUMENT"

        # Truncated JPEG without EOI marker
        bad_jpg = client.post(
            "/api/v1/bills/upload",
            files={"file": ("broken.jpg", b"\xff\xd8\xff\xe0" + b"a" * 40, "image/jpeg")},
        )
        assert bad_jpg.status_code == 400
        assert bad_jpg.json()["error"]["code"] == "INVALID_DOCUMENT"

    def test_path_traversal_filename_sanitized_and_not_used_as_path(
        self, client: TestClient, upload_env: Path
    ) -> None:
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("../../etc/passwd..bill.pdf", VALID_PDF, "application/pdf")},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "/" not in data["display_filename"]
        assert "\\" not in data["display_filename"]
        assert ".." not in data["display_filename"] or data["display_filename"].startswith("passwd")

    def test_capability_token_verification_and_expiry(
        self, client: TestClient, upload_env: Path
    ) -> None:
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("bill.pdf", VALID_PDF, "application/pdf")},
        )
        assert resp.status_code == 201
        upload_id = resp.json()["upload_id"]
        token = resp.json()["upload_token"]

        # Valid token succeeds and returns safe metadata only
        ok = client.get(
            f"/api/v1/bills/uploads/{upload_id}/status",
            headers={"X-Upload-Token": token},
        )
        assert ok.status_code == 200
        assert ok.json()["upload_id"] == upload_id

        # Missing or wrong token rejected
        missing = client.get(f"/api/v1/bills/uploads/{upload_id}/status")
        assert missing.status_code == 403
        wrong = client.get(
            f"/api/v1/bills/uploads/{upload_id}/status",
            headers={"X-Upload-Token": "wrong-token"},
        )
        assert wrong.status_code == 403

        # Simulate expired metadata
        meta_file = upload_env / "metadata" / f"{upload_id}.json"
        meta = StoredObjectMetadata.model_validate_json(meta_file.read_text(encoding="utf-8"))
        expired_meta = meta.model_copy(
            update={"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}
        )
        meta_file.write_text(expired_meta.model_dump_json(indent=2), encoding="utf-8")

        expired_resp = client.get(
            f"/api/v1/bills/uploads/{upload_id}/status",
            headers={"X-Upload-Token": token},
        )
        assert expired_resp.status_code == 410
        assert expired_resp.json()["error"]["code"] == "UPLOAD_CAPABILITY_EXPIRED"

    def test_storage_failure_returns_safe_503(
        self, client: TestClient, upload_env: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def broken_save(*args, **kwargs):
            raise StorageUnavailableError("Disk full")

        monkeypatch.setattr(LocalDocumentStorage, "save_document", broken_save)
        resp = client.post(
            "/api/v1/bills/upload",
            files={"file": ("bill.pdf", VALID_PDF, "application/pdf")},
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "STORAGE_UNAVAILABLE"


class TestStorageAndRetention:
    """Tests for production GCS enforcement, mocked GCS adapter, and retention cleanup."""

    def test_production_without_gcs_bucket_raises_configuration_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "gcs")
        monkeypatch.delenv("GCS_UPLOAD_BUCKET", raising=False)
        monkeypatch.delenv("FIREBASE_STORAGE_BUCKET", raising=False)

        settings = UploadSettings.from_env()
        with pytest.raises(StorageConfigurationError):
            get_document_storage(settings)

    def test_production_refuses_local_storage_fallback(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("UPLOAD_STORAGE_BACKEND", "local")
        settings = UploadSettings.from_env()
        with pytest.raises(StorageConfigurationError, match="prohibited in production"):
            get_document_storage(settings)

    def test_gcs_adapter_with_mock_client(self) -> None:
        mock_client = MagicMock()
        mock_bucket = MagicMock()
        mock_blob = MagicMock()
        mock_client.bucket.return_value = mock_bucket
        mock_bucket.blob.return_value = mock_blob

        gcs = GcsDocumentStorage(
            bucket_name="private-bill-bucket",
            prefix="bill-uploads",
            client=mock_client,
        )
        now = datetime.now(timezone.utc)
        meta = StoredObjectMetadata(
            upload_id="upl_test1234",
            object_key="bill-uploads/objects/abc.pdf",
            display_filename="bill.pdf",
            detected_type="PDF",
            mime_type="application/pdf",
            size_bytes=len(VALID_PDF),
            uploaded_at=now,
            expires_at=now + timedelta(hours=24),
            token_hash="a" * 64,
            storage_backend="gcs",
        )
        gcs.save_document(content=VALID_PDF, metadata=meta)
        assert mock_blob.upload_from_string.call_count == 2

        mock_blob.exists.return_value = True
        mock_blob.download_as_text.return_value = meta.model_dump_json()
        loaded = gcs.get_metadata("upl_test1234")
        assert loaded is not None
        assert loaded.upload_id == "upl_test1234"

    def test_local_retention_cleanup_skips_active_and_unexpired(
        self, tmp_path: Path
    ) -> None:
        storage = LocalDocumentStorage(tmp_path / "uploads")
        now = datetime.now(timezone.utc)

        expired_idle = StoredObjectMetadata(
            upload_id="upl_expired1",
            object_key="expired1.pdf",
            display_filename="expired.pdf",
            detected_type="PDF",
            mime_type="application/pdf",
            size_bytes=len(VALID_PDF),
            uploaded_at=now - timedelta(hours=30),
            expires_at=now - timedelta(hours=1),
            token_hash="a" * 64,
            storage_backend="local",
            processing_active=False,
        )
        expired_active = expired_idle.model_copy(
            update={
                "upload_id": "upl_active12",
                "object_key": "active12.pdf",
                "processing_active": True,
            }
        )
        fresh = expired_idle.model_copy(
            update={
                "upload_id": "upl_fresh123",
                "object_key": "fresh123.pdf",
                "expires_at": now + timedelta(hours=12),
            }
        )

        storage.save_document(content=VALID_PDF, metadata=expired_idle)
        storage.save_document(content=VALID_PDF, metadata=expired_active)
        storage.save_document(content=VALID_PDF, metadata=fresh)

        deleted = storage.cleanup_expired(now=now)
        assert deleted == 1
        assert storage.get_metadata("upl_expired1") is None
        assert storage.get_metadata("upl_active12") is not None
        assert storage.get_metadata("upl_fresh123") is not None

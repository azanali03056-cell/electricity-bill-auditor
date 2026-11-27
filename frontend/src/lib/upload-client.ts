/**
 * Multipart upload client for POST /api/v1/bills/upload.
 * Holds capability tokens strictly in caller memory (never persistent browser storage).
 */

export interface BillUploadSuccess {
  upload_id: string;
  display_filename: string;
  detected_type: string;
  mime_type: string;
  file_size_bytes: number;
  uploaded_at: string;
  expires_at: string;
  status: "ACCEPTED";
  upload_token: string;
  validation_notes: string[];
  processing_note: string;
}

export interface BillUploadFailure {
  code: string;
  message: string;
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL;
  return (configured && configured.trim()) || "http://127.0.0.1:8000";
}

export function uploadBillFile(
  file: File,
  onProgress?: (percent: number | null) => void
): Promise<BillUploadSuccess> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();
    formData.append("file", file);

    xhr.open("POST", `${getApiBaseUrl()}/api/v1/bills/upload`);

    xhr.upload.onprogress = (event) => {
      if (!onProgress) return;
      if (event.lengthComputable && event.total > 0) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        onProgress(pct);
      } else {
        onProgress(null);
      }
    };

    xhr.onload = () => {
      let parsed: unknown = null;
      try {
        parsed = JSON.parse(xhr.responseText);
      } catch {
        parsed = null;
      }

      if (xhr.status >= 200 && xhr.status < 300 && parsed && typeof parsed === "object") {
        resolve(parsed as BillUploadSuccess);
        return;
      }

      const errObj =
        parsed &&
        typeof parsed === "object" &&
        "error" in parsed &&
        parsed.error &&
        typeof parsed.error === "object"
          ? (parsed.error as { code?: unknown; message?: unknown })
          : null;

      reject({
        code: typeof errObj?.code === "string" ? errObj.code : "UPLOAD_FAILED",
        message:
          typeof errObj?.message === "string"
            ? errObj.message
            : `Upload failed with server status ${xhr.status}.`,
      } satisfies BillUploadFailure);
    };

    xhr.onerror = () => {
      reject({
        code: "NETWORK_ERROR",
        message:
          "Network error interrupted the upload. Check that the backend server is reachable and retry.",
      } satisfies BillUploadFailure);
    };

    xhr.onabort = () => {
      reject({
        code: "UPLOAD_ABORTED",
        message: "The upload was cancelled.",
      } satisfies BillUploadFailure);
    };

    xhr.send(formData);
  });
}

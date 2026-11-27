/**
 * Centralized frontend file-support policy matching backend/app/core/upload_config.py.
 */

export const SUPPORTED_EXTENSIONS = [".pdf", ".jpg", ".jpeg", ".png", ".webp"] as const;

export const SUPPORTED_MIME_TYPES = [
  "application/pdf",
  "image/jpeg",
  "image/pjpeg",
  "image/png",
  "image/webp",
] as const;

export const SUPPORTED_FORMAT_LABELS = ["PDF", "JPEG", "PNG", "WebP"] as const;

export const ACCEPT_ATTRIBUTE =
  ".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp";

const parsedMaxMb = Number(process.env.NEXT_PUBLIC_MAX_UPLOAD_MB ?? "10");
export const MAX_UPLOAD_MB =
  Number.isFinite(parsedMaxMb) && parsedMaxMb > 0 ? Math.floor(parsedMaxMb) : 10;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;

export type LocalValidationStatus =
  | "Ready to upload"
  | "Unsupported file type"
  | "File too large"
  | "Invalid document";

export interface LocalFileValidationResult {
  valid: boolean;
  status: LocalValidationStatus;
  message: string;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getExtension(filename: string): string {
  const idx = filename.lastIndexOf(".");
  if (idx <= 0) return "";
  return filename.slice(idx).toLowerCase();
}

function matchesExpectedSignature(ext: string, header: Uint8Array): boolean {
  if (header.length < 4) return false;
  if (ext === ".pdf") {
    return (
      header.length >= 5 &&
      header[0] === 0x25 && // %
      header[1] === 0x50 && // P
      header[2] === 0x44 && // D
      header[3] === 0x46 && // F
      header[4] === 0x2d    // -
    );
  }
  if (ext === ".jpg" || ext === ".jpeg") {
    return header[0] === 0xff && header[1] === 0xd8 && header[2] === 0xff;
  }
  if (ext === ".png") {
    return (
      header.length >= 8 &&
      header[0] === 0x89 &&
      header[1] === 0x50 &&
      header[2] === 0x4e &&
      header[3] === 0x47 &&
      header[4] === 0x0d &&
      header[5] === 0x0a &&
      header[6] === 0x1a &&
      header[7] === 0x0a
    );
  }
  if (ext === ".webp") {
    return (
      header.length >= 12 &&
      header[0] === 0x52 && // R
      header[1] === 0x49 && // I
      header[2] === 0x46 && // F
      header[3] === 0x46 && // F
      header[8] === 0x57 && // W
      header[9] === 0x45 && // E
      header[10] === 0x42 && // B
      header[11] === 0x50    // P
    );
  }
  return false;
}

export async function validateSelectedFile(
  file: File
): Promise<LocalFileValidationResult> {
  if (file.size === 0) {
    return {
      valid: false,
      status: "Invalid document",
      message: "The selected file is empty (0 bytes).",
    };
  }

  if (file.size > MAX_UPLOAD_BYTES) {
    return {
      valid: false,
      status: "File too large",
      message: `Selected file (${formatFileSize(file.size)}) exceeds the ${MAX_UPLOAD_MB} MB limit.`,
    };
  }

  const ext = getExtension(file.name);
  if (
    !SUPPORTED_EXTENSIONS.includes(ext as (typeof SUPPORTED_EXTENSIONS)[number])
  ) {
    return {
      valid: false,
      status: "Unsupported file type",
      message: `Unsupported file extension "${ext || "none"}". Accepted formats: PDF, JPEG, PNG, WebP.`,
    };
  }

  if (
    file.type &&
    !SUPPORTED_MIME_TYPES.includes(
      file.type.toLowerCase() as (typeof SUPPORTED_MIME_TYPES)[number]
    )
  ) {
    return {
      valid: false,
      status: "Unsupported file type",
      message: `Unsupported MIME type "${file.type}". Accepted formats: PDF, JPEG, PNG, WebP.`,
    };
  }

  if (typeof file.slice === "function" && typeof file.arrayBuffer === "function") {
    try {
      const sliceBuffer = await file.slice(0, 12).arrayBuffer();
      const header = new Uint8Array(sliceBuffer);
      if (header.length > 0 && !matchesExpectedSignature(ext, header)) {
        return {
          valid: false,
          status: "Invalid document",
          message:
            "File content signature does not match its extension. Please select a valid PDF, JPEG, PNG, or WebP file.",
        };
      }
    } catch {
      // Fall back to server-side signature validation if browser slice fails.
    }
  }

  return {
    valid: true,
    status: "Ready to upload",
    message: "File passed local validation and is ready to upload.",
  };
}

import { createHash } from "node:crypto";

/**
 * Server-side inspection of an uploaded document (P4.4 G-A). The browser uploads straight to private storage through a
 * one-shot signed URL; before the document is recorded as uploaded, the server reads the stored bytes back and checks
 * them here. The client's MIME type, declared size and hash are claims to verify, never facts to trust.
 */
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // 10,485,760: the same limit as register_candidate_document()

export const PDF = "application/pdf";
export const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
export const PNG = "image/png";
export const JPEG = "image/jpeg";
const ALLOWED = new Set([PDF, DOCX, PNG, JPEG]);

export type UploadRejection =
  | "empty"
  | "too_large"
  | "size_mismatch"
  | "type_not_allowed"
  | "bad_signature"
  | "malformed"
  | "macro_enabled"
  | "encrypted"
  | "hash_mismatch"
  | "not_found";

export type InspectResult = { ok: true; sha256: string; bytes: number } | { ok: false; reason: UploadRejection; message: string };

export const REJECTION_MESSAGE: Record<UploadRejection, string> = {
  empty: "The file is empty.",
  too_large: "The file is larger than 10 MB.",
  size_mismatch: "The stored file does not have the size that was registered. Upload it again.",
  type_not_allowed: "Only PDF and DOCX files (and PNG/JPEG receipts) are accepted.",
  bad_signature: "The file content does not match its type (for example, a renamed file).",
  malformed: "The file is damaged or incomplete.",
  macro_enabled: "Documents with macros are not accepted.",
  encrypted: "Encrypted or password-protected documents are not accepted.",
  hash_mismatch: "The stored file differs from the file your browser uploaded. Upload it again.",
  not_found: "The upload did not reach private storage. Upload the file again.",
};

function reject(reason: UploadRejection): InspectResult {
  return { ok: false, reason, message: REJECTION_MESSAGE[reason] };
}

const ascii = (b: Uint8Array, start: number, end: number) => Buffer.from(b.subarray(start, end)).toString("latin1");

function startsWith(b: Uint8Array, sig: number[]): boolean {
  return b.length >= sig.length && sig.every((v, i) => b[i] === v);
}

/** PDF: header `%PDF-1.x` or `%PDF-2.0` at offset 0 and an `%%EOF` marker in the last 2 KB. */
export function checkPdf(b: Uint8Array): UploadRejection | null {
  if (!/^%PDF-(1\.[0-7]|2\.0)/.test(ascii(b, 0, 8))) return "bad_signature";
  if (b.length < 64) return "malformed";
  if (!ascii(b, Math.max(0, b.length - 2048), b.length).includes("%%EOF")) return "malformed";
  if (/\/Encrypt\b/.test(ascii(b, Math.max(0, b.length - 65536), b.length))) return "encrypted";
  return null;
}

/** PNG: signature, IHDR first, IEND last. */
export function checkPng(b: Uint8Array): UploadRejection | null {
  if (!startsWith(b, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) return "bad_signature";
  if (b.length < 8 + 25 + 12 || ascii(b, 12, 16) !== "IHDR") return "malformed";
  if (ascii(b, b.length - 8, b.length - 4) !== "IEND") return "malformed";
  return null;
}

/** JPEG: SOI marker at the start, EOI marker at the end. */
export function checkJpeg(b: Uint8Array): UploadRejection | null {
  if (!startsWith(b, [0xff, 0xd8, 0xff])) return "bad_signature";
  if (b.length < 4 || b[b.length - 2] !== 0xff || b[b.length - 1] !== 0xd9) return "malformed";
  return null;
}

/**
 * DOCX: a ZIP whose central directory is intact and lists `[Content_Types].xml` and `word/document.xml`. Rejects
 * macro-enabled documents (`word/vbaProject.bin`), encrypted entries, unsafe entry names and ZIP64/multi-disk archives.
 * Nothing is decompressed.
 */
export function checkDocx(b: Uint8Array): UploadRejection | null {
  if (!startsWith(b, [0x50, 0x4b, 0x03, 0x04])) return "bad_signature";
  const dv = new DataView(b.buffer, b.byteOffset, b.byteLength);
  const minEocd = 22;
  if (b.length < 30 + minEocd) return "malformed";
  let eocd = -1;
  for (let i = b.length - minEocd; i >= Math.max(0, b.length - minEocd - 0xffff); i--) {
    if (dv.getUint32(i, true) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) return "malformed";
  const disk = dv.getUint16(eocd + 4, true);
  const cdDisk = dv.getUint16(eocd + 6, true);
  const entriesHere = dv.getUint16(eocd + 8, true);
  const entries = dv.getUint16(eocd + 10, true);
  const cdSize = dv.getUint32(eocd + 12, true);
  const cdOffset = dv.getUint32(eocd + 16, true);
  if (disk !== 0 || cdDisk !== 0 || entriesHere !== entries) return "malformed";
  if (entries === 0xffff || cdSize === 0xffffffff || cdOffset === 0xffffffff) return "malformed"; // ZIP64: not expected
  if (entries === 0 || cdOffset + cdSize > eocd) return "malformed";
  const names = new Set<string>();
  let p = cdOffset;
  for (let n = 0; n < entries; n++) {
    if (p + 46 > eocd || dv.getUint32(p, true) !== 0x02014b50) return "malformed";
    const flags = dv.getUint16(p + 8, true);
    const nameLen = dv.getUint16(p + 28, true);
    const extraLen = dv.getUint16(p + 30, true);
    const commentLen = dv.getUint16(p + 32, true);
    const localOffset = dv.getUint32(p + 42, true);
    if (p + 46 + nameLen + extraLen + commentLen > eocd) return "malformed";
    if (localOffset + 30 > cdOffset || dv.getUint32(localOffset, true) !== 0x04034b50) return "malformed";
    const name = ascii(b, p + 46, p + 46 + nameLen);
    if (flags & 0x0001) return "encrypted";
    if (name.startsWith("/") || name.includes("\\") || name.split("/").includes("..")) return "malformed";
    names.add(name);
    p += 46 + nameLen + extraLen + commentLen;
  }
  if (p !== cdOffset + cdSize) return "malformed";
  if (names.has("word/vbaProject.bin")) return "macro_enabled";
  if (!names.has("[Content_Types].xml") || !names.has("word/document.xml")) return "malformed";
  return null;
}

export type DeclaredUpload = { content_type: string; size_bytes: number | null; kind: string };

/** Size first (empty, over the limit, not the registered size), then structure for the registered type, then hash. */
export function inspectUpload(bytes: Uint8Array, declared: DeclaredUpload, clientSha256?: string | null): InspectResult {
  if (bytes.length === 0) return reject("empty");
  if (bytes.length > MAX_UPLOAD_BYTES) return reject("too_large");
  if (declared.size_bytes !== null && declared.size_bytes !== bytes.length) return reject("size_mismatch");
  if (!ALLOWED.has(declared.content_type)) return reject("type_not_allowed");
  if ((declared.content_type === PNG || declared.content_type === JPEG) && declared.kind !== "application_receipt") return reject("type_not_allowed");
  const problem =
    declared.content_type === PDF ? checkPdf(bytes)
    : declared.content_type === DOCX ? checkDocx(bytes)
    : declared.content_type === PNG ? checkPng(bytes)
    : checkJpeg(bytes);
  if (problem) return reject(problem);
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  if (clientSha256 && clientSha256 !== sha256) return reject("hash_mismatch");
  return { ok: true, sha256, bytes: bytes.length };
}

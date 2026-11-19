import "server-only";
/**
 * Deterministic document text extraction and claim ↔ excerpt matching. No model calls: PDF text comes from the PDF's own
 * text layer (unpdf), DOCX from its XML (mammoth). Scanned PDFs without a text layer yield little or no text, which the
 * UI reports as such rather than guessing.
 */
import { matchClaim, splitExcerpts, type ExcerptMatch } from "./match";

export async function extractDocumentText(bytes: Uint8Array, contentType: string): Promise<{ text: string; pages: number | null; method: string }> {
  if (contentType === "application/pdf") {
    const { extractText } = await import("unpdf");
    const r = await extractText(bytes, { mergePages: true });
    return { text: normalise(r.text), pages: r.totalPages, method: "pdf text layer (unpdf)" };
  }
  if (contentType === "application/vnd.openxmlformats-officedocument.wordprocessingml.document") {
    const mammoth = await import("mammoth");
    const r = await mammoth.extractRawText({ buffer: Buffer.from(bytes) });
    return { text: normalise(r.value), pages: null, method: "docx XML (mammoth)" };
  }
  return { text: "", pages: null, method: "unsupported content type (images are not OCR'd)" };
}

function normalise(t: string): string {
  return t.replace(/\r/g, "").replace(/[ \t]+/g, " ").replace(/\n{3,}/g, "\n\n").trim();
}

export { matchClaim, splitExcerpts };
export type { ExcerptMatch };

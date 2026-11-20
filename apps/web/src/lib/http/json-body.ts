import { AppError } from "@/lib/errors";

export const MAX_JSON_BODY_BYTES = 65_536;

/**
 * Read a JSON request body with a byte cap. The Content-Length header is parsed as a number and checked when present,
 * but the bytes actually received decide: reading stops as soon as the cap is passed. (P4.4 G-A: the earlier check
 * compared the header as text, so "75" > "65536" was true and "100000" > "65536" was false.)
 */
export async function readJsonBody(request: Request, maxBytes: number = MAX_JSON_BODY_BYTES): Promise<unknown> {
  const header = request.headers.get("content-length");
  if (header !== null) {
    if (!/^\d{1,15}$/.test(header.trim())) throw new AppError("VALIDATION", "Invalid Content-Length");
    if (Number(header.trim()) > maxBytes) throw new AppError("VALIDATION", "Body too large");
  }
  const chunks: Uint8Array[] = [];
  let received = 0;
  if (request.body) {
    const reader = request.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      received += value.byteLength;
      if (received > maxBytes) {
        await reader.cancel().catch(() => undefined);
        throw new AppError("VALIDATION", "Body too large");
      }
      chunks.push(value);
    }
  }
  if (received === 0) throw new AppError("VALIDATION", "Empty body");
  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(Buffer.concat(chunks.map((c) => Buffer.from(c))));
    return JSON.parse(text);
  } catch {
    throw new AppError("VALIDATION", "Invalid JSON");
  }
}

import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import { DOCX, JPEG, MAX_UPLOAD_BYTES, PDF, PNG, inspectUpload } from "@/lib/upload-check/inspect";
import { MAX_JSON_BODY_BYTES, readJsonBody } from "@/lib/http/json-body";
import { verifyAndMarkUploaded } from "@/lib/db/profile";
import type { OwnerContext } from "@/lib/auth/require-owner";

/* ---------- synthetic files (no real document) ---------- */
const enc = (s: string) => new Uint8Array(Buffer.from(s, "latin1"));
const cat = (...parts: Uint8Array[]) => new Uint8Array(Buffer.concat(parts.map((p) => Buffer.from(p))));
const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");

function pdf(size = 200, trailer = "trailer << /Root 1 0 R >>"): Uint8Array {
  const head = enc("%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\n");
  const tail = enc(`\n${trailer}\n%%EOF\n`);
  return cat(head, new Uint8Array(Math.max(0, size - head.length - tail.length)).fill(0x20), tail);
}

const CRC = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
const crc32 = (b: Uint8Array) => {
  let c = 0xffffffff;
  for (const x of b) c = CRC[(c ^ x) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
};

/** A stored (uncompressed) ZIP built entry by entry, so each structural defect can be produced on purpose. */
function zip(entries: { name: string; data?: string; flags?: number }[], opts: { cutCentral?: boolean } = {}): Uint8Array {
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const e of entries) {
    const name = Buffer.from(e.name, "latin1");
    const data = Buffer.from(e.data ?? "<x/>", "latin1");
    const crc = crc32(new Uint8Array(data));
    const lh = Buffer.alloc(30);
    lh.writeUInt32LE(0x04034b50, 0); lh.writeUInt16LE(20, 4); lh.writeUInt16LE(e.flags ?? 0, 6); lh.writeUInt16LE(0, 8);
    lh.writeUInt32LE(crc, 14); lh.writeUInt32LE(data.length, 18); lh.writeUInt32LE(data.length, 22); lh.writeUInt16LE(name.length, 26);
    locals.push(lh, name, data);
    const ch = Buffer.alloc(46);
    ch.writeUInt32LE(0x02014b50, 0); ch.writeUInt16LE(20, 4); ch.writeUInt16LE(20, 6); ch.writeUInt16LE(e.flags ?? 0, 8);
    ch.writeUInt32LE(crc, 16); ch.writeUInt32LE(data.length, 20); ch.writeUInt32LE(data.length, 24); ch.writeUInt16LE(name.length, 28);
    ch.writeUInt32LE(offset, 42);
    centrals.push(ch, name);
    offset += 30 + name.length + data.length;
  }
  const central = Buffer.concat(centrals);
  const eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0); eocd.writeUInt16LE(entries.length, 8); eocd.writeUInt16LE(entries.length, 10);
  eocd.writeUInt32LE(central.length, 12); eocd.writeUInt32LE(offset, 16);
  const all = Buffer.concat([...locals, opts.cutCentral ? central.subarray(0, 10) : central, eocd]);
  return new Uint8Array(all);
}
const DOCX_PARTS = [{ name: "[Content_Types].xml" }, { name: "_rels/.rels" }, { name: "word/document.xml", data: "<w:document/>" }];
const docx = () => zip(DOCX_PARTS);

function png(withEnd = true): Uint8Array {
  const sig = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  const ihdr = cat(new Uint8Array([0, 0, 0, 13]), enc("IHDR"), new Uint8Array(13), new Uint8Array(4));
  const iend = cat(new Uint8Array([0, 0, 0, 0]), enc("IEND"), new Uint8Array([0xae, 0x42, 0x60, 0x82]));
  return withEnd ? cat(sig, ihdr, iend) : cat(sig, ihdr);
}
const jpeg = (withEnd = true) => new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 16, ...enc("JFIF"), 0, 1, ...(withEnd ? [0xff, 0xd9] : [0x00])]);

const cv = (content_type: string, size_bytes: number | null) => ({ content_type, size_bytes, kind: "original_cv" });
const receipt = (content_type: string, size_bytes: number | null) => ({ content_type, size_bytes, kind: "application_receipt" });

/* ---------- inspection ---------- */
describe("server-side upload inspection", () => {
  it("accepts a well-formed PDF and computes the hash itself", () => {
    const b = pdf();
    expect(inspectUpload(b, cv(PDF, b.length))).toEqual({ ok: true, sha256: sha(b), bytes: b.length });
  });
  it("enforces the size limit at the exact boundary", () => {
    const max = pdf(MAX_UPLOAD_BYTES);
    expect(max.length).toBe(10_485_760);
    expect(inspectUpload(max, cv(PDF, max.length)).ok).toBe(true);
    const over = pdf(MAX_UPLOAD_BYTES + 1);
    expect(inspectUpload(over, cv(PDF, null))).toMatchObject({ ok: false, reason: "too_large" });
  });
  it("rejects empty files and a size that differs from the registered one", () => {
    expect(inspectUpload(new Uint8Array(0), cv(PDF, 10))).toMatchObject({ ok: false, reason: "empty" });
    const b = pdf(300);
    expect(inspectUpload(b, cv(PDF, 299))).toMatchObject({ ok: false, reason: "size_mismatch" });
    expect(inspectUpload(b, cv(PDF, 301))).toMatchObject({ ok: false, reason: "size_mismatch" });
  });
  it("does not trust the declared type: a renamed file is refused", () => {
    expect(inspectUpload(png(), cv(PDF, png().length))).toMatchObject({ ok: false, reason: "bad_signature" });
    expect(inspectUpload(pdf(), cv(DOCX, pdf().length))).toMatchObject({ ok: false, reason: "bad_signature" });
    expect(inspectUpload(enc("hello world, plain text"), cv(DOCX, 23))).toMatchObject({ ok: false, reason: "bad_signature" });
    expect(inspectUpload(pdf(), cv("text/plain", pdf().length))).toMatchObject({ ok: false, reason: "type_not_allowed" });
  });
  it("rejects truncated and encrypted PDFs", () => {
    const b = pdf();
    const cut = b.subarray(0, b.length - 8);
    expect(inspectUpload(cut, cv(PDF, cut.length))).toMatchObject({ ok: false, reason: "malformed" });
    const e = pdf(400, "trailer << /Root 1 0 R /Encrypt 5 0 R >>");
    expect(inspectUpload(e, cv(PDF, e.length))).toMatchObject({ ok: false, reason: "encrypted" });
    const tiny = enc("%PDF-1.4\n%%EOF");
    expect(inspectUpload(tiny, cv(PDF, tiny.length))).toMatchObject({ ok: false, reason: "malformed" });
  });
  it("accepts a well-formed DOCX and rejects broken, macro-enabled, encrypted or unsafe ones", () => {
    const ok = docx();
    expect(inspectUpload(ok, cv(DOCX, ok.length)).ok).toBe(true);
    const cases: [Uint8Array, string][] = [
      [zip([{ name: "[Content_Types].xml" }]), "malformed"],                                   // no word/document.xml
      [zip([...DOCX_PARTS, { name: "word/vbaProject.bin" }]), "macro_enabled"],
      [zip(DOCX_PARTS.map((p, i) => (i === 2 ? { ...p, flags: 1 } : p))), "encrypted"],
      [zip([...DOCX_PARTS, { name: "../escape.xml" }]), "malformed"],
      [zip(DOCX_PARTS, { cutCentral: true }), "malformed"],
      [ok.subarray(0, ok.length - 30), "malformed"],                                             // end of central directory cut off
    ];
    for (const [b, reason] of cases) expect(inspectUpload(b, cv(DOCX, b.length))).toMatchObject({ ok: false, reason });
  });
  it("accepts images only as receipts and checks their structure", () => {
    expect(inspectUpload(png(), receipt(PNG, png().length)).ok).toBe(true);
    expect(inspectUpload(jpeg(), receipt(JPEG, jpeg().length)).ok).toBe(true);
    expect(inspectUpload(png(), cv(PNG, png().length))).toMatchObject({ ok: false, reason: "type_not_allowed" });
    expect(inspectUpload(png(false), receipt(PNG, png(false).length))).toMatchObject({ ok: false, reason: "malformed" });
    expect(inspectUpload(jpeg(false), receipt(JPEG, jpeg(false).length))).toMatchObject({ ok: false, reason: "malformed" });
  });
  it("compares the browser's hash with the stored bytes", () => {
    const b = pdf();
    expect(inspectUpload(b, cv(PDF, b.length), sha(b)).ok).toBe(true);
    expect(inspectUpload(b, cv(PDF, b.length), "0".repeat(64))).toMatchObject({ ok: false, reason: "hash_mismatch" });
  });
});

/* ---------- JSON body cap (the former text comparison of Content-Length) ---------- */
const req = (body: string | Uint8Array | null, headers: Record<string, string> = {}) =>
  new Request("http://localhost/api/profile/cv-upload", { method: "POST", body: body as BodyInit | null, headers });

describe("JSON body reader", () => {
  const minimal = JSON.stringify({ kind: "original_cv", content_type: "application/pdf", size_bytes: 123456 });
  it("accepts a minimal 75-byte upload request that the old string comparison refused", async () => {
    expect(minimal.length).toBe(75);
    await expect(readJsonBody(req(minimal, { "content-length": "75" }))).resolves.toEqual(JSON.parse(minimal));
    await expect(readJsonBody(req(minimal, { "content-length": "700" }))).resolves.toBeTruthy();
  });
  it("caps the bytes actually received at exactly 65,536", async () => {
    const at = JSON.stringify({ pad: "x".repeat(MAX_JSON_BODY_BYTES - 10) });
    expect(Buffer.byteLength(at)).toBe(MAX_JSON_BODY_BYTES);
    await expect(readJsonBody(req(at))).resolves.toBeTruthy();
    const over = JSON.stringify({ pad: "x".repeat(MAX_JSON_BODY_BYTES - 9) });
    await expect(readJsonBody(req(over))).rejects.toThrow("Body too large");
    await expect(readJsonBody(req(over, { "content-length": "10" }))).rejects.toThrow("Body too large"); // a lying header does not help
  });
  it("parses Content-Length as a number", async () => {
    await expect(readJsonBody(req(minimal, { "content-length": "100000" }))).rejects.toThrow("Body too large");
    await expect(readJsonBody(req(minimal, { "content-length": "abc" }))).rejects.toThrow("Invalid Content-Length");
    await expect(readJsonBody(req(minimal, { "content-length": "-1" }))).rejects.toThrow("Invalid Content-Length");
  });
  it("rejects empty bodies, invalid JSON and invalid UTF-8", async () => {
    await expect(readJsonBody(req(null))).rejects.toThrow("Empty body");
    await expect(readJsonBody(req("{not json"))).rejects.toThrow("Invalid JSON");
    await expect(readJsonBody(req(new Uint8Array([0x7b, 0xff, 0xfe, 0x7d])))).rejects.toThrow("Invalid JSON");
  });
});

/* ---------- confirmation path: the server reads the stored object back ---------- */
type Row = { id: string; bucket_id: string; storage_key: string; kind: string; content_type: string; size_bytes: number | null; status: string };

function fakeCtx(row: Row | null, stored: Uint8Array | null,
                 opts: { rejectError?: { code: string; message: string }; removeBlocked?: boolean } = {}) {
  const calls: { rpc: [string, Record<string, unknown>][]; removed: string[][]; read: number } = { rpc: [], removed: [], read: 0 };
  const supabase = {
    from: () => ({ select: () => ({ eq: () => ({ maybeSingle: async () => ({ data: row, error: null }) }) }) }),
    storage: {
      from: () => ({
        download: async () => {
          if (!stored) return { data: null, error: { message: "Object not found" } };
          const blob = new Blob([Buffer.from(stored)]);
          return { data: { size: blob.size, arrayBuffer: async () => { calls.read += 1; return blob.arrayBuffer(); } }, error: null };
        },
        // Storage lists what it deleted; a delete that a policy blocks returns an empty list and no error
        remove: async (keys: string[]) => { calls.removed.push(keys); return { data: opts.removeBlocked ? [] : keys.map((name) => ({ name })), error: null }; },
      }),
    },
    rpc: async (name: string, args: Record<string, unknown>) => {
      calls.rpc.push([name, args]);
      if (name === "reject_candidate_document" && opts.rejectError) return { data: null, error: opts.rejectError };
      return { data: null, error: null };
    },
  };
  return { ctx: { supabase } as unknown as OwnerContext, calls };
}
const row = (over: Partial<Row> = {}): Row => ({ id: "d1", bucket_id: "candidate-originals", storage_key: "o/d1.pdf", kind: "original_cv",
  content_type: PDF, size_bytes: pdf().length, status: "pending", ...over });

describe("verifyAndMarkUploaded", () => {
  it("records a valid upload with the hash computed on the server", async () => {
    const { ctx, calls } = fakeCtx(row(), pdf());
    await expect(verifyAndMarkUploaded(ctx, "d1", sha(pdf()))).resolves.toMatchObject({ ok: true, sha256: sha(pdf()) });
    expect(calls.rpc).toEqual([["mark_candidate_document_uploaded", { p_document_id: "d1", p_sha256: sha(pdf()) }]]);
  });
  it("never records a rejected upload; with proposal 008 it is marked failed and removed", async () => {
    const bad = png();
    const { ctx, calls } = fakeCtx(row({ size_bytes: bad.length }), bad);
    await expect(verifyAndMarkUploaded(ctx, "d1", sha(bad))).resolves.toMatchObject({ ok: false, reason: "bad_signature", cleanup: "marked_failed_and_removed" });
    expect(calls.rpc.map((c) => c[0])).toEqual(["reject_candidate_document"]);
    expect(calls.rpc[0][1]).toEqual({ p_document_id: "d1", p_reason: "bad_signature" });
    expect(calls.removed).toEqual([["o/d1.pdf"]]);
  });
  it("a removal that a storage policy blocks is not reported as done (an empty list, no error)", async () => {
    const bad = png();
    const { ctx, calls } = fakeCtx(row({ size_bytes: bad.length }), bad, { removeBlocked: true });
    await expect(verifyAndMarkUploaded(ctx, "d1", sha(bad))).resolves.toMatchObject({ ok: false, reason: "bad_signature", cleanup: "marked_failed" });
    expect(calls.rpc.map((c) => c[0])).toEqual(["reject_candidate_document"]);
    expect(calls.removed).toEqual([["o/d1.pdf"]]);
  });
  it("before proposal 008 a rejected upload stays pending (never offered by the app) and nothing is removed", async () => {
    const { ctx, calls } = fakeCtx(row({ size_bytes: 999 }), pdf(), { rejectError: { code: "PGRST202", message: "Could not find the function" } });
    await expect(verifyAndMarkUploaded(ctx, "d1", null)).resolves.toMatchObject({ ok: false, reason: "size_mismatch", cleanup: "kept_pending" });
    expect(calls.rpc.map((c) => c[0])).toEqual(["reject_candidate_document"]);
    expect(calls.removed).toEqual([]);
  });
  it("an object that never reached storage is not recorded and nothing is removed", async () => {
    const { ctx, calls } = fakeCtx(row(), null);
    await expect(verifyAndMarkUploaded(ctx, "d1", null)).resolves.toMatchObject({ ok: false, reason: "not_found", cleanup: "kept_pending" });
    expect(calls.rpc).toEqual([]);
    expect(calls.removed).toEqual([]);
  });
  it("an oversized object is refused without reading it into memory", async () => {
    const big = new Uint8Array(MAX_UPLOAD_BYTES + 1);
    const { ctx, calls } = fakeCtx(row({ size_bytes: null }), big);
    await expect(verifyAndMarkUploaded(ctx, "d1", null)).resolves.toMatchObject({ ok: false, reason: "too_large" });
    expect(calls.read).toBe(0);
  });
  it("refuses documents that are missing or were already checked", async () => {
    await expect(verifyAndMarkUploaded(fakeCtx(null, pdf()).ctx, "d1", null)).rejects.toMatchObject({ code: "NOT_FOUND" });
    await expect(verifyAndMarkUploaded(fakeCtx(row({ status: "uploaded" }), pdf()).ctx, "d1", null)).rejects.toMatchObject({ code: "STATE_CONFLICT" });
  });
});

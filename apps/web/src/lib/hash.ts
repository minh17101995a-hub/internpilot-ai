import { createHash } from "node:crypto";

/** SHA-256 hex of raw bytes (used for uploaded documents and PDF artifacts). */
export function sha256Hex(data: Uint8Array | string): string {
  return createHash("sha256").update(data).digest("hex");
}

/**
 * Canonical JSON (RFC 8785 subset: sorted object keys, no whitespace, UTF-8, JSON number formatting).
 * Must stay byte-identical with the worker's implementation (agents/src/internpilot/canonical.py in P4).
 */
export function canonicalJson(value: unknown): string {
  return JSON.stringify(sortKeys(value));
}

function sortKeys(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(sortKeys);
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const k of Object.keys(value as Record<string, unknown>).sort()) {
      const v = (value as Record<string, unknown>)[k];
      if (v !== undefined) out[k] = sortKeys(v);
    }
    return out;
  }
  if (typeof value === "number" && !Number.isFinite(value)) throw new Error("non-finite number in canonical JSON");
  return value;
}

export function answersSha256(answers: Record<string, unknown>): string {
  return sha256Hex(canonicalJson(answers));
}

/** Mirrors public.compute_package_sha256() in migration 002. */
export function packageSha256(p: { cvSha256: string; answersSha256: string; jobSnapshotSha256: string | null; version: number; coverLetterSha256: string | null }): string {
  return sha256Hex(`${p.cvSha256}.${p.answersSha256}.${p.jobSnapshotSha256 ?? ""}.${p.version}.${p.coverLetterSha256 ?? ""}`);
}

export const SHA256_HEX = /^[0-9a-f]{64}$/;

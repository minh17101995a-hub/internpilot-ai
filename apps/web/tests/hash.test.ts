import { describe, expect, it } from "vitest";
import { answersSha256, canonicalJson, packageSha256, sha256Hex } from "@/lib/hash";

describe("canonical JSON", () => {
  it("sorts keys recursively and drops undefined", () => {
    expect(canonicalJson({ b: 1, a: { d: [3, { z: 1, y: 2 }], c: undefined } })).toBe('{"a":{"d":[3,{"y":2,"z":1}]},"b":1}');
  });
  it("hashes answers deterministically regardless of key order", () => {
    expect(answersSha256({ q1: "yes", q2: 2 })).toBe(answersSha256({ q2: 2, q1: "yes" }));
  });
});

describe("package hash parity with public.compute_package_sha256()", () => {
  it("matches the value computed by the SQL function for the same inputs", () => {
    // Same inputs as agents/tests/db/test_hash_parity.py; expected value produced by PostgreSQL sha256().
    const v = packageSha256({ cvSha256: "a".repeat(64), answersSha256: "b".repeat(64), jobSnapshotSha256: "c".repeat(64), version: 1, coverLetterSha256: null });
    expect(v).toBe("890a797ea015971e546aa1658bbd59d06b9fd863a648345dc1faa5cabd81c009");
  });
  it("is plain sha256 of the dotted string", () => {
    expect(packageSha256({ cvSha256: "x", answersSha256: "y", jobSnapshotSha256: null, version: 2, coverLetterSha256: null })).toBe(sha256Hex("x.y..2."));
  });
});

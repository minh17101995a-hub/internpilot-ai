import { describe, expect, it } from "vitest";
import { careerBriefSchema, eligibilitySchema, factSchema, uploadRequestSchema } from "@/lib/validation/profile";

describe("eligibility", () => {
  it("never allows owner_confirmed without an attestation", () => {
    const r = eligibilitySchema.safeParse({ work_auth_status: "owner_confirmed", school_eligibility_status: "unknown", attestation: false, attestation_text: "" });
    expect(r.success).toBe(false);
  });
  it("requires a 10+ character statement", () => {
    expect(eligibilitySchema.safeParse({ work_auth_status: "owner_confirmed", school_eligibility_status: "unknown", attestation: true, attestation_text: "short" }).success).toBe(false);
    expect(eligibilitySchema.safeParse({ work_auth_status: "owner_confirmed", school_eligibility_status: "unknown", attestation: true, attestation_text: "Confirmed with programme office" }).success).toBe(true);
  });
  it("defaults stay unknown", () => {
    expect(eligibilitySchema.parse({ work_auth_status: "unknown", school_eligibility_status: "unknown" }).attestation).toBe(false);
  });
  it("rejects end before start", () => {
    expect(eligibilitySchema.safeParse({ work_auth_status: "unknown", school_eligibility_status: "unknown", availability_start: "2027-06-01", availability_end: "2027-01-01" }).success).toBe(false);
  });
});

describe("facts", () => {
  it("requires a provenance prefix", () => {
    expect(factSchema.safeParse({ category: "skill", claim: "Python", source_ref: "somewhere" }).success).toBe(false);
    expect(factSchema.safeParse({ category: "skill", claim: "Python", source_ref: "cv:skills" }).success).toBe(true);
  });
  it("rejects unknown fields (no smuggling verified flags)", () => {
    expect(factSchema.safeParse({ category: "skill", claim: "Python", source_ref: "cv:skills", verified_by_owner: true }).success).toBe(false);
  });
});

describe("uploads", () => {
  it("accepts only PDF/DOCX up to 10 MB", () => {
    expect(uploadRequestSchema.safeParse({ kind: "original_cv", content_type: "text/plain", size_bytes: 10 }).success).toBe(false);
    expect(uploadRequestSchema.safeParse({ kind: "original_cv", content_type: "application/pdf", size_bytes: 11 * 1024 * 1024 }).success).toBe(false);
    expect(uploadRequestSchema.safeParse({ kind: "original_cv", content_type: "application/pdf", size_bytes: 1024 }).success).toBe(true);
  });
});

describe("career brief", () => {
  it("strips nothing silently: unknown keys are rejected", () => {
    expect(careerBriefSchema.safeParse({ tracks: ["AI Product"], work_authorization: "yes" }).success).toBe(false);
  });
});

import { z } from "zod";

const text = (max: number) => z.string().trim().max(max);

export const careerBriefSchema = z
  .object({
    target_market: text(80).default("Singapore"),
    target_start: z.string().regex(/^\d{4}-\d{2}$/, "Use YYYY-MM").optional().or(z.literal("")),
    target_duration_months: z.coerce.number().int().min(1).max(24).optional(),
    tracks: z.array(text(80)).max(10).default([]),
    excluded_tracks: z.array(text(80)).max(20).default([]),
    preferred_companies: z.array(text(120)).max(100).default([]),
    excluded_companies: z.array(text(120)).max(100).default([]),
    notes: text(4000).optional().or(z.literal("")),
  })
  .strict();
export type CareerBrief = z.infer<typeof careerBriefSchema>;

export const eligibilityStatus = z.enum(["unknown", "owner_confirmed", "needs_review"]);

export const eligibilitySchema = z
  .object({
    work_auth_status: eligibilityStatus,
    school_eligibility_status: eligibilityStatus,
    availability_start: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().or(z.literal("")),
    availability_end: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().or(z.literal("")),
    attestation: z.boolean().default(false),
    attestation_text: text(1000).optional().or(z.literal("")),
  })
  .strict()
  .refine(
    (v) => !(v.work_auth_status === "owner_confirmed" || v.school_eligibility_status === "owner_confirmed") || (v.attestation && (v.attestation_text ?? "").trim().length >= 10),
    { message: "Confirming eligibility requires ticking the attestation and writing a short statement (10+ characters).", path: ["attestation_text"] },
  )
  .refine((v) => !v.availability_start || !v.availability_end || v.availability_end >= v.availability_start, { message: "End date must be on or after start date", path: ["availability_end"] });
export type EligibilityInput = z.infer<typeof eligibilitySchema>;

export const FACT_CATEGORIES = ["education", "experience", "skill", "project", "achievement", "certification", "language", "other"] as const;

export const factSchema = z
  .object({
    category: z.enum(FACT_CATEGORIES),
    claim: text(600).min(3),
    source_ref: text(200).min(2).regex(/^(cv|transcript|portfolio|owner|linkedin):/i, "Source must start with cv:, transcript:, portfolio:, owner: or linkedin:"),
  })
  .strict();
export type FactInput = z.infer<typeof factSchema>;

export const ALLOWED_UPLOAD_TYPES = {
  "application/pdf": "pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
} as const;

export const uploadRequestSchema = z
  .object({
    kind: z.enum(["original_cv", "transcript", "portfolio", "other"]),
    content_type: z.enum(Object.keys(ALLOWED_UPLOAD_TYPES) as [keyof typeof ALLOWED_UPLOAD_TYPES, ...(keyof typeof ALLOWED_UPLOAD_TYPES)[]]),
    size_bytes: z.number().int().positive().max(10 * 1024 * 1024),
    label: text(120).optional().or(z.literal("")),
  })
  .strict();
export type UploadRequest = z.infer<typeof uploadRequestSchema>;

export const markUploadedSchema = z.object({ document_id: z.string().uuid(), sha256: z.string().regex(/^[0-9a-f]{64}$/) }).strict();

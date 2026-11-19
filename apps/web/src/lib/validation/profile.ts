import { z } from "zod";

const text = (max: number) => z.string().trim().max(max);

export const careerBriefSchema = z
  .object({
    target_market: text(80).default("Singapore"),
    target_start: z.string().regex(/^\d{4}-\d{2}$/, "Use YYYY-MM").optional().or(z.literal("")),
    target_duration_months: z.coerce.number().int().min(1).max(24).nullable().optional(), // null = explicitly cleared; undefined = not provided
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
  "image/png": "png",
  "image/jpeg": "jpg",
} as const;

/** Document kinds accepted by migration 004. Images are accepted only as application receipts (screenshots). */
export const DOCUMENT_KINDS = ["original_cv", "prior_tailored_cv", "transcript", "portfolio", "eligibility_document", "third_party_letter", "application_receipt", "other"] as const;
export const DOCUMENT_KIND_LABELS: Record<(typeof DOCUMENT_KINDS)[number], string> = {
  original_cv: "Master CV (original)",
  prior_tailored_cv: "Prior tailored CV — not proof of submission",
  transcript: "Transcript",
  portfolio: "Portfolio",
  eligibility_document: "Eligibility document (pass details, programme office confirmation)",
  third_party_letter: "Third-party letter (employer / referee) — may corroborate experience and achievements",
  application_receipt: "Application receipt (portal confirmation / e-mail screenshot)",
  other: "Other",
};

export const uploadRequestSchema = z
  .object({
    kind: z.enum(DOCUMENT_KINDS),
    content_type: z.enum(Object.keys(ALLOWED_UPLOAD_TYPES) as [keyof typeof ALLOWED_UPLOAD_TYPES, ...(keyof typeof ALLOWED_UPLOAD_TYPES)[]]),
    size_bytes: z.number().int().positive().max(10 * 1024 * 1024),
    label: text(120).optional().or(z.literal("")),
  })
  .strict()
  .refine((v) => !v.content_type.startsWith("image/") || v.kind === "application_receipt", { message: "Images are accepted only as application receipts", path: ["content_type"] });
export type UploadRequest = z.infer<typeof uploadRequestSchema>;

export const markUploadedSchema = z.object({ document_id: z.string().uuid(), sha256: z.string().regex(/^[0-9a-f]{64}$/) }).strict();

/** Evidence review decisions (Profile → Review). Accept verifies through verify_fact(); the others never verify. */
export const factReviewSchema = z
  .object({
    fact_id: z.string().uuid(),
    decision: z.enum(["accept", "edit", "reject", "leave_unverified", "unverify"]),
    document_id: z.string().uuid().optional().or(z.literal("")),
    claim: text(600).optional().or(z.literal("")),
    note: text(300).optional().or(z.literal("")),
    // owner-reviewed claim ↔ document relationship (accept with a document): required by Migration 005 review_fact()
    excerpt: z.string().trim().max(2000).optional().or(z.literal("")),
    location: text(120).optional().or(z.literal("")),
    value_confirmed: z.boolean().default(false),
    period_confirmed: z.boolean().default(false),
    scope_confirmed: z.boolean().default(false),
  })
  .strict()
  .refine((v) => v.decision !== "edit" || (v.claim ?? "").trim().length >= 3, { message: "Edited claim must be at least 3 characters", path: ["claim"] })
  .refine((v) => !(v.decision === "accept" && v.document_id) || (v.excerpt ?? "").trim().length >= 20, { message: "Quote the excerpt (20+ characters) from the document that states this claim", path: ["excerpt"] });
export type FactReviewInput = z.infer<typeof factReviewSchema>;

/**
 * Eligibility checklist E1–E11 (privacy-conscious: statuses, evidence type, source and date — never document numbers).
 * Defaults are `needs_review`; nothing is inferred from enrolment, nationality, location or past employment.
 */
export const ELIGIBILITY_ITEMS = [
  ["E1", "Residency basis for working in Singapore (pass/exemption type only)"],
  ["E2", "Pass validity end date and whether it allows this full-time internship"],
  ["E3", "Full-time 6-month internship permitted (MOM/university basis with official source)"],
  ["E4", "university approval: credit-bearing registration, allowed duration and window"],
  ["E5", "Availability start/end dates and hours per week; Jan–Jul 2027 timetable"],
  ["E6", "Current role during the internship: permitted? hours?"],
  ["E7", "Minimum stipend / paid-only preference"],
  ["E8", "Enrolment and expected graduation (enrolment letter / transcript)"],
  ["E9", "CV-derived facts confirmed against the master CV"],
  ["E10", "Academic / learning skills: independent work vs course exercise"],
  ["E11", "Targeting: track order, allow/block lists, employer caps"],
] as const;
export type EligibilityItemId = (typeof ELIGIBILITY_ITEMS)[number][0];
export const eligibilityItemStatus = z.enum(["needs_review", "owner_confirmed", "not_applicable"]);
export const eligibilityEvidenceType = z.enum(["none", "owner_attestation", "document", "official_source"]);

/** Optional numeric form field: "" / null → undefined, otherwise coerced. */
const optionalNumber = <T extends z.ZodTypeAny>(inner: T) => z.preprocess((v) => (v === "" || v === null || v === undefined ? undefined : v), inner.optional());

export const MAX_RULE_WEEKS = 104; // mirrors internpilot.eligibility.checklist.MAX_RULE_WEEKS
/** Normalise an official academic duration value to weeks (1 decimal); months use 52/12 weeks — same as the engine. */
export function weeksFrom(unit: string | undefined, value: number | undefined): number | undefined {
  if (value === undefined) return undefined;
  return Math.round((unit === "months" ? (value * 52) / 12 : value) * 10) / 10;
}

/**
 * Storage contract (P3-C, C2): career_brief.eligibility_checklist.<E1..E11>. New keys are optional, so profile versions
 * saved earlier load unchanged; career_brief is jsonb with no key constraints, so no migration. Metadata never confirms
 * anything by itself — the engine's tier rules decide (owner_confirmed + a referenced document / official source).
 */
export const eligibilityItemSchema = z
  .object({
    status: eligibilityItemStatus.default("needs_review"),
    evidence_type: eligibilityEvidenceType.default("none"),
    source: text(200).optional().or(z.literal("")),
    document_id: z.string().uuid().optional().or(z.literal("")),
    confirmed_on: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().or(z.literal("")),
    note: text(300).optional().or(z.literal("")),
    // E4: the official academic duration rule as stated (unit + values) and its normalised weeks
    rule_source_unit: z.enum(["weeks", "months"]).optional().or(z.literal("")),
    rule_source_min: optionalNumber(z.coerce.number().positive()),
    rule_source_max: optionalNumber(z.coerce.number().positive()),
    rule_wording: text(200).optional().or(z.literal("")),
    allowed_min_weeks: optionalNumber(z.coerce.number().positive().max(MAX_RULE_WEEKS)),
    allowed_max_weeks: optionalNumber(z.coerce.number().positive().max(MAX_RULE_WEEKS)),
    // E5: optional owner-reported hours per week (context only)
    hours_per_week: optionalNumber(z.coerce.number().int().min(1).max(60)),
    // E8: structured expected graduation and its provenance
    expected_graduation: z.string().regex(/^20\d{2}-(0[1-9]|1[0-2])$/, "Use YYYY-MM").optional().or(z.literal("")),
    graduation_provenance: z.enum(["anticipated", "university_confirmed"]).optional().or(z.literal("")),
  })
  .strict()
  .refine((v) => v.status !== "owner_confirmed" || v.evidence_type !== "none", { message: "A confirmed item needs an evidence type", path: ["evidence_type"] })
  .refine((v) => v.status !== "owner_confirmed" || (v.confirmed_on ?? "") !== "", { message: "A confirmed item needs a confirmation date", path: ["confirmed_on"] })
  .refine((v) => v.evidence_type !== "official_source" || (v.source ?? "").trim().length > 0, { message: "An official source needs a URL or reference", path: ["source"] })
  .refine((v) => (v.rule_source_min === undefined && v.rule_source_max === undefined) || v.rule_source_unit === "weeks" || v.rule_source_unit === "months",
    { message: "State the unit the official rule uses (weeks or months)", path: ["rule_source_unit"] })
  .refine((v) => v.rule_source_min === undefined || v.rule_source_max === undefined || v.rule_source_min <= v.rule_source_max,
    { message: "Minimum must not exceed maximum", path: ["rule_source_min"] })
  .refine((v) => [v.rule_source_min, v.rule_source_max].every((x) => (weeksFrom(v.rule_source_unit || undefined, x) ?? 0) <= MAX_RULE_WEEKS),
    { message: `The rule must not exceed ${MAX_RULE_WEEKS} weeks`, path: ["rule_source_max"] })
  .refine((v) => (v.rule_source_min === undefined && v.rule_source_max === undefined) || v.evidence_type === "document" || v.evidence_type === "official_source",
    { message: "An academic duration rule needs the official source or document it comes from", path: ["evidence_type"] })
  .refine((v) => v.graduation_provenance !== "university_confirmed"
      || ((v.evidence_type === "document" || v.evidence_type === "official_source") && ((v.source ?? "").trim() !== "" || (v.document_id ?? "") !== "") && (v.expected_graduation ?? "") !== ""),
    { message: "University-confirmed graduation needs the month and a referenced university document or official source", path: ["graduation_provenance"] });

const ITEM_ONLY_FIELDS: Record<string, readonly string[]> = {
  E4: ["rule_source_unit", "rule_source_min", "rule_source_max", "rule_wording", "allowed_min_weeks", "allowed_max_weeks"],
  E5: ["hours_per_week"],
  E8: ["expected_graduation", "graduation_provenance"],
};

export const eligibilityChecklistSchema = z
  .object(Object.fromEntries(ELIGIBILITY_ITEMS.map(([id]) => [id, eligibilityItemSchema])) as Record<EligibilityItemId, typeof eligibilityItemSchema>)
  .strict()
  .superRefine((cl, ctx) => {
    for (const [owner, fields] of Object.entries(ITEM_ONLY_FIELDS)) {
      for (const [id] of ELIGIBILITY_ITEMS) {
        if (id === owner) continue;
        const item = (cl as Record<string, Record<string, unknown>>)[id] ?? {};
        for (const f of fields) {
          const val = item[f];
          if (val !== undefined && val !== "") ctx.addIssue({ code: "custom", message: `${f} belongs to ${owner} only`, path: [id, f] });
        }
      }
    }
  });
export type EligibilityChecklist = z.infer<typeof eligibilityChecklistSchema>;

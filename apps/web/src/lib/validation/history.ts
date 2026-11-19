import { z } from "zod";

const text = (max: number) => z.string().trim().max(max);
const uuid = z.string().uuid();
const date = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Use YYYY-MM-DD");

export const historyQuerySchema = z
  .object({
    q: text(100).optional(),
    research_stage: z.enum(["researched", "cv_drafted"]).optional(),
    submission_state: z.enum(["unknown", "not_submitted", "submitted"]).optional(),
    progress_state: z.enum(["none", "acknowledged", "assessment", "interview", "offer", "rejected", "withdrawn", "closed"]).optional(),
  })
  .strict();
export type HistoryQuery = z.infer<typeof historyQuerySchema>;

export function parseHistoryQuery(sp: Record<string, string | string[] | undefined>): HistoryQuery {
  const pick = (k: string) => (typeof sp[k] === "string" && sp[k] ? (sp[k] as string) : undefined);
  // Each field is validated on its own so one junk parameter does not discard the others.
  const out: HistoryQuery = {};
  for (const k of ["q", "research_stage", "submission_state", "progress_state"] as const) {
    const r = historyQuerySchema.shape[k].safeParse(pick(k));
    if (r.success && r.data !== undefined) (out as Record<string, string>)[k] = r.data;
  }
  return out;
}

/** link_prior_opportunity(): requisition identity and CV association. Only https URLs; canonical key provider:site:id. */
export const linkOpportunitySchema = z
  .object({
    id: uuid,
    posting_url: z.string().trim().url().startsWith("https://", "Only https URLs").max(500).optional().or(z.literal("")),
    ats_requisition_id: text(120).optional().or(z.literal("")),
    canonical_key: z.string().trim().regex(/^[a-z]+:[^:]+:.+$/, "provider:site:id").max(200).optional().or(z.literal("")),
    job_id: uuid.optional().or(z.literal("")),
    cv_document_id: uuid.optional().or(z.literal("")),
  })
  .strict()
  .refine((v) => [v.posting_url, v.ats_requisition_id, v.canonical_key, v.job_id, v.cv_document_id].some((x) => x), { message: "Nothing to link", path: ["posting_url"] });

/** record_prior_submission(): a receipt document (T1) or a dated attestation (T2). Never both empty. */
export const recordSubmissionSchema = z
  .object({
    id: uuid,
    submitted_on: date,
    evidence_document_id: uuid.optional().or(z.literal("")),
    attestation_text: text(500).optional().or(z.literal("")),
    attest: z.boolean().default(false),
  })
  .strict()
  .refine((v) => Boolean(v.evidence_document_id) || (v.attest && (v.attestation_text ?? "").trim().length >= 10), {
    message: "Provide an uploaded receipt, or tick the attestation and write at least 10 characters",
    path: ["attestation_text"],
  });

export const PROGRESS_STATES = ["acknowledged", "assessment", "interview", "offer", "rejected", "withdrawn", "closed"] as const;
export const setProgressSchema = z.object({ id: uuid, state: z.enum(PROGRESS_STATES), occurred_on: date.optional().or(z.literal("")), note: text(500).optional().or(z.literal("")) }).strict();
export const notSubmittedSchema = z.object({ id: uuid, note: text(500).optional().or(z.literal("")) }).strict();

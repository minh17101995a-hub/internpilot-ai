import { z } from "zod";

/** Providers the owner may add from the UI (read-only boards). gmail_alert is wired in a later phase. */
export const UI_PROVIDERS = ["greenhouse", "lever", "fixture"] as const;

export const jobSourceInputSchema = z
  .object({
    provider: z.enum(UI_PROVIDERS),
    site_token: z.string().trim().toLowerCase().regex(/^[a-z0-9][a-z0-9._-]{0,63}$/, "Board token: lowercase letters, digits, dot, underscore or dash, max 64"),
    company_name: z.string().trim().max(120).optional().or(z.literal("")),
    region: z.enum(["us", "eu"]).default("us"),
    enabled: z.boolean().default(false),
  })
  .strict();
export type JobSourceInput = z.infer<typeof jobSourceInputSchema>;

export const JOB_STATUSES = ["open", "unverified", "stale", "closed"] as const;
export const INTERNSHIP_TYPES = ["internship", "non_internship", "unknown"] as const;

export const jobsQuerySchema = z
  .object({
    status: z.enum(JOB_STATUSES).optional(),
    internship_type: z.enum(INTERNSHIP_TYPES).optional(),
    source_id: z.string().uuid().optional(),
    q: z.string().trim().max(100).optional(),
    limit: z.coerce.number().int().min(1).max(100).default(50),
  })
  .strict();
export type JobsQuery = z.infer<typeof jobsQuerySchema>;

/** Parse URL search params leniently: unknown or invalid values fall back to defaults instead of erroring the page. */
export function parseJobsQuery(params: Record<string, string | string[] | undefined>): JobsQuery {
  const pick = (k: string) => {
    const v = params[k];
    const s = Array.isArray(v) ? v[0] : v;
    return s === undefined || s === "" ? undefined : s;
  };
  const r = jobsQuerySchema.safeParse({ status: pick("status"), internship_type: pick("internship_type"), source_id: pick("source_id"), q: pick("q"), limit: pick("limit") ?? 50 });
  return r.success ? r.data : { limit: 50 };
}

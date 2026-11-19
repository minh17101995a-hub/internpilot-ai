/**
 * Pure helpers for the History page and the Jobs indicator. Mirrors public.prior_application_match() so the Jobs page
 * can evaluate 50 jobs against the 46 history rows in one query instead of 50 RPCs. Never merges, never marks submitted.
 */
import type { JobRow, PriorOpportunityRow } from "@/lib/db/types";

export function normaliseText(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim();
}

export function normaliseUrl(u: string | null | undefined): string | null {
  if (!u) return null;
  return u.toLowerCase().replace(/[?#].*$/, "").replace(/\/+$/, "");
}

/** Employer alias groups for cap counting and duplicate review (owner-reviewable, never auto-merged). */
export const EMPLOYER_GROUPS: Record<string, string> = { tiktok: "bytedance", bytedance: "bytedance", "tiktok shop": "bytedance" };

export function employerGroup(employerNormalized: string): string {
  return EMPLOYER_GROUPS[employerNormalized] ?? employerNormalized;
}

export type MatchLevel = "exact_key" | "exact_url" | "probable";
export type PriorMatch = { opportunity: PriorOpportunityRow; level: MatchLevel };

export function matchJobToHistory(job: Pick<JobRow, "canonical_key" | "original_url" | "employer" | "title">, history: PriorOpportunityRow[]): PriorMatch[] {
  const url = normaliseUrl(job.original_url);
  const emp = normaliseText(job.employer);
  const title = normaliseText(job.title);
  const out: PriorMatch[] = [];
  for (const o of history) {
    if (o.canonical_key && o.canonical_key === job.canonical_key) out.push({ opportunity: o, level: "exact_key" });
    else if (url && o.posting_url_normalized && o.posting_url_normalized === url) out.push({ opportunity: o, level: "exact_url" });
    else if (o.employer_normalized === emp && o.title_normalized === title) out.push({ opportunity: o, level: "probable" });
  }
  const rank = { exact_key: 0, exact_url: 1, probable: 2 } as const;
  return out.sort((a, b) => rank[a.level] - rank[b.level]);
}

/** What the Jobs page shows. Only a confirmed submission is "previously applied"; unknown is a warning; probable asks for review. */
export function priorIndicator(matches: PriorMatch[]): { tone: "ok" | "warn" | "neutral"; label: string } | null {
  if (matches.length === 0) return null;
  const m = matches[0];
  if (m.level !== "probable" && m.opportunity.submission_state === "submitted") return { tone: "ok", label: `previously applied${m.opportunity.submitted_on ? " " + m.opportunity.submitted_on : ""}` };
  if (m.level !== "probable") return { tone: "warn", label: m.opportunity.submission_state === "not_submitted" ? "in history: not submitted" : "possible prior application — review" };
  return { tone: "neutral", label: "probable match — owner review" };
}

const STOP = new Set(["intern", "internship", "and", "the", "of", "in", "2027", "h1", "2026"]);

/** Same-employer rows whose titles overlap (Jaccard ≥ 0.25) — shown as "possible duplicate"; the owner decides. */
export function nearDuplicates(rows: PriorOpportunityRow[]): Array<{ a: PriorOpportunityRow; b: PriorOpportunityRow; jaccard: number }> {
  const out: Array<{ a: PriorOpportunityRow; b: PriorOpportunityRow; jaccard: number }> = [];
  for (let i = 0; i < rows.length; i++) {
    for (let j = i + 1; j < rows.length; j++) {
      const a = rows[i], b = rows[j];
      if (a.employer_normalized !== b.employer_normalized) continue;
      const ta = new Set(a.title_normalized.split(" ").filter((t) => t && !STOP.has(t)));
      const tb = new Set(b.title_normalized.split(" ").filter((t) => t && !STOP.has(t)));
      const inter = [...ta].filter((t) => tb.has(t)).length;
      const union = new Set([...ta, ...tb]).size;
      const jac = union ? inter / union : 0;
      if (jac >= 0.25) out.push({ a, b, jaccard: Math.round(jac * 100) / 100 });
    }
  }
  return out;
}

export function groupCounts(rows: PriorOpportunityRow[]): Array<{ group: string; employers: string[]; total: number; submitted: number }> {
  const m = new Map<string, { employers: Set<string>; total: number; submitted: number }>();
  for (const r of rows) {
    const g = employerGroup(r.employer_normalized);
    const e = m.get(g) ?? { employers: new Set(), total: 0, submitted: 0 };
    e.employers.add(r.employer); e.total += 1; if (r.submission_state === "submitted") e.submitted += 1;
    m.set(g, e);
  }
  return [...m.entries()].map(([group, e]) => ({ group, employers: [...e.employers].sort(), total: e.total, submitted: e.submitted })).sort((a, b) => b.total - a.total || a.group.localeCompare(b.group));
}

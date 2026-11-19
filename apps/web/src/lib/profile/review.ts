/**
 * Pure helpers for the evidence-review workflow (Migration 005 switch-over). Review decisions go through the
 * owner-checked database function review_fact(); their history lives in evidence_fact_reviews and the fact carries
 * review_state / corroboration. source_ref holds provenance only (the pre-005 ` || review:` marker is retired).
 */
import type { EvidenceFactRow } from "@/lib/db/types";

export const EXCLUDED_EXERCISES = ["betterrate", "rewear", "refash"] as const;

export const REVIEW_STATE_LABEL: Record<string, { label: string; tone: "neutral" | "ok" | "warn" | "danger" }> = {
  pending: { label: "not yet reviewed", tone: "warn" },
  accepted: { label: "accepted", tone: "ok" },
  edited: { label: "edited (unverified)", tone: "neutral" },
  rejected: { label: "rejected", tone: "danger" },
  left_unverified: { label: "left unverified (explicit)", tone: "neutral" },
};

/** Evidence class from the source_ref prefix written by the import (T1..T4; 'T2-candidate' = not yet attested). */
export function evidenceClassOf(f: Pick<EvidenceFactRow, "evidence_class" | "source_ref">): "T1" | "T2" | "T3" | "T4" | "—" {
  if (f.evidence_class) return f.evidence_class;
  const p = f.source_ref.split(":", 1)[0];
  return p === "T1" || p === "T2" || p === "T3" || p === "T4" ? p : "—";
}

export type FactGroup = "professional" | "academic" | "education" | "other";

/** Professional experience is kept apart from academic skills / coursework (owner requirement A.9). */
export function factGroup(f: Pick<EvidenceFactRow, "category" | "claim">): FactGroup {
  if (f.category === "education") return "education";
  if (f.category === "experience" || f.category === "achievement" || f.category === "project" || f.category === "certification") return "professional";
  if (f.category === "skill") {
    const ctx = /\[(PROFESSIONAL|ACADEMIC|LEARNING|ACADEMIC_EXPOSURE|UNKNOWN)\]/.exec(f.claim)?.[1];
    return ctx === "PROFESSIONAL" ? "professional" : "academic";
  }
  return "other";
}

/** Quantified achievements stay flagged for stronger evidence (owner requirement A.8). */
export function needsStrongerEvidence(f: Pick<EvidenceFactRow, "category" | "claim">): boolean {
  return f.category === "achievement" && /\d/.test(f.claim);
}

export function mentionsExcludedExercise(text: string): boolean {
  const t = text.toLowerCase();
  return EXCLUDED_EXERCISES.some((x) => t.includes(x));
}

export const TRUST_LABEL: Record<string, { label: string; tone: "neutral" | "ok" | "warn" | "danger" }> = {
  unverified: { label: "unverified", tone: "warn" },
  cv_reported: { label: "CV-reported (unverified)", tone: "warn" },
  self_reported: { label: "self-reported (unverified)", tone: "warn" },
  owner_reported: { label: "owner-reported (unverified)", tone: "warn" },
  owner_attested: { label: "verified · owner attested", tone: "ok" },
  document_backed: { label: "verified · document-backed", tone: "ok" },
};

/**
 * Trust ladder (owner rule, 2026-10-26, rev 3): COMPATIBILITY is not CORROBORATION.
 *   documentCompatibility(category, claim, kind) — the CEILING a document KIND can reach for a claim (null = refused):
 *     original_cv → cv_match (any claim); portfolio → supporting_document (skill/project/achievement);
 *     transcript → independent (education/certification/[ACADEMIC] coursework); eligibility_document → independent
 *     (education); third_party_letter → independent (experience/achievement/project/skill).
 *   corroboration — what the owner's review of the CONTENTS established, stored by Migration 005 review_fact():
 *     cv_match | supporting_document | partial (compatible document, contents not confirmed) | independent (compatible
 *     third-party document + reviewed excerpt + value/period/scope confirmed + deterministic figure/year checks).
 * Nothing is promoted because a document is attached. The stored column is authoritative after Migration 005;
 * quantified achievements keep the warning unless corroboration === "independent".
 */
export type Corroboration = "none" | "cv_match" | "supporting_document" | "partial" | "independent";
export type Compatibility = "cv_match" | "supporting_document" | "independent";
export const EVIDENCE_DOCUMENT_KINDS = ["original_cv", "transcript", "portfolio", "eligibility_document", "third_party_letter"] as const;
export function documentCompatibility(category: string, claim: string, docKind: string | null | undefined): Compatibility | null {
  const academic = /^\s*\[academic\]/i.test(claim);
  switch (docKind) {
    case "original_cv": return "cv_match";
    case "portfolio": return ["skill", "project", "achievement"].includes(category) ? "supporting_document" : null;
    case "transcript": return ["education", "certification"].includes(category) || (["skill", "project"].includes(category) && academic) ? "independent" : null;
    case "eligibility_document": return category === "education" ? "independent" : null;
    case "third_party_letter": return ["experience", "achievement", "project", "skill"].includes(category) ? "independent" : null;
    default: return null;
  }
}
/** Document kinds whose ceiling is non-null for this claim (what the evidence selector offers). */
export function relevantDocumentKinds(f: Pick<EvidenceFactRow, "category" | "claim">): string[] {
  return EVIDENCE_DOCUMENT_KINDS.filter((k) => documentCompatibility(f.category, f.claim, k) !== null);
}
/**
 * Display value. After 005 the stored column is authoritative (pass it as `stored`); before 005 only the ceiling is
 * known and the contents were never reviewed, so a compatible non-CV document shows as `partial`, never `independent`.
 */
export function corroborationOf(f: Pick<EvidenceFactRow, "trust" | "evidence_document_id" | "category" | "claim"> & { corroboration?: Corroboration | null }, docKind: string | null | undefined, stored?: Corroboration | null): Corroboration {
  if (f.trust !== "document_backed" || !f.evidence_document_id) return "none";
  const value = stored ?? f.corroboration;
  if (value) return value;  // Migration 005 column is authoritative ('none' = incompatible document, re-review)
  // defensive fallback for a row without the column (should not occur after 005): never more than cv_match / partial
  const ceiling = documentCompatibility(f.category, f.claim, docKind);
  return ceiling === null ? "none" : ceiling === "cv_match" ? "cv_match" : "partial";
}
/** Mirror of public.excerpt_states_claim(): figures (years excluded when other figures exist) and the claim's year. */
export function excerptStatesClaim(claim: string, excerpt: string): { value: boolean; period: boolean; figures: string[]; years: string[] } {
  const norm = (t: string) => t.replace(/,/g, "");
  const figs = norm(claim).match(/[$€£]?\d+(?:\.\d+)?%?/g) ?? [];
  const years = figs.filter((x) => /^(19|20)\d\d$/.test(x));
  const nonyear = figs.filter((x) => !/^(19|20)\d\d$/.test(x));
  const ex = norm(excerpt);
  const value = nonyear.length === 0 || nonyear.some((x) => ex.includes(x));
  const period = years.length === 0 || !/(19|20)\d\d/.test(ex) || years.some((y) => ex.includes(y));
  return { value, period, figures: nonyear, years };
}
export type EvidenceReview = { excerpt: string; location?: string; value_confirmed: boolean; period_confirmed: boolean; scope_confirmed: boolean };
/** What review_fact() will record for an accept with a document — same decision table as the SQL (null = refused). */
export function expectedCorroboration(f: Pick<EvidenceFactRow, "category" | "claim">, docKind: string, evidence: EvidenceReview): { result: Corroboration | null; reason?: string } {
  const ceiling = documentCompatibility(f.category, f.claim, docKind);
  if (!ceiling) return { result: null, reason: `a ${docKind} cannot corroborate a ${f.category} claim` };
  if (evidence.excerpt.trim().length < 20) return { result: null, reason: "an excerpt of at least 20 characters is required" };
  if (ceiling !== "independent") return { result: ceiling };
  if (!(evidence.value_confirmed && evidence.period_confirmed && evidence.scope_confirmed)) return { result: "partial", reason: "value, period and scope not all confirmed — warning retained" };
  const chk = excerptStatesClaim(f.claim, evidence.excerpt);
  if (!chk.value) return { result: null, reason: `the excerpt does not contain the claim's figure (${chk.figures.join(", ")})` };
  if (!chk.period) return { result: null, reason: `the excerpt names a different period than the claim (${chk.years.join(", ")})` };
  return { result: "independent" };
}
export const CORROBORATION_LABEL: Record<Corroboration, { label: string; tone: "neutral" | "ok" | "warn" }> = {
  none: { label: "document not relevant to this claim — re-review", tone: "warn" },
  cv_match: { label: "CV match — the CV states it; not independent corroboration", tone: "warn" },
  supporting_document: { label: "supporting document (owner-produced); not independent", tone: "neutral" },
  partial: { label: "document attached — contents not confirmed for this claim (re-review with excerpt)", tone: "warn" },
  independent: { label: "independently corroborated — reviewed excerpt confirms value, period and scope", tone: "ok" },
};
/** The stronger-evidence recommendation is cleared only by reviewed, relevant independent corroboration. */
export function stillNeedsStrongerEvidence(f: Pick<EvidenceFactRow, "category" | "claim">, corroboration: Corroboration): boolean {
  return needsStrongerEvidence(f) && corroboration !== "independent";
}

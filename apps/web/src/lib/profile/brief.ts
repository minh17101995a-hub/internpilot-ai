/**
 * Career-brief merge rules (owner decision 2026-10-28, UAT Observation E: MERGE, not overwrite).
 *
 * A profile version's `career_brief` jsonb holds several families of keys written by different paths:
 *   - the Career brief form (CAREER_BRIEF_FORM_KEYS) — targeting preferences the owner edits directly;
 *   - the eligibility checklist (RESERVED_BRIEF_KEYS) — written only by the checklist save;
 *   - historical context imported with the candidate package (e.g. education, positioning, school_rules, work_auth,
 *     internship_window_reported, credit_bearing_minimum_weeks_reported, preferred_duration_months, targeting) — never
 *     written by any form; kept as context, never read as confirmed eligibility (hard statuses live in their own
 *     columns and change only through set_profile_eligibility with an attestation).
 *
 * Rules: every key the form submits (including one cleared to "" / []) takes the owner's new value; every key the form
 * does not submit is carried over unchanged from the LATEST version only — nothing is reached back for from older
 * versions (a key already absent from the latest version stays absent; restoring it is a separate, owner-reviewed
 * decision, never an automatic side effect of saving). The brief form can never write a reserved checklist key.
 */
import type { CareerBrief } from "@/lib/validation/profile";

export const CAREER_BRIEF_FORM_KEYS = [
  "target_market",
  "target_start",
  "target_duration_months",
  "tracks",
  "excluded_tracks",
  "preferred_companies",
  "excluded_companies",
  "notes",
] as const;

export const RESERVED_BRIEF_KEYS = ["eligibility_checklist", "eligibility_checklist_saved_on"] as const;

/** Imported-context keys that may exist in a brief; listed so the UI and the recovery proposal can name them. */
export const IMPORTED_CONTEXT_KEYS = [
  "education",
  "positioning",
  "school_rules",
  "work_auth",
  "internship_window_reported",
  "credit_bearing_minimum_weeks_reported",
  "preferred_duration_months",
  "targeting",
] as const;

export type BriefJson = Record<string, unknown>;

/** Merge the owner's edited Career brief into the latest stored brief. Pure; the caller persists the result. */
export function mergeCareerBrief(latest: BriefJson | null | undefined, edited: CareerBrief): BriefJson {
  const patch: BriefJson = {};
  for (const k of CAREER_BRIEF_FORM_KEYS) {
    const v = (edited as BriefJson)[k];
    if (v !== undefined) patch[k] = v; // undefined = not provided → keep; null / "" / [] = explicitly cleared → replace
  }
  return mergeBriefPatch(latest, patch);
}

/** Generic merge used by every path that writes a new version: latest keys kept, patch keys replaced. */
export function mergeBriefPatch(latest: BriefJson | null | undefined, patch: BriefJson): BriefJson {
  return { ...(latest ?? {}), ...patch };
}

/** Refuse a brief-form patch that tries to write checklist keys (defence in depth; the schema is strict already). */
export function assertNoReservedKeys(patch: BriefJson): void {
  for (const k of RESERVED_BRIEF_KEYS) {
    if (k in patch) throw new Error(`VALIDATION: ${k} cannot be written by the career brief form`);
  }
}

/** Keys of `latest` that the merged result no longer carries (should always be empty for a merge). */
export function droppedKeys(latest: BriefJson | null | undefined, merged: BriefJson): string[] {
  return Object.keys(latest ?? {}).filter((k) => !(k in merged));
}

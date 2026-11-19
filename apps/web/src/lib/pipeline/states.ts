/**
 * InternPilot 2.0 pipeline: pure helpers for the review pages. No database, no clock, no network.
 * The transition table is generated from the worker's state machine (transitions.json); the database enforces the
 * same rules again (proposal 007), so nothing here is the only guard.
 */
import { createHash } from "node:crypto";
import { z } from "zod";
import table from "./transitions.json";

export type PipelineState = (typeof table.states)[number];
export const MIN_REASON = table.min_reason_length;

export const STATE_LABEL: Record<string, string> = {
  DISCOVERED: "Discovered", JD_VERIFIED: "Posting verified", EVALUATED: "Evaluated", SHORTLISTED: "Shortlisted",
  CV_DRAFTED: "CV drafted", QA_PASSED: "CV passed QA", READY_FOR_OWNER_REVIEW: "CV ready for your review",
  OWNER_REVIEWED: "Reviewed by you", SUBMITTED_USER_CONFIRMED: "Submitted (confirmed by you)", INELIGIBLE: "Not eligible",
  NEEDS_CONFIRMATION: "Needs your decision", SOURCE_LIMITED: "Posting not readable", ARCHIVED: "Archived",
  QA_FAILED: "CV failed QA", REJECTED_BY_OWNER: "Rejected by you", CLOSED: "Closed", DUPLICATE: "Already on record",
};

export function stateTone(state: string): "neutral" | "ok" | "warn" | "danger" {
  if (state === "SUBMITTED_USER_CONFIRMED" || state === "READY_FOR_OWNER_REVIEW" || state === "OWNER_REVIEWED" || state === "QA_PASSED") return "ok";
  if (state === "INELIGIBLE" || state === "QA_FAILED") return "danger";
  if (state === "NEEDS_CONFIRMATION" || state === "SOURCE_LIMITED" || state === "SHORTLISTED" || state === "CV_DRAFTED") return "warn";
  return "neutral";
}

/** Which page section an opportunity belongs to. */
export const QUEUES = {
  cvReview: ["READY_FOR_OWNER_REVIEW", "QA_PASSED", "OWNER_REVIEWED"],
  shortlist: ["SHORTLISTED", "CV_DRAFTED", "QA_FAILED"],
  decide: ["NEEDS_CONFIRMATION", "SOURCE_LIMITED"],
  closedOut: ["INELIGIBLE", "ARCHIVED", "REJECTED_BY_OWNER", "CLOSED", "DUPLICATE", "SUBMITTED_USER_CONFIRMED"],
} as const;

export type OwnerAction = "mark_reviewed" | "reject" | "confirm_submitted" | "override_shortlist" | "request_new_cv";
const ACTION_TARGET: Record<OwnerAction, string> = {
  mark_reviewed: "OWNER_REVIEWED", reject: "REJECTED_BY_OWNER", confirm_submitted: "SUBMITTED_USER_CONFIRMED",
  override_shortlist: "SHORTLISTED", request_new_cv: "CV_DRAFTED",
};

export function canMove(from: string, to: string): boolean {
  return table.transitions.some((t) => t.from === from && t.to === to);
}

/**
 * What the owner may do from a state. A mandatory eligibility conflict can never be shortlisted, by anyone.
 * `request_new_cv` is listed for completeness of the table but is not offered: a new CV version is a worker task.
 */
export function ownerActions(state: string, hardConflict: boolean): OwnerAction[] {
  const out: OwnerAction[] = [];
  for (const a of ["mark_reviewed", "confirm_submitted", "override_shortlist", "reject"] as OwnerAction[]) {
    if (!canMove(state, ACTION_TARGET[a])) continue;
    if (a === "override_shortlist" && (hardConflict || !table.transitions.some((t) => t.from === state && t.to === "SHORTLISTED" && t.is_override))) continue;
    out.push(a);
  }
  return out;
}

export function actionTarget(a: OwnerAction): string {
  return ACTION_TARGET[a];
}

/** Stable key for one owner decision: retrying the same form never records it twice. */
export function transitionKey(jobId: string, to: string, payload: Record<string, unknown>): string {
  const body = JSON.stringify([jobId, to, Object.keys(payload).sort().map((k) => [k, payload[k]])]);
  return createHash("sha256").update(body).digest("hex");
}

/** Only an https address is ever offered as the employer's page. */
export function safeHttpsUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "https:" && u.hostname ? u.toString() : null;
  } catch {
    return null;
  }
}

const id = z.string().uuid();
const reason = z.string().trim().min(MIN_REASON, `Write at least ${MIN_REASON} characters.`).max(500);

export const reviewedSchema = z.object({ job_id: id, resume_version: z.coerce.number().int().min(1), cv_sha256: z.string().regex(/^[0-9a-f]{64}$/) });
export const rejectSchema = z.object({ job_id: id, reason });
export const overrideSchema = z.object({ job_id: id, evaluation_sha256: z.string().regex(/^[0-9a-f]{64}$/), reason });
export const submittedSchema = z.object({
  job_id: id,
  owner_statement: z.string().trim().min(MIN_REASON, `Write at least ${MIN_REASON} characters in your own words.`).max(500),
  confirmed_on: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Choose the date you submitted."),
  confirm: z.literal(true, { message: "Tick the box to confirm that you submitted the application yourself." }),
});

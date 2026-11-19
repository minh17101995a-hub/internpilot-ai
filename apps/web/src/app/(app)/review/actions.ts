"use server";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError } from "@/lib/errors";
import { pipelineTransition } from "@/lib/db/pipeline";
import { overrideSchema, rejectSchema, reviewedSchema, submittedSchema, transitionKey } from "@/lib/pipeline/states";
import type { ActionResult } from "../profile/actions";

function fail(err: unknown): ActionResult<never> {
  if (err instanceof z.ZodError) {
    const fieldErrors: Record<string, string[]> = {};
    for (const i of err.issues) fieldErrors[i.path.join(".") || "_"] = [...(fieldErrors[i.path.join(".") || "_"] ?? []), i.message];
    return { ok: false, code: "VALIDATION", message: "Please fix the highlighted fields.", fieldErrors };
  }
  if (err instanceof AppError) return { ok: false, code: err.code, message: err.message };
  return { ok: false, code: "INTERNAL", message: "Something went wrong." };
}

const s = (fd: FormData, k: string) => (fd.get(k) == null ? "" : String(fd.get(k)));

async function move(jobId: string, to: string, payload: Record<string, unknown>, message: string): Promise<ActionResult> {
  const ctx = await requireOwner();
  const r = await pipelineTransition(ctx, jobId, to, payload, transitionKey(jobId, to, payload));
  revalidatePath("/review");
  revalidatePath(`/review/${jobId}`);
  revalidatePath("/pipeline");
  return { ok: true, message: r.applied ? message : "Already recorded." };
}

export async function markReviewedAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const i = reviewedSchema.parse({ job_id: s(fd, "job_id"), resume_version: s(fd, "resume_version"), cv_sha256: s(fd, "cv_sha256") });
    return await move(i.job_id, "OWNER_REVIEWED", { resume_version: i.resume_version, cv_sha256: i.cv_sha256 }, "Marked as reviewed by you. Nothing has been sent to the employer.");
  } catch (e) {
    return fail(e);
  }
}

export async function rejectAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const i = rejectSchema.parse({ job_id: s(fd, "job_id"), reason: s(fd, "reason") });
    return await move(i.job_id, "REJECTED_BY_OWNER", { reason: i.reason }, "Rejected. The role will not be recommended again unless you reopen it.");
  } catch (e) {
    return fail(e);
  }
}

export async function overrideShortlistAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const i = overrideSchema.parse({ job_id: s(fd, "job_id"), evaluation_sha256: s(fd, "evaluation_sha256"), reason: s(fd, "reason") });
    return await move(i.job_id, "SHORTLISTED", { evaluation_sha256: i.evaluation_sha256, reason: i.reason }, "Moved to the shortlist on your decision (recorded with your reason).");
  } catch (e) {
    return fail(e);
  }
}

/** The only way an application becomes "submitted": the owner says so, in their own words, with the date. */
export async function confirmSubmittedAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const i = submittedSchema.parse({ job_id: s(fd, "job_id"), owner_statement: s(fd, "owner_statement"), confirmed_on: s(fd, "confirmed_on"), confirm: fd.get("confirm") === "on" });
    return await move(i.job_id, "SUBMITTED_USER_CONFIRMED", { owner_statement: i.owner_statement, confirmed_at: i.confirmed_on, source: "owner_form" }, "Recorded as submitted by you. This is final.");
  } catch (e) {
    return fail(e);
  }
}

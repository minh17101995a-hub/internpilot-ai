"use server";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError } from "@/lib/errors";
import * as db from "@/lib/db/history";
import { linkOpportunitySchema, notSubmittedSchema, recordSubmissionSchema, setProgressSchema } from "@/lib/validation/history";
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

function done(id: string, message: string): ActionResult {
  revalidatePath("/history");
  revalidatePath(`/history/${id}`);
  revalidatePath("/jobs");
  return { ok: true, message };
}

export async function linkOpportunityAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const i = linkOpportunitySchema.parse({ id: s(fd, "id"), posting_url: s(fd, "posting_url"), ats_requisition_id: s(fd, "ats_requisition_id"), canonical_key: s(fd, "canonical_key"), job_id: s(fd, "job_id"), cv_document_id: s(fd, "cv_document_id") });
    await db.linkOpportunity(ctx, i);
    return done(i.id, "Identity / CV linked (audited).");
  } catch (e) {
    return fail(e);
  }
}

export async function recordSubmissionAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const i = recordSubmissionSchema.parse({ id: s(fd, "id"), submitted_on: s(fd, "submitted_on"), evidence_document_id: s(fd, "evidence_document_id"), attestation_text: s(fd, "attestation_text"), attest: fd.get("attest") === "on" });
    await db.recordSubmission(ctx, { id: i.id, submitted_on: i.submitted_on, evidence_document_id: i.evidence_document_id || undefined, attestation_text: i.evidence_document_id ? undefined : i.attestation_text });
    return done(i.id, "Submission recorded with evidence. This row now counts as a confirmed application.");
  } catch (e) {
    return fail(e);
  }
}

export async function setProgressAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const i = setProgressSchema.parse({ id: s(fd, "id"), state: s(fd, "state"), occurred_on: s(fd, "occurred_on"), note: s(fd, "note") });
    await db.setProgress(ctx, i);
    return done(i.id, `Progress set to ${i.state}.`);
  } catch (e) {
    return fail(e);
  }
}

export async function setNotSubmittedAction(_prev: ActionResult | undefined, fd: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const i = notSubmittedSchema.parse({ id: s(fd, "id"), note: s(fd, "note") });
    await db.setNotSubmitted(ctx, i);
    return done(i.id, "Marked as not submitted.");
  } catch (e) {
    return fail(e);
  }
}

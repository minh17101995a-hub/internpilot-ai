"use server";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError } from "@/lib/errors";
import * as db from "@/lib/db/profile";
import { careerBriefSchema, eligibilitySchema, factSchema, markUploadedSchema, uploadRequestSchema, factReviewSchema, eligibilityChecklistSchema } from "@/lib/validation/profile";
import { buildChecklistFromForm } from "@/lib/profile/evidence";
import { expectedCorroboration, mentionsExcludedExercise } from "@/lib/profile/review";

export type ActionResult<T = undefined> = { ok: true; data?: T; message?: string } | { ok: false; code: string; message: string; fieldErrors?: Record<string, string[]> };

function fail(err: unknown): ActionResult<never> {
  if (err instanceof z.ZodError) {
    const fieldErrors: Record<string, string[]> = {};
    for (const i of err.issues) fieldErrors[i.path.join(".") || "_"] = [...(fieldErrors[i.path.join(".") || "_"] ?? []), i.message];
    return { ok: false, code: "VALIDATION", message: "Please fix the highlighted fields.", fieldErrors };
  }
  if (err instanceof AppError) return { ok: false, code: err.code, message: err.message };
  return { ok: false, code: "INTERNAL", message: "Something went wrong." };
}

const lines = (v: FormDataEntryValue | null) =>
  String(v ?? "")
    .split(/\r?\n|,/)
    .map((s) => s.trim())
    .filter(Boolean);

export async function saveCareerBrief(_prev: ActionResult | undefined, formData: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const brief = careerBriefSchema.parse({
      target_market: formData.get("target_market") || "Singapore",
      target_start: formData.get("target_start") || "",
      target_duration_months: formData.get("target_duration_months") || null, // the form always posts the field: empty = explicitly cleared
      tracks: lines(formData.get("tracks")),
      excluded_tracks: lines(formData.get("excluded_tracks")),
      preferred_companies: lines(formData.get("preferred_companies")),
      excluded_companies: lines(formData.get("excluded_companies")),
      notes: formData.get("notes") || "",
    });
    // MERGE (Observation E): form keys replace, every other key of the latest version is carried over; never overwrite.
    await db.createProfileVersionMergedBrief(ctx, brief);
    revalidatePath("/profile");
    return { ok: true, message: "Saved as a new profile version (other profile fields preserved)." };
  } catch (e) {
    return fail(e);
  }
}

export async function saveEligibility(_prev: ActionResult | undefined, formData: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const input = eligibilitySchema.parse({
      work_auth_status: formData.get("work_auth_status"),
      school_eligibility_status: formData.get("school_eligibility_status"),
      availability_start: formData.get("availability_start") || "",
      availability_end: formData.get("availability_end") || "",
      attestation: formData.get("attestation") === "on",
      attestation_text: formData.get("attestation_text") || "",
    });
    await db.setEligibility(ctx, input);
    revalidatePath("/profile");
    return { ok: true, message: "Eligibility recorded with an audit event." };
  } catch (e) {
    return fail(e);
  }
}

export async function addFact(_prev: ActionResult | undefined, formData: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const profile = await db.getLatestProfile(ctx);
    if (!profile) throw new AppError("STATE_CONFLICT", "Save a career brief first to create your profile.");
    const input = factSchema.parse({ category: formData.get("category"), claim: formData.get("claim"), source_ref: formData.get("source_ref") });
    await db.addFact(ctx, profile.id, input);
    revalidatePath("/profile");
    return { ok: true, message: "Fact added (unverified)." };
  } catch (e) {
    return fail(e);
  }
}

export async function setFactVerified(formData: FormData): Promise<void> {
  const ctx = await requireOwner();
  const id = z.string().uuid().parse(formData.get("fact_id"));
  const verified = formData.get("verified") === "true";
  await db.setFactVerified(ctx, id, verified);
  revalidatePath("/profile");
}

export async function requestUpload(input: unknown): Promise<ActionResult<db.UploadGrant>> {
  try {
    const ctx = await requireOwner();
    const req = uploadRequestSchema.parse(input);
    const grant = await db.registerUpload(ctx, req);
    return { ok: true, data: grant };
  } catch (e) {
    return fail(e);
  }
}

export async function confirmUpload(input: unknown): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const { document_id, sha256 } = markUploadedSchema.parse(input);
    const checked = await db.verifyAndMarkUploaded(ctx, document_id, sha256); // the server reads the stored bytes back
    revalidatePath("/profile");
    if (!checked.ok) return { ok: false, code: "VALIDATION", message: checked.message };
    return { ok: true, message: "Upload checked and recorded." };
  } catch (e) {
    return fail(e);
  }
}

// ---- P3-A: evidence review and eligibility checklist -----------------------------------------------------------------

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

/**
 * One review decision per call, through Migration 005 review_fact(): owner-checked, audited, append-only history.
 * Accept with a document requires the reviewed excerpt and the value/period/scope confirmations; the server validates
 * the same decision table first so a refusal is explained before the database refuses it again.
 */
export async function reviewFact(_prev: ActionResult | undefined, formData: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const input = factReviewSchema.parse({
      fact_id: formData.get("fact_id"), decision: formData.get("decision"), document_id: formData.get("document_id") || "",
      claim: formData.get("claim") || "", note: formData.get("note") || "",
      excerpt: formData.get("excerpt") || "", location: formData.get("location") || "",
      value_confirmed: formData.get("value_confirmed") === "on", period_confirmed: formData.get("period_confirmed") === "on", scope_confirmed: formData.get("scope_confirmed") === "on",
    });
    const facts = await db.listFacts(ctx);
    const fact = facts.find((f) => f.id === input.fact_id);
    if (!fact) throw new AppError("NOT_FOUND");
    if (mentionsExcludedExercise(fact.claim) || mentionsExcludedExercise(input.claim ?? "")) {
      throw new AppError("VALIDATION", "Exercise A, Exercise B and Exercise C are excluded from professional CV evidence and cannot be verified.");
    }
    let evidence: db.ReviewFactInput["evidence"] = null;
    let expected = "";
    if (input.decision === "accept" && input.document_id) {
      const docs = await db.listDocuments(ctx);
      const doc = docs.find((d) => d.id === input.document_id && d.status === "uploaded");
      if (!doc) throw new AppError("VALIDATION", "Choose an uploaded document of yours.");
      evidence = { excerpt: (input.excerpt ?? "").trim(), location: input.location || undefined, value_confirmed: input.value_confirmed, period_confirmed: input.period_confirmed, scope_confirmed: input.scope_confirmed };
      const verdict = expectedCorroboration(fact, doc.kind, evidence);
      if (verdict.result === null) throw new AppError("VALIDATION", `Not accepted as evidence: ${verdict.reason}.`);
      expected = verdict.result;
    }
    await db.reviewFactRpc(ctx, { fact_id: fact.id, decision: input.decision, document_id: input.document_id || null, claim: input.decision === "edit" ? (input.claim ?? "").trim() : null, note: input.note || null, evidence });
    revalidatePath("/profile");
    revalidatePath("/profile/review");
    const suffix = input.decision === "accept" ? (input.document_id ? ` (${expected.replace("_", " ")})` : " (owner attested)") : "";
    return { ok: true, message: `Recorded: ${input.decision.replace("_", " ")}${suffix}.` };
  } catch (e) {
    return fail(e);
  }
}

/**
 * Eligibility checklist E1–E11 → new profile version (career_brief.eligibility_checklist) plus the two hard statuses
 * through set_profile_eligibility (attestation text required for owner_confirmed). Nothing is inferred.
 */
export async function saveEligibilityChecklist(_prev: ActionResult | undefined, formData: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const checklist = eligibilityChecklistSchema.parse(buildChecklistFromForm(formData)); // P3-C: E4 rule, E5 hours, E8 month/provenance kept
    const hard = eligibilitySchema.parse({
      work_auth_status: formData.get("work_auth_status"), school_eligibility_status: formData.get("school_eligibility_status"),
      availability_start: formData.get("availability_start") || "", availability_end: formData.get("availability_end") || "",
      attestation: formData.get("attestation") === "on", attestation_text: formData.get("attestation_text") || "",
    });
    await db.createProfileVersionMerged(ctx, { eligibility_checklist: checklist, eligibility_checklist_saved_on: today() });
    await db.setEligibility(ctx, hard);
    revalidatePath("/profile");
    return { ok: true, message: "Eligibility checklist saved as a new profile version; hard statuses recorded with an audit event." };
  } catch (e) {
    return fail(e);
  }
}

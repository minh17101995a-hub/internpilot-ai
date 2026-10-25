"use server";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError } from "@/lib/errors";
import * as db from "@/lib/db/profile";
import { careerBriefSchema, eligibilitySchema, factSchema, markUploadedSchema, uploadRequestSchema } from "@/lib/validation/profile";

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
      target_duration_months: formData.get("target_duration_months") || undefined,
      tracks: lines(formData.get("tracks")),
      excluded_tracks: lines(formData.get("excluded_tracks")),
      preferred_companies: lines(formData.get("preferred_companies")),
      excluded_companies: lines(formData.get("excluded_companies")),
      notes: formData.get("notes") || "",
    });
    await db.createProfileVersion(ctx, brief);
    revalidatePath("/profile");
    return { ok: true, message: "Saved as a new profile version." };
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
    await db.markUploaded(ctx, document_id, sha256);
    revalidatePath("/profile");
    return { ok: true, message: "Upload recorded." };
  } catch (e) {
    return fail(e);
  }
}

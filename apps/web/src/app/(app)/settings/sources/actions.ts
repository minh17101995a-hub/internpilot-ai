"use server";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError } from "@/lib/errors";
import { upsertSource } from "@/lib/db/jobs";
import { jobSourceInputSchema } from "@/lib/validation/sources";
import type { ActionResult } from "@/app/(app)/profile/actions";

function fail(e: unknown): ActionResult {
  if (e instanceof z.ZodError) return { ok: false, code: "VALIDATION", message: e.issues.map((i) => i.message).join("; ") };
  if (e instanceof AppError) return { ok: false, code: e.code, message: e.message };
  return { ok: false, code: "INTERNAL", message: "Something went wrong." };
}

export async function addSource(_prev: ActionResult | undefined, formData: FormData): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const input = jobSourceInputSchema.parse({
      provider: formData.get("provider"),
      site_token: formData.get("site_token"),
      company_name: formData.get("company_name") || "",
      region: formData.get("region") || "us",
      enabled: formData.get("enabled") === "on",
    });
    await upsertSource(ctx, input);
    revalidatePath("/settings/sources");
    revalidatePath("/jobs");
    return { ok: true, message: `Saved ${input.provider}:${input.site_token}${input.enabled ? " (enabled)" : " (disabled)"}.` };
  } catch (e) {
    return fail(e);
  }
}

export async function setSourceEnabled(formData: FormData): Promise<void> {
  const ctx = await requireOwner();
  const input = jobSourceInputSchema.parse({
    provider: formData.get("provider"),
    site_token: formData.get("site_token"),
    company_name: formData.get("company_name") || "",
    region: formData.get("region") || "us",
    enabled: formData.get("enabled") === "true",
  });
  await upsertSource(ctx, input);
  revalidatePath("/settings/sources");
  revalidatePath("/jobs");
}

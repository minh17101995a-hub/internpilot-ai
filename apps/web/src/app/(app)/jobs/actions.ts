"use server";
import { revalidatePath } from "next/cache";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError } from "@/lib/errors";
import { enqueueScan } from "@/lib/db/jobs";
import type { ActionResult } from "@/app/(app)/profile/actions";

export async function scanNow(): Promise<ActionResult> {
  try {
    const ctx = await requireOwner();
    const r = await enqueueScan(ctx);
    revalidatePath("/jobs");
    return { ok: true, message: r.reused ? `A scan is already ${r.status} for this minute.` : "Scan queued for the worker. Results appear once it runs." };
  } catch (e) {
    if (e instanceof AppError) return { ok: false, code: e.code, message: e.message };
    return { ok: false, code: "INTERNAL", message: "Could not queue the scan." };
  }
}

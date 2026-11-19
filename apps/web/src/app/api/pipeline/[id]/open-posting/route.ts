import { randomUUID } from "node:crypto";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError, toResponse } from "@/lib/errors";
import { getPipelineItem, pipelineEvent } from "@/lib/db/pipeline";
import { safeHttpsUrl } from "@/lib/pipeline/states";

/**
 * GET /api/pipeline/{job id}/open-posting: 302 to the employer's official posting (https only).
 * It records that the link was opened. It never changes the state: opening a posting is not an application.
 */
export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  const requestId = randomUUID();
  try {
    const ctx = await requireOwner();
    const { id } = await context.params;
    if (!z.string().uuid().safeParse(id).success) throw new AppError("NOT_FOUND");
    const { item } = await getPipelineItem(ctx, id);
    const url = safeHttpsUrl(item?.job?.original_url);
    if (!item || !url) throw new AppError("NOT_FOUND");
    await pipelineEvent(ctx, id, "apply_link_opened", { request_id: requestId }, `apply_link_opened:${requestId}`);
    return new Response(null, { status: 302, headers: { location: url, "cache-control": "no-store", "referrer-policy": "no-referrer", "x-request-id": requestId } });
  } catch (err) {
    return toResponse(err, requestId);
  }
}

import { randomUUID } from "node:crypto";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { AppError, toResponse } from "@/lib/errors";
import { getDocumentDownloadUrl } from "@/lib/db/profile";

/** GET /api/profile/documents/{id}/download — 302 to a 60-second signed URL; 404 for other owners' ids. */
export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  const requestId = randomUUID();
  try {
    const ctx = await requireOwner();
    const { id } = await context.params;
    const parsed = z.string().uuid().safeParse(id);
    if (!parsed.success) throw new AppError("NOT_FOUND");
    const { url } = await getDocumentDownloadUrl(ctx, parsed.data);
    return new Response(null, { status: 302, headers: { location: url, "cache-control": "no-store", "x-request-id": requestId } });
  } catch (err) {
    return toResponse(err, requestId);
  }
}

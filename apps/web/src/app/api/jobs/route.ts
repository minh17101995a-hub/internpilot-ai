import { randomUUID } from "node:crypto";
import { requireOwner } from "@/lib/auth/require-owner";
import { toResponse } from "@/lib/errors";
import { listJobs } from "@/lib/db/jobs";
import { parseJobsQuery } from "@/lib/validation/sources";

/** GET /api/jobs — docs/API_ENDPOINTS.md §1 (read-only, owner session, RLS). */
export async function GET(request: Request) {
  const requestId = randomUUID();
  try {
    const ctx = await requireOwner();
    const q = parseJobsQuery(Object.fromEntries(new URL(request.url).searchParams));
    const items = await listJobs(ctx, q);
    return Response.json({ items: items.map((j) => ({ ...j, description_text: undefined })), next_cursor: null }, { headers: { "x-request-id": requestId, "cache-control": "no-store" } });
  } catch (err) {
    return toResponse(err, requestId);
  }
}

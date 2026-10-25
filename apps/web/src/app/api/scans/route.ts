import { randomUUID } from "node:crypto";
import { assertSameOrigin, requireOwner } from "@/lib/auth/require-owner";
import { toResponse } from "@/lib/errors";
import { enqueueScan } from "@/lib/db/jobs";

/** POST /api/scans — docs/API_ENDPOINTS.md §2: enqueue scan_manual (202), idempotent per minute (200 on reuse). */
export async function POST(request: Request) {
  const requestId = randomUUID();
  try {
    assertSameOrigin(request);
    const ctx = await requireOwner();
    const r = await enqueueScan(ctx);
    return Response.json(r, { status: r.reused ? 200 : 202, headers: { "x-request-id": requestId } });
  } catch (err) {
    return toResponse(err, requestId);
  }
}

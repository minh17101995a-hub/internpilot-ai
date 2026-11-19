import { randomUUID } from "node:crypto";
import { assertSameOrigin, requireOwner } from "@/lib/auth/require-owner";
import { AppError, toResponse } from "@/lib/errors";
import { registerUpload } from "@/lib/db/profile";
import { uploadRequestSchema } from "@/lib/validation/profile";

/** POST /api/profile/cv-upload — docs/API_ENDPOINTS.md §2. Returns a signed upload grant for an opaque key. */
export async function POST(request: Request) {
  const requestId = randomUUID();
  try {
    assertSameOrigin(request);
    const ctx = await requireOwner();
    if ((request.headers.get("content-length") ?? "0") > "65536") throw new AppError("VALIDATION", "Body too large");
    const body = uploadRequestSchema.safeParse(await request.json().catch(() => null));
    if (!body.success) throw new AppError("VALIDATION", "Invalid upload request", { issues: body.error.issues.map((i) => ({ path: i.path.join("."), message: i.message })) });
    const grant = await registerUpload(ctx, body.data);
    return Response.json({ document_id: grant.document_id, storage_key: grant.storage_key, bucket: grant.bucket, token: grant.token }, { status: 201, headers: { "x-request-id": requestId } });
  } catch (err) {
    return toResponse(err, requestId);
  }
}

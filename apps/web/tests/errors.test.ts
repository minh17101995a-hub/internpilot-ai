import { describe, expect, it } from "vitest";
import { AppError, fromDbError, toResponse } from "@/lib/errors";

describe("fromDbError", () => {
  it("maps function error codes to HTTP semantics without leaking SQL", async () => {
    expect(fromDbError({ message: "NOT_OWNER" }).status).toBe(403);
    expect(fromDbError({ message: "HASH_MISMATCH" }).status).toBe(409);
    expect(fromDbError({ message: "STATE_CONFLICT: package is approved" }).status).toBe(409);
    expect(fromDbError({ message: "SUBMISSION_DISABLED: execute_application cannot be enqueued" }).status).toBe(403);
    expect(fromDbError({ message: "ATTESTATION_REQUIRED: owner_confirmed needs explicit attestation text" }).code).toBe("VALIDATION");
    expect(fromDbError({ message: 'new row violates row-level security policy for table "x"' }).status).toBe(403);
    const internal = fromDbError({ message: 'syntax error at or near "select" in function foo' });
    expect(internal.status).toBe(500);
    const body = await toResponse(internal, "rid").json();
    expect(JSON.stringify(body)).not.toContain("syntax error");
    expect(body.error.request_id).toBe("rid");
  });
  it("AppError carries status", () => {
    expect(new AppError("UNAUTHENTICATED").status).toBe(401);
  });
});

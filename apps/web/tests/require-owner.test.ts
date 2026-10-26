import { beforeEach, describe, expect, it, vi } from "vitest";

const getClaims = vi.fn();
const { connection } = vi.hoisted(() => ({ connection: vi.fn(async (): Promise<void> => undefined) }));
vi.mock("@/lib/supabase/server", () => ({ createClient: async () => ({ auth: { getClaims } }) }));
vi.mock("next/server", () => ({ connection }));

import { assertSameOrigin, requireOwner } from "@/lib/auth/require-owner";

describe("requireOwner", () => {
  beforeEach(() => { getClaims.mockReset(); connection.mockClear(); });
  it("awaits the request boundary (connection) before verifying claims", async () => {
    const order: string[] = [];
    connection.mockImplementationOnce(async () => { order.push("connection"); });
    getClaims.mockImplementationOnce(async () => { order.push("getClaims"); return { data: null, error: { message: "no session" } }; });
    await expect(requireOwner()).rejects.toMatchObject({ code: "UNAUTHENTICATED" });
    expect(order).toEqual(["connection", "getClaims"]);
  });
  it("401 without a verified session", async () => {
    getClaims.mockResolvedValue({ data: null, error: { message: "no session" } });
    await expect(requireOwner()).rejects.toMatchObject({ code: "UNAUTHENTICATED", status: 401 });
  });
  it("403 for a signed-in user who is not the owner", async () => {
    getClaims.mockResolvedValue({ data: { claims: { sub: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2" } }, error: null });
    await expect(requireOwner()).rejects.toMatchObject({ code: "NOT_OWNER", status: 403 });
  });
  it("returns the owner context for the configured owner", async () => {
    getClaims.mockResolvedValue({ data: { claims: { sub: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1" } }, error: null });
    const ctx = await requireOwner();
    expect(ctx.userId).toBe("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1");
  });
});

describe("assertSameOrigin", () => {
  it("refuses cross-origin and missing origins", () => {
    expect(() => assertSameOrigin(new Request("http://localhost:3000/api/x", { headers: { origin: "https://evil.example" } }))).toThrow(/Cross-origin/);
    expect(() => assertSameOrigin(new Request("http://localhost:3000/api/x"))).toThrow(/Missing Origin/);
    expect(() => assertSameOrigin(new Request("http://localhost:3000/api/x", { headers: { origin: "http://localhost:3000" } }))).not.toThrow();
  });
});

describe("getServerEnv policy", () => {
  it("refuses any live SUBMISSION_MODE on the web tier", async () => {
    const { getServerEnv } = await import("@/lib/env");
    process.env.SUBMISSION_MODE = "assisted";
    expect(() => getServerEnv()).toThrow(/SUBMISSION_MODE must be 'disabled'/);
    process.env.SUBMISSION_MODE = "disabled";
    expect(getServerEnv().OWNER_USER_ID).toBe("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1");
  });
});

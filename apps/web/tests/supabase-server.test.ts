import { describe, expect, it, vi } from "vitest";

const order: string[] = [];
vi.mock("next/server", () => ({ connection: vi.fn(async () => { order.push("connection"); }) }));
vi.mock("next/headers", () => ({ cookies: vi.fn(async () => { order.push("cookies"); return { getAll: () => [], set: () => {} }; }) }));
vi.mock("@supabase/ssr", () => ({ createServerClient: vi.fn(() => { order.push("createServerClient"); return {}; }) }));

import { createClient } from "@/lib/supabase/server";

describe("createClient request boundary", () => {
  it("awaits connection() before reading cookies or constructing the auth client", async () => {
    await createClient();
    expect(order).toEqual(["connection", "cookies", "createServerClient"]);
  });
});

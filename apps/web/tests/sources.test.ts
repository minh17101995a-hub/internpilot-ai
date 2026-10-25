import { describe, expect, it } from "vitest";
import { jobSourceInputSchema, parseJobsQuery } from "@/lib/validation/sources";
import { relativeAge, sgt } from "@/lib/format";

describe("job source input", () => {
  it("accepts only read-only providers and safe tokens", () => {
    expect(jobSourceInputSchema.safeParse({ provider: "gmail_alert", site_token: "x" }).success).toBe(false);
    expect(jobSourceInputSchema.safeParse({ provider: "greenhouse", site_token: "Bad Token!" }).success).toBe(false);
    const ok = jobSourceInputSchema.parse({ provider: "lever", site_token: "ExampleCorp" });
    expect(ok.site_token).toBe("examplecorp");
    expect(ok.enabled).toBe(false);
  });
});

describe("jobs query parsing", () => {
  it("falls back to defaults on invalid values instead of throwing", () => {
    expect(parseJobsQuery({ status: "bogus", limit: "9999" })).toEqual({ limit: 50 });
    expect(parseJobsQuery({ status: "stale", q: "intern", limit: "10" })).toMatchObject({ status: "stale", q: "intern", limit: 10 });
  });
});

describe("time rendering", () => {
  it("renders UTC storage in Singapore time", () => {
    expect(sgt("2026-10-25T00:00:00Z")).toContain("8:00");
    expect(sgt("2026-10-25T00:00:00Z")).toContain("SGT");
    expect(relativeAge("2026-10-25T00:00:00Z", Date.parse("2026-10-25T03:30:00Z"))).toBe("3 h ago");
    expect(sgt(null)).toBe("—");
  });
});

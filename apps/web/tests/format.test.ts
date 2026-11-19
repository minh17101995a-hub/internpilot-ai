import { describe, expect, it } from "vitest";
import { relativeAge, sgt } from "@/lib/format";

const NOW = Date.parse("2026-10-26T12:00:00Z");

describe("relativeAge (deterministic with explicit now)", () => {
  it("formats minutes, hours and days against the supplied reference", () => {
    expect(relativeAge("2026-10-26T11:45:00Z", NOW)).toBe("15 min ago");
    expect(relativeAge("2026-10-26T07:00:00Z", NOW)).toBe("5 h ago");
    expect(relativeAge("2026-10-23T12:00:00Z", NOW)).toBe("3 d ago");
  });
  it("is stable across repeated calls and never reads the clock", () => {
    const real = Date.now;
    Date.now = () => { throw new Error("clock read"); };
    try {
      expect(relativeAge("2026-10-26T11:00:00Z", NOW)).toBe(relativeAge("2026-10-26T11:00:00Z", NOW));
    } finally { Date.now = real; }
  });
  it("handles missing, invalid and future timestamps", () => {
    expect(relativeAge(null, NOW)).toBe("never");
    expect(relativeAge("not-a-date", NOW)).toBe("—");
    expect(relativeAge("2026-10-26T12:30:00Z", NOW)).toBe("0 min ago");
  });
  it("sgt renders in Singapore time", () => {
    expect(sgt("2026-10-26T00:00:00Z")).toMatch(/8:00.*SGT$/i);
  });
});

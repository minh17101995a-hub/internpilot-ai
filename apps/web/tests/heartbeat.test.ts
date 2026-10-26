import { describe, expect, it } from "vitest";
import { HEARTBEAT_STALE_MS, isHeartbeatStale } from "@/lib/db/profile";

const NOW = Date.parse("2026-10-26T12:00:00Z");

describe("isHeartbeatStale (explicit now)", () => {
  it("is stale with no heartbeat or an invalid timestamp", () => {
    expect(isHeartbeatStale(null, NOW)).toBe(true);
    expect(isHeartbeatStale("garbage", NOW)).toBe(true);
  });
  it("uses the 36 h threshold against the supplied reference", () => {
    expect(isHeartbeatStale(new Date(NOW - HEARTBEAT_STALE_MS + 1000).toISOString(), NOW)).toBe(false);
    expect(isHeartbeatStale(new Date(NOW - HEARTBEAT_STALE_MS - 1000).toISOString(), NOW)).toBe(true);
  });
});

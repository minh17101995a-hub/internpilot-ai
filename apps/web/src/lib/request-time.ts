import "server-only";
import { connection } from "next/server";

/**
 * The single wall-clock read for a server render (epoch ms).
 *
 * Next.js 16 Cache Components refuse Date.now() in a prerender (docs: blocking-prerender-current-time). Awaiting
 * connection() first makes the read request-bound, and returning one value lets a page pass the same explicit `now`
 * to every pure formatter (relativeAge, isHeartbeatStale), so the output is deterministic within a request and
 * React's purity rule is respected (no clock read during render).
 */
export async function requestNow(): Promise<number> {
  await connection();
  return Date.now();
}

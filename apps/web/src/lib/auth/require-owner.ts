import "server-only";
import { connection } from "next/server";
import type { SupabaseClient } from "@supabase/supabase-js";
import { AppError } from "@/lib/errors";
import { getServerEnv } from "@/lib/env";
import { createClient } from "@/lib/supabase/server";

export type OwnerContext = { supabase: SupabaseClient; userId: string };

/**
 * Verified JWT subject of the current request, or null. Uses getClaims() (signature-verified), never getSession().
 *
 * Request-time boundary (Next.js 16 Cache Components): getClaims() checks token expiry against the wall clock
 * (Date.now()), which Next refuses to bake into a prerender ("blocking-prerender-current-time"). `await connection()`
 * marks everything after it as request-bound, so the prerender stalls here and auth always runs per request, with
 * real cookies. createClient() awaits it too (the client reads the clock when it loads the session); this explicit
 * call keeps the guarantee when a caller passes in a pre-built client. In Route Handlers and Server Functions it
 * resolves immediately. Never move this check into a "use cache" scope: authenticated output must not become shared
 * cached content.
 */
export async function getVerifiedUserId(supabase?: SupabaseClient): Promise<string | null> {
  await connection();
  const sb = supabase ?? (await createClient());
  const { data, error } = await sb.auth.getClaims();
  if (error || !data?.claims?.sub) return null;
  return String(data.claims.sub);
}

/**
 * Tenant scope guard for every Server Function and Route Handler (docs/API_ENDPOINTS.md §0).
 * 401 without a verified session; 403 when the session is not the configured owner.
 * The database re-checks ownership independently (public.require_owner()).
 */
export async function requireOwner(): Promise<OwnerContext> {
  const supabase = await createClient();
  const userId = await getVerifiedUserId(supabase);
  if (!userId) throw new AppError("UNAUTHENTICATED");
  if (userId !== getServerEnv().OWNER_USER_ID) throw new AppError("NOT_OWNER");
  return { supabase, userId };
}

/** True when public.app_owner holds the current user (the DB-side half of ADR-008). */
export async function isOwnerConfiguredInDb(ctx: OwnerContext): Promise<boolean> {
  const { data } = await ctx.supabase.from("app_owner").select("owner_id").limit(1).maybeSingle();
  return Boolean(data?.owner_id) && data!.owner_id === ctx.userId;
}

/** CSRF guard for Route Handlers (Server Functions get Next.js's own origin check). */
export function assertSameOrigin(request: Request): void {
  const origin = request.headers.get("origin") ?? request.headers.get("referer");
  if (!origin) throw new AppError("CSRF", "Missing Origin");
  const expected = new URL(getServerEnv().APP_BASE_URL).host;
  let actual: string;
  try {
    actual = new URL(origin).host;
  } catch {
    throw new AppError("CSRF", "Invalid Origin");
  }
  if (actual !== expected) throw new AppError("CSRF", "Cross-origin request refused");
}

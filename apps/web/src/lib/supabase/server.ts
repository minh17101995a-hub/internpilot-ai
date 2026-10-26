import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { connection } from "next/server";

/**
 * Server client bound to the request's auth cookies. Create one per request (never a module global).
 * Uses the publishable key: the web tier holds no service-role key (ADR-006).
 *
 * Request-time boundary (Next.js 16 Cache Components): constructing the auth client loads the cookie session and
 * checks its expiry against Date.now(), and getClaims() does the same. Next refuses wall-clock reads in a prerender
 * (docs: blocking-prerender-current-time), so `await connection()` comes first: during a prerender this stalls and
 * nothing authenticated is ever baked into a static shell; in a real request (pages, Server Functions, Route
 * Handlers) it resolves immediately. Never call this from a "use cache" scope.
 */
export async function createClient() {
  await connection();
  const cookieStore = await cookies();
  return createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, {
    cookies: {
      getAll() {
        return cookieStore.getAll();
      },
      setAll(cookiesToSet) {
        try {
          cookiesToSet.forEach(({ name, value, options }) => cookieStore.set(name, value, options));
        } catch {
          // Called from a Server Component: cookies cannot be set there. The proxy refreshes sessions instead.
        }
      },
    },
  });
}

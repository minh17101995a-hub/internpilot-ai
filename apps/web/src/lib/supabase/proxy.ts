import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

const PUBLIC_PATHS = ["/login", "/api/health", "/auth"];

/**
 * Refreshes the Supabase session cookie on every matched request and redirects anonymous users to /login.
 * This is an optimistic gate only: every Server Function and Route Handler re-checks ownership itself.
 */
export async function updateSession(request: NextRequest) {
  let supabaseResponse = NextResponse.next({ request });
  const supabase = createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
        supabaseResponse = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) => supabaseResponse.cookies.set(name, value, options));
      },
    },
  });

  // Do not insert logic between client creation and getClaims(): it would break session refresh.
  const { data } = await supabase.auth.getClaims();
  const pathname = request.nextUrl.pathname;
  const isPublic = PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(p + "/"));

  if (!data?.claims && !isPublic) {
    if (pathname.startsWith("/api/")) {
      // API contract (docs/API_ENDPOINTS.md §0): JSON 401, never a redirect.
      return Response.json({ error: { code: "UNAUTHENTICATED", message: "Sign in required", request_id: crypto.randomUUID() } }, { status: 401, headers: { "cache-control": "no-store" } });
    }
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    return NextResponse.redirect(url);
  }
  return supabaseResponse;
}

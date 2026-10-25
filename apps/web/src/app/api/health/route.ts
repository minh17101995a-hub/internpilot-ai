/** Unauthenticated liveness probe. No PII, no secrets, no database access. */
export async function GET() {
  return Response.json({ ok: true, build_sha: process.env.VERCEL_GIT_COMMIT_SHA ?? null, time: new Date().toISOString() }, { headers: { "cache-control": "no-store" } });
}

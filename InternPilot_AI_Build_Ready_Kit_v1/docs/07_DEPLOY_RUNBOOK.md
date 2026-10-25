# 07 — Deployment, Environment & Operations Runbook

## Prerequisites
- A **private** GitHub repository and a nonproduction Supabase project.
- Node LTS, Python 3.11+, npm or pnpm, Docker/local Postgres optional.
- Separate web and worker environment configurations; use vault/project secrets.
- Owner-reviewed CV/profile imported through an authenticated UI, never into git.

## Recommended local setup
1. Clone project, copy `.env.example` into local `.env` files; fill from cloud dashboards, **never share them in chat**.
2. Build Next.js UI + Supabase Auth session. Run `npm install`, `npm run lint`, `npm run typecheck`, `npm test` (exact scripts defined during P1).
3. Review + apply `db/migrations/001_initial.sql` in a disposable Supabase project; run RLS owner-vs-intruder and no-auth tests.
4. Create **private** buckets `candidate-originals`, `tailored-resumes`, `application-receipts` and signed URL policies; verify denied unauthenticated access.
5. Run read-only Greenhouse/Lever adapters against fixtures then approved real public sources.
6. Connect Gmail only when needed using the provider OAuth flow; if unavailable, mark source disabled and continue.
7. Start worker with `WORKER_MODE=dry_run`, `SUBMISSION_MODE=disabled`, `MODEL_CALLS_ENABLED` as appropriate. Test E2E on mock ATS.
8. Configure monitoring and test notifications to owner-only channel.

## Scheduling
- Daily 08:00 Singapore equals 00:00 UTC (`0 0 * * *`) when using UTC-based cron.
- Vercel **Hobby** cron daily min with up to hour scheduling jitter; not suitable for immediate high-priority job alerts. Plan separate scheduler/worker for more frequent checks and reliable queue execution.
- Scheduler should enqueue durable jobs, not execute long LLM, PDF or Playwright operations within a short function.
- Validate auth to scheduler callback with `CRON_SECRET` and audit each job run.

## Deployment plan
- Vercel: authenticated frontend and small API, runtime environment secret variables, no real candidate files in build artifacts.
- Supabase: Postgres, Auth, private storage, RLS; migrations via CI only after review.
- Worker: separate managed container/service (select and validate in P0). Autoscaling optional; start one worker concurrency=1 for execution queue.
- Rollback: disable schedule and submission; roll back web deployment; do not roll back DB migrations with destructive manual edits; use compensating migration and backup.

## Operational dashboard
- Scan freshness, source success rate and last error; 36-hour missed-run alert.
- Pending approvals age and stale JD warnings.
- PDF generation errors, model JSON failure rate, token costs, run time.
- Submit attempts vs confirmed receipts; `needs_verification` backlog.
- Weekly job pipeline conversion with accurate denominators.

## Environment vars
See `.env.example`. Production secrets exclusively in deployment settings. Rotate OAuth tokens/revoke integration when no longer needed.

## Release gates
- Demo web deployed behind auth; 0 exposed PII and `SUBMISSION_MODE=disabled`.
- Public job sources validated; rate limits honored; complete sample run history.
- Approval and state machine pass T12–T20.
- Manual handoff workflow completes a permissible end-to-end application with owner action.
- Browser/ATS execution P1/P2 only after separate explicit owner go-live and provider terms check.

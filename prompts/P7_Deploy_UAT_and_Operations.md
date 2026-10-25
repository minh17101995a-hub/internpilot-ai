# P7 — Deployment, UAT, Observability & Release Gate (Claude Code)

Act as release manager and security-minded full-stack engineer. Read `CLAUDE.md`, runbook, test plan and P0–P6 phase gate records. **Deploy and harden only after explicit owner permission to connect accounts/hosting. No live employer application submission unless separately authorized for a specific job and site.**

## Build / verify
1. CI pipeline: install, lint, typecheck, unit/integration/contract tests, DB migration validation, secret leak scan and build; deployment blocked on fail.
2. Deploy authenticated Next.js app to Vercel, Supabase database/Storage with private RLS, and separate worker to chosen environment. Verify production env names (not values), health checks and queues.
3. Establish daily 08:00 SGT discovery and optional priority refresh only if scheduler supports frequency; document Vercel Hobby jitter/limits and exact UTC expression.
4. Test with synthetic candidate + fake jobs, then read-only real job sources. Gmail connector opt-in if available, otherwise label disabled.
5. Run full UAT for one daily scan, one eligible + one unknown + one ineligible job, three CV templates, approval/revision/reject flow and mock submission confirmation.
6. Configure backups, job scan missed-run alerts, rate limits, token/cost instrumentation, artifact retention, incident response and rollback.
7. Red-team: cross-owner document access, audit mutation, prompt injection JD, duplicate submit race, hash mismatch, external URL SSRF, force client state=applied.
8. Prepare user operator guide (daily routine, how to approve, how to reconcile uncertain state, how to revoke OAuth and pause worker).
9. Produce a final gate report with proven successful tests, unknowns, external API restrictions, owner signoff, and whether app is safe for *assisted* application use.

## Exit criteria
- No leaked secrets/PII; authenticated owner-only; RLS and private file retrieval verified.
- Sources/ingestion failures observable, no fictitious jobs.
- All critical tests T01–T24 and T28–T32 pass or explicit owner accepted deferral on non-critical tests; **critical safety tests are never waived**.
- Every approved CV package remains immutable and tied to exact job.
- Actual deployment URL validated; only mark ready after functional smoke test.
- Live auto-submit remains off unless the owner explicitly approves the site-specific permission/flow and each package separately.

## Final handoff
Provide production URLs (if actually deployed), branch/commit SHA, exact test commands/results, screenshots, schema migrations, runbook, user onboarding steps, costs/limits, blocked integration list, and deferred features. Never claim deployment success without actual verification.

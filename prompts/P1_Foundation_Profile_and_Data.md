# P1 — Foundation, Secure Profile & Persistence (Claude Code)

Act as lead full-stack engineer. **Implement ONLY the application foundation and authenticated candidate profile**, not the job scout or resume AI yet. Read `CLAUDE.md`, PRD, architecture, data model, security policy, P0 ADR and `db/migrations/001_initial.sql` first.

## Build
1. Initialize monorepo with `apps/web` Next.js + TypeScript + Tailwind, `agents/` Python skeleton, shared contracts, package scripts, gitignore, `.env.example`, README instructions.
2. Setup Supabase Auth login/logout, authenticated layout and one-user data scoping. Choose supported SSR/auth patterns documented for installed version; do not hardcode a user ID.
3. Review/refine and apply baseline database migration with a CLI or disposable Supabase project, under version control. Verify FK ownership, nonpublic API writes for approvals/applications, RLS enabled, and table names per kit.
4. Create authenticated Candidate Profile page: import original CV to private bucket (PDF/DOCX), show raw upload status, structured facts editor, verify/unverify each fact with provenance. No automatic claims from CV without owner review. Save career brief and exclusions.
5. Create private Storage buckets with access policies; server-side signed short-lived downloads; no public CV URL or PII in logs.
6. Implement reusable app shell/navigation for Dashboard, Jobs, Review, Pipeline, Profile, Settings; placeholders clearly labeled, not fake functional cards.
7. Implement tested typed server methods and DB utilities, tenant scope guard and status handling.

## Non-negotiable
- `SUBMISSION_MODE=disabled` in all environments; no employer network submission, no recruiters contacted.
- Don't upload real candidate data in code or version control. Synthetic test fixture only.
- Work authorization and university internship eligibility start `UNKNOWN` until verified owner confirmation.
- Do not create OAuth tokens in plaintext files or require the owner to paste credentials into chat.

## Acceptance tests
- Build passes typecheck/lint/tests; server requires authenticated user.
- Two test identities cannot read/write each other's profile/evidence/files; anonymous identity denied.
- Original private CV signed URL expires; public URL denied.
- Profile fact editing creates auditable version or event and preserves sources.
- Validate schema migration in disposable environment; print commands, real output and limitations.
- No hidden real API calls and no outbound submissions.

## Deliver
Commit scoped code/docs/tests; demonstrate local flows and share actual test commands + results, security findings, environment vars needed (names only), risks, next P2 gate. Do not proceed to P2.

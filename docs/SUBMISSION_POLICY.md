# SUBMISSION_POLICY — No-live-submission development policy

**Effective:** 2026-10-25 (P0) until revoked by a written owner decision recorded in `checklists/PHASE_GATE.md` for a specific channel.

## Policy
1. `SUBMISSION_MODE=disabled` is the only permitted value in every environment (local, CI, preview, production) through the end of P5, and remains the default thereafter.
2. **Authorized employer sends to date: 0.** No application, form POST, email to an employer or recruiter, ATS account creation, or LinkedIn automation may be performed by any component, in any mode, in any test.
3. Discovery read access (public Greenhouse/Lever GET, optional owner-consented Gmail read) is **not** apply permission. The ability to fetch a posting never implies the ability to submit to it.
4. The worker enforces an **egress allowlist**: `boards-api.greenhouse.io`, `api.lever.co`, `api.eu.lever.co`, `gmail.googleapis.com`/`oauth2.googleapis.com` (only when `ENABLE_GMAIL_INGESTION=true`), `api.anthropic.com`, the Supabase project host, and the configured notification provider host. Any other destination raises `UNAUTHORIZED_CHANNEL` and is logged. Tests assert zero outbound requests to non-allowlisted hosts.
5. `enqueue_work_item('execute_application', …)` refuses while `SUBMISSION_MODE=disabled`. The worker refuses to process such an item even if present (defence in depth), and records `blocked` with `error_code=SUBMISSION_DISABLED`.
6. A matched, scored, approved package still ends in `manual_handoff` by default: the owner submits through the employer's official form themselves; the system records what the owner reports and only reaches `applied` with receipt evidence.
7. A button click, an HTTP 200, or a rendered "thank you" page is **not** proof of a successful application. `applied` requires `confirmed_at` plus `confirmation_reference` and/or `receipt_storage_key` (SQL CHECK, VERIFIED in P0).

## What a future enablement requires (P6+, not now)
- A site-permission review record for **one named channel** (provider, board/site token, documented apply mechanism, ToS reference, rate limits), signed off by the owner in a phase gate.
- `SUBMISSION_MODE` set to `assisted` or `permitted_browser` or `authorized_api` **per environment by the owner**, plus a per-source `execution_permissions` row enabling that channel, plus the per-package approval carrying the same `execution_mode`. All three must agree; any mismatch → `UNAUTHORIZED_CHANNEL`.
- Mock-ATS tests T15–T20, T26, T27, T30 passing on the same commit.
- CAPTCHA/MFA → stop and hand off; never bypass. Visa/sponsorship/work-rights/EEO questions are never auto-answered.

## Development and test rules
- Fixtures only: `fixtures/mock_jobs.json`, `fixtures/mock_submission_result.json`, synthetic candidate. Real CV text never enters the repo, logs, screenshots or CI artifacts.
- Mock ATS lives in the test suite; it never listens on a public interface.
- Any accidental outbound send is a P0 incident: disable the feature flag, keep a minimal log, inform the owner, regression-test before re-enable (per `docs/06_SECURITY_AND_POLICY.md`).

# P6 — Safe Application Execution, Handoff & Tracking (Claude Code)

Build controlled **application execution infrastructure**, with production submission feature flag disabled by default. Read `CLAUDE.md`, Security, state machine, executor contract, and P5 handoff. **Implement and test against mock ATS only first. Do not send real applications during this phase without a later explicit, separate, role-specific go-live approval.**

## Build
1. Support `disabled`, `assisted`, `permitted_browser`, `authorized_api` execution modes. Default disabled globally and per-source; feature flag + site-level allowlist + human per-package approval must all pass.
2. Assisted mode: guide owner to official employer form and generate exact approved files/answers; owner completes submission; system records status as `manual_handoff`, then verified receipt via owner evidence.
3. Mock ATS adapter: simulated posting, varying form questions, MFA/CAPTCHA, success receipt, HTTP 429, timeout and ambiguous outcome. Test all hazardous transitions without employer traffic.
4. Optional Playwright executor interface only for explicitly permitted sites, built with detection/handoff for CAPTCHA/MFA and any unseen visa/salary/consent question; no bypass or prohibited LinkedIn automation.
5. No assumed universal Greenhouse/Lever application API. Keep apply API adapter behind separate credential and contract-policy review; do not place employer API keys in candidate app.
6. Atomic submit state transition with idempotency key and lock, preventing duplicate sends across two workers; recheck exact approval hashes, JD/form version, applicant consent and job existence immediately before action.
7. On ambiguous submit result, mark `needs_verification`; block all retries until human checks receipt or employer system state. No automatic second send.
8. Confirmation verifier requires concrete receipt ID, reliable success page or confirmed owner-supplied evidence before state `applied`; capture `confirmed_at` and immutable audit event.
9. Pipeline tracks application statuses and response/interview outcomes, no fabricated outcomes. Provide controlled cancellation/withdrawal if permitted and owner approved separately.

## Acceptance
- T15–T20, T26–T27, T30–T31; race/concurrency tests.
- Zero unauthorized send, duplicate send, retry after uncertain POST and unsupported answer.
- Mock ATS states show manual handoff, verified applied, blocked and needs verification correctly.
- Prove global `SUBMISSION_MODE=disabled` prevents all real outgoing application traffic.

## Deliver
Test-only execution demo, state traces, exact run outputs, site-permission review template, blockers and owner go-live checklist. Never claim a live application was submitted when it wasn't. Stop after P6.

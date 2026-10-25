# P5 — Human Review / Approval / Revision (Claude Code)

Implement a production-shaped **human approval gate**, without enabling employer submission. Read `CLAUDE.md`, Security policy, application contracts and P4 handoff. `SUBMISSION_MODE` remains `disabled`.

## Build
1. Private Application Review view: verified JD link, eligibility, match score/rationale, evidence gaps, downloadable tailored CV, optional cover letter, exact proposed answers and warnings.
2. Owner can Approve, Reject, or Request Revision for each individual role. Batch list is allowed but every package approval is recorded separately after content review.
3. On approval, capture server-recomputed immutable `package_sha256`, `cv_sha256`, `answers_sha256`, package version, job ID, owner identity, consent text, timestamp and permitted execution mode.
4. API requires authenticated session, CSRF protections, authorization check, atomic DB transaction and a package in `awaiting_approval` after QA passed. Client-supplied hash may be used only as expected value; server must recompute and compare.
5. Any change to CV, JD target or application answer invalidates old approval and generates a new package version requiring fresh approval.
6. Display state machine transitions; audit events append-only, visible to owner. Other user cannot access or approve someone else's packages.
7. Create in-app priority and daily approval notifications with idempotent message keys. Sending alert to owner's verified email is allowed only if explicitly configured; employer communication forbidden.
8. Implement time-to-review metrics, revision reasons and PDF preview ergonomics.

## Tests / acceptance
- T12–T16, T21–T22, T32.
- Attempt direct API `submit` without valid approval -> 403/blocked, zero external sends.
- Changing any material package field after approval makes approval unusable.
- Cross-user attempts and stale CSRF/session denied.
- Tests prove no client can arbitrarily set application `applied`.

## Deliver
Web review screenshots, API tests and exact command output, audit sample (synthetic), no-submit evidence, P6 handoff. Stop; no ATS integration submissions.

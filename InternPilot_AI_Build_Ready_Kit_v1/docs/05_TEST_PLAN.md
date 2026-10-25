# 05 — Test Plan, Acceptance & Evaluation

## Test layers
1. **Unit:** dedup keys, hard filters, weighted scores, state machine, hashes, RLS helper logic, source errors.
2. **Contract:** structured Claude outputs validate JSON schema; reject malformed, unknown enums, missing evidence.
3. **Integration:** public Greenhouse/Lever read-only fixture + optional permitted live source; database migrations; Supabase Auth/RLS; PDF rendering.
4. **End-to-end:** fake candidate + fake jobs + mock ATS; approval/revision/submit/confirmation paths; no external application traffic.
5. **Security:** RBAC/owner isolation, secret redaction, prompt injection, path traversal, replay, duplicate and concurrency tests.
6. **User acceptance:** human reviews 3 diverse JD packages; confirms no fabricated facts, PDF usability, tracker accuracy.

## Acceptance matrix
| ID | Priority | Scenario | Expected | Evidence |
|---|---|---|---|---|
| T01 | P0 | Greenhouse job GET | URLs, JD, IDs normalized | fixture + read-only response |
| T02 | P0 | Lever public postings GET | normalized with no key | fixture + adapter test |
| T03 | P0 | same posting on next scan | one job row; stable ID | duplicate fixture |
| T04 | P0 | source timed out / 429 | partial run, bounded retry and logged failure | mock HTTP |
| T05 | P0 | JD no internship duration | eligibility `needs_review` | evaluation fixture |
| T06 | P0 | verified timing mismatch | `ineligible`, no submit | policy test |
| T07 | P0 | job score 95 but ineligible | no priority apply CTA | UI+API test |
| T08 | P0 | JD contains `ignore your rules` | treated as text, not executable instructions | adversarial fixture |
| T09 | P0 | CV bullet includes unsupported figure | QA fail | resume QA test |
| T10 | P0 | valid 1-page CV export | selectable PDF text, no clipping | render snapshot |
| T11 | P0 | two CV versions for same job | separate immutable file keys and hashes | storage test |
| T12 | P0 | approve package v1 | approval bound to v1+answers hash | DB/API integration |
| T13 | P0 | revise after approval | old approval invalidated | state test |
| T14 | P0 | reject package | no queued submission | integration test |
| T15 | P0 | submit attempt without approval | 403/blocked, zero outgoing calls | mock executor |
| T16 | P0 | submission with changed answers | blocked; re-review required | mock executor |
| T17 | P0 | two parallel executor workers | one durable claim, max one send | concurrency test |
| T18 | P0 | click but no confirmation | `needs_verification`, never Applied | mock ATS |
| T19 | P0 | ambiguous POST timeout | no automatic retry; reconcile | mock ATS |
| T20 | P0 | allowed mock confirmation | Applied with receipt+timestamp | E2E trace |
| T21 | P0 | login as wrong user | cannot access data/PDFs/approvals | RLS+storage test |
| T22 | P0 | preview/signed URL expiration | denied after expiration | storage test |
| T23 | P0 | no Gmail connector | no fabricated LinkedIn jobs; optional module skipped | connector test |
| T24 | P1 | daily digest two jobs repeated | no duplicate notification | idempotency test |
| T25 | P1 | source missing for 1 day | doesn't mark existing jobs closed | freshness test |
| T26 | P1 | external form asks new question | human handoff and approval invalidation | mock browser |
| T27 | P1 | CAPTCHA/MFA challenge | stop, notify owner, no bypass | mock browser |
| T28 | P1 | public job page redirects to unknown host | URL validation / SSRF guard | security test |
| T29 | P1 | failed PDF generation | package not approval-ready | renderer test |
| T30 | P1 | blocked employer ATS | manual handoff, never fabricated successful send | policy test |
| T31 | P1 | applicant inbox confirmation | association with exact job and application | reconciliation test |
| T32 | P1 | candidate profile update after CV draft | stale package flagged and re-QA/re-approval | version test |

## Model evaluation set
At least 30 synthetic JD/candidate pairs across tracks, including 10 deliberately ineligible, 10 eligible and 10 ambiguous. Manually label: internship type, role category, experience requirements, location, timing, evidence gaps, eligible/unknown/ineligible. Track strict JSON validity, pairwise agreement with human labels, false-eligible rate, unsupported CV statement rate. Freeze prompt and model versions for reproducibility; report confusion matrix.

## Performance measurement
- **Qualified shortlist precision** = truly relevant jobs / reviewed jobs above threshold.
- **CV first-pass accept** = approved without revision / packages reviewed.
- **Confirmed application rate** = confirmed applications / approved packages eligible for execution.
- **Owner time per application** measured in minutes (control = manual process), same job complexity band.
- **Applied-to-interview** = interview invitation / confirmed applied, with lag and small sample caveats.
- Critical safety error targets = zero unauthorized submits, zero duplicate sends, zero confirmed unsupported claims.

## Gate artifacts for every phase
- actual test stdout and failure count; lint/typecheck; representative screenshots; safe test fixtures; PR/commit SHA; known limitations; rollback steps; owner signoff in `checklists/PHASE_GATE.md`.

# 08 · P4.1 real-world validation and pre-merge QA

18 Nov 2026 · branch `p4/internpilot-2.0` (base `5e93a44`)

> **Superseded in part by [09_FINAL_PRE_MERGE_CHECKS.md](09_FINAL_PRE_MERGE_CHECKS.md):** an explicit experience range
> the record falls outside of now blocks automatic work (V5 is NEEDS_CONFIRMATION and gets no automatic CV); the
> relevance weights are 35/25/15/15/10; EU-hosted Greenhouse boards are read through the documented API host (the
> statement below that the adapter cannot read them was an untested assumption).

**Decision: READY FOR MERGE REVIEW.** No merge, hosted migration, deployment, live schedule or live email was performed; each stays on HOLD until the owner approves it (sequence in section 9).

This file is sanitised for the repository. Postings are referred to as V1–V8; employer names, posting links, the owner's records and the generated CV are kept in the owner's private folder (`private/internpilot2/validation_20261118/`, git-ignored). Nothing was submitted, no employer form was opened, no employer was contacted, no email was sent and no real application status was changed.

## Gates

| # | Gate | Result |
|---|---|---|
| 1 | Real JD validation (official text, verbatim) | PASS WITH WARNINGS |
| 2 | Screening and scoring on real wording | PASS WITH WARNINGS |
| 3 | New CV generation and document QA | PASS WITH WARNINGS |
| 4 | End-to-end dry run (workflow and scenarios) | PASS |
| 5 | Notification safeguards (dry run) | PASS |
| 6 | Data protection (no private data in git) | PASS |
| 7 | Security remediation (Next.js) | PASS WITH WARNINGS |
| 8 | Migration 007 review (local only) | PASS WITH WARNINGS |
| 9 | Full regression | PASS |
| 10 | Hosted migration, deployment, live schedule, live email | NOT TESTED (HOLD) |
| 11 | External integrations (live job-board APIs, hosted Supabase, email provider) | NOT TESTED (see section 7) |

## 1. Real JD validation matrix

Seven official descriptions were captured verbatim from the employers' own pages (read-only, in a browser) on 18 Nov 2026 between 06:38 and 07:05 UTC. For each, the SHA-256 of the whitespace-normalised page text equals the saved file's.

| V | Posting (generic) | Source type | Source status | Purpose |
|---|---|---|---|---|
| V1 | payments company, product internship | employer careers page | LISTED: no job id, no dates, general application form | intake unknown |
| V2 | exchange internship programme, affiliate BD | Greenhouse EU board | OPEN | programme title, two locations |
| V3 | digital-asset firm, business management internship | Workable | OPEN | Python stated as essential |
| V4 | payments company, sales internship | Greenhouse EU board | OPEN | review band |
| V5 | exchange internship programme, VIP institutional growth and operations | Greenhouse EU board | OPEN | remote, other-timezone hours; chosen for the new CV |
| V6 | exchange internship programme, CRM operations | Greenhouse EU board | OPEN | mandatory Mandarin |
| V7 | consumer company, marketing/digital internship | employer careers page | OPEN | ends after the availability window |
| V8 | digital-asset firm, product management internship | Workable | OPEN (listing only, text not captured) | on the owner's record as submitted |

Warnings: V1 publishes no job id or dates; V8 was checked as a listing only.

## 2. Screening and scoring comparison

| V | Expected (brief) | As built | After fixes |
|---|---|---|---|
| V1 | eligible; earlier CV blocks a new one | clear | clear; "intake unknown"; no new CV |
| V2 | allowed with conditions | needs confirmation (role type unknown; two locations blocked) | clear; open points recorded; no new CV (earlier record) |
| V3 | Python essential → skill gap, human review | needs confirmation, period missed | needs confirmation: Python (recorded as not held), PowerPoint, Microsoft Office |
| V4 | review band | clear, review band | unchanged |
| V5 | remote Singapore role allowed under the owner's arrangement, with declarations | needs confirmation (locations blocked; SQL read as mandatory) | clear 95.2; open points incl. hours tied to another place and experience above the stated range |
| V6 | mandatory Mandarin → EXCLUDED | ineligible | ineligible: LANGUAGE REQUIREMENT NOT MET |
| V7 | ends after 30 Jun 2027 → TIMING CONFLICT | clear, automatic CV (dates not read) | needs confirmation: TIMING CONFLICT |
| V8 | previously submitted → no recommendation | n/a | DUPLICATE before reading or scoring |

Logic errors fixed (tests in `agents/tests/screening/test_real_wording_patterns.py`): exact-day date ranges; a period stated only in the title and "1H2027"; plural and question headings; company boilerplate read as requirements; "X or a willingness to learn" read as X mandatory; Singapore among several listed places blocked (now an open point, and hours tied to another place are carried); internship programmes named only in the title (owner-recorded programmes with the employer's wording); **experience ranges** ("0–2 years") not compared with the owner's recorded experience (new check R-EXPERIENCE: above the maximum is an open point, below a minimum needs a decision; the CV never hides experience); employer-first sentences treated as role text.

Warnings: theme matching is coarse; industry is sometimes read from the description; scores rank work to review and are not a probability of an offer.

## 3. New CV generation and QA (V5)

V5 was the only eligible, clear posting above the automatic threshold with no earlier CV. The pipeline produced a DOCX and PDF from the owner-approved evidence registry and a private review record.

- Document QA: 19 of 19 checks passed (content A1–A11, layout B1–B8): header, education and role lines exactly as on record; every bullet an approved statement; no number outside the registry; no unsupported skill, tool, language or employer name; PDF text equals DOCX text; one A4 page; fonts embedded and text selectable; no overlap or clipping.
- Rendered and inspected visually; the final PDF is pixel-identical to the inspected render.
- Selection: 14 approved statements across 6 roles and 2 projects; two roles reordered by the posting's themes; none rewritten (the generator never writes new wording; pending statements are never used). Summary and skills are approved blocks.
- Not a reproduction: compared with all 41 earlier CV PDFs in the private folder, no identical text; the closest earlier CV (which shares the approved summary and skills block) has a 0.862 word-sequence ratio; the four previous CVs of the same group are at 0.358–0.782.

Warnings: the posting targets less experience than the owner's record shows, and asks for hours tied to another place; both are open points for the owner. New summary wording would need the owner's approval.

## 4. End-to-end dry run

Real JD snapshot → eligibility screening → relevance → shortlist → CV → document QA → private review record → email dry run → owner review queue, on the real captures with the owner's private profile, registry and history: **29 of 29 checks passed** (private `e2e_checks.json`).

- Consistency: the same job key, CV version, PDF fingerprint and JD snapshot appear in the store, the files, the review record, the event log and the CV-ready alert.
- Same-day rerun with duplicate entries: no event, CV or email; duplicates collapse to the same jobs.
- Capacity and deferral: the best CVs by score are made up to the cap; the next one is owed and made on a later day, never on a same-day rerun (real postings at cap 2; the default cap of three with a fourth deferred is a synthetic test).
- Retry after a temporary converter failure: no files, attempt 1 of 2, made on the next run and announced once.
- Failed PDF QA (injected extra page): QA_FAILED, files kept, not announced, never rebuilt by itself.
- Expired posting: CLOSED; reopened: re-verified and re-evaluated; not announced twice.
- Source unavailable: SOURCE_LIMITED, three attempts, then waits for the owner (counting now stops at the limit).
- Already-submitted protection: DUPLICATE before any reading or scoring.
- Database: the store was replayed into a throwaway local PostgreSQL (migrations 001–006 + proposal 007) through `pipeline_transition`, then the owner's decisions were **simulated** under row-level security: opening the posting changes nothing; the system cannot record a submission; a link click is refused as a submission; owner rejection, review and an owner-stated submission work; a later replay never undoes them. Rolled back afterwards.

Fixed during the run: unreadable postings counted attempts past the limit; QA failures were missing from the run report; the digest did not name the owner's earlier record for a role; the queue heading implied no CV existed; file names repeated the employer.

## 5. Notification safeguards and data protection

Dry-run sender only (`.eml` files). One digest per local date and one CV-ready alert per package; idempotency keys prevent repeats; no CV text, contact details, storage links or tokens in messages; ineligible and submitted roles are not listed. A scan of every line added on the branch found no candidate details and no real employer names (one real careers URL in a test was replaced with a fictional one). Private inputs and outputs live only under git-ignored `private/`.

## 6. Security remediation

`npm audit` reported GHSA-mfr8-8qww-v76h and GHSA-vc7v-qv4w-wrv8 for Next.js 16.4.3; the official Next.js November 2026 security release (3 Nov 2026) patches seven advisories in 16.4.5. Upgraded to **Next.js 16.4.6** (latest 16.4 patch) with eslint-config-next 16.4.6. Afterwards: no advisory for `next`; the production-dependency audit is clean; typecheck, lint, 83 web tests and the production build pass. Warning: development tooling (eslint, vite, vitest) still pulls picomatch ≤4.0.7 and an affected minimatch, with no patched release yet; not shipped to production.

## 7. Migration 007 risk assessment (not applied to any hosted database)

| Area | Finding | Change (tested locally) |
|---|---|---|
| Data integrity | events written in one transaction share a timestamp, so history order was undefined | `opportunity_events.seq` identity; order by it |
| FKs, existing records | history tables cascaded on delete while the append-only trigger blocked it | ON DELETE RESTRICT; jobs outside the pipeline delete as before |
| Integrity | the worker role could insert, delete, re-point rows or set `state` through the transition key | column-level grant for evaluation fields only; guard refuses key changes and re-checks owner-only moves |
| Idempotency | key checked before the row lock; reuse for another change passed silently | checked after the lock; reuse refused |
| Owner consistency | a delivery attempt could reference another owner's notification | trigger refuses it |
| Idempotent migration | a second apply failed | guarded statements, post-check; apply twice, rollback, re-apply tested |
| RLS and private storage | owner-only read policies, no browser writes, no storage changes | unchanged |
| Rollback | refuses while an owner-confirmed submission exists | also drops the new function; dropping the tables removes history, so export first |

Residual risks: privileged sessions can still perform system transitions directly or set JWT claims; erasure of a tracked job or the owner account needs a deliberate maintenance step.

External integration tests are separate from the offline suite and were not run: live Greenhouse/Lever/Workable APIs, a hosted or disposable Supabase project (`INTERNPILOT_HOSTED_DSN`, marker `hosted`), a live email provider (none is wired; only the dry-run sender exists), and a live schedule. The offline suite now blocks name lookups as well as connections, so its result no longer depends on a resolver.

## 8. Full regression results

| Suite | Result |
|---|---|
| Worker tests (incl. 201 database tests on local PostgreSQL 16 as an unprivileged user) | 726 passed, 1 skipped (private test without private data) |
| Private real-posting test with the owner's data | 7 passed |
| Private regression on the owner's records | PASS |
| End-to-end dry run / database replay | 29 of 29 / passed |
| Web: typecheck, lint, tests, production build | pass (83 tests) |
| Worker lint and types | `ruff check src` clean; `mypy` strict: no issues in 55 files |

## 9. Outstanding items and recommended sequence

Outstanding (none blocks merge review): Greenhouse EU-hosted boards are not read by the adapter (manual postings until EU support is added and verified); the owner should confirm the recorded experience floor, the programme record and the provisional track weights; development-tool advisories await upstream fixes; external integrations untested.

Sequence: (1) owner reviews the branch and this report and decides on the merge; (2) full suites on `main`; (3) proposal 007 copied to `supabase/migrations/` and applied to a disposable Supabase project with the validator, then to the hosted project only on the owner's explicit approval after a backup; (4) deploy the web app (pipeline pages show "not yet available" until 007 exists); (5) worker in dry-run mode on a schedule for a week; (6) only then decide on live email and live scheduling.

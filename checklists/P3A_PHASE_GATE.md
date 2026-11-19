# P3-A Phase Gate — Candidate Profile Verification & Application History

Status: **P3-A ACCEPTED — CONDITIONAL GO (owner decision 2026-10-28, on rev 14 / commit `cdecab6`).** Accepted limitations: Flow 6b positive link remains BLOCKED (no verified posting URL; local contract validated, no synthetic link); Deviation A stays OPEN as an observed, unresolved, non-release-blocking defect; Deviation D recorded as two distinct owner submissions 4 min 20 s apart with owner-intent confirmation pending; profile-context recovery deferred (proposal and versions 1–4 preserved, no automatic restoration). Next phase: **P3-B LOCAL ENGINE ACCEPTED** (owner 2026-10-28; `80f9f39` validated on macOS: 307 passed, 0 failed, 0 skipped, exit 0; limitations disclosed: G9 posting-specific requirements, absence-of-evidence wording, non-self-inclusive digest; `P3B_ELIGIBILITY_SCORING_PROPOSAL.md` §9–11, walkthrough `P3B_FIXTURE_WALKTHROUGH.md`); read-only hosted adapter implemented (`3838133`, macOS 309 passed) and the one bounded real-data UAT run **executed — PASS** (14 jobs; eligible 0 / needs_review 11 / ineligible 3; zero writes: before/after preflight identical, digest prefixes equal); **final UAT acceptance PENDING** owner review of explanation accuracy and sample composition (findings: S2 lacked a role-type filter, G5 phrase fallback may pass a 'New Grad' role, missing-evidence keyword lists are generic; remediated LOCALLY 2026-10-30 — shared role classifier, internship-focused sampler, curated grounded skill requirements, listed_open wording, contract 1.1, no migration; validated on macOS (`fdc5119`: 334 passed, exit 0); design-review fixes R1–R8 implemented and VALIDATED on macOS (`8000311`: 387 passed, exit 0; engine 0.3.0, contract 1.2, no migration — `P3B_DESIGN_REVIEW_20261030.md` §7–8); post-validation findings F1 (application/interview date ranges read as the internship window) and F2 (unlisted workplace phrasing) FIXED and VALIDATED on macOS (`2f1cf04`: 409 passed, exit 0; engine 0.3.1, contract 1.2 — `P3B_DESIGN_REVIEW_20261030.md` §9–10); hosted UAT round 2 EXECUTED 2026-10-30 — execution and safety PASS (4 internship jobs; eligible 0 / needs_review 4; before/after identical); Final Quality Acceptance PENDING owner review of the four full explanations (`P3B_READONLY_ADAPTER_PROPOSAL.md` §13); bounded read-only four-job explanation review EXECUTED 2026-10-30 (`bfc45e4`; local tests exit 0; before/after preflight identical, zero writes) — eligibility outcomes correct (4 × needs_review, no unknown promoted), explanation defects D1 (graduation-cohort restriction read as G9 'no restriction'; G3 mislabelled) and D2 (excluded-track labels never match titles) HIGH, D3/D4/D6 MEDIUM, D5/D7 LOW; owner decision 2026-10-30: **P3-B Real-data Quality = CONDITIONAL PASS (not Final PASS; explanations not operationally ready)**; D2 policy Option A (possible_match, owner confirmation); D1–D7 remediated and VALIDATED on macOS (`70a612f`: 451 tests, 0 failures, MACOS_EXIT=0; ruff/mypy clean in the cloud, not captured on macOS; engine p3b-0.4.0, contract 1.3, no migration); Final Quality Acceptance remains CONDITIONAL PASS; bounded read-only re-review of the same four IDs EXECUTED once 2026-10-30 (before/after IDENTICAL; privacy gate PASS after diagnosis `be687fb`; D1–D7 PASS on real inputs; 4 × needs_review; minor R-1 'comfort with' cue and R-2 diagnostic display open) — recommendation PASS with disclosed limitations, recommendation PASS with disclosed limitations (§12) → **P3-B FINAL PASS (owner decision 2026-10-31)** — scope and limits in §10 below; functional quality accepted, NOT hosted operational deployment readiness (`P3B_FINAL_EXPLANATION_REVIEW_20261030.md` §9) — `P3B_READONLY_ADAPTER_PROPOSAL.md` §9–11); stopped before any hosted or operational integration; Matching Engine NOT to be activated or executed on hosted data; all safeguards unchanged (2026-10-28, rev 15). Branch `p3/eligibility-scoring`, local commits through `cdecab6` plus this one; not pushed.
Safeguards unchanged: `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0`, `ENABLE_REAL_JOB_FETCH=false`. No model calls, no discovery, no employer contact, no Matching Engine, no further migrations (006 applied under explicit EXECUTE; none pending), no hosted writes by the implementation (only the owner's own UI actions write, through `review_fact()` / Migration 004–005 functions; five Flow 3 writes recorded in `checklists/evidence/p3a_uat_20261026.md`).

## 1. What was built (smallest viable, reusing Migration 004)

| Deliverable | Where | Writes go through |
|---|---|---|
| Profile page: all 45 facts with trust, evidence class (T1–T4), provenance, review markers, grouped professional / academic / education; quantified-achievement flag; excluded-exercise badge | `apps/web/src/app/(app)/profile/page.tsx`, `facts-overview.tsx` | read-only |
| Upload form with the 004 kinds (master CV, prior tailored CV, transcript, portfolio, eligibility document, application receipt); PNG/JPEG accepted **only** as receipts | `profile/cv-upload.tsx`, `lib/validation/profile.ts` | existing `register_upload` / `mark_uploaded` (private buckets, SHA-256) |
| Evidence review `/profile/review`: deterministic text extraction (PDF text layer via `unpdf`, DOCX via `mammoth`; no AI, server-side only, bytes fetched under the owner's JWT, nothing persisted), per-claim top-3 excerpts by token overlap, Accept / Edit / Reject / Leave unverified / Unverify, review history | `profile/review/page.tsx`, `review-form.tsx`, `lib/text/*`, `lib/profile/review.ts`, `profile/actions.ts#reviewFact` | Accept → `link_fact_document` + `verify_fact(true)` (→ `document_backed` / `owner_attested`); Unverify → `verify_fact(false)`; Edit/Reject/Leave → owner-scoped `evidence_facts.source_ref` update (review marker), never verification |
| Eligibility checklist E1–E11 (status / evidence type / source / linked document / date / note; defaults `needs_review`; confirmed requires evidence type + date) plus hard statuses with attestation | `profile/eligibility-checklist-form.tsx`, `profile/actions.ts#saveEligibilityChecklist` | new immutable profile version (`career_brief.eligibility_checklist`) + existing `set_profile_eligibility` (audited) |
| History `/history`: 46 rows, three independent dimensions, counts, confirmed-applications count from `confirmed_prior_applications`, search + filters, possible-duplicate list (same employer, title Jaccard ≥ 0.25), employer groups ([employer]/[employer] = one group) | `history/page.tsx`, `lib/db/history.ts`, `lib/history/match.ts` | read-only |
| History detail `/history/[id]`: fields, duplicate warning, append-only timeline; actions: link URL / requisition / canonical key / job / CV file; record submission (receipt **or** dated attestation ≥ 10 chars); progress (only after submission); mark not submitted | `history/[id]/page.tsx`, `actions-panel.tsx`, `history/actions.ts`, `lib/validation/history.ts` | `link_prior_opportunity`, `record_prior_submission`, `set_prior_progress`, `set_prior_not_submitted` |
| Jobs integration: "Prior" column + detail panel. `submitted` + exact key/URL → "previously applied <date>"; exact match but `unknown` → "possible prior application — review"; employer+title only → "probable match — owner review". Informational only; nothing merged or marked. | `jobs/page.tsx`, `jobs/[id]/page.tsx` | read-only |
| Nav: "History" added | `(app)/layout.tsx` | — |

**Web switch-over (post Migration 005):** `reviewFact` now calls the hosted `review_fact(p_fact_id, p_decision, p_document_id, p_claim, p_note, p_evidence)`; the five decisions (Accept / Edit / Reject / Leave unverified / Unverify) go through that owner-checked function and nothing else; the ` || review:` marker and `updateFactSourceRef` are retired, so `source_ref` is provenance only. Accept with a document sends the reviewed excerpt, location and value/period/scope confirmations; the server pre-validates the same decision table and the database decides. The stored `corroboration` and `review_state` columns are authoritative in the UI (a `none` on a document-backed row means "incompatible document — re-review"); the review page shows the append-only `evidence_fact_reviews` history (prev → new values, excerpt, confirmations, notes) beside the audit events. `third_party_letter` is an upload kind (PDF/DOCX only, private bucket). No client path can set corroboration; the browser role has no column grant and the database guard refuses direct promotion.

Trust ladder (rev 3, owner requirement, claim-specific): a claim found in the uploaded CV stays **CV-reported** until the owner acts. Accepting without a document → **owner-attested**. Accepting with a document → **document-backed**, qualified by what the document proves *for this claim*: master CV → *CV match* (proves the CV states it, not that it happened); portfolio → *supporting document* for skills/projects/achievements; university transcript → **independently corroborated** for education, certification and `[ACADEMIC]` coursework only — never for a business achievement; eligibility document → education; employer/referee letter (`third_party_letter`, arrives with Migration 005) → experience/achievement/project/skill. A document's kind is only a ceiling: **independently corroborated** is recorded solely when the owner quotes the excerpt that states the claim, confirms value, period and scope, and the excerpt contains the claim's figure and year (deterministic checks); otherwise the fact is *partial* and keeps its stronger-evidence recommendation. Attaching a document never promotes a claim; until 005 is applied the UI records only CV match / owner attestation. Tailored CVs and receipts can be read for excerpts but are never accepted as evidence.

Invariants enforced in code and tests: a drafted CV never counts as an application (only `submission_state=submitted` is counted, and only the DB function can set it, with evidence); CV-reported facts are never auto-verified; work authorisation / school eligibility are never inferred (forms default to `needs_review`/`unknown`, confirmation needs attestation); Exercise A / Exercise B / Exercise C claims cannot be accepted (server-side refusal + no action offered in the UI).

## 2a. Actual test results — cloud Linux copy (2026-10-26, rev 2; evidence `checklists/evidence/p3a_cloud_checks_20261026.txt`)

| Check | Result |
|---|---|
| `tsc --noEmit` | clean |
| `eslint .` | clean |
| `vitest run` | **9 files, 56 tests passed** (new `tests/p3a.test.ts`: 24 tests — text matching, indicator semantics, [employer]/[employer]-style duplicate pairs, [employer]/[employer] grouping, review markers, grouping, excluded exercises, trust ladder / corroboration, eligibility defaults/refinements, image-only receipts, submission evidence rule, https/canonical-key validation, query parsing) |
| `agents` pytest (PostgreSQL 16 harness) | **262 passed, 3 failed** — the 3 are cloud-environment only (`contracts/`, `fixtures/` not synced; network-guard test needs DNS failure). Includes the 21 Migration 005 rev 3 proposal tests (incl. the isolated rehearsal) and the 20 Migration 004 proposal tests |
| `next build` (placeholder env) | success; `/history`, `/history/[id]`, `/profile`, `/profile/review` compiled as dynamic routes |
| Dev-server probes (placeholder env, no DB) | anonymous **and** forged-cookie requests to `/history`, `/history/<uuid>`, `/profile`, `/profile/review`, `/profile/review?document=<uuid>`, `/jobs` → `307 /login`; `/api/jobs` → 401 `UNAUTHENTICATED`; no `Date.now`/blocking/hydration signals in the log |

## 2a-ii. Switch-over — cloud checks (evidence file, last section)
tsc clean, eslint clean, vitest 9 files / 56 tests, `next build` compiled, anonymous and forged-cookie probes to `/history`, `/history/<id>`, `/profile`, `/profile/review`, `/jobs` → 307 `/login`, `/api/jobs` → 401. Migration 005 contract tests (21, incl. owner authorization, RLS, immutability, rehearsal) and the 004 tests (20) pass on the cloud PostgreSQL 16 harness — the same SQL is now on hosted.

## 2c. Switch-over — macOS authoritative run: EVIDENCED (owner, 2026-10-26 22:33 SGT, `checklists/evidence/p3a_macos_regression_20261026.txt`: two consecutive runs, each 267 passed on Homebrew PostgreSQL 16.15, 56 vitest, build compiled, PYTEST/TSC/LINT/VITEST/BUILD_EXIT=0, no skips). The commands below are kept for re-runs.
```
cd ~/code/internpilot-ai && E=checklists/evidence/p3a_macos_switchover_$(date +%Y%m%d).txt
( cd agents && pytest 2>&1 ) | tee "$E"; echo "PYTEST_EXIT=${PIPESTATUS[0]}" | tee -a "$E"
npm run typecheck 2>&1 | tee -a "$E"; echo "TSC_EXIT=${PIPESTATUS[0]}" | tee -a "$E"
npm run lint 2>&1 | tee -a "$E"; echo "LINT_EXIT=${PIPESTATUS[0]}" | tee -a "$E"
npm run test 2>&1 | tee -a "$E"; echo "VITEST_EXIT=${PIPESTATUS[0]}" | tee -a "$E"
npm run build 2>&1 | tee -a "$E"; echo "BUILD_EXIT=${PIPESTATUS[0]}" | tee -a "$E"
```
Expected 265 passed / 56 passed / all `_EXIT=0`; the previous authoritative run (pre-switch-over code, `p3a_macos_final_20261026.txt`) had exactly those values.

## 2b. macOS acceptance — code checks EVIDENCED (owner-run 2026-10-26 21:30 SGT; `checklists/evidence/p3a_macos_20261026.txt`)
| Check | Status | Evidence |
|---|---|---|
| TypeScript (web + contracts) | PASS | log inspected: no diagnostics |
| ESLint | PASS | log inspected: no diagnostics |
| Vitest | PASS — 9 files, 56 tests, 0 skipped | log inspected |
| Production build | PASS — compiled, 20/20 pages | log inspected; `.next/BUILD_ID` on disk |
| agents pytest (full suite, Homebrew PostgreSQL 16.15) | PASS — 265 passed, 0 failed, 0 skipped | log inspected |
| process exit codes | PASS — `PYTEST_EXIT=0 TSC_EXIT=0 LINT_EXIT=0 VITEST_EXIT=0 BUILD_EXIT=0` | `p3a_macos_final_20261026.txt` (265 passed in 17.25s, PostgreSQL 16.15; 56 vitest; build compiled) |
| Signed-in Profile page (45 facts, groups, flags) | pending | screenshot(s) or owner-attested — labelled as such |
| Signed-in History page (46 rows, 0 confirmed, duplicate pairs, employer groups) | pending | screenshot(s) or owner-attested |
| CV upload + extraction (`/profile/review`) | pending | screenshot or owner-attested; note the extraction method shown |
| Eligibility checklist save (new profile version, audit event) | pending | screenshot or owner-attested |
| Signed-out access (`/history`, `/profile/review` → `/login`) | pending (cloud probes passed) | owner-observed redirect |
Browser rows stay pending until the UAT checklist is run; owner-attested results are recorded as owner-attested, never as screenshot-backed.

## 3. Owner instructions (hosted, your account only — post Migration 005: decisions go through `review_fact()`; accepting with a document requires the excerpt and confirmations; see `P3A_UAT_SIGNED_IN_FLOWS.md` for the first pass)

Preparation on the Mac: `cd ~/code/internpilot-ai && npm install && cd apps/web && npx tsc --noEmit && npx vitest run` — then start the web app as usual (`npm run dev` in `apps/web`). Keep `.env.local` unchanged.

### 3.1 Upload the master CV and verify facts
1. Profile → *Original documents* → Kind **Master CV (original)**, label e.g. `CV-003 master`, choose the PDF/DOCX → Upload. (Earlier bases CV-001/002 and tailored CVs: kind **Prior tailored CV**.) Files go straight from the browser to the private bucket; the page shows status `uploaded`.
2. Profile → **Open evidence review** (or `/profile/review`) → choose the master CV → *Extract and match*. The page shows how many characters/pages were extracted. If it says very little text was found, the PDF has no text layer — upload the original DOCX or the PDF exported from it.
3. For each of the 45 facts (grouped professional / academic / education), read the suggested excerpts and choose one decision: **Accept** (pick the evidence document → fact becomes `document_backed`; with no document → `owner_attested`), **Edit** (corrects wording, stays unverified), **Reject**, or **Leave unverified**. The 7 quantified achievements carry a "stronger source recommended" badge — accept them only if the CV excerpt (or a transcript/portfolio upload) actually shows the number. Academic-skill facts are listed separately; do not accept them as professional experience.
4. "Review history" under a fact shows the audit events; markers (rejected / edited / left unverified, with date) appear as badges and in the provenance line.

### 3.2 Verify eligibility (E1–E11)
1. Profile → *Eligibility checklist E1–E11*. Leave anything you cannot evidence as `needs_review`. For an item you can confirm: status `owner_confirmed`, the evidence type (owner attestation / document / official source), the date, and — for documents — upload the file first (kind **Eligibility document**) and pick it in *Linked document*. Never type pass or ID numbers; only the type of evidence and a source reference.
2. In *Hard statuses*, set work authorisation and school eligibility only if you can attest to them: tick the attestation and write a short statement (10+ characters). Otherwise leave them `unknown` or `needs_review`. Save. A new profile version is created and `set_profile_eligibility` logs an audit event.

### 3.3 Reconcile prior applications
1. History (nav) → review the three cards. *Possible duplicates* lists same-employer rows with overlapping titles (expected: [employer] APP-004/APP-038, [employer] APP-013/APP-019); open each pair and decide. *Employer groups* shows [employer] + [employer] combined.
2. Open a row → **1. Link**: paste the original posting URL (https) and/or ATS requisition id; optionally the canonical key `provider:site:id` or a discovered job's uuid from `/jobs`; pick the CV file you actually used (upload it first as *Prior tailored CV*). If two rows are truly one posting, link both to the same requisition — the database refuses a second row with the same canonical key, which is the signal to mark one of them "not submitted" with a note instead.
3. **2. Record submission**: date + either a receipt (upload first as *Application receipt*: PDF, PNG or JPEG) or the attestation checkbox with a statement. Only this makes the row count as a confirmed application. It is immutable afterwards.
4. **3. Progress** (acknowledged / assessment / interview / offer / rejected / withdrawn / closed) only after a recorded submission. **4. Mark not submitted** for rows where you drafted a CV but never applied.
5. Jobs page: the *Prior* column now warns on matches; it never changes anything by itself.

## 4. Reproducible local UAT steps (owner, screenshots optional)
1. Signed out: open `/history`, `/profile/review` → expect redirect to `/login`.
2. Signed in: Profile shows 45 facts, all `unverified`, 30 `cv_reported` / 15 `self_reported`, 7 "stronger evidence" badges, academic group separate; History shows 46 rows, confirmed applications **0**, 16 `cv_drafted` / 30 `researched`, 46 `unknown`.
3. Upload a CV; `/profile/review` extracts text and shows excerpts; Accept one fact → badge `document_backed`, "document linked", review history shows `fact_verified`.
4. History row: record submission with attestation → row shows `submitted` + T2, confirmed count becomes 1, timeline gains `submission_recorded`; try recording again → "Submission evidence is immutable" (no form shown). Try progress on an unsubmitted row → disabled.
5. Jobs: a job whose canonical key / URL equals a submitted row shows "previously applied <date>"; otherwise no badge.

## 5. Security limitations, data-verification limitations and proposals (none applied)
Security limitations
- (Resolved by Migration 005) review decisions are recorded in the immutable `evidence_fact_reviews` log through `review_fact()`; `source_ref` is provenance only.
- (Resolved by Migration 005) `review_state` / `corroboration` are stored, CHECK-constrained columns; the UI reads them.
- The owner's P0 right to edit the claim text of an *unverified* fact directly (facts editor) is captured as a `direct_update` review row.
- Extracted CV text is processed in the web server process only (not stored); the review page fetches the file under the owner's JWT. The server still handles CV bytes in memory for that request.
- The near-duplicate and [employer]/[employer] rules are code constants, not database rules.
- Accept-with-tailored-CV is refused by the database function; the UI hides tailored CVs and any kind incompatible with the claim from the evidence selector (tailored CVs remain selectable for excerpt extraction).

Data-verification limitations
- A CV match confirms what the CV says, nothing more; owner attestation is the owner's word; transcript / eligibility documents are third-party-issued but corroborate only education-type claims. Until Migration 005 adds `third_party_letter`, the seven quantified achievements cannot reach "independently corroborated" at all, and the system cannot verify that a letter is genuine — it records that the owner reviewed it.
- Eligibility E1–E11 statuses are owner-declared with evidence type and date; the system never checks a pass, an university record or a timetable, and it must not. Hard statuses go through `set_profile_eligibility` with attestation.
- Prior-application submission is evidenced by a receipt file or a dated attestation; the system cannot verify a receipt's authenticity.
- Research-package facts (`T3` / `T4`) remain unverified until the owner acts; nothing is promoted by import, extraction or matching.
- Text extraction runs on demand in the web server process (no persistence of extracted text); scanned PDFs without a text layer yield no excerpts.
- Duplicate detection is a title-overlap heuristic for review only; the [employer]/[employer] alias list is a code constant (`EMPLOYER_GROUPS`).
- `prior_application_match` (DB function) is not called by the UI; the same three-level rule is applied in TypeScript over the owner's own 46 rows (identical semantics, covered by tests). The worker can still use the DB function in P3.
- Screenshots: none produced by me; the steps in §4 are for your run. Results you report are owner-attested unless you attach screenshots.

## 6. Migration 005 — COMPLETE
Applied by the owner 2026-10-26 22:00:40 SGT (`migrate-005 --apply`: 55 passed, push exit 0, second dry run clean, 26 post-checks; `validate-005` 35/35; `breakdown --expect-real 2607 --post-cleanup` 27/27). Hosted history exactly 001–005. Before/after: 16 owner-scoped counts identical (45 facts, 46 opportunities, 46 events, 1 batch, 2619 jobs = 2607 real + 12 synthetic, 40 audit events, 0 applications/packages/approvals); claims / provenance / prior-opportunity digests unchanged; 0 markers, 0 `marker_migrated` rows, 0 facts independently corroborated; confirmed prior applications 0; all five safeguards disabled in every phase. Staged SQL SHA-256 `d10039040336ce91ca0e6cb613fc629fd4fd41f2ee32acd3f05775c99c1fcd41` (= approved proposal). Full record: `P3_MIGRATION_005_PLAN.md` §0.

## 6b. Browser UAT status (evidence `checklists/evidence/p3a_uat_20261026.md`)
Flow 1 PASS, Flow 6a PASS (screenshot-backed); Flow 2 PASS (single read-only upload, 13 owner-attested checks); Flow 4 PASS (4/4, owner-attested, 27 Oct); Flow 7 PASS (3/3, owner-attested, 28 Oct); Flow 8 PASS (8.3 screenshot-backed 401 UNAUTHENTICATED, rest owner-attested, 28 Oct); Flow 3 on "Prompt Engineering [ACADEMIC]": 5a PASS (0 mutation), Steps 1–4 performed (accept → unverify → accept → unverify → reject `uat` → leave_unverified `uat-final`; 6 review rows, 10 audit events, verified 0, independent 0). Open: Deviation A (Step 3 note lost once, not reproduced in Step 4 — kept OPEN); **Deviation B DEFECT** (trust `cv_reported` after unverify of a `T2-candidate` fact); Fictional Exchange accidental accept/unverify RESOLVED (history retained). Flow 5 PASS (28 Oct: E8 refusal observed with no write; E8 owner-attested save persisted in version 4 — two submissions 21:04:58 / 21:09:18 SGT, Deviation D, versions 3+4 kept). Flow 6b (28 Oct, APP-003 [employer]): negative `http://` validation PASS with counts 46/46/63 unchanged before/after; positive `https://` link BLOCKED — missing verified posting URL (none of the 46 tracker rows has a job_url, requisition id or submission evidence; nothing substituted); functional coverage of the positive path validated on macOS by `test_flow_6b_linking_contract_https_only_single_event_and_states_preserved` (function-level http refusal with no write, one `identity_linked` event + one `prior_opportunity_linked` audit row, states preserved). Hosted-UAT coverage of a real link remains outstanding until a verified URL exists. Observation E: `saveCareerBrief` overwrote the brief (version 2 lost the imported context keys) → fixed to MERGE in `01eacc1`, validated on macOS; recovery of version-1 keys is an owner decision (`P3A_PROFILE_BRIEF_RECOVERY_PROPOSAL.md`). UX items 1–7 recorded, none applied.

## 6c. Migration 006 — COMPLETE (2026-10-27)
Applied by the owner 2026-10-27 09:34 SGT (`migrate-006 --apply` 53/53, `validate-006` 33/33; `checklists/evidence/p2_hosted_20261027.md`). Hosted history 001–006. 16 table counts identical (45 facts, 58 audit events); 27 facts reclassified T3→T2; 13 unverified facts corrected cv_reported→self_reported (review rows 10→23, all `direct_update`/`service`); verified 0, independent 0; invariant and prior-opportunities digests unchanged. Inspector confirms Prompt Engineering `self_reported` / `left_unverified` with its six UAT rows intact; Fictional Exchange `cv_reported` with its four rows intact. Deviation B RESOLVED. Full record `P3_MIGRATION_006_PLAN.md` §0; importer follow-up §9 (committed separately, tests added, no import run).

## 7. Known limitations and remaining risks
- Deviation A (open): the Step 3 reject note was lost once before the RPC and not reproduced in Step 4; root cause unknown (candidates in `p3a_uat_20261026.md`). Owner notes on reject should be re-checked in the review history until closed.
- Importer correction is committed locally with tests but has not been exercised by a real import (none authorised); a future import must run the dry run and confirm `VERIFIED marker raised trust: 0` first.
- Semantic limit (`P3_MIGRATION_005_PLAN.md` §5.5): a matching excerpt plus owner confirmations support a review decision, not the truth of a business claim; figure/year matching cannot verify units, scope or attribution, nor a document's authenticity.
- The seven quantified achievements can only reach `independent` through a `third_party_letter`; none exists yet, so all seven remain flagged.
- Hosted facts changed only by the owner's own UAT actions (2 facts reviewed, 10 review rows, 0 verified, 0 independent); the remaining 43 are `unverified` and unreviewed.
- Near-duplicate detection and the [employer]/[employer] alias are code heuristics for owner review only.
- `REVIEW_REQUIRED` from the database guard is surfaced as a STATE_CONFLICT message; it should never be reachable from the UI.
- Rollback of 005 is refused once any review row exists (by design).

## 8. Gate decision — final acceptance assessment (2026-10-28)
**Owner decision: ACCEPTED as CONDITIONAL GO (2026-10-28).** The assessment that led to it is kept verbatim below.

**Recommendation: CONDITIONAL GO for P3-A.** Everything P3-A set out to deliver is implemented, migrated (004–006 applied and independently validated on hosted), regression-tested on macOS (286 pytest, 64 vitest, tsc/lint/build exit 0) and exercised signed-in against hosted data with every result recorded as observed: Flows 1, 2, 3, 4, 5, 6a, 7, 8 PASS and Flow 6b's negative path PASS. No safeguard changed (`SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0`, `ENABLE_REAL_JOB_FETCH=false`); 0 applications, 0 confirmed submissions, 0 facts verified by code, 0 independent corroborations.

Conditions (what "conditional" means — none is a defect in the delivered code, each is an owner-side decision or an input that does not exist yet):
1. **Flow 6b positive link — BLOCKED by missing input, not by a defect.** No verified posting URL exists for any historical row; the linking contract is proven locally. Accept the functional coverage as sufficient for P3-A, or hold the gate until you can supply one authentic URL for a single confirmed row (one audited write).
2. **Deviation A — OPEN, unexplained.** The Step 3 reject note `uat` was lost once and persisted in Step 4; not reproduced; root cause unknown. Low impact (the decision itself was recorded; only the note was missing) but it is the one observed behaviour without an explanation. Options: accept as a known limitation with a note in the UX items, or authorise one more confirmed reject-with-note on a different fact to try to reproduce it before Final GO.
3. **Deviation D — owner-intent confirmation pending** (two E8 submissions 4 min 20 s apart; data correct either way).
4. **Profile-context recovery — owner decision pending** (`P3A_PROFILE_BRIEF_RECOVERY_PROPOSAL.md`); not required for the gate, since version 1 keeps the data and the overwrite path is fixed.

Not blockers but recorded: UX items 1–7 (display counter, retained-link label, class badge, etc.); the inspector's `origin_trust` column shown only after `01eacc1`; the importer fix is committed but unexercised by a real import (none authorised). Genuine blockers to a plain GO: none in code; the gate is conditional only on decisions 1 and 2 above. The Matching Engine stays blocked until your separate approval.

## 9. Open-issue register at acceptance (owners and acceptance criteria)
| Item | Status | Owner | Acceptance criterion to close |
|---|---|---|---|
| Flow 6b hosted positive link (APP-003 or another single `cv_drafted` row) | BLOCKED — missing verified posting URL; local contract validated | owner (input), Claude (procedure) | Owner supplies the authentic `https://` posting URL for one row → one audited `link_prior_opportunity` write → read-only check shows +1 `identity_linked` event, +1 `prior_opportunity_linked` audit row, `submission_state` still `unknown`, 0 confirmed applications. Never a synthetic or careers-page URL |
| Deviation A — reject note lost once (Step 3, 26 Oct) | OPEN — observed, unresolved, non-release-blocking | Claude (diagnosis), owner (authorises any further review write) | Root cause identified from code/dev-server behaviour, or reproduced on one further owner-authorised reject-with-note on a different fact; fix + regression test; then a reject note persists in `evidence_fact_reviews.note` on every try. Until then the badge "decision retained, note may be missing" applies — not to be labelled resolved |
| Deviation D — two E8 submissions (21:04:58 / 21:09:18 SGT, 28 Oct) | RECORDED; owner-intent confirmation pending | owner | Owner states whether the second Save was intentional. Either way versions 3 and 4 and events #97–#100 stay; if unintentional, a UX guard (disable Save while pending, show the result inline) becomes a P3-B-adjacent local change |
| Profile-context recovery (version-1 keys absent from versions 2–4) | DEFERRED — owner decision | owner (key selection), Claude (dry run + one audited version) | Owner selects keys from `P3A_PROFILE_BRIEF_RECOVERY_PROPOSAL.md`; read-only v4→v5 diff reviewed; one `create_profile_version` in the owner session; inspector confirms. No automatic restoration |
| UX items 1–7 (`p3a_uat_20261026.md`) | OPEN — cosmetic / display | Claude | Each item fixed locally with a vitest or screenshot check; none gates P3-B |
| P3-B R-1 — requirement wording gaps (e.g. 'comfort with developer tools') | BACKLOG — non-blocking improvement | Claude (local), owner (approval) | Cue added with fixtures; macOS suite exit 0; no hosted run needed |
| P3-B R-2 — review diagnostic shows first mention, not the final merged classification | BACKLOG — non-blocking improvement (tool only) | Claude | Diagnostic prints the mention that determined the extracted level beside the first mention; test |
| P3-B disclosed limitations (finite phrase vocabularies; requirement headings not inherited; track synonyms; conservative experience matching; provisional soft-fit weights; track dimension title-token overlap) | ACCEPTED LIMITATIONS — backlog | owner (priority) | Each addressed only by a separately approved local change |
| P3-B explanation defects D1–D7 (`P3B_FINAL_EXPLANATION_REVIEW_20261030.md` §4) | VERIFIED ON REAL DATA (re-review 2026-10-30, §12: D1–D7 PASS, privacy PASS); minor R-1/R-2 open (local fix only) | Claude (fixes), owner (macOS run, acceptance) | macOS full suite exit 0 with the D1–D7 regression tests; then the owner decides whether a separately authorised read-only re-review of the same four IDs is needed before Final PASS |
| Importer correction (`01eacc1`/`685cc3a`) | COMMITTED, unexercised by a real import | owner (authorises any import) | A future dry run prints `VERIFIED marker raised trust: 0`; no bulk import without separate approval |

## 10. P3-B Final Quality Acceptance — FINAL PASS (owner decision 2026-10-31)

**Decision.** P3-B is **FINAL PASS, with documented limitations.** It was CONDITIONAL PASS on 2026-10-30; the history and every UAT finding above are preserved.

**Accepted scope.** Exactly the following, and nothing beyond it:

1. **Deterministic eligibility and soft-fit scoring:** engine `p3b-0.4.0`, JSON contract 1.3. Model-free and reproducible, with pinned time and digest.
2. **Explainability:**
   - gates G1–G9 with assessment, inputs, tiers, reasons and actions;
   - candidate-side vs job-side gaps;
   - graduation-cohort conditions separated from internship dates;
   - owner track exclusions surfaced as possible matches, never applied automatically;
   - skill levels distinguishing required, example, preferred, responsibility and context;
   - grounded-only experience credit;
   - no claim text, notes, URLs or full job descriptions in any output.
3. **Local validation:** macOS `70a612f`, 451 tests, exit 0, plus Step 1 checks on `d10011e` (ruff, mypy and targeted tests exit 0).
4. **Bounded real-data read-only UAT:**
   - Round 1 (14 jobs), Round 2 (4 jobs), the four-job explanation review and the four-job re-review;
   - every run read-only, with before/after identical;
   - 0 job evaluations and 0 applications persisted;
   - privacy gate PASS (`be687fb`).

**Acceptance basis.** The owner accepted the P3-B release on these grounds:

- **Eligibility:** the four real-job decisions were correct (4 × needs_review), and unknown candidate eligibility stayed unknown.
- **Defect fixes:** D1–D7 passed their real-data criteria.
- **Privacy:** the gate passed.
- **Data safety:** no change to the inspected database state.

**Not accepted (explicitly out of scope).** Hosted operational deployment readiness, meaning any of:

- persisted evaluations;
- scheduled or worker execution;
- Matching Engine activation;
- job fetching;
- model calls;
- application submission.

These need their own phases and authorisations. All safeguards are unchanged: `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `DAILY_APPLICATION_LIMIT=0`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false`.

**Interpretation rule.** A low evidence-based fit score measures what the profile currently evidences. It is **never proof of low candidate ability**. "Not evidenced" never means "lacking".

**Backlog:** R-1, R-2 and the disclosed limitations, listed in §9.

**Next phase:** P3-C Candidate Evidence Completion, owner-led. The proposal is `P3C_CANDIDATE_EVIDENCE_COMPLETION_PROPOSAL.md`; it is a **proposal only**, awaiting separate approval.

**Open items carried forward:** Deviation A OPEN; Deviation D owner intent pending; profile recovery deferred; Flow 6b positive link BLOCKED.

## 11. P3-C Candidate Evidence Completion — C1–C4 implemented locally (2026-10-31)

**Owner decision 2026-10-31.**

- **Approved:** C1–C4, for local implementation and testing only.
- **C5 (owner saves) NOT AUTHORISED.**
- **P3-D** (per-job requirement verification) is on the roadmap only.

**Built** (details: `P3C_CANDIDATE_EVIDENCE_COMPLETION_PROPOSAL.md` §9):

- the deterministic read-only evidence plan (`evidence_plan-1.0`, `scripts/p3c_evidence_plan.py`, local fixtures only);
- structured E4 rule (in its source unit, normalised to weeks), E5 hours per week (optional) and E8 month with provenance;
- checklist guidance generated from the engine;
- regression tests.

**Engine `p3b-0.5.0`; evaluation contract 1.3 unchanged.** Trust boundaries tightened, not loosened:

- a document or official-source claim counts as confirmed only when the owner confirmed it **and** it carries a reference;
- E8 stays *anticipated* unless it is university-confirmed with a referenced source;
- the proposal's G1 statement is corrected: E1/E2 are necessary, not sufficient.

**No migration needed:** `career_brief` is jsonb with no key constraints, and the storage contract is documented.

**Validation so far:**

- **Cloud:** Python 482 collected → 479 passed + 3 cloud-only failures; ruff and mypy clean.
- **Web:** vitest 76 passed; tsc, eslint and build all succeed.
- **Authoritative macOS run: GREEN** (`evidence/p3c_macos_20261031.txt`, `f522460`: ruff, mypy, pytest (482 tests, 0 F/E), vitest (76), tsc, eslint and build all exit 0; PIPELINE_EXIT=0) → **C1–C4 LOCALLY VALIDATED** (owner-approved 2026-10-31).
- **C5 write contract reconciled with Flow 5:** one save = 1 new profile version + **2** audit events (`profile_version_created`, `profile_eligibility_set`). The two calls are not atomic, and recovery is forward-only. C5 plan (E5 → E3/E4 → E1/E2 → optional E8, with prerequisite C5-0, a read-only inspector update) is in proposal §10. **C5 NOT AUTHORISED.**
- **C5-0 implemented and validated locally** (owner GO 2026-10-31; `scripts/p3_profile_history.py`: read-only history, privacy-safe snapshot, offline before/after comparison classifying NO_WRITE / PARTIAL_W1 / COMPLETE / COMPLETE_WITH_UNEXPECTED_FIELDS / UNEXPECTED, never suggesting a retry; 8 harness tests; cloud suite 489 collected → 486 passed + 3 cloud-only; ruff and mypy clean). G-1 safety protocol is in proposal §10.6. **G-1 and all real profile saves NOT AUTHORISED.** C5-0 **LOCALLY VALIDATED on macOS** (`evidence/p3c_c50_macos_20261031.txt`: ruff, mypy, pytest (489 tests, 0 F/E) and pipeline all exit 0). Owner rule: one GO = one Save attempt (a retry after NO_WRITE also needs a new GO). G-1 readiness package: `P3C_G1_READINESS.md` rev 2 — **owner payload review PASS** (availability 2027-01-01..2027-06-30; E5 owner_confirmed by attestation, confirmed_on = actual save date; hours not recorded; statuses stay unknown). Two-stage approval. **Stage A (hosted read-only baseline) EXECUTED and ACCEPTED 2026-10-31** (`evidence/p3c_g1_preflight_before_20261031.txt`: 24 passed + the 3 known failures, identity and safeguards PASS, counts and digests identical to the last verified state; `evidence/p3c_g1_baseline_20261031.txt`: 13/13 PASS, latest v4, statuses unknown, availability unset, E5 needs_review, E8 owner-attested with note present; snapshot in git-ignored `private/`). Stage B checklist: `P3C_G1_STAGE_B.md`. **Stage B NOT AUTHORISED.**
- P3-B FINAL PASS is preserved. Open items are unchanged: Deviation A OPEN; Deviation D intent pending; profile recovery deferred; Flow 6b BLOCKED.

**Not done:** no hosted writes, profile saves, uploads, adapter runs or job evaluations.

## 12. Fast-Track MVP (owner priority shift, 2026-11-01)
Owner decision: test Browse → Shortlist → Dry-run Apply. Deferred: C5 G-2/G-3/G-4, P3-D, R-1/R-2, profile recovery and broader Matching Engine work. Plan: `FASTTRACK_MVP_PLAN.md`.

**F1 shortlist — LOCAL PASS** (`b009272`):
- read-only shortlist over database Singapore rows plus owner-entered postings, with explicit provenance states;
- deterministic relevance-first ranking (the fit score never ranks or drops a row);
- historical rows labelled, never used to suppress a job; unknown gates preserved;
- the full report is written only under the repository's git-ignored `private/` (fail-closed path guard; the macOS `/private/var` case found by the `f7a9c3b` failure is fixed).

**macOS validation** (`evidence/f1_macos2_20261101.txt`): isolated F1 tests pass; full run 517 progress dots (14 isolated + 503 full suite), 0 F/E; ruff and mypy clean; demo OK; refusal of an unsafe output path verified.

**GO-F1 RUN: NOT authorised.** Checkpoint: `F1_RUN_CHECKPOINT.md` rev 2 (manual-postings workflow, commands, stop rules). No E5 Save has been attempted; G-1 Stage B remains available but is not required.

**Unchanged:** P3-B FINAL PASS; P3-C C1–C4 and C5-0 LOCAL PASS; all safeguards; Deviation A OPEN; Deviation D pending; Flow 6b BLOCKED.

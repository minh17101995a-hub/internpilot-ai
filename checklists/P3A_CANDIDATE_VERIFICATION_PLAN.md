# P3-A — Candidate Profile Verification & Application History (proposed next phase)

Status: PROPOSAL (2026-10-26). Follows IMPORT B/C COMPLETE. Not started. Precedes the P3 Matching Engine, which stays blocked until this phase delivers verified facts and attested eligibility.
Safeguards unchanged throughout: `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0`, `ENABLE_REAL_JOB_FETCH=false`. No employer contact, no discovery runs, no model calls, no pushes without separate approval.

## Starting state (hosted, verified)
- 1 candidate profile version (statuses unknown, availability null); 45 evidence facts, all unverified (30 `cv_reported`, 15 `self_reported`); 46 prior opportunities (16 `cv_drafted`, 30 `researched`), all `submission_state=unknown`; `confirmed_prior_applications` empty; batch `402ee904…` applied.
- Schema 004 in place: `link_fact_document`, `verify_fact` (records `owner_attested` / `document_backed`), `record_prior_submission`, `set_prior_progress`, `set_prior_not_submitted`, `link_prior_opportunity`, `prior_application_match`, `rollback_candidate_import`.

## Workstreams and acceptance

### 1. Master CV upload and evidence verification
- Owner uploads the master CV (CV-003) via Profile → Upload (`original_cv`, private bucket, SHA-256 recorded); optionally earlier bases CV-001/002.
- Deterministic (no model) text extraction on the worker side, owner-triggered: builds a per-fact review sheet "claim ↔ CV excerpt" and an *unsupported wording* list for tailored CVs.
- Owner reviews the 45 facts in Profile: accept → `link_fact_document` + `verify_fact(true)` (→ `document_backed`), edit, or reject; the 7 quantified achievements show the "stronger source recommended" flag; the 13 academic/learning skills require a one-line scope statement (independent vs course exercise); 2 education facts need the enrolment letter/transcript (`eligibility_document`/`transcript` kinds).
- Acceptance: every fact is either verified with a documented basis (`document_backed` or `owner_attested`) or explicitly left unverified; 0 facts promoted without owner action; `claim_sha256` audit for each verification.

### 2. Actual submitted-application reconciliation
- Owner supplies, per opportunity, what exists: posting URL / requisition id (→ `link_prior_opportunity`, canonical key), the CV file actually used (`prior_tailored_cv` upload → `cv_document_id`), a receipt (`application_receipt` upload) or a dated attestation (→ `record_prior_submission`), progression (`set_prior_progress`), or an explicit "not submitted" (`set_prior_not_submitted`).
- Near-duplicates APP-004/APP-038 and APP-013/APP-019 resolved by the owner; canonical-key uniqueness enforces merges; [employer]/[employer] rows reviewed for the employer cap.
- Acceptance: each of the 46 rows is `submitted` (with evidence), `not_submitted`, or consciously left `unknown` with a note; `confirmed_prior_applications` lists only evidenced submissions; no inference from a drafted CV.

### 3. university eligibility and work authorisation confirmation
- Owner answers E1–E7 in Profile → Eligibility via `set_profile_eligibility` (attestation text required for `owner_confirmed`); supporting documents (pass details page, university Programme Office confirmation) uploaded as `eligibility_document` where available; MOM/university rule sources recorded with URL and date in `career_brief.school_rules` / `work_auth`.
- Acceptance: `work_auth_status` and `school_eligibility_status` each `owner_confirmed`, `needs_review` or deliberately `unknown`; availability dates/hours set or null; nothing inferred from student status or nationality.

### 4. Candidate Profile and Application History UI (web, P3-A scope)
- Profile: upload form gains the new kinds; facts editor shows trust, evidence class, linked document and the per-fact requirement; eligibility form shows attestation text and document links.
- New **History** page (`/history`): 46 opportunities with research/submission/progress badges and evidence class; actions = link requisition, link CV, record submission (receipt or attestation), set progress, mark not submitted; events timeline; `confirmed_prior_applications` summary.
- Jobs page: "possible prior application" warning via `prior_application_match` (warn only for `unknown`; "applied on <date>" for `submitted`).
- Acceptance: all actions go through the 004 owner functions (no direct table writes); anonymous access redirected; no PII in logs; tsc/eslint/vitest/build green; owner UAT with screenshots.

## Guard-rails carried forward
- Model calls stay off; extraction and matching helpers are deterministic.
- No fact becomes verified without owner action; no opportunity becomes submitted without evidence; eligibility is never inferred.
- Every write audited; rollback of the import batch is refused once facts are verified or submissions recorded (by design).
- P3 Matching Engine starts only after: verified facts ≥ the set the owner wants used, eligibility statuses set (or explicitly unknown → `needs_review` everywhere), and a separate GO.

## Owner inputs needed to begin
1. Master CV file (and any tailored CV files / receipts you still have).
2. Answers or documents for E1–E7, or an explicit "leave unknown" per item.
3. Confirmation of the History page scope and whether P3-A may use the worker for offline text extraction (no network, no model).

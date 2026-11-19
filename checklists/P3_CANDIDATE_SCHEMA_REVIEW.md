# P3 Candidate Data Model — Schema Review, Migration Proposal and Import-Readiness Review

Date: 2026-10-26 · Status: **PROPOSAL — nothing applied, no hosted writes, no model calls.**
Decisions received: C1 conditional (approach approved, no execution) · C2 schema review required · C3 CVs to follow · C4 eligibility stays unknown.
Safeguards unchanged: `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `DAILY_APPLICATION_LIMIT=0`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false`.
Files: `db/proposals/004_p3_candidate_history.proposed.sql` (proposed migration, not in `supabase/migrations/`), `agents/tests/db/test_p3_candidate_history_proposal.py` (8 tests, local Postgres only), `scripts/p3_evidence_map.py` (private evidence map). The imported package, staged plan and evidence maps stay in git-ignored `private/candidate_package_2026-10/` — all 46 opportunities (incl. 30 research leads) and all 19 CV references preserved there.

## 1. Refined candidate data model

The earlier `prior_applications` design collapsed "what happened before" and "was it submitted" into one status. The refined model keeps **three orthogonal states** on one table, `prior_opportunities`, so a drafted CV can never look like an application:

| Column | Values | Meaning |
|---|---|---|
| `research_stage` | `researched` · `cv_drafted` | what the owner did before any submission (from the package) |
| `submission_state` | `unknown` · `not_submitted` · `submitted` | **only `submitted` is an application**; default `unknown` |
| `progress_state` | `none` · `acknowledged` · `assessment` · `interview` · `offer` · `rejected` · `withdrawn` · `closed` | post-submission progression; CHECK: non-`none` requires `submitted` |

Package rows map as: `RESEARCHED` → (`researched`, `unknown`, `none`); `CV_DRAFTED` → (`cv_drafted`, `unknown`, `none`). Nothing becomes `submitted` at import.

Guards built into the table:
- `submitted` requires `submitted_on` **and** evidence: a receipt document (`evidence_class='T1'`, `evidence_document_id`) or a dated attestation (`'T2'`, `attested_at`, `attestation_text ≥ 10 chars`). Enforced by CHECK, and by `record_prior_submission()` which raises `EVIDENCE_REQUIRED` otherwise.
- `location_verified` defaults `false` (the package's "Singapore" is a constant); `live_status` defaults `unknown` (snapshot ≠ open job).
- `job_id` nullable → P2 `jobs` (`ON DELETE SET NULL`); `cv_document_id` / `evidence_document_id` → `candidate_documents` (`RESTRICT`).
- `canonical_key` unique per owner → two tracker rows resolving to the same requisition **must** be merged by the owner (the DB refuses the second link).
- Append-only `prior_opportunity_events` (immutable trigger) records every state change with evidence class.
- **View `confirmed_prior_applications`** (`submission_state='submitted'`, `security_invoker`) is the only surface the dashboard, reporting and dedup may treat as "applications".

Supporting additions: `import_batches` (idempotency and rollback unit; unique per owner × package hash); `evidence_facts` gains nullable `trust`, `evidence_class`, `evidence_document_id`, `import_batch_id`, `source_row_sha256` plus CHECK `verified ⇒ trust ∈ {owner_attested, document_backed}`; `candidate_documents` gains kinds `prior_tailored_cv`, `application_receipt`, `eligibility_document`, image receipts (png/jpg) in the `application-receipts` bucket only, and a composite `(owner_id, id)` key.

Nothing in the existing `applications` / `approvals` / `application_packages` path is touched; INV-01…04 are unaffected.

## 2. Proposed migration — summary for approval (`db/proposals/004_p3_candidate_history.proposed.sql`)

| Area | Change | Additive? |
|---|---|---|
| `import_batches` | new table | yes |
| `evidence_facts` | 5 nullable/defaulted columns, 2 FKs, partial unique index `(owner_id, source_row_sha256)`, CHECK on verified trust | yes (existing rows: `trust='unverified'`, all other new columns null) |
| `verify_fact()` | same signature; verifying sets `trust` to `document_backed` (document linked) or `owner_attested`; un-verifying falls back to the origin class | behaviour extension, no data rewrite |
| `candidate_documents` | widened `kind` / `content_type` / `storage_key` CHECKs; bucket-by-kind CHECK; `(owner_id,id)` unique | yes |
| `register_candidate_document()` | same signature; receipts → `application-receipts`; images only as receipts | extension |
| storage policy `owner_upload_receipts` | now requires a pending `candidate_documents` row (same as originals) | tightening |
| `prior_opportunities`, `prior_opportunity_events`, view `confirmed_prior_applications` | new | yes |
| functions `record_prior_submission`, `set_prior_progress`, `set_prior_not_submitted`, `link_prior_opportunity`, `prior_application_match`, `rollback_candidate_import` | new, SECURITY DEFINER, owner-checked, audited | yes |

**RLS:** every new table has RLS enabled with owner-only `SELECT` (`owner_id = auth.uid()`); `INSERT/UPDATE/DELETE` are **revoked** from `authenticated`/`anon` (Supabase grants ALL by default — tests prove a browser session cannot write). Writes happen only through the owner functions (which call `require_owner()`) or the owner-run import script (DB role, explicit `owner_id`).

**Uniqueness:** `(owner_id, source_row_sha256)` on facts and opportunities (re-import inserts 0); `(owner_id, canonical_key)` partial unique; `(owner_id, package_sha256)` on batches.

**Audit trail:** `log_audit` on every function (`prior_submission_recorded/denied`, `prior_progress_set`, `prior_opportunity_linked`, `candidate_import_rolled_back`, `fact_verified` with trust) — opaque ids, counts, hashes; no claim text or contact data. Plus the immutable event log per opportunity.

**Rollback:** `rollback_candidate_import(batch)` deletes only that batch's rows and **refuses** if any fact is owner-verified or document-backed, any opportunity is `submitted` or linked (job/CV), or any fact is cited by a `job_evaluations` row. The profile version created by the import is kept (INV-05: versions are immutable history).

Local verification: the proposal applies cleanly on top of 001–003 in the test harness; 8 tests pass covering every rule above (plus the existing DB suite, 2 environment-only failures in the partial cloud copy as before). Not run against hosted Supabase.

## 3. Source-to-field evidence map

Private per-fact map: `private/candidate_package_2026-10/staged/evidence_map.csv` (45 rows) and `evidence_map_profile.csv` (6 profile fields). Rules and counts:

| Category | n | Imported as | Required before the owner may verify | Checklist |
|---|---|---|---|---|
| experience | 6 | `cv_reported`, T3 | owner confirmation against the uploaded master CV (titles, employers, month ranges); resolve `Fictional App`/`Fictional App` | E9 |
| achievement (all quantified) | 7 | `cv_reported`, T3 | owner confirms exact figure, period and scope; **stronger source recommended** (employer letter, dashboard export) before any exported CV uses the number | E9 |
| skill — professional | 12 | `cv_reported`, T3 | owner confirmation against master CV; "level not measured" caveats stay | E9 |
| skill — academic / learning / exposure | 13 | `self_reported`, T3 | per-item owner statement of what was completed independently vs a course exercise; never "production" | E10 |
| skill — unknown evidence | 2 | `self_reported`, T3 | leave unverified | E10 |
| project (professional) | 3 | `cv_reported`, T3 | owner confirmation against master CV | E9 |
| education | 2 | `cv_reported`, T3 | **document required** (enrolment letter / transcript) | E8 |

No category is auto-promoted; `verify_fact()` is the only path to `verified_by_owner=true` and it records *how* (`owner_attested` vs `document_backed`).

## 4. Preservation of imported data

- `private/candidate_package_2026-10/pkg/` — the 14 original files, byte-identical to the generator output.
- `staged/staged_import_plan.json` — 46 opportunities (16 drafted + 30 research leads), 19 CV references, 45 facts, 4 rejections, 12 owner questions; `dry_run_report.md`; evidence maps.
- In the database (after approval) all 46 rows go into `prior_opportunities` with their original `source_ref` (APP-xxx), `source_snapshot_date`, `cv_version_ref` (CV-xxx) and `source_row_sha256`; research leads keep `research_stage='researched'`. Nothing is dropped; nothing is upgraded.

## 5. Preventing duplicate recommendations for confirmed historical applications

`prior_application_match(owner, canonical_key, posting_url_normalized, employer_normalized, title_normalized)` returns match level **exact_key → exact_url → probable** with the opportunity's `submission_state`. P3 (and the Jobs UI) call it for every job before evaluation:

| Match | `submission_state` | Effect in P3 |
|---|---|---|
| exact_key / exact_url | `submitted` | evaluation flagged `already_applied`; job can never enter an apply-ready queue; shown as "applied on <date>" |
| exact_key / exact_url | `unknown` | **warning** "possible prior application — confirm"; not blocked, not counted as applied; owner resolves via `record_prior_submission` or `set_prior_not_submitted` |
| probable | any | needs-review note; owner links or dismisses; never auto-merged |
| none | — | normal evaluation |

Progression `rejected`/`withdrawn` → "previously rejected/withdrawn on <date>" warning. Employer caps are counted over `confirmed_prior_applications` only, grouped by an employer alias map (e.g. [employer] ≡ [employer]). Reporting counts use the view, never the base table. Tests show `unknown` and `submitted` are returned distinctly for the same requisition.

## 6. Private CV upload and review workflow (existing architecture)

Already in place: `POST /api/profile/cv-upload` → `register_candidate_document()` (pending row, opaque key `owner/uuid.ext`) → direct upload to the private `candidate-originals` bucket (policy requires the pending row) → `mark_candidate_document_uploaded(sha256)`; signed 60-second downloads only; `verify_fact()` from the Profile facts editor. Reused as follows:

1. **Master CV (CV-003):** Profile → Upload, kind `original_cv`, label "master CV 2026-09". SHA-256 recorded.
2. **Earlier bases (CV-001/002) and tailored CVs (CV-004…009):** kind `prior_tailored_cv` (new), label "prior tailored CV — <employer/role> — not proof of submission"; after upload the owner links it to the opportunity (`cv_document_id`). AI text drafts (CV-101…110) have no file; they stay as `cv_version_ref` only.
3. **Receipts:** kind `application_receipt` (pdf/png/jpg) → `application-receipts` bucket → `record_prior_submission(id, date, document_id, null)` (T1). Without a receipt, a dated attestation (T2) is the only alternative.
4. **Fact review:** the import links each fact's `source_ref` to the master CV document once uploaded (`evidence_document_id`), so verification becomes `document_backed`; facts not traceable to the master CV stay `owner_attested` at best.
5. **Diff aid (offline, later):** text extraction of master vs tailored CVs produces an "unsupported wording" list for review — deterministic, no model calls.

Needed UI additions (P3 scope, not now): kind options in the upload form, a History page listing `prior_opportunities` with evidence badges, and the record-submission / link forms calling the new functions.

## 7. Minimal owner verification checklist (privacy-conscious)

Answer each with **a statement or a document — or "unknown"**; nothing is inferred from student status, nationality or past employment. Documents go only into the private bucket; the system stores statuses, dates and hashes, not scans in logs.

| # | Item | Minimal answer |
|---|---|---|
| E1 | Residency basis for working in Singapore | pass/exemption type only (no document number) or unknown |
| E2 | Pass validity end date and work conditions | date + "allows full-time internship: yes/no/unknown" |
| E3 | Full-time 6-month internship permitted (MOM/university basis) | official source URL + date checked, or unknown |
| E4 | university approval: credit-bearing, duration allowed, window | Programme Office confirmation (T1) or unknown |
| E5 | Availability start/end, hours/week | dates + hours |
| E6 | Current role during internship: allowed? hours? | yes/no/unknown + hours |
| E7 | Minimum stipend / paid only | SGD figure or "no minimum" |
| E8 | Enrolment + expected graduation | enrolment letter (T1) |
| E9 | 28 CV-derived facts confirmed against master CV | per-fact accept/edit/reject in Profile |
| E10 | 15 academic/learning skills: independent vs course exercise | per-item one-line scope |
| E11 | Targeting: track order, allow/block lists, employer caps | short list |

## 8. Revised import plan with approval boundaries

| Phase | What happens | Writes | Approval needed |
|---|---|---|---|
| **A. Migration** | copy proposal to `supabase/migrations/…_004_…sql`; validator dry run (exact pending list); `supabase db push --yes`; post-check: tables/policies/functions exist, existing row counts unchanged | schema only | **A** (this document) |
| **B. Profile + facts** | `import_batches` row; new `profile_version` (statuses unknown, availability null); 45 facts `verified=false` with trust/evidence_class/batch/hash; audit `candidate_import` ×2; pre/post keep-set fingerprint; rollback on count or fingerprint mismatch | 1 + 45 rows | **B** (after A) |
| **C. Opportunities** | 46 `prior_opportunities` (16 `cv_drafted`, 30 `researched`; all `submission_state=unknown`, `location_verified=false`, `live_status=unknown`) + 46 `imported` events; audit ×1 | 46 + 46 rows | **C** (can be combined with B) |
| **D. Documents** | owner uploads master CV, prior CVs, receipts through the Profile UI | owner-driven | none (owner acts) |
| **E. Reconciliation** | per opportunity: link URL/requisition, link CV, record submission (receipt or attestation), set progress; near-duplicates APP-004/038 and APP-013/019 resolved; `set_prior_not_submitted` where applicable | owner-driven via functions | none (owner acts; each call audited) |
| **F. Verification** | owner reviews facts in Profile; `verify_fact` records trust; eligibility set via `set_profile_eligibility` with attestation text | owner-driven | none |
| **R. Rollback** | `rollback_candidate_import(batch)` dry-run first (validator phase), then execute | deletes batch rows only | **R** (separate) |

Fixed boundaries: no `applications` rows; no `submitted` at import; no fact verified at import; package weights never adopted; model calls stay off; the 30 research leads are never written to `jobs`; P3 evaluation code is not started by this plan.

## 9. Import-readiness review

| Item | Status |
|---|---|
| Data-quality approach, classification, staged design | approved (C1) |
| Proposed migration + RLS + idempotency + audit + rollback | **ready for review** (this document + SQL); tested locally, not applied |
| Evidence map | ready (private CSV; rules in §3) |
| Original data preserved | yes (private staging, 46 + 19 intact) |
| Duplicate-recommendation prevention | designed and tested at DB level; P3 wiring pending |
| CV upload/review workflow | existing path reused; 3 UI additions deferred to P3 |
| Owner inputs | master CV + tailored CVs (C3) and E1–E11 (C4) pending |

**Recommendation: NO hosted write until approval A (migration) is given; then B+C in one approved session. Stopped here.**

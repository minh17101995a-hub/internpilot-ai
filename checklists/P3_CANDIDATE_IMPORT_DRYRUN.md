# P3 Candidate Intelligence Import — Audit, Mapping and Dry-Run Plan

Date: 2026-10-26 · Status: **DRY RUN ONLY — no hosted writes, no migration applied, no model calls.**
Package: `InternPilot_AI_Candidate_Handoff_2026-10-26.zip` (14 files; byte-identical to the output of the supplied generator script; CRC OK). Private copy staged under `private/candidate_package_2026-10/` (git-ignored). Companion QA report: `INTERNPILOT_IMPORT_QA.md` (all of its findings confirmed below).
Safeguards unchanged: `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `DAILY_APPLICATION_LIMIT=0`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false`.
This document deliberately contains **no contact data** and no per-row personal detail; the per-row plan lives only in the private staging folder (`staged_import_plan.json`).

## 1. Candidate Intelligence Import Audit

| Area | Package content | Finding | Recorded as |
|---|---|---|---|
| Identity | name, email, phone, LinkedIn present; citizenship `UNKNOWN` | Contact data is excluded from this import (Profile UI only, P4). Citizenship unknown; **never inferred** from name, university or pass. | owner question |
| Employment chronology | 6 roles, 2019-05 → present, all `VERIFIED` | Contiguous, month-granular, no gaps/overlaps. Source is the CV (not bundled) → `VERIFIED` is **CV-reported**, not verified. Employer spelled two ways (`Fictional App`/`Fictional App`). Current role (2026-01 → present) overlaps the full-time MSc (2026-08 →) → clarify scope/hours (OPEN_QUESTIONS #14). | 6 `evidence_facts` (experience, `cv_reported`, unverified) |
| Academic background | MSc Business AI, university, 2026-08 → 2027-08 (`CV_REPORTED_NOT_OFFICIALLY_VERIFIED`); Bachelor 2013–2017 | Graduation date unverified; one elective registration cited as source. Degree level is the only hard check the package marks `VERIFIED`; still needs T1 (enrolment letter/transcript). | 2 `evidence_facts` (education) + `career_brief.education` |
| Internship availability | window 2027-01-04 → 2027-07-11 reported; 6 months preferred; 10-week credit minimum; university approval required | Reported in conversation; **6-month authorisation `UNKNOWN`**; class/work schedule unverified. | `availability_*` **null**; `school_eligibility_status=unknown` |
| Work authorisation | Student's Pass claimed; validity `None`; concurrent remote work `None` | No document, no attestation. | `work_auth_status=unknown` |
| Skills (27) | 12 `VERIFIED`, 12 `USER_REPORTED`, 3 `UNKNOWN`; all sourced to the conversation | Even "VERIFIED" skills are conversation-asserted, CV-backed at best (3 cite the CV explicitly). Caveats preserved verbatim (e.g. SQL/Python = fundamentals; agent work = academic exercises). | 27 `evidence_facts` (skill, `cv_reported`/`self_reported`) |
| Achievements (7) | all `VERIFIED`, scope "Candidate CV claim" | CV claims restated by an AI; no document bundled. Metrics kept exactly as stated; **not independently verified**. | 7 `evidence_facts` (achievement, `cv_reported`) |
| Projects (6) | 3 professional (CV), 3 MSc group exercises `cv_eligible=false` | Exercise A, Exercise B, Exercise C **rejected** from import (docs/09 exclusion). | 3 facts; 3 rejected |
| CV versions (19) | 3 base, 6 drafted (files referenced, not included), 10 AI text drafts; `submission_evidence` empty for all | **0 files in the package.** No CV proves a submission. | 9 expected uploads; 10 T3 references |
| Opportunities (46) | 16 `CV_DRAFTED`, 30 `RESEARCHED`; 0 `SUBMITTED`; all URLs/dates empty; location = "Singapore" for all (generator constant); `job_status_live_verified=NO` for all | 30 are research leads from the 24 Oct snapshot — **not open jobs, not applications**. 16 have a drafted CV — **submission unresolved**, not "not applied". Location unverified per source. None of the 46 employers is a P2 board (Databricks/Stripe/Anthropic/Palantir) → 0 `job_id` links today. | 16 `prior_applications` (unresolved); 30 research leads (not imported) |
| Employer targets (14) | `NOT_AN_APPLICATION`, role unconfirmed | Networking/research list only. | not imported (future source-list input) |
| Matching config | proposed weights 30/25/15/15/10/5; 7 hard checks (5 `UNKNOWN`) | **Rejected**: P3 contract is role 30 / experience evidence 25 / timing-eligibility 20 / industry 10 / learning 10 / recency 5 (`contracts/evaluation.schema.json`). Hard checks map to profile status fields, all `unknown`. | policy not imported |

Totals after classification: **45 evidence facts (0 verified)** · **1 new profile version** · **16 unresolved prior applications** · **30 research leads** · **0 confirmed submissions** · **4 rejected items** · **12 owner questions**.

## 2. P3 Candidate Schema Mapping

Evidence classes: **T1** primary document · **T2** owner attestation · **T3** AI-derived / CV-restated · **T4** external research (checklist §2). `trust` values stored on each fact: `cv_reported`, `self_reported`, `owner_reported`, `unverified_research`; `verified_by_owner` is set only through the Profile review UI.

| Package field | Target | Transform | Evidence class → trust |
|---|---|---|---|
| `candidate_profile.identity.*` (contact) | — (Profile UI, P4) | excluded from import | — |
| `identity.citizenship_status` | `career_brief.work_auth.citizenship` | keep `unknown` | owner question |
| `education[]` | `evidence_facts(category=education)` + `career_brief.education[]` | verbatim; `graduation_status` kept as note | T3 → `cv_reported` |
| `internship.school_internship_window_reported` | `career_brief.internship_window_reported` | kept as *reported*; `availability_start/end` stay **null** | T2-candidate (needs attestation) |
| `internship.six_month_authorization_status`, `smu_approval_required`, `credit_bearing_minimum_weeks` | `school_eligibility_status=unknown`; `career_brief.school_rules` | unknown until university T1 or T2 | owner question |
| `internship.student_pass_*`, `concurrent_remote_work_permission` | `work_auth_status=unknown`; `career_brief.work_auth` | unknown | owner question |
| `internship.minimum_compensation_sgd` | `career_brief.targeting.paid_minimum_sgd` | null | owner question |
| `work_preferences.*`, `positioning` | `career_brief.targeting`, `career_brief.positioning` | verbatim | T2-candidate → `owner_reported` |
| `employment_history.csv` rows | `evidence_facts(experience)` | one fact per role: role, employer, dates, responsibilities; `evidence_status=VERIFIED` **downgraded** | T3 → `cv_reported` |
| `achievements.csv` rows | `evidence_facts(achievement)` | metric kept exactly (`411000+`, `291000000+ USD`, …) | T3 → `cv_reported` |
| `skills_inventory.csv` rows | `evidence_facts(skill)` | claim includes context and caveat | T3 → `cv_reported` (VERIFIED) / `self_reported` (others) |
| `projects_registry.json` cv_eligible=true | `evidence_facts(project)` | verbatim results | T3 → `cv_reported` |
| `projects_registry.json` cv_eligible=false | **rejected** | — | — |
| `cv_version_registry.csv` base versions | `candidate_documents(kind=original_cv)` **when the file is uploaded** (CV-003 = master) | upload via Profile; SHA-256 recorded | T1 once uploaded |
| `cv_version_registry.csv` CV_DRAFTED (files) | `candidate_documents(kind=other, label="prior tailored CV — not proof of submission")` when uploaded | diff vs master → new wording flagged unsupported | T3 |
| `cv_version_registry.csv` ASSISTANT_DRAFTED (text) | reference only (`prior_applications.cv_version_id`) | no document row unless the owner exported a file | T3 |
| tracker `CV_DRAFTED` rows | **`prior_applications`** (new additive table, §4) | `submission_status=unresolved`, `location_verified=false`, `live_status=unknown`, `job_id=null` | T2-candidate |
| tracker `RESEARCHED` rows | not imported (kept in private staging as research leads) | future input to an owner-approved source list; never a `jobs` row | T4 |
| `employer_targets.csv` | not imported | — | T4 |
| `config/matching_rules.json` weights | **rejected** | P3 contract weights kept | — |
| `config/matching_rules.json` hard checks | profile status fields | all `unknown` | — |

Six-way separation used throughout: (1) verified evidence — **none yet**; (2) owner-reported facts — preferences, positioning, reported window; (3) AI-generated/drafted — 10 CV text drafts, restated achievements/skills; (4) unverified historical research — 30 leads, 14 employer targets, MOM/university rules; (5) unknown eligibility — citizenship, pass validity, 6-month authorisation, schedule, stipend, concurrent work; (6) confirmed historical applications — **zero**.

## 3. Eligibility Verification Checklist (owner)

Each item is **unknown** until answered; P3 outputs `needs_review` (never `eligible`) while any hard item is unknown.

| # | Question | Evidence accepted | Profile field |
|---|---|---|---|
| E1 | Citizenship / residency status | T2 attestation (document optional) | `career_brief.work_auth.citizenship` |
| E2 | Current pass type, validity end date and conditions (e.g. Student's Pass work rules) | T1 pass document or T2 dated attestation | `work_auth_status` |
| E3 | Is a full-time 6-month internship (Jan–Jul 2027) permitted under the pass and MOM rules? Basis (e.g. school-arranged, credit-bearing exemption) | official MOM/university source URL + access date (T4→T1) or T2 | `work_auth_status` |
| E4 | university programme approval for the full duration; credit-bearing registration (10-week/1 CU default vs 6 months); required window | university Programme Office confirmation (T1) | `school_eligibility_status`, `career_brief.school_rules` |
| E5 | Exact availability start/end and hours per week; Jan–Jul 2027 class timetable | T2 attestation + timetable (T1) | `availability_start/end`, `career_brief.availability` |
| E6 | Concurrent employment (current role) allowed during the internship? Scope/hours of the current role | T2 attestation; employer/university rule if any | `career_brief.availability.concurrent_work` |
| E7 | Minimum acceptable stipend (SGD/month) and paid-only preference | T2 | `career_brief.targeting.paid_minimum_sgd` |
| E8 | Expected graduation date and enrolment status | T1 enrolment letter / transcript | education fact → verified |
| E9 | Confirm each of the 6 employment rows and 7 achievement metrics against the master CV; resolve `Fictional App`/`Fictional App` | master CV upload (T1) + per-fact review | `evidence_facts.verified_by_owner` |
| E10 | Which AI-agent/automation items were completed independently vs course exercises | T2 per item (+ repo/URL if any) | skill facts |
| E11 | Track ordering, company allow/block lists, excluded role types, per-employer caps ([employer]/[employer]: 6 tracker rows) | T2 | `career_brief.targeting` |

## 4. CV and Application Reconciliation Report

**Facts:** 46 tracker rows → 16 with a drafted CV, 30 research-only; 0 URLs, 0 dates, 0 receipts; 19 CV references, 0 files. The owner states some tailored CVs were actually submitted → the tracker is **incomplete**; "no evidence" is **unresolved**, not "not applied".

**Duplicate detection:** exact (company, title) duplicates: 0. Near-duplicates (same employer, title overlap ≥25%) for owner review — never auto-merged: APP-004/APP-038 ([employer]), APP-013/APP-019 ([employer]). Multi-row employers: [employer] 5, [employer] 4, [employer]/[employer]/[employer]/[employer]/[employer]/[employer]/[employer] 2 each; [employer]+[employer] = 6 rows (employer-cap question). Four titles are research headings, not requisitions (APP-026, 028, 039, 041). Links to P2 `jobs`: **0 possible** (different employers).

**Proposed additive table `prior_applications`** (approval required before migration; design from checklist §5.2, extended):
`id, owner_id, import_batch_id, source_application_id (APP-xxx), employer, employer_normalized, role_title, title_normalized, location_claimed, location_verified bool, posting_url, posting_url_normalized, ats_requisition_id, canonical_key, job_id (nullable FK → jobs, ON DELETE SET NULL), cv_version_id, cv_document_id (nullable FK → candidate_documents), submission_status ('unresolved'|'not_submitted'|'submitted'|'acknowledged'|'assessment'|'interview'|'offer'|'rejected'|'withdrawn'), submitted_on, evidence_class ('T1'|'T2'), evidence_document_id, evidence_note, live_status, status_on, source_row_sha256, created_at, updated_at` — RLS owner-only; unique `(owner_id, source_row_sha256)`; check: `submission_status in ('submitted',…) ⇒ evidence_class is not null`. A small `prior_application_events` (status change log, append-only) is optional. The table never feeds the submission engine and is never an approval.

**Reconciliation workflow (to run later, per row, owner-driven):**
1. **Requisition identity** — owner supplies the original URL (or the ATS "job id" from the posting/confirmation email); system normalises it (lower-case host, tracking params stripped) and derives `canonical_key` (`greenhouse:<token>:<id>`, `lever:<site>:<id>`, `workday:<tenant>:<req>`, otherwise `url:<sha256>`).
2. **CV files** — owner uploads the master CV and the tailored CV actually used; system records SHA-256s, links `cv_document_id`, and diffs tailored vs master (new wording → unsupported claims list).
3. **Submission** — owner provides confirmation email/portal screenshot (uploaded to `application-receipts` as T1) **or** a dated per-row attestation (T2); only then `submission_status` moves to `submitted` with `submitted_on`.
4. **Progression** — later statuses (acknowledged/assessment/interview/offer/rejected/withdrawn) appended as events with evidence class; "no reply" is never `rejected`.
5. **Duplicates / prior-submission guard** — before any future application: match by `canonical_key` → `posting_url_normalized` → (employer alias + normalised title + location + month) → owner review; a match in `submitted…offer` blocks the queue (`already_applied`); `rejected` warns.
6. **Employer caps** — counted over `prior_applications` per employer group (alias table, e.g. [employer] = [employer]); enforced as warnings for owner review.
7. **Live status** — never inferred from the 24 Oct snapshot; re-verified only by an owner-approved read-only fetch (P2 pipeline) when a source is added.

## 5. Dry-Run Import Results

Run: `python3 -I scripts/p3_candidate_import.py --package private/candidate_package_2026-10/pkg --out private/candidate_package_2026-10/staged` (no DB, no network; tests `agents/tests/scripts/test_p3_candidate_import.py` 2 passed).

| Target | Action | Count |
|---|---|---|
| `candidate_profiles` | insert new `profile_version` (work_auth=unknown, school=unknown, availability=null) | 1 |
| `evidence_facts` | insert, all `verified_by_owner=false` | 45 (experience 6, achievement 7, skill 27, project 3, education 2; trust: cv_reported 30, self_reported 15) |
| `candidate_documents` | **none now** (0 files in package); expected later uploads | 9 PDFs (1 master, 2 earlier bases, 6 tailored); 10 AI text drafts have no file |
| `prior_applications` | insert as `submission_status=unresolved` (**requires the approved migration first**) | 16 |
| research leads | not imported; kept in private staging | 30 |
| employer targets | not imported | 14 |
| config | weights rejected; hard checks → unknown status fields | 0 rows |
| rejected | 3 excluded exercises, 1 config | 4 |
| audit_events | one `candidate_import` event per table group (counts + batch id only, no PII) | 3 |

Validation: all JSON/CSV parse; 46 APP ids and 19 CV ids unique; all CV references resolve; invariants held — CV_DRAFTED→submitted 0, VERIFIED→verified_by_owner 0, package weights adopted no, excluded projects imported 0, contact data staged 0 (asserted by the script).

Data-quality issues: `Fictional App`/`Fictional App` spelling; all 7 achievements and 6 employment rows labelled VERIFIED without documents; current role overlaps full-time study; 46 locations are a generator constant; 10 CV "versions" are text drafts; graduation date unverified; 4 research-heading titles.

**Safe import plan (when approved):**
1. Preconditions: owner approval of this plan and of the `prior_applications` migration; migration applied via the P2 validator pattern (`supabase db push --yes`, exact pending list, dry run first); `p2_hosted_validate --phase breakdown` baseline recorded.
2. Pre-write fingerprint (same technique as the benchmark cleanup): counts + content hashes of `candidate_profiles`, `evidence_facts`, `candidate_documents`, `jobs`, `job_sources`, `work_items`, `agent_runs`, existing `audit_events`.
3. One transaction per table group under the owner's JWT (RLS enforced; no service key on the web tier): (a) profile version; (b) 45 facts; (c) 16 prior applications. Idempotent on `(owner_id, source_row_sha256)`; re-running inserts 0.
4. In-transaction guards: expected row counts exactly; keep-set unchanged; `verified_by_owner=false` for every inserted fact; no row references excluded projects; otherwise rollback.
5. One audit event per group: `candidate_import` with `import_batch_id`, table, count — no claim text, no contact data.
6. Post-import read-only report: counts by category/trust, unknown fields remaining, 0 verified until the owner reviews.
7. Rollback: `--phase cleanup-import --batch <id>` (dry run first, owner-approved) deletes only rows with that `import_batch_id` and with no dependants; earlier profile versions are never touched.

## 6. Import Readiness: **CONDITIONAL GO**

Ready now (no approval needed to prepare): classification, mapping, dry-run plan, tests.
**Blocked until the owner acts:**
- **C1** approve this plan (tables, counts, trust rules) — explicit written approval required before any hosted write;
- **C2** approve (or decline) the `prior_applications` additive migration; without it, only the profile version and the 45 facts can be imported, and the 16 drafted applications stay in private staging;
- **C3** upload the master CV (CV-003) through the Profile UI so the 45 facts can be reviewed against a T1 source — the import can proceed before this, but no fact becomes verified until then;
- **C4** answer E1–E7 (or explicitly leave them unknown) — not required for import, required before P3 can ever output `eligible`.
No-go conditions: any request to import tracker rows as `applications`, to mark anything submitted without evidence, to adopt the package weights, or to set work authorisation from student status.

**Stopped here. No hosted database writes have been made. Awaiting explicit owner approval of this plan.**

## 7. Import runner (added 2026-10-26 after Migration A) — `--phase import-candidate`

`agents/.venv/bin/python scripts/p2_hosted_validate.py --phase import-candidate` (dry run; default `--staged private/candidate_package_2026-10/staged`).
Execution only with `--i-approve-import` after the owner's explicit B/C approval. Rollback: `--phase rollback-import --batch <id prefix>` (dry run) then `--i-approve-import-rollback`.

What it enforces, in order: staged plan present → plan integrity (1 / 45 / 46 = 16 + 30; every fact unverified with a trust class and a 64-hex row hash; no opportunity submitted; row hashes unique; profile statuses unknown; 4 rejections; **no contact data** in the plan) → the plan equals a fresh dry run of the 14-file package (package re-hashed; the staged plan is not trusted blindly) → owner identity (hosted `app_owner` = `OWNER_USER_ID`) → schema 001–004 recorded and 004 objects/columns present → existing batch for this package (idempotency) → no queued/leased work, no worker session, no live source, applications/packages/approvals 0 → keep-set fingerprint of 14 groups (jobs, sources, work items, runs, applications, packages, approvals, evaluations, CV versions, documents, pre-existing profiles/facts/opportunities, existing audit rows).
Writes (only when approved): **group B** in one transaction — `import_batches` row (deterministic uuid5 of owner + package hash, status `applied`), one new `candidate_profiles` version (statuses `unknown`, availability null), 45 `evidence_facts` (`verified_by_owner=false`, trust/evidence_class/batch/row hash, `ON CONFLICT DO NOTHING`), guards (exact count, zero verified, keep-set unchanged) else rollback, one `candidate_import` audit row; **group C** in a second transaction — 46 `prior_opportunities` (16 `cv_drafted` + 30 `researched`, all `submission_state=unknown`, `progress=none`, `location_verified=false`, `live_status=unknown`) + 46 `imported` events, same guards, one audit row. Then a read-only post-import report (counts, 0 verified, 46 unknown, view empty, applications 0, keep-set unchanged after commit).
Re-running inserts 0 rows (row-hash uniqueness) and reports it. Local tests: `agents/tests/db/test_candidate_import_runner.py` (synthetic package of identical shape): exact counts; duplicate import inserts zero; a failing group rolls back only that group; cross-owner (`OWNER_USER_ID` mismatch) refused; tampered plan (verified fact / submitted opportunity) refused; keep-set preserves P2 rows; rollback dry-run-first and executed through `rollback_candidate_import()`; wildcard batch prefixes refused.

## 8. Hosted dry run — 2026-10-26 19:14:50 SGT (owner-executed, no writes): **34 passed, 0 failed**
- Owner `357b8ddf…` = `OWNER_USER_ID`; hosted PostgreSQL 17.11; migrations 001–004 recorded; 004 columns/tables present.
- Plan: 1 profile version, 45 facts (all unverified, trust + row hash), 46 opportunities (16 drafted + 30 researched, none submitted), 4 rejections, no contact data; staged plan equals a fresh dry run of the 14-file package.
- **Approved package content hash (sha256 over the 14 extracted files): `1dec200258c8c6a9…`**; deterministic batch id `402ee904…`, profile id `643fbfdb…`. The execute run must print the same three values.
- Preconditions: no queued/leased work, no worker session, no live source; applications / packages / approvals 0; no execute_application items.
- Keep-set before import: jobs 2,619 (`a84ce925f6de…`), sources 6, work_items 8, agent_runs 9, audit_events 38 (`7498a0011473…`), all other groups empty.
- Decision: **READY for Import B/C** — execution only on the owner's explicit approval (`--i-approve-import`).

## 9. Execution record — **IMPORT B/C COMPLETE** (2026-10-26, owner-executed from macOS Terminal)
| Run (SGT) | Phase | Result |
|---|---|---|
| 19:28:47 | `import-candidate --i-approve-import` | **65/65**: the full 34-check preflight passed inside the run (existing batch = none; package `1dec200258c8c6a9…`; batch `402ee904…`; profile `643fbfdb…`), then **group B committed** (profile_inserted=1, facts_inserted=45) and **group C committed** (opportunities_inserted=46, events_inserted=46), then the post-import report: batch applied; 45 facts, 0 verified, trust classes preserved; 46 opportunities all `submission_state=unknown` / `progress=none`, 16 cv_drafted / 30 researched; `confirmed_prior_applications` = 0; profile statuses unknown, availability null; 46 `imported` events; audit events for groups B and C; applications / packages / approvals 0; all 14 keep-set groups unchanged after commit |
| 19:29:53 and 19:30:12 | `import-candidate` (dry run ×2) | **34/34** each: existing batch `402ee904…` status=applied; counts profiles 1, facts 45, opportunities 46, events 46, batches 1; "nothing changed" — idempotent, no duplicates |
| 19:30:27 | `breakdown --expect-real 2607 --post-cleanup` | **27/27**: real 2,607; synthetic 12; applications / packages / approvals / evaluations / CV versions 0; no live source enabled |

Before → after (owner-scoped): candidate_profiles 0 → 1 (version 1), evidence_facts 0 → 45 (verified 0), prior_opportunities 0 → 46 (submitted 0), prior_opportunity_events 0 → 46, import_batches 0 → 1 (`402ee904…`, applied), audit_events 38 → 40 (+2 `candidate_import`); jobs 2,619 / job_sources 6 / work_items 8 / agent_runs 9 unchanged (hashes `a84ce925f6de…`, `7afc766d3547…`, `6f19f17ede47…`, `8c5d8e8f292b…`); applications, packages, approvals, evaluations, CV versions, documents all 0 before and after. Safeguards verified on every run: `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `ENABLE_REAL_JOB_FETCH=false`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0`. Evidence scanned: no contact data, secrets or local paths. Note: the owner ran the execute step directly; the runner performs the complete preflight before any write, so the pre-execution condition was met within the same run.

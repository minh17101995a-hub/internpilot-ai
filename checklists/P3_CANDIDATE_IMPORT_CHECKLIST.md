# P3 Pre-work — Candidate Intelligence Import Checklist & P3 Readiness

Status: **PLAN ONLY — nothing imported, nothing written to hosted Supabase.** Prepared 2026-10-26 after P2 Final GO.
Applies to: the owner's Candidate Intelligence Package from a previous AI conversation (CVs, application history, academic background, eligibility, experience, preferences).
Submission stays `disabled`; `MODEL_CALLS_ENABLED=false`; P3 implementation not started.

## 0. Non-negotiable rules
1. **AI-drafted ≠ verified.** Anything that originates in a previous AI conversation (summaries, rewritten bullets, research notes) enters as an *unverified claim*. It becomes a verified fact only when the owner confirms it in the Profile UI **and** it has a primary source or an explicit owner attestation.
2. **Tailored CV ≠ submitted application.** A tailored CV file proves only that a draft existed. An application counts as submitted only with submission evidence or an explicit owner attestation per application.
3. **Unknown work authorisation ≠ eligible.** `work_auth_status` and `school_eligibility_status` stay `unknown` until the owner attests; P3 must output `needs_review` (never `eligible`) while either is unknown.
4. **Tailored-CV wording is not a fact source.** Bullets that differ from the original CV (new metrics, titles, dates, scope) are flagged *unsupported* until traced to a primary source.
5. Existing exclusion stands: MSc group exercises **Exercise A, Exercise B, Exercise C** are never presented as employer projects or external business outcomes (`docs/09_CANDIDATE_INPUT_CHECKLIST.md`).
6. No personal file or record is committed to git, pasted into logs/audit metadata, or written to hosted Supabase before the owner approves the concrete import plan (§6).

## 1. How the package is supplied (owner action)
- Put the package in a private folder **outside the repository**, e.g. `~/InternPilot-Private/candidate_package_2026-10/` (the repo's `.gitignore` also ignores `private/` and `candidate_package*/` as a safety net). Connect that folder to the session only when ready.
- Expected contents (any subset is fine; missing items stay `unknown`):

| File | Purpose |
|---|---|
| `original_cv.pdf` / `.docx` | Master CV written/approved by the owner (primary source) |
| `tailored_cvs/<employer>_<role>_<date>.pdf` | Prior tailored versions (drafts unless an application record proves submission) |
| `applications.csv` | Application history, one row per application (template §5.1) |
| `academic/` | university admission/enrolment letter, transcript, programme internship guidance (primary sources) |
| `eligibility.md` | Owner's own statement of pass type, conditions, availability, hours (owner attestation) |
| `evidence/` | Certificates, portfolio/project URLs, employer letters, award notices |
| `preferences.md` | Track ordering, target/blocked companies, excluded roles, paid requirement |
| `ai_conversation_export.*` | The previous AI conversation, for traceability only (never a verification source) |

## 2. Evidence classes (stored with every claim)
| Class | Examples | Can support `verified_by_owner=true`? |
|---|---|---|
| **T1 primary document** | original CV, transcript, admission/enrolment letter, offer/employer letter, certificate, live portfolio URL | Yes, after owner review |
| **T2 owner attestation** | explicit, dated statement for one fact ("I hold X pass, valid to Y") | Yes, recorded as attestation |
| **T3 AI-derived** | previous-conversation summaries, tailored-CV rewrites, generated skill lists | **No** — candidate claim only, must be upgraded to T1/T2 |
| **T4 external research** | prior AI research on MOM/university rules, employer caps, deadlines | **No** — must be re-checked against an official source URL with access date |

`evidence_facts.source_ref` format: `<class>:<locator>`, e.g. `T1:doc/<document_id>#experience[2]`, `T2:attest/<YYYY-MM-DD>/<topic>`, `T3:ai_export#msg<n>` (T3 rows are never `verified_by_owner=true`).

## 3. Import mapping (package → existing schema)
| Package item | Target | Initial state | Verification required |
|---|---|---|---|
| Original CV file | `candidate_documents` (`kind=original_cv`, bucket `candidate-originals`) via the existing authenticated upload; SHA-256 recorded | `uploaded` | Owner confirms it is the current master |
| Facts in the original CV | `evidence_facts` (`category` ∈ experience, achievement, education, skill, project, certification, language; `claim` verbatim; `source_ref=T1:doc/…#section`) | `verified_by_owner=false` | Owner accepts/edits/rejects each fact |
| Tailored CVs | `candidate_documents` (`kind=other`, `label="prior tailored CV — <employer/role> — not proof of submission"`) | `uploaded` | Diff against original; new wording → T3 claims |
| Tailored CVs → `resume_versions` | **Not mapped.** `resume_versions` is for system-generated, QA'd, job-linked CVs (P4) | — | — |
| Academic background | `evidence_facts` (education) + `candidate_profiles.career_brief.education` {programme title, intake, expected completion} | unverified | T1 transcript/letter |
| School internship rules | `candidate_profiles.school_eligibility_status` + `career_brief.school_rules` {credit-bearing?, units, min/max duration, allowed window, registration steps, source URL/date} | `unknown` | university primary guidance or owner attestation |
| Work authorisation | `candidate_profiles.work_auth_status` + `career_brief.work_auth` {pass type, basis, conditions, valid_until, attested_at} | `unknown` | **T2 attestation required; never inferred from nationality or student status** |
| Availability | `candidate_profiles.availability_start/end` + `career_brief.availability` {hours/week, full/part-time, notice} | null | T2 attestation |
| Experience, achievements, AI skills | `evidence_facts` with metrics exactly as in the source | unverified | T1 (or T2 for undocumented items); AI skills need a project/URL/certificate or stay `self-reported` |
| Preferences & exclusions | `career_brief.targeting` {ordered tracks, locations, company allow/block lists, excluded role types, paid requirement, per-employer caps} | draft | Owner approves |
| Application history | **New additive table required** (§5) — not `applications` | — | Owner confirms each row |

Notes:
- `candidate_profiles` is versioned (INV-05): the import creates a **new `profile_version`**; earlier reviewed facts are never mutated.
- The existing `applications` table cannot hold historical, externally submitted applications: it requires an internal `job_id`, and `approved…applied` states require a system `approval_id` + `package_id` (INV-01/02/03). Writing history there would falsify those invariants.

## 4. Verification workflow
1. **Stage locally** (owner's Mac, outside the repo): inventory files, SHA-256 each, no uploads.
2. **Parse deterministically** (text extraction only; no model calls unless the owner separately approves provider, data handling and cost cap). Produce a *review sheet*: one row per proposed fact with class, source locator and conflicts.
3. **Diff tailored vs original CV**: every bullet absent from the original, or with a changed metric/title/date/scope, is listed as `unsupported` (T3).
4. **Conflict report**: dates that disagree across documents, duplicate employers/titles, AI claims without a source, course exercises presented as employer work.
5. **Owner review**: accept / edit / reject per fact; attest work authorisation, school rules and availability explicitly (or leave `unknown`).
6. **Approval of the concrete plan** (row counts per table, the profile version to create, the documents to upload) — only then any hosted write.
7. **Write** in one transaction per table group, with one `audit_events` row per batch (opaque ids and counts only, no PII); idempotent via `import_batch_id` + per-row source hash; re-running creates no duplicates.
8. **Post-import read-only report**: counts by class/category, verified vs unverified, unknown fields remaining.

## 5. Application history & deduplication
### 5.1 `applications.csv` template (owner fills; one row per application)
`employer, role_title, location, posting_url, ats_job_id (if known), date_submitted, channel (company site | Greenhouse | Lever | Workday | LinkedIn | email | referral | other), cv_file_used, status, status_date, evidence (receipt email | portal screenshot | none), notes`

Status vocabulary: `drafted_not_submitted | submitted | acknowledged | assessment | interview | offer | rejected | withdrawn | no_response | unknown`.
`submitted` and later states require `evidence` **or** an explicit owner attestation for that row; a CV file alone maps to `drafted_not_submitted`.

### 5.2 Proposed additive table `prior_applications` (owner approval needed before migration)
`id, owner_id, import_batch_id, employer, employer_normalized, role_title, title_normalized, location, posting_url, canonical_key (nullable), job_id (nullable FK to jobs, ON DELETE SET NULL), submitted_on, channel, status, status_on, evidence_class (T1|T2), evidence_document_id (nullable), source_row_sha256, created_at` — RLS owner-only, unique `(owner_id, source_row_sha256)`. It never feeds the submission engine and is never treated as a system approval.

### 5.3 Matching rules
1. **Exact**: ATS identity → `canonical_key` (`greenhouse:<token>:<gh_jid>`, `lever:<site>:<posting_id>`), or normalised posting URL (scheme/host lower-case, tracking params stripped). Exact match → link `job_id`.
2. **Probable**: normalised employer (alias table, e.g. "[employer]"/"[employer]") + normalised title (strip "intern/internship/2027/Jan", punctuation) + location + submission month → **needs_review**, owner confirms the link.
3. **No match** → kept unlinked (still counts for employer-level caps and history).

### 5.4 Effect on P3 (read-only use)
- Job linked to a prior application in `submitted…offer` → evaluation carries `already_applied` and the job can never enter an apply queue.
- Prior `rejected` → flagged `previously_rejected (<date>)`; re-application only by explicit owner decision.
- Per-employer caps (e.g. the T4 note "max 2 [employer] applications" — to be verified) are counted from `prior_applications` and enforced as warnings.
- Within the system, INV-04 (one active application per job) still applies separately.

## 6. Security & privacy
- Package files stay outside git; documents enter Supabase only via the authenticated, private-bucket upload flow (no public URLs, signed downloads only).
- No PII in logs, evidence files or audit metadata; evidence reports show counts and opaque ids.
- Third-party personal data in the AI conversation export (recruiter names, emails, phone numbers) is not imported.
- Contact details (email/phone) go only to the private profile for P4.
- The owner can delete an import batch; deletion is approval-gated like the benchmark cleanup.

## 7. P3 readiness requirements
| # | Requirement | Status |
|---|---|---|
| R1 | P2 Final GO and backup | **Done** (`2e2cfbf`) |
| R2 | Candidate package supplied and staged locally | PENDING (owner) |
| R3 | Import plan approved; new `profile_version` created; core facts reviewed (education, each role, key achievements, AI skills) | PENDING |
| R4 | Work authorisation attested **or** explicitly left `unknown` (P3 then outputs `needs_review` for every job) | PENDING (owner) |
| R5 | School internship rules confirmed with an university source: duration (default 10-week/1 CU vs 6 months), credit-bearing registration, allowed window | PENDING (owner; T4 note to verify) |
| R6 | Availability dates and hours attested | PENDING (owner) |
| R7 | Targeting config approved (track order, allow/block lists, exclusions, paid requirement, caps) | PENDING (owner) |
| R8 | Additive migration for `prior_applications` (and an optional `candidate_documents.kind='prior_tailored_cv'`) reviewed and approved | PENDING (owner approval) |
| R9 | Application history imported and deduplicated; all probable matches resolved | PENDING |
| R10 | ≥30 labelled synthetic job/profile pairs (10 eligible / 10 ineligible / 10 ambiguous), test-only, never in hosted `jobs` | PENDING (P3 build) |
| R11 | Model-call decision (provider, data handling, cost cap) **or** deterministic-only P3 first | PENDING (owner) |
| R12 | Discovery coverage acknowledged: 4 real Singapore internship-classified postings; 2,148 real postings without JD | Acknowledged (P2 gate) |
| R13 | P3 input filter: exclude `fixture`/`synthetic=true`; exclude `manual` until a controlled verification workflow exists; align the web label (`manual` currently shown as synthetic) | Planned |

## 8. Owner decisions needed now
1. Package location (folder outside the repo) and when to connect it.
2. Whether P3 may use model calls for JD extraction, or deterministic-only first.
3. Approval in principle for the `prior_applications` additive table (design in §5.2; migration shown before apply).
4. Which T4 rules (MOM work-pass exemption basis, university internship duration, Student's Pass end date, employer caps) you will confirm with official sources yourself.

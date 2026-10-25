# 04 — Agent / Tool Contracts

## System-wide requirements
Each call receives `request_id`, `owner_id`, `schema_version`, `trace_id`, `mode=(dry_run|live_readonly|approved_execution)`. Every response has `status`, `data`, `warnings[]`, `errors[]`, `timestamp_utc`, `evidence_refs[]`. Never return secrets or raw personally identifying text in logs. All JSON outputs validated using schemas in `contracts/`.

## A1: Job Scout
**Function:** `discover_jobs(source_config, since_utc, limit, mode)`.
**Input:** allowed boards/sites, saved cursor, lookback window and request context.
**Output:** `jobs[]` with source + external ID + title, employer, location, JD text, original URL, first/last seen, source status `ok|partial|blocked|failed`.
**No AI side effects:** public GET source adapters; no applicant POST or login to employer forms.
**Errors:** `SOURCE_BLOCKED`, `RATE_LIMITED`, `SOURCE_TIMEOUT`, `INVALID_RESPONSE`, `SOURCE_UNAVAILABLE`, `DUPLICATE`.
**Rules:** missing source != zero market jobs; unknown internship type classified needs_review.
**Schema:** `contracts/job_record.schema.json`.

## A2: Job Evaluator
**Function:** `evaluate_job(job, candidate_profile_version, verified_evidence_ids, policy_version)`.
**Input:** a normalized job and versioned approved candidate facts.
**Output:** eligibility + reasons + required fields gaps + score breakdown sum to 100 weighted + `evidence_fact_ids[]`, `model_version`.
**Decision:** deterministic hard filters FIRST; LLM may classify JD ambiguities but cannot override ineligible/unknown.
**Errors:** `INSUFFICIENT_JD`, `PROFILE_UNVERIFIED`, `SCHEMA_INVALID`, `MODEL_TIMEOUT`.
**Schema:** `contracts/evaluation.schema.json`.

## A3: Resume Tailor and QA
**Function:** `tailor_resume(job, verified_profile_snapshot, accepted_evaluation, template_id)`.
**Output:** `resume_version_id`, drafted bullets with `evidence_fact_ids` and JD relevance, `qa_report`, docx/pdf secure storage keys, SHA-256 `cv_hash`.
**Rules:** no new metric/date/company/degree; unsupported bullet causes QA failure; job-specific keyword matching must remain accurate; no invisible keywords.
**Errors:** `EVIDENCE_GAP`, `UNSUPPORTED_CLAIM`, `PDF_RENDER_FAIL`, `NO_TEMPLATE`, `MODEL_TIMEOUT`.
**Schema:** `contracts/resume_package.schema.json`.

## A4: Application Executor
**Function:** `execute_application(approved_package_id, approval_id, execution_mode, caller_identity)`.
**Preconditions:** authenticated owner, valid exact package+answers hash, job still open, question set unchanged, site permits method, no prior application/uncertain send.
**Outputs:** `state=manual_handoff|needs_verification|applied|blocked`, `confirmation_ref`, `receipt_key`, `attempt_id`, timestamp and errors.
**Never:** submit without approval, bypass MFA/CAPTCHA, auto-answer consent/visa questions, retry uncertain POST, mark Applied on attempted click alone.
**Errors:** `MISSING_APPROVAL`, `HASH_MISMATCH`, `JOB_CLOSED`, `UNKNOWN_QUESTION`, `UNAUTHORIZED_CHANNEL`, `MFA_REQUIRED`, `CAPTCHA_REQUIRED`, `SUBMIT_UNCERTAIN`, `ALREADY_APPLIED`.
**Schema:** `contracts/submission_result.schema.json`.

## Human Approval API
- `POST /api/packages/{id}/approve`: authenticated owner submits `expected_package_sha256`, `answers_sha256`, `explicit_confirm=true`; server recomputes hashes and checks status; atomic transaction records immutable approval and transition.
- `POST /api/packages/{id}/request-revision`: creates revision feedback, invalidates approval.
- `POST /api/packages/{id}/reject`: terminal for package, job may be reconsidered only as a new package with explicit consent.
- `POST /api/applications/{id}/handoff-confirm`: accept receipt evidence from owner; verify against target and transition to Applied only if credible.
- CSRF protection and rate-limited authenticated calls required. Client cannot set state/applied directly.

## Tool selection policy
- `source_fetch`: public read-only access, allowlisted domains + timeouts + bounded retry.
- `document_export`: private storage, no public CV URLs; log only opaque IDs.
- `notification_send`: verified destination and dedupe key; approval notification may be sent, but employer communication always after approval.
- `browser_execute`: behind explicit feature flag and allowlist; mock only until P6 security review.

## Structured output examples
All example payloads are synthetic and live in `fixtures/` and `contracts/`. Do not use sample posting URLs for applications.

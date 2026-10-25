# API_ENDPOINTS — authenticated HTTP surface (P0 freeze)

**Scope.** Everything the Next.js app on Vercel exposes. The worker exposes **no HTTP endpoints**; it talks to Postgres and Storage directly with the service key (ADR-006). Background actions are therefore listed as *work-item kinds*, not URLs.

## 0. Conventions
- Base path `/api`. JSON request/response, `Content-Type: application/json`. All timestamps ISO-8601 UTC.
- **Auth guard `requireOwner`** on every endpoint except `/api/health` and `/api/cron/*`: Supabase session cookie must resolve to a user **and** `user.id === OWNER_USER_ID`. Else `401 UNAUTHENTICATED` (no session) / `403 NOT_OWNER`.
- **CSRF guard** on every non-GET: `Origin` (or `Referer`) host must equal `APP_BASE_URL` host; `SameSite=Lax` cookies; else `403 CSRF`.
- **Rate limit** per owner: 60 req/min reads, 10 req/min mutations, 5 req/min on `/approve`; `429 RATE_LIMITED` with `Retry-After`.
- **Idempotency**: mutating endpoints accept `Idempotency-Key` header (UUID); replay within 24 h returns the original response. Approval endpoints **require** it.
- **Error body**: `{ "error": { "code": string, "message": string, "request_id": string, "details"?: object } }`. Never includes stack traces, SQL, file paths, or PII.
- **Validation**: Zod on the server; body size ≤ 64 KB; unknown fields rejected (`400 VALIDATION`).
- **Mode vocabulary (frozen):** `SUBMISSION_MODE` (env, global): `disabled|assisted|permitted_browser|authorized_api`. `execution_mode` (per approval/application, same enum). `WORKER_MODE` (env): `dry_run|live_readonly` only; "approved_execution" is not a worker mode but the conjunction of `SUBMISSION_MODE≠disabled` ∧ `execution_permissions` row ∧ approval `execution_mode`. Agent-call `mode` in `docs/04` maps to `WORKER_MODE`.
- Status codes used: `200`, `201`, `202` (enqueued), `400 VALIDATION`, `401`, `403` (`NOT_OWNER`, `CSRF`, `SUBMISSION_DISABLED`, `POLICY`), `404 NOT_FOUND` (also for rows of other owners — never 403 to avoid existence leaks), `409` (`STATE_CONFLICT`, `HASH_MISMATCH`, `ALREADY_EXISTS`, `STALE_VERSION`), `410 JOB_CLOSED`, `413`, `422 SEMANTIC` (e.g. unverified facts referenced), `429`, `500 INTERNAL`, `503 DEPENDENCY_DOWN` (Supabase/storage unreachable).

## 1. UI read endpoints (GET, owner session, RLS)
Server components may read Supabase directly under the owner's JWT; these routes exist for client-side fetches and are read-only. All return `404` for ids owned by anyone else.

| Method | Path | Query/params | Response type | Notes |
|---|---|---|---|---|
| GET | `/api/dashboard/summary` | — | `DashboardSummary` | KPIs, last run status, pending approvals count, stale-scan flag (>36 h) |
| GET | `/api/jobs` | `status?, eligibility?, min_score?, source_id?, q?, cursor?, limit≤100` | `Page<JobListItem>` | Joined with latest evaluation; `synthetic:boolean` label from `job_sources.provider='fixture'` |
| GET | `/api/jobs/{id}` | — | `JobDetail` | JD text (sanitized), source status, timestamps, original_url, latest evaluation, evidence gaps |
| GET | `/api/jobs/{id}/evaluations` | — | `JobEvaluation[]` | History, newest first |
| GET | `/api/packages` | `status?, cursor?` | `Page<PackageListItem>` | Review queue |
| GET | `/api/packages/{id}` | — | `PackageDetail` | job snapshot, resume version, bullets+evidence map, answers, hashes, approval history, warnings |
| GET | `/api/packages/{id}/download` | `artifact=pdf\|docx\|cover_letter` | `{ url: string, expires_at: string }` | Signed URL TTL 120 s, created under owner JWT + storage RLS; audit event `artifact_downloaded`; `404` if key null |
| GET | `/api/applications` | `state?, cursor?` | `Page<ApplicationListItem>` | Pipeline |
| GET | `/api/applications/{id}` | — | `ApplicationDetail` | incl. attempt history, receipt presence (never receipt bytes) |
| GET | `/api/runs` | `cursor?` | `Page<AgentRun>` | source_summary, errors, cost |
| GET | `/api/audit-events` | `entity_type?, entity_id?, cursor?` | `Page<AuditEvent>` | metadata is PII-free by construction |
| GET | `/api/work-items` | `status?, cursor?` | `Page<WorkItem>` | queue visibility (read-only) |
| GET | `/api/profile` | — | `CandidateProfile` | current version + `work_auth_status`, `school_eligibility_status` |
| GET | `/api/profile/facts` | `verified?` | `EvidenceFact[]` | |
| GET | `/api/profile/original-cv` | — | `{ url, expires_at }` or `404` | signed URL to the owner's uploaded original, TTL 60 s |
| GET | `/api/sources` | — | `JobSource[]` | tokens shown, never secrets |
| GET | `/api/notifications` | `unread?` | `Notification[]` | |
| GET | `/api/settings` | — | `Settings` | `submission_mode` (read from env, display only), notification destination (masked), limits |
| GET | `/api/health` | — | `{ ok, build_sha, time }` | **no auth, no PII**, for uptime checks |

## 2. Owner action endpoints (POST/PATCH, owner session + CSRF + idempotency)
| Method | Path | Request type | Response | Guards & effects | Errors |
|---|---|---|---|---|---|
| PUT | `/api/profile` | `CareerBriefInput` | `CandidateProfile` (new version) | RLS insert; creates `profile_version+1` (INV-05); audit `profile_updated` | 400, 422 (dates inconsistent) |
| PATCH | `/api/profile/eligibility` | `{ work_auth_status, school_eligibility_status, availability_start?, availability_end?, attestation: true }` | `CandidateProfile` | Only values `unknown\|owner_confirmed\|needs_review`; `owner_confirmed` requires `attestation=true` and writes audit with consent text; **never inferred** | 400, 422 |
| POST | `/api/profile/facts` | `EvidenceFactInput { category, claim, source_ref }` | `EvidenceFact` (unverified) | RLS insert; `verified_by_owner=false` | 400 |
| POST | `/api/profile/facts/{id}/verify` | `{ verified: boolean }` | `EvidenceFact` | RPC `verify_fact()` sets `verified_at`, audit; unverify invalidates draft packages referencing it (flags `stale`) | 404, 409 |
| POST | `/api/profile/cv-upload` | `{ filename, content_type: 'application/pdf'\|'application/vnd.openxmlformats-officedocument.wordprocessingml.document', size_bytes ≤ 10 MB }` | `{ upload_url, storage_key, expires_at }` | signed **upload** URL into `candidate-originals/{owner_id}/{uuid}.{ext}`; filename never used as key; audit `cv_uploaded` on completion callback | 400, 413 |
| POST | `/api/sources` | `JobSourceInput { provider: 'greenhouse'\|'lever'\|'fixture', site_token, enabled }` | `JobSource` | Server validates `site_token` charset `^[a-z0-9-]{1,64}$`, provider ∈ allowlist; `gmail_alert` only when `ENABLE_GMAIL_INGESTION`; audit | 400, 409 duplicate |
| PATCH | `/api/sources/{id}` | `{ enabled?, config? }` | `JobSource` | same validation; disabling never deletes jobs (INV-08) | 404 |
| POST | `/api/scans` | `{ kind: 'scan_manual' }` | `202 { work_item_id }` | RPC `enqueue_work_item`; idempotency key `scan_manual:{owner}:{minute}` → repeated clicks return same item (`200`) | 429 |
| POST | `/api/packages/{id}/approve` | `ApproveInput { expected_package_sha256, expected_cv_sha256, expected_answers_sha256, package_version, execution_mode: 'disabled'\|'assisted', explicit_confirm: true, consent_text }` | `Approval` + `ApplicationDetail` | RPC `approve_package()` **atomic**: package must be `awaiting_approval` with `qa_status='passed'`; server recomputes all hashes (ADR-009) and compares; job must be `open` and `last_verified_at` < 24 h else `410`; inserts immutable approval; package→`approved`; application→`approved`; audit; enqueues `send_notification`. `execution_mode` must be ≤ `SUBMISSION_MODE` (so only `disabled`/`assisted` until P6) | 404, 409 `HASH_MISMATCH`/`STATE_CONFLICT`/`STALE_VERSION`, 410, 403 `SUBMISSION_DISABLED` |
| POST | `/api/packages/{id}/reject` | `{ reason: string ≤ 2000 }` | `Approval` | RPC: package→`rejected` (terminal), application→`rejected`; audit | 404, 409 |
| POST | `/api/packages/{id}/request-revision` | `{ feedback: string ≤ 4000 }` | `{ package: PackageDetail, next_version: number }` | RPC: package→`revision_requested`; any prior approval row stays immutable but is **unusable** because application.approval_id is cleared and package status changed; enqueues `tailor_package` v+1 | 404, 409 |
| POST | `/api/applications/{id}/handoff-confirm` | `HandoffConfirmInput { outcome: 'applied'\|'needs_verification'\|'withdrawn', confirmation_reference?, receipt_upload_key?, submitted_at?, note? }` | `ApplicationDetail` | RPC `confirm_application_receipt()`: state must be `manual_handoff` or `needs_verification`; `applied` requires reference **or** receipt key (SQL CHECK); receipt key must be under `application-receipts/{owner_id}/`; audit with actor `owner` | 404, 409, 422 |
| POST | `/api/applications/{id}/receipt-upload` | `{ content_type, size_bytes ≤ 5 MB }` | `{ upload_url, storage_key }` | signed upload into `application-receipts/{owner_id}/{application_id}/{uuid}` | 404, 413 |
| POST | `/api/applications/{id}/withdraw` | `{ reason }` | `ApplicationDetail` | **P6**: only from `approved`/`manual_handoff`/`needs_verification`; never contacts employer; audit | 404, 409 |
| POST | `/api/notifications/{id}/ack` | — | `Notification` | marks read | 404 |
| PATCH | `/api/settings/notifications` | `{ channel: 'in_app'\|'email'\|'telegram', destination? }` | `Settings` | email/telegram require a verification round-trip (P5); until verified, channel stays `in_app` | 400, 422 |
| POST | `/api/jobs/{id}/feedback` | `{ label: 'false_positive'\|'false_negative'\|'ok', note? }` | `204` | P3 labelling for threshold tuning; audit | 404 |

**Never exposed:** any endpoint that sets `applications.state` directly, writes `approvals` columns, edits `audit_events`, writes `job_evaluations`/`resume_versions`, or triggers `execute_application`.

## 3. Background / worker actions (no HTTP; work-item kinds)
| Kind | Trigger | Preconditions (checked in worker **and** DB) | Writes | Failure semantics |
|---|---|---|---|---|
| `scan_daily` | pg_cron 00:00 UTC / worker scheduler | owner exists; ≥1 enabled source | `agent_runs`, `jobs` upsert by `(owner_id, source_id, external_job_id)`, `job_sources.last_*`, `audit_events`; enqueues `evaluate_job` for new/changed JDs | per-source `partial`; never deletes/closes jobs (INV-08); bounded retries on 429/5xx with jitter |
| `scan_priority` | worker interval (if enabled) | same | same | same; dedupe by idempotency key per hour |
| `scan_manual` | `/api/scans` | same | same | same |
| `evaluate_job` | after scan | job has description; profile version exists; verified facts loaded | `job_evaluations` (append); may enqueue `tailor_package` if `eligible` ∧ score ≥ `priority_threshold` and daily draft cap not hit | schema-invalid model output → item `failed`, no row; ineligible/needs_review never enqueue tailoring |
| `tailor_package` | after evaluate / revision | evaluation `eligible`; `DAILY_CV_DRAFT_LIMIT` not exceeded | `resume_versions` (new version), `application_packages` (new version, `draft`→`awaiting_approval` only if QA passed else `qa_failed`), `applications` row (`cv_ready`→`awaiting_approval`), `audit_events`, `send_notification` | unsupported claim → `qa_failed`, surfaced in UI; never auto-corrected without evidence |
| `render_package` | inside tailor | QA passed | PDF/DOCX objects (new keys), `cv_sha256` | render failure → package not approval-ready (T29) |
| `send_notification` | approve / digest / priority | dedupe key unused | `notifications` (`sent` only with provider id) | failure → `failed`, retried ≤3 |
| `execute_application` | **P6 only**, enqueued by `approve_package()` **only when** `SUBMISSION_MODE≠disabled` ∧ `execution_permissions` ∧ approval `execution_mode≠disabled` | atomic CAS `approved→submitting` with fresh `attempt_key`; hashes re-verified; job re-fetched and still open; question set unchanged; no prior uncertain attempt | `applications` state, `audit_events`, receipt object | uncertain outcome → `needs_verification`, retries **disabled** until owner reconciles (never auto-resend) |
| `reconcile_application` | owner handoff-confirm | — | `applications` | — |
| `heartbeat` | `/api/cron/heartbeat` (Vercel, optional) | `Authorization: Bearer ${CRON_SECRET}` constant-time compare; else `401` | `agent_runs(run_type='heartbeat')`; if no successful `scan_*` in 36 h → `send_notification(kind='scan_stale')` | executes nothing else |

## 4. Shared TypeScript types (wire format; mirrors `contracts/*.schema.json`)
```ts
type UUID = string; type ISODate = string; type Sha256Hex = string; // ^[0-9a-f]{64}$
type Page<T> = { items: T[]; next_cursor: string | null };
type Eligibility = 'eligible' | 'ineligible' | 'needs_review';
type PackageStatus = 'draft'|'qa_failed'|'awaiting_approval'|'approved'|'revision_requested'|'rejected'|'invalidated';
type ApplicationState = 'discovered'|'qualified'|'cv_ready'|'awaiting_approval'|'approved'|'manual_handoff'|'submitting'|'needs_verification'|'applied'|'rejected'|'withdrawn';
type ExecutionMode = 'disabled'|'assisted'|'permitted_browser'|'authorized_api';
type JobListItem = { id: UUID; employer: string; title: string; location: string|null; original_url: string; status: 'open'|'unverified'|'stale'|'closed'; internship_type: 'internship'|'non_internship'|'unknown'; synthetic: boolean; first_seen_at: ISODate; last_seen_at: ISODate; latest_evaluation: { eligibility: Eligibility; score: number|null; evaluated_at: ISODate } | null };
type PackageDetail = { id: UUID; job: JobListItem; version: number; status: PackageStatus; resume_version: { id: UUID; version: number; cv_sha256: Sha256Hex|null; qa_status: 'pending'|'passed'|'failed'; qa_report: unknown; bullets: { text: string; evidence_fact_ids: UUID[]; jd_requirement_ids: string[] }[] }; answers: Record<string, unknown>; answers_sha256: Sha256Hex; package_sha256: Sha256Hex; job_snapshot_sha256: Sha256Hex; approvals: Approval[]; warnings: string[] };
type Approval = { id: UUID; package_id: UUID; decision: 'approved'|'rejected'|'revision_requested'; package_sha256: Sha256Hex; cv_sha256: Sha256Hex; answers_sha256: Sha256Hex; execution_mode: ExecutionMode; decided_at: ISODate; consent_text: string|null };
type ApproveInput = { expected_package_sha256: Sha256Hex; expected_cv_sha256: Sha256Hex; expected_answers_sha256: Sha256Hex; package_version: number; execution_mode: ExecutionMode; explicit_confirm: true; consent_text: string };
type ApplicationDetail = { id: UUID; job: JobListItem; package_id: UUID|null; approval_id: UUID|null; state: ApplicationState; execution_mode: ExecutionMode; attempt_key: string|null; confirmation_reference: string|null; has_receipt: boolean; confirmed_at: ISODate|null; last_attempt_at: ISODate|null };
type ApiError = { error: { code: string; message: string; request_id: string; details?: Record<string, unknown> } };
```

## 5. Guard matrix
| Guard | Reads | Owner actions | Cron | Health |
|---|---|---|---|---|
| Session + `OWNER_USER_ID` | ✔ | ✔ | — | — |
| Origin/CSRF | — | ✔ | — | — |
| `Idempotency-Key` | — | ✔ (required on approve/reject/revision/handoff) | — | — |
| `CRON_SECRET` bearer | — | — | ✔ | — |
| Rate limit | ✔ | ✔ | ✔ (1/min) | ✔ (30/min) |
| RLS (DB) | ✔ | ✔ (+ SECURITY DEFINER owner check) | n/a | n/a |
| `SUBMISSION_MODE` check | — | approve (`execution_mode` ≤ env) | — | — |

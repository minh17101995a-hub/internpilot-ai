# DB_REVIEW — `db/migrations/001_initial.sql` and `contracts/*.schema.json` (P0)

**Verdict:** `001_initial.sql` is a sound *baseline* and is **not production-ready**. It applies cleanly, isolates owners correctly under RLS, and enforces several of the critical invariants with CHECKs. It does **not** make approvals, approved packages or audit events immutable, does not bind an approval to the package it approves, has no state-transition guard, no queue table, no storage policies, and is not replayable. Fixes go in a new migration `002_p0_review.sql` (spec in §6); 001 stays untouched as the reviewed baseline.

## 1. What was actually executed (evidence)
Environment: PostgreSQL 14.3 binaries found at `/Library/PostgreSQL/14/bin` on this machine; a **throwaway cluster** was initialised in a session scratch directory on port 54329 (the owner's running server on 5432 was not touched). Supabase's `auth` schema was stubbed (`docs/evidence/P0_supabase_auth_stub.sql`: `auth.users`, `auth.uid()` reading `request.jwt.claim.sub`, roles `anon`/`authenticated`/`service_role` with Supabase-like default grants). Supabase itself runs a newer Postgres major; nothing in 001 is version-sensitive, but this is a **local approximation, not a Supabase run** — P1 must repeat it in a disposable Supabase project.

| Step | Command (abridged) | Result |
|---|---|---|
| Apply 001 | `psql -v ON_ERROR_STOP=1 -f db/migrations/001_initial.sql` | exit 0, no errors |
| Replay 001 | same again | exit 3: `policy "owner_select_candidate_profiles" ... already exists` (as the file's own footnote warns) |
| Probes | `psql -f docs/evidence/P0_db_probes.sql` | output in `docs/evidence/P0_db_probe_output.txt` |
| Kit validator | `python3 -I scripts/validate_kit.py` (jsonschema 4.25.1 present) | `PASS` |
| Manifest | SHA-256 of all 34 files vs `MANIFEST.json` | 0 mismatches |

## 2. Confirmed good (VERIFIED by probe)
- RLS enabled on all 12 tables; SELECT policy on all; INSERT/UPDATE only on `candidate_profiles`, `evidence_facts`, `job_sources`; **no DELETE policy anywhere**.
- Cross-owner composite FK `(owner_id, profile_id)` rejects a row whose owner differs from the referenced row's owner (same pattern on jobs, evaluations, resumes, packages, approvals, applications).
- Authenticated user B sees 0 of owner A's profiles/approvals/jobs; B cannot insert a row with `owner_id=A`; A cannot insert into `approvals`; `UPDATE applications SET state='applied'` and `DELETE FROM audit_events` affect 0 rows as `authenticated`; `anon` sees 0 rows.
- CHECKs hold: `approved_by = owner_id`; `decision='approved' ⇒ explicit_consent`; `state='applied' ⇒ confirmed_at ∧ (confirmation_reference ∨ receipt_storage_key)`; `state ∈ approved+ ⇒ approval_id not null`; `original_url ~ '^https://'`; `qa_status='passed' ⇒ pdf_storage_key ∧ cv_sha256`.
- Partial unique index `(owner_id, attempt_key)` rejects a second application row with the same attempt key.

## 3. Gaps (VERIFIED by probe unless marked static)
| ID | Severity | Finding | Evidence | Fix (002) |
|---|---|---|---|---|
| G-A1 | **Critical** | `approvals` rows can be UPDATEd/DELETEd by the service role (worker) — approvals are not immutable (INV-01, CLAUDE.md #10) | probe: `update approvals set decision='rejected'` succeeded | `BEFORE UPDATE OR DELETE` trigger raising `IMMUTABLE_ROW` for all roles; revoke UPDATE/DELETE grants |
| G-A2 | **Critical** | Approval hashes are not bound to the package: an `approved` row with arbitrary `package_sha256/cv_sha256/answers_sha256` is accepted | probe G-A2 succeeded | `approve_package()` recomputes from stored rows; trigger on insert compares to `application_packages`/`resume_versions` values |
| G-A3 | High | An approval can be recorded for a package in `draft` (or any status) | probe G-A3 succeeded | insert trigger: package must be `awaiting_approval` and resume `qa_status='passed'` for `approved` |
| G-P1 | **Critical** | `application_packages` content (answers hash, resume ref, snapshot) is mutable after `approved` | probe G-P1 succeeded | trigger: once status ∉ {`draft`,`qa_failed`} content columns are frozen; revision = new version row |
| G-S1 | High | `applications` in `approved`+ states may have `package_id NULL` | probe G-S1 succeeded | CHECK `state ∈ approved+ ⇒ package_id not null` |
| G-S2 | **Critical** | `applications.approval_id` may reference a **rejected** approval or an approval of a **different** package | probe G-S2 succeeded | composite FK `(owner_id, package_id, approval_id) → approvals(owner_id, package_id, id)` + CHECK via trigger that referenced `decision='approved'` |
| G-S3 | High | No state-transition guard; any state→any state (e.g. `needs_verification→approved`) | probe G-S3 succeeded | `BEFORE UPDATE` trigger with transition table (ADR-010); `submitting` requires `attempt_key` set in same statement |
| G-S4 | Medium | `unique(owner_id, job_id)` means one application **ever**; a withdrawn/rejected application blocks any later legitimate re-application (conflicts with INV-04 "active") | probe G-S4: insert after `withdrawn` rejected | replace with partial unique index `where state not in ('rejected','withdrawn')` |
| G-R1 | Medium | No format CHECK on `cv_sha256`, `answers_sha256`, `package_sha256`, `description_sha256` (contracts require `^[0-9a-f]{64}$`) | probe G-R1: `'not-a-hash'` accepted with `qa_status='passed'` | CHECK `~ '^[0-9a-f]{64}$'` on all hash columns |
| G-L1 | **Critical** | `audit_events` can be UPDATEd/DELETEd by service role (append-only not enforced) | probe G-L1 succeeded | immutability trigger; revoke UPDATE/DELETE |
| G-RL1 | High | Owner's browser session can UPDATE **any** column of `candidate_profiles` and `job_sources`, including `work_auth_status='owner_confirmed'` with no attestation record, and `provider`/`site_token`/`enabled` with no allowlist validation (worker would then fetch an arbitrary token) | probe G-RL1 succeeded | narrow UPDATE policies to non-sensitive columns (column-level `GRANT UPDATE (…)`), route eligibility/source changes through `SECURITY DEFINER` functions that validate and audit (API §2) |
| G-M1 | High (static) | Not replayable; no migration tooling/versions table | replay failed on policies | use Supabase CLI migrations (`supabase/migrations/`), one file per change, CI applies to a disposable project |
| G-Q1 | High (static) | No durable queue table, no `app_owner` singleton, no `execution_permissions`, no `heartbeat` | — | add in 002 (§6) |
| G-ST1 | High (static) | No `storage.objects` policies / bucket definitions; buckets `candidate-originals`, `tailored-resumes`, `application-receipts` must be private with owner-prefix policies, no UPDATE policy | — | 002 §6.5 |
| G-C1 | Medium (static) | Cascade from `jobs` deletes `resume_versions`/`application_packages` (and their approvals when no application references them): a job hard-delete would erase approved artifacts | FK `on delete cascade` in 001 | never hard-delete jobs (status only); change package/resume FKs to `on delete restrict` |
| G-C2 | Medium (static) | `agent_runs` has no idempotency key though `docs/02` requires "scan-run per idempotency key"; `job_evaluations` has no `prompt_version`; `approvals` lacks `execution_mode`, `job_id`, `job_snapshot_sha256`, `package_version` though `docs/06` requires them | — | add columns in 002 |
| G-C3 | Low (static) | `jobs.unique(owner_id, canonical_key)`: if the same posting appears via two sources the second insert fails instead of linking; acceptable for P2 if the adapter treats conflict as "already known" and records a `job_aliases` note; revisit when Gmail ingestion (P2+) can surface the same URL | — | document behaviour; optional `job_aliases` table later |
| G-C4 | Low (static) | `updated_at` columns have no trigger | — | `moddatetime` trigger in 002 |
| G-C5 | Low (static) | `force row level security` is off (table owner bypasses). Expected for Supabase (`service_role` bypasses by design) but the migration should state which role owns the tables and that application code never runs as table owner | probe: `relforcerowsecurity=f` | document; keep off (Supabase convention) |

## 4. Storage and private files (not testable locally — UNVERIFIED until P1)
- Three private buckets, object key = `{bucket}/{owner_id}/{uuid}.{ext}`; filename from user never used; `Content-Disposition` set on signed download.
- `storage.objects` policies: `select`/`insert` for `authenticated` where `bucket_id ∈ (…)` and `(storage.foldername(name))[1] = auth.uid()::text`; **no update, no delete** for `authenticated`; worker writes with service key under the owner prefix.
- Signed URL TTL: 60–120 s; T22 verifies expiry; T21 verifies cross-owner denial with the test identity.

## 5. Naming freeze — contracts (wire) ↔ SQL (storage)
| Contract field | SQL column | Note |
|---|---|---|
| `job_record.company` | `jobs.employer` | keep both names; adapter maps |
| `job_record.source.status` ∈ ok/partial/blocked/**failed** | `job_sources.last_status` (+`never`) | `docs/02` says `error` → change doc to `failed` |
| `job_record.source.checked_at` | `job_sources.last_checked_at` | |
| `job_record.last_observed_at` | `jobs.last_seen_at` | |
| `job_record.description_text` (+ computed) | `jobs.description_text`, `jobs.description_sha256` | hash computed by adapter from normalized text |
| `evaluation.rationale` | `job_evaluations.fit_rationale` | |
| `evaluation.evaluated_at` | `job_evaluations.created_at` | |
| `evaluation.score_breakdown.*` (6 keys) | `job_evaluations.score_breakdown` jsonb | CHECK in code that keys sum to `score` |
| `resume_package.bullets[]` | `resume_versions.statement_provenance` jsonb | |
| `resume_package.qa_errors[]` | `resume_versions.qa_report.errors` | |
| `submission_result.receipt_key` | `applications.receipt_storage_key` | |
| `submission_result.verified_at` | `applications.confirmed_at` | |
| `submission_result.state` (4 values) | `applications.state` subset | executor may only return these four |
| `docs/03` "approved_at" | `approvals.decided_at` | doc fix |
Contracts themselves: all four parse and `Draft202012Validator.check_schema` passes; fixtures validate. Two observations: `job_record.source.count` is required per item although it is a source-level number (acceptable; adapter repeats it); `evaluation.model_version` is nullable but should be **required** once P3 pins models (contract 1.1).

## 6. Specification for `002_p0_review.sql` (P1 writes it; P0 does not)
1. `app_owner(owner_id uuid primary key references auth.users)` single row; helper `is_owner()`.
2. `work_items` per ADR-003 with RLS select-only for owner; `enqueue_work_item(kind, payload, idempotency_key)` SECURITY DEFINER: owner check, refuses `execute_application` when `current_setting('app.submission_mode', true)` ≠ expected or when no `execution_permissions` row.
3. `execution_permissions(owner_id, source_id, mode, review_record_url, enabled_by, enabled_at)`; default none.
4. Columns: `approvals.{job_id, execution_mode, job_snapshot_sha256, package_version}`, `applications` composite FK to approvals on `(owner_id, package_id, approval_id)`, `agent_runs.idempotency_key unique`, `job_evaluations.prompt_version`, `application_packages.job_snapshot_sha256`, `resume_versions.docx_sha256`.
5. CHECKs: hash formats; `state ∈ approved+ ⇒ package_id`; partial unique active application.
6. Triggers: immutability (`approvals`, `audit_events`, frozen package/resume columns), transition table, `updated_at`.
7. Functions (SECURITY DEFINER, owner-checked, `SET search_path = public, pg_temp`): `approve_package`, `reject_package`, `request_package_revision`, `confirm_application_receipt`, `verify_fact`, `set_profile_eligibility`, `upsert_job_source`, `enqueue_work_item`, `enqueue_system_work` (pg_cron only, `SECURITY DEFINER` owned by a role pg_cron can use).
8. Storage buckets + policies (§4). 9. Narrow `authenticated` UPDATE policies (G-RL1). 10. Revoke UPDATE/DELETE on `approvals`, `audit_events` from all roles except the migration owner.

## 7. P1 implementation notes (2026-10-25)
- `002_p0_review.sql` implements §6 and is exercised by `agents/tests/db` on a throwaway local PostgreSQL (stubbed `auth`/`storage` schemas). Hosted validation on a disposable Supabase project remains a P1 gate item.
- `answers_sha256` is computed by the component that creates the package (worker, P4) using canonical JSON (`apps/web/src/lib/hash.ts` ↔ worker implementation in P4) and is protected by the frozen-columns trigger; `package_sha256` is recomputed inside the database (`compute_package_sha256`) from stored components and verified on approval. Hash parity between SQL and TypeScript is tested (`test_hash_parity.py`, `hash.test.ts`).
- Consequence of immutable `audit_events`: deleting the owner's `auth.users` row cascades into `audit_events` and is refused by the trigger. Owner deletion / retention purge needs a dedicated, audited procedure (P7 runbook), never an ad-hoc `DELETE`.
- Record-null gotcha fixed during P1: PL/pgSQL `record IS NOT NULL` is false when any column is null; functions use `FOUND` instead.

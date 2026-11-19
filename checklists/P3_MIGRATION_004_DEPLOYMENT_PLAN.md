# Migration 004 — Final Verification and Deployment Plan (NOT EXECUTED)

Date: 2026-10-26 · Branch `p3/eligibility-scoring` · Status: **awaiting the owner's separate instruction `EXECUTE MIGRATION A`**.
Nothing has been applied to hosted Supabase. No candidate data imported. No model calls. No push. Submission safeguards unchanged (`SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `DAILY_APPLICATION_LIMIT=0`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false`).

## 1. Validation runs — what was run where, with counts

The agent's shell on the Mac is a Linux VM (Python 3.10, no PostgreSQL binaries, Mac venv not runnable; pip blocked). The authoritative macOS suite therefore has to be run by the owner (commands in §1.3). Actual results obtained:

| Suite | Where | Result |
|---|---|---|
| Proposal 004 security + rehearsal tests (`agents/tests/db/test_p3_candidate_history_proposal.py`) | isolated local PostgreSQL 16 (cloud) | **19 passed, 0 failed, 0 skipped** |
| Validator unit tests incl. new `migrate-004` checks (`tests/scripts/test_p2_hosted_validate.py`) | cloud | **38 passed** |
| Dry-run import script tests (`tests/scripts/test_p3_candidate_import.py`) | cloud | **2 passed** |
| → the three suites together | cloud | **59 passed, 0 failed, 0 skipped** (`checklists/evidence/p3_migration_rehearsal_20261026.txt`) |
| Whole `agents/tests` in the cloud copy | cloud | 2 failures, both artefacts of the partial copy (missing `db/migrations/001_initial.sql`; stale copy of `test_validator_queue_visibility.py` from an earlier upload — the Mac's own version passed in the owner's 206-test run). Not dismissed: they are reproducible only in the copy, not on the Mac tree. |
| `agents/tests` via the VM's Python 3.10 | Mac VM | **collection error** — project requires Python ≥ 3.12 (`from datetime import UTC`), so this environment cannot run the suite; not a code failure. |
| `tsc --noEmit` (apps/web) | Mac tree, VM | exit 0 |
| `eslint .` (apps/web) | Mac tree, VM | exit 0, 0 problems |
| `vitest run` | Linux `npm ci` copy of the Mac tree (no `.env*`) | **8 files, 30 passed** |
| `next build` (production) | same | exit 0, 17 routes, 0 errors |

### 1.3 Owner's authoritative macOS run (please paste the summary lines)
```bash
cd ~/code/internpilot-ai && git switch p3/eligibility-scoring
agents/.venv/bin/python -m pytest agents/tests -q -rs          # expect: previous 206 + 2 (import script) + 19 (proposal) + 2 (validator 004) = 229 passed, 0 failed, 0 skipped
npm run typecheck && npm run lint && npm test && npm run build
```
`-rs` lists skips: the DB tests skip only if no PostgreSQL binaries are found; your previous run had 0 skips.

## 2. Final security checks (all verified by tests on the isolated database)

| Check | Mechanism | Test |
|---|---|---|
| A normal session cannot exploit the rollback flag | Event DELETE is allowed only when `internpilot.batch_rollback` equals the **id of an `applied` batch that owns the event**; `rollback_candidate_import()` sets it transaction-locally, deletes the batch's events while parents are visible, clears it before returning. Setting the flag to `on`, a random uuid, or a rolled-back batch id still raises `IMMUTABLE_ROW`; browser roles additionally hold no DELETE privilege. | `…rollback_removes_batch_with_events_but_events_stay_append_only_otherwise` |
| Every SECURITY DEFINER has a safe search_path and an authorization boundary | All 10 new/replaced definers: `set search_path = public, pg_temp`; owner functions call `require_owner()` first; `prior_application_match` requires owner identity or an explicit service context; catalogue assertion that no definer lacks the pinned search_path, none executable by `anon`. | `…security_definer_functions_have_safe_search_path_and_no_public_execute`; validator `validate-004` repeats the catalogue check on hosted |
| Worker/service access explicitly authenticated; null identity not trusted | `is_service_context()` = no JWT subject **and** (JWT role claim `service_role`, or no claim and an RLS-bypassing *session* role). `authenticated`/`anon` requests without a subject → `UNAUTHENTICATED`. (`current_user` deliberately not used: inside a definer it is the owner.) | `…match_function_rejects_sessions_without_identity_unless_service_context` |
| Cross-owner reads/writes/document links denied | RLS owner-only SELECT; write functions `require_owner()` (singleton owner → any other user gets `NOT_OWNER`); composite FKs `(owner_id, document_id)` make cross-owner document references impossible even for privileged roles; function-level kind/status checks on top. | `…cross_owner_access_is_denied`, `…invalid_receipt_and_document_references_are_rejected` |
| Submission evidence cannot be silently changed or deleted | Trigger `prior_opportunities_guard`: `submitted → *`, any change to `submitted_on/evidence_class/evidence_document_id/attested_at/attestation_text`, or to import provenance, raises for every role; `set_prior_not_submitted` refuses on submitted rows; receipts referenced by a submission are `ON DELETE RESTRICT`; events append-only. | `…submitted_cannot_be_silently_downgraded_even_by_privileged_role` |
| No grants/default privileges expose writes | Default `ALL` grants on the 3 new tables and the view are revoked for `anon`/`authenticated`; `authenticated` keeps SELECT only (RLS-filtered); `anon` has nothing; trigger functions not executable by API roles; `evidence_facts` INSERT limited to provenance columns. Catalogue diff of 004 reviewed (below). | `…no_public_execute` (table/column privilege assertions) |
| Existing P1/P2 functionality and data preserved | Post-004 on local: sources, queue, profile versions, add/edit/verify facts, document register/upload, eligibility, jobs insert all work; row counts unchanged across 13 tables; 002 UI paths unaffected (new kinds unreachable until P3 UI). | `…existing_p1_p2_workflows_still_function`; catalogue diff `row_counts_unchanged = True` |

Pre-existing observations (not introduced by 004, not changed by it, recorded for a later hardening migration): Supabase default grants give `authenticated` table-level `DELETE/TRUNCATE` on P1/P2 tables (RLS has no DELETE policies, and `TRUNCATE` is unreachable through PostgREST); `anon` retains default grants on P1/P2 tables (no `anon` policies exist, so RLS returns nothing).

## 3. Exact catalogue effect of 004 (computed by applying it to 001–003 locally)

| Object class | Added | Removed | Notes |
|---|---|---|---|
| Tables | 3: `import_batches`, `prior_opportunities`, `prior_opportunity_events` | 0 | all RLS-enabled, owner-only SELECT policy |
| Views | 1: `confirmed_prior_applications` (`security_invoker`) | 0 | |
| Columns | 89 (84 on the new tables; 5 on `evidence_facts`: `trust`, `evidence_class`, `evidence_document_id`, `import_batch_id`, `source_row_sha256`) | 0 | new `evidence_facts` columns nullable/defaulted → existing rows unchanged |
| Constraints | 42 | 3 (`candidate_documents` `kind`/`content_type`/`storage_key` CHECKs, re-created as supersets) | plus `candidate_documents (owner_id,id)` unique, `candidate_documents_bucket_kind`, `evidence_facts_verified_trust`, FKs |
| Indexes | 12 | 0 | incl. partial uniques `(owner_id, source_row_sha256)`, `(owner_id, canonical_key)` |
| Functions | 10 new (`is_service_context`, `link_fact_document`, `record_prior_submission`, `set_prior_progress`, `set_prior_not_submitted`, `link_prior_opportunity`, `prior_application_match`, `rollback_candidate_import`, 2 trigger functions); 2 replaced with identical signatures (`verify_fact`, `register_candidate_document`) | 0 | |
| Triggers | 3 | 0 | `prior_opportunities_guard`, `set_updated_at`, events guard |
| Policies | 3 new SELECT policies; 1 re-created (`owner_upload_receipts`, now requires a pending document row) | — | |
| Grants | `evidence_facts`: `authenticated` INSERT → column-level (5 provenance columns); new relations: `authenticated` SELECT only, `anon` none, `service_role` defaults; 8 owner functions executable by `authenticated`+`service_role` only | | |
| Data | **no row rewritten, no row deleted**; 13 baseline tables' counts identical | | |

## 4. Deployment plan (for `EXECUTE MIGRATION A`)

1. **Single file:** `supabase/migrations/20261027000000_004_p3_candidate_history.sql`, created at execution time as a verbatim copy of `db/proposals/004_p3_candidate_history.proposed.sql` (sha256 recorded; the validator refuses if they differ).
2. **Pre-migration baseline (validator `migrate-004` dry run):** hosted `schema_migrations` = exactly {001, 002, 003}; local migrations dir = exactly 001–003 (+004); 004 additive check (allow-list of four re-creations); owner-scoped counts: `jobs` 2,619 (2,607 real + 12 fixtures), `job_sources` 6, `work_items` 8, `agent_runs` 9, `audit_events` ≥ 38, `applications`/`application_packages`/`approvals`/`job_evaluations`/`resume_versions` 0, `evidence_facts`/`candidate_profiles`/`candidate_documents` as found (expected 0/0/0); no 004 objects present; no queued/leased work item; no worker session; no live source enabled.
3. **Command and target confirmation:** `agents/.venv/bin/python scripts/p2_hosted_validate.py --phase migrate-004` (dry run → must print *exactly one pending migration: 004*), then `… --phase migrate-004 --apply`. The apply path runs `confirm_target_project` (hosted `app_owner` = `OWNER_USER_ID` from `apps/web/.env.local`; 001+002 recorded; linked project-ref matches the DSN) and only then `supabase db push --yes` via the Session Pooler DSN, followed by a second dry run that must list nothing pending. Nothing is reset or recreated: `db push` applies the one new file.
4. **Post-migration validation (automatic in the apply path; re-runnable with `--phase validate-004`):** 004 recorded; 3 tables, 1 view, 10 functions, 5 columns exist; all public tables RLS-enabled; every SECURITY DEFINER pins `search_path`; `anon` has no privilege on 004 relations and `authenticated` SELECT only; `confirmed_prior_applications` = 0 rows; `prior_opportunities` = 0; existing `evidence_facts` all `trust='unverified'`; row counts identical to the baseline. Then `--phase breakdown --expect-real 2607 --post-cleanup` must still pass 27/27.
5. **Failure handling:** `db push` applies the file in one transaction — a statement error leaves the schema unchanged and 004 unrecorded; fix and re-run the dry run. If the push succeeds but post-validation fails: stop, report, no further writes. Emergency reversal: `db/proposals/004_rollback.proposed.sql` (compensating script, approval-gated, refuses if any 004 object holds data; tested to restore the 001–003 catalogue exactly — `test_emergency_rollback_script_restores_the_002_003_catalog_exactly`), then `supabase migration repair --status reverted 20261027000000` and removal of the file. Later, once import batches exist, the only supported reversal is `rollback_candidate_import(batch)` per batch (refuses on verified/submitted/linked rows).
6. **Commit after success:** evidence appended to `checklists/evidence/p2_hosted_<date>.md`; gate note; local commit on `p3/eligibility-scoring`; no push.

## 5. Files and commits in this step
- New: `db/proposals/004_rollback.proposed.sql`, `checklists/P3_MIGRATION_004_DEPLOYMENT_PLAN.md`.
- Modified: `db/proposals/004_p3_candidate_history.proposed.sql` (v3: explicit service-context check, batch-bound rollback flag, privilege hygiene), `agents/tests/db/test_p3_candidate_history_proposal.py` (19 tests), `scripts/p2_hosted_validate.py` (`migrate-004`, `validate-004`, additive check), `agents/tests/scripts/test_p2_hosted_validate.py` (+2), `checklists/evidence/p3_migration_rehearsal_20261026.txt`.
- Commit: see `git log` on `p3/eligibility-scoring` (one new commit). `p2/job-scout` unchanged at `2e2cfbf`; nothing pushed.

## 6. Status
**READY FOR EXECUTE MIGRATION A** (final readiness record below). Execution starts only on the explicit instruction `EXECUTE MIGRATION A`. B/C import, P3 matching, model calls and pushes remain out of scope.

## 7. Final readiness record (2026-10-26)
- **Authoritative macOS Python suite** (`checklists/evidence/p3_local_pytest_20261026.txt`, run by the owner without an extra `-q`): harness line `[internpilot pg harness] binaries /opt/homebrew/opt/postgresql@16/bin → server 16.15 (Homebrew)`; genuine pytest summary **`233 passed in 14.58s`** — no failed, no skipped, no error counts; **`PYTEST_EXIT=0`** (pytest's own exit code via `PIPESTATUS`). Progress markers in the file add up to 233. The earlier "missing summary" was caused by a doubled `-q` (pyproject `addopts` already sets `-q`), not by any test.
- **Web** (owner): Vitest 30/30, Next.js production build OK; agent: `tsc` 0, `eslint` 0.
- **Hosted preflight** (`--phase migrate-004`, 17:46 SGT): 21/21 substantive checks pass; the only reported item is the deliberately unstaged migration file. Target project confirmed (server 17.11, single owner, migrations exactly 001–003); baseline jobs 2,619 / sources 6 / work_items 8 / agent_runs 9 / audit_events 38 / applications, packages, approvals, evaluations, resume_versions 0; no queued/leased items, no worker session, no live source enabled; all five safeguards verified from `agents/.env`.
- **Proposal unchanged** since the review: sha256 `46359acd9ea70a28…` (file and preflight agree); `supabase/migrations/` still holds exactly 001–003.
- **Pending at execution:** staging the file makes 004 the single pending migration; the apply path refuses unless the CLI lists exactly `[004]`, confirms the target project again, pushes the one file, re-checks nothing pending, and validates (objects, RLS, privileges, empty history tables, identical baseline counts).
- Decision: **READY FOR EXECUTE MIGRATION A** — awaiting the owner's explicit instruction.

## 8. Execution record (2026-10-26, owner-executed from macOS Terminal)
| Step | Time (SGT) | Result |
|---|---|---|
| Stage file | — | `supabase/migrations/20261027000000_004_p3_candidate_history.sql`, sha256 `46359acd9ea70a28…` = reviewed proposal |
| `migrate-004` dry run | 18:57:15 | **23/23**; CLI pending list exactly `[004]`; baseline jobs 2,619, sources 6, work_items 8, agent_runs 9, audit_events 38, all application/evaluation tables 0; no queued items, no worker session, no live source |
| `migrate-004 --apply` | 18:57:48 | target project reconfirmed; `supabase db push --yes` exit 0 (one file); second dry run: nothing pending; 004 recorded. Post-validation ran 6/13 then crashed on a validator bug (`LIKE '%…%'` vs psycopg placeholders) — **no effect on the migration**; fixed in `22ac329` with regression tests |
| `validate-004` (fixed) | 19:01:36 | **12/12 post-validation checks PASS**: 004 recorded; 3 tables, view, 10 functions, 5 `evidence_facts` columns exist; RLS on all public tables; every SECURITY DEFINER pins `search_path`; `anon` no privilege / `authenticated` SELECT-only on 004 relations; `confirmed_prior_applications` empty; `prior_opportunities` empty; existing facts all `trust=unverified` |
| `breakdown --expect-real 2607 --post-cleanup` | 18:58:35 | **27/27**: real 2,607; synthetic 12; mismatches 0; applications/packages/approvals/evaluations/CV versions 0; no live source enabled; benchmark source kept, disabled, 0 rows |
| `validate-004` (final) | 19:04:48 | **13/13** (24/24 incl. connect): all twelve checks above plus *row counts unchanged across all 13 baseline tables — identical*. Comparison source: the owner-scoped `baseline row counts` line recorded by the 18:57:48 apply run immediately before the push (the three recorded baseline lines in the evidence are identical, so there is no ambiguity); all 13 keys parsed, none missing |

Hosted migration history after execution: `20261025000000 001_initial`, `20261025000100 002_p0_review`, `20261025000200 003_p2_scout`, `20261027000000 004_p3_candidate_history`.
Status: **MIGRATION A COMPLETE** (2026-10-26 19:04 SGT). Hosted schema 001–004; 13/13 post-deployment checks; P2 breakdown 27/27 preserved; security, migration and data-integrity evidence retained in `checklists/evidence/p2_hosted_20261026.md`, `p3_migration_rehearsal_20261026.txt`, `p3_local_pytest_20261026.txt`. No B/C import, no model calls, no discovery, no push; safeguards unchanged.

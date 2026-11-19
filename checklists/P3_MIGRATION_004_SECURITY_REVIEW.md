# Migration 004 (proposed) — Security Review, Rehearsal and Approval Recommendation

Date: 2026-10-26 · Branch: `p3/eligibility-scoring` (created from the local HEAD; `p2/job-scout` local = remote = `2e2cfbf`, untouched) · Status: **NOT DEPLOYED — review only.**
Reviewed file: `db/proposals/004_p3_candidate_history.proposed.sql` (outside `supabase/migrations/`, so no tool can apply it by accident). Rehearsal: `agents/tests/db/test_p3_candidate_history_proposal.py` on an isolated local PostgreSQL 16 cluster with the Supabase stub + migrations 001–003; evidence `checklists/evidence/p3_migration_rehearsal_20261026.txt`.
Safeguards unchanged: `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `DAILY_APPLICATION_LIMIT=0`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false`.

## 1. Git branch isolation
- Before: the three P3 commits (`393ea79`, `0a9ade1`, `3c461fb`) sat on local `p2/job-scout` ahead of the pushed `2e2cfbf`.
- Action: `git checkout -b p3/eligibility-scoring` at that HEAD; local `p2/job-scout` re-pointed to `origin/p2/job-scout` (`2e2cfbf`). No remote ref changed; no force-push; `main` untouched. `p3/eligibility-scoring` contains the full P2 history and is not pushed.

## 2. Security review findings (and what changed)

| # | Area | Finding | Severity | Resolution in the revised proposal |
|---|---|---|---|---|
| F1 | `prior_application_match` | SECURITY DEFINER with a caller-supplied `p_owner`, executable by `authenticated` → any signed-in user could read another owner's history by passing their uuid | **High** | Function now raises `NOT_OWNER` when `auth.uid()` is set and ≠ `p_owner`; worker/service connections (no JWT) still work. Test: cross-owner call rejected. |
| F2 | `evidence_facts` browser inserts | Default INSERT grant would let the browser set `trust`, `evidence_class`, `evidence_document_id`, `import_batch_id` on new facts | Medium | `revoke insert … from authenticated; grant insert (owner_id, profile_id, category, claim, source_ref)`. UPDATE grant was already column-limited. New `link_fact_document()` (owner-checked, kind/status-checked, audited) is the only way to attach a document. Test: insert with `trust` → `InsufficientPrivilege`; existing Profile add-fact path unchanged. |
| F3 | `cv_document_id` | No owner-checked path to set it (import or privileged only) | Medium | `link_prior_opportunity(…, p_cv_document_id)` accepts only the owner's **uploaded** `original_cv`/`prior_tailored_cv`. FK `(owner_id, cv_document_id)` additionally blocks cross-owner ids at the table level. |
| F4 | Silent downgrade of a recorded submission | Owner functions refused it, but a privileged role (DB owner/service) could `UPDATE submission_state` or clear evidence | Medium | New trigger `prior_opportunities_guard`: `submitted → anything else`, any change to `submitted_on/evidence_*/attested_*`, or any change to `import_batch_id/source_row_sha256` raises `IMMUTABLE_*` regardless of role. Test: four privileged updates rejected. |
| F5 | Event vocabulary | `set_prior_not_submitted` logged as generic `note` | Low | Event types `marked_not_submitted`, `identity_linked` added. |
| F6 | `link_prior_opportunity` cannot clear links | By design (no unlink); a wrong link needs a correcting link + note | Low | Accepted; documented. |
| F7 | Import concurrency | Two concurrent imports of the same package | Low | `(owner_id, package_sha256)` unique on batches and `(owner_id, source_row_sha256)` unique on facts/opportunities: the second transaction blocks on the unique index and fails on commit; `ON CONFLICT DO NOTHING` makes re-runs insert 0. Test: duplicate import inserts 0. |
| F8 | Rollback vs append-only events | `prior_opportunity_events` was immutable on DELETE, so the cascade from a batch rollback would have failed → rollback impossible | **High (functional)** | Event guard now permits DELETE only while the transaction-local flag `internpilot.batch_rollback` is `on`; `rollback_candidate_import()` sets it, performs the audited delete, and resets it before returning. Direct deletes (any role) still raise `IMMUTABLE_ROW`. Test: rollback removes 46 rows + 46 events; direct delete rejected; flag closed afterwards. |
| F9 | View `security_invoker` | Requires PostgreSQL ≥ 15 | Info | Hosted is 17.11, local 16 — RLS of the base table applies to the view (test: non-owner sees 0 rows). |
| F10 | SECURITY DEFINER hygiene | All definers: `set search_path = public, pg_temp`; owner check via `require_owner()` first; `auth.uid()` schema-qualified; grants revoked from `public`, granted to `authenticated` + `service_role` (project convention) | OK | — |
| F11 | UI compatibility | Web `uploadRequestSchema` still allows only the four original kinds; new kinds/functions are unreachable from the current UI until P3 adds them | OK | Existing P1/P2 UI paths (`create_profile_version`, `set_profile_eligibility`, add/edit/verify fact, register/mark document, `upsert_job_source`, `enqueue_work_item`) exercised post-migration in the rehearsal: all work. |
| F12 | Existing data | New columns are nullable/defaulted; widened CHECKs are supersets; `candidate_documents` has 0 rows on hosted; bucket-by-kind CHECK is satisfied by every existing kind | OK | Local apply on top of 001–003 succeeds. |
| F13 | Storage receipts policy | Tightened to require a pending `candidate_documents` row (as originals) | OK | No existing code uploads receipts. |

Trust promotion rules (unchanged, now enforced by CHECK): `verified_by_owner=true ⇒ trust ∈ {owner_attested, document_backed}`; only `verify_fact()` sets those; un-verify falls back to the origin class; the import writes `verified=false` with `cv_reported`/`self_reported` only.

## 3. Migration rehearsal results (isolated local database; 15/15 passed)

| Owner's check | Test | Result |
|---|---|---|
| All 46 opportunities remain submission-unknown after import | `test_rehearsal_all_46_stay_submission_unknown_and_duplicate_import_is_idempotent` | PASS — 16 `cv_drafted` + 30 `researched`, all `submission_state=unknown`, `progress=none`, `location_verified=false`, `live_status=unknown`; 46 `imported` events |
| Only confirmed submissions appear in application reporting | same + `test_states_are_distinct…`, `test_owner_cannot_record_submission…` | PASS — view count 0 after import; 1 after a dated attestation |
| Unresolved opportunities never create an apply-ready state | `test_rehearsal_unresolved_rows_never_reach_an_apply_ready_state` | PASS — `applications` = 0; match returns `unknown` (warn-only semantics) |
| Submitted records cannot be silently downgraded | `test_rehearsal_submitted_cannot_be_silently_downgraded_even_by_privileged_role` | PASS — privileged UPDATEs and `set_prior_not_submitted` rejected |
| Duplicate import is idempotent | (first test) | PASS — second run inserts 0; same batch id |
| Cross-owner access denied | `test_rehearsal_cross_owner_access_is_denied` | PASS — RLS 0 rows; `NOT_OWNER` from write and match functions; cross-owner document refs rejected by function and FK |
| Invalid receipt/document references rejected | `test_rehearsal_invalid_receipt_and_document_references_are_rejected` | PASS — pending, non-existent and wrong-kind documents rejected; uploaded receipt → T1 |
| Verified or submitted records block destructive rollback | `test_rollback_only_removes_unverified_unreferenced_rows` | PASS — verified fact blocks; refusal message names the reason |
| Rollback works and events stay append-only | `test_rehearsal_rollback_removes_batch_with_events…` | PASS |
| Existing P2 structures and workflows functional | `test_rehearsal_existing_p1_p2_workflows_still_function` | PASS — sources, queue, profile version, add/edit/verify fact, documents, eligibility, jobs insert |
| Browser role cannot write history | `test_browser_role_cannot_write_history_directly` | PASS |
| Match levels | `test_match_levels_and_dedup_semantics` | PASS — exact_key / exact_url / probable / none; `unknown` vs `submitted` distinct |

Wider suites in the cloud copy: DB + scripts 2 failures, both pre-existing environment artefacts of the partial copy (`db/migrations/001` not present; stale copy of `test_validator_queue_visibility.py`), unrelated to the proposal. The owner's macOS run (206 passed) remains the authoritative baseline; please re-run `agents/.venv/bin/python -m pytest agents/tests -q` on the Mac — the new file needs local PostgreSQL binaries, otherwise it skips.

Not rehearsed: application on hosted Supabase (requires approval A); `supabase db push` dry run will list exactly one pending migration when the file is moved into `supabase/migrations/`.

## 4. Import readiness (preservation)
- Private staging `private/candidate_package_2026-10/` (git-ignored): 14 original files; `staged_import_plan.json` with 45 facts (0 verified), 46 opportunities (16 + 30), 19 CV references, 4 rejections, 12 owner questions; `evidence_map.csv`, `evidence_map_profile.csv`, `dry_run_report.md`.
- Eligibility fields stay `unknown`/null in the staged profile; no fact is verified; no opportunity is `submitted`. The import script writes only what the staged plan contains.

## 5. Files and commits
- Branch `p3/eligibility-scoring`, commits: `393ea79` (import checklist), `0a9ade1` (audit + dry-run script), `3c461fb` (data model + proposal v1), and the new commit for this review (proposal v2 with F1–F8, rehearsal tests, evidence, this document). Nothing pushed.
- Modified in this step: `db/proposals/004_p3_candidate_history.proposed.sql`, `agents/tests/db/test_p3_candidate_history_proposal.py`, `checklists/P3_MIGRATION_004_SECURITY_REVIEW.md` (new), `checklists/evidence/p3_migration_rehearsal_20261026.txt` (new).

## 6. Recommendation
**Migration A — APPROVE (recommended)**, as revised (v2). Conditions on execution: move the file verbatim to `supabase/migrations/20261027000000_004_p3_candidate_history.sql`; run the validator `migrate` dry run and confirm the pending list is exactly that file; apply with `--apply`; post-check that P2 counts (2,607 real jobs, 12 fixtures, sources, runs, audit rows) are unchanged and that `confirmed_prior_applications` returns 0 rows.

**Data import B/C — CONDITIONAL GO, after A**: the staged plan is final (1 profile version; 45 unverified facts; 46 opportunities all submission-unknown); the import runs under the DB role in one transaction per group with count/keep-set guards and audit rows; rollback is approval-gated. Still open before B/C can run: your explicit approval of B and C; optional first — upload of the master CV so facts can be document-linked at import rather than later. B/C does **not** depend on E1–E11, which stay unknown until you answer them.

Stopped. No hosted writes, no migration applied, no push, no model calls.

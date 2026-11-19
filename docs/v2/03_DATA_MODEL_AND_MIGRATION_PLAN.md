# InternPilot AI 2.0 — Data model and migration plan

## What is reused unchanged

| Existing object | Use in 2.0 |
|---|---|
| `jobs`, `job_sources` | Discovered postings and their sources |
| `work_items`, `agent_runs`, `audit_events` | Queue, run records, audit log |
| `candidate_profiles`, `evidence_facts`, `evidence_fact_reviews` | Candidate data and its review trail |
| `prior_opportunities`, `prior_opportunity_events`, `import_batches`, `confirmed_prior_applications` | Earlier applications, including the 2.0 history import |
| `resume_versions`, `candidate_documents`, private buckets | Target for CV packages once the worker writes them (not built yet) |
| `notifications` | One row per message key (`unique(owner_id, dedupe_key)`) |
| `applications`, `approvals`, `application_packages`, `execution_permissions` | Untouched. They belong to the submitting-agent design and stay empty |

## Proposal 007 (not applied)

File: `db/proposals/007_internpilot2_pipeline.proposed.sql`. Rollback: `db/proposals/007_rollback.proposed.sql`.
It creates new objects only. No existing table, column, constraint, policy, function or row is changed.

| New object | Purpose | Guard |
|---|---|---|
| `pipeline_transitions` | Allowed state changes, generated from `pipeline/state.py` | A test compares the table with the state machine and with the web app's copy |
| `opportunity_pipeline` | Current state, score, open conditions and attempt counters per discovered job | State changes only through `pipeline_transition()`; a direct update is refused |
| `opportunity_events` | Every state change and non-transition event | Append-only; unique idempotency key per owner |
| `job_snapshots` | Timestamped observations: new, changed, reopened, closed | Append-only |
| `notification_attempts` | Attempted, sent, failed per notification | Append-only |
| `candidate_screening_profiles` | Versioned owner-provided screening constraints | Append-only; saved by the owner only |
| `pipeline_register`, `pipeline_transition`, `pipeline_event`, `save_screening_profile` | The only write paths | Owner or service context; search path pinned |

Rules the database enforces itself: owner-only targets and overrides need the signed-in owner; an override needs a written
reason; a mandatory conflict cannot be shortlisted; each target state needs its evidence; a submission needs the owner's
statement, cannot follow from an apply-link click and is final; RLS is on, the browser role can read its own rows and
write nothing directly.

Tested on a local PostgreSQL 16 cluster on top of migrations 001–006 (`agents/tests/db/test_v2_pipeline_proposal.py`):
additive check (the repository's own `additive_violations`), catalogue before and after, rollback restores the catalogue
exactly and refuses while an owner-confirmed submission exists.

## How states map

| 2.0 state | Stored in |
|---|---|
| All states of a discovered job | `opportunity_pipeline.state` (after 007) |
| Earlier work imported from the manifest | `prior_opportunities` (`research_stage`, `submission_state`), existing rules |
| A submission of an earlier application | `prior_opportunities.submission_state = 'submitted'`, only through `record_prior_submission()` by the owner with a date and a statement or receipt |

## History import

`scripts/v2_history_import.py` reads the private manifest (`private/internpilot2/history_manifest.json`):
one record per earlier opportunity with its original identifier, employer, role, requisition id, posting link, status,
provenance and every file with its SHA-256.

- It verifies each file against its hash and reports missing or changed files. It never creates or repairs a file.
- Statuses: `SUBMITTED_USER_CONFIRMED` (needs the owner's confirmation in the record), `CV_PREPARED_NOT_SUBMITTED`,
  `RESEARCHED`, `EXCLUDED` (with the recorded reason), `NOT_PURSUED`. A CV file never implies a submission.
- The import plan writes `submission_state = 'unknown'` on every row. The owner-reported submissions are listed so the
  owner can confirm each in History with its date. Their dates were never stated, and none is invented.
- Idempotent: the batch is keyed by the manifest hash, each row by its own hash; a second import inserts nothing.
- `--apply-local` accepts a local database only. A hosted import is an owner-run step.

## Steps to bring 2.0 storage to the hosted database (owner decisions, in order)

1. Review proposal 007 and its tests.
2. Copy it verbatim to `supabase/migrations/<timestamp>_007_internpilot2_pipeline.sql`.
3. Add `preflight-007`, `migrate-007` and `validate-007` phases to `scripts/p2_hosted_validate.py` on the pattern of
   004–006 (not written yet).
4. Dry run, then apply on the owner's explicit instruction, then post-validate.
5. Save the screening profile from the web app (form not built yet) or through `save_screening_profile()`.
6. Import the history plan; confirm the reported submissions in History with their dates.

Until then the daily run keeps its state in `private/internpilot2/run/state.json`.

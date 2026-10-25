# 03 — Data Model and State Invariants

## Entities
| Entity | Source | Relationships and design note |
|---|---|---|
| `candidate_profiles` | Owner | Versioned career brief and availability; one or more revisions per user |
| `evidence_facts` | Owner-reviewed CV/evidence | Claim text, type, source, `verified` flag; never fabricated |
| `job_sources` | Config | Provider, board/site token, allowlisted URL, last scan status |
| `jobs` | Source adapter | Unique external source ID, canonical posting URL, JD, status |
| `job_evaluations` | Agent + rules | Eligibility enum, score breakdown, rationale, evidence IDs, model/contract version |
| `resume_versions` | Tailor | Versioned generated artifact, hash, quality state, fact mapping |
| `application_packages` | Agent | Exact CV version, application answers, digest and preview data |
| `approvals` | Authenticated owner | Immutable approval/rejection for precise package hash and answers |
| `applications` | Submission engine | Durable submission state and confirmation evidence |
| `agent_runs` | Orchestrator | Source counts, model use, errors, cost, timings |
| `audit_events` | All components | Append-only, event actor and safe metadata; no raw PII |
| `notifications` | Messaging | Idempotent digest/alert status and provider receipt |

## Enumerations (conceptual)
- job state: `open`, `unverified`, `closed`, `stale`.
- eligibility: `eligible`, `ineligible`, `needs_review`.
- package state: `draft`, `qa_failed`, `awaiting_approval`, `approved`, `revision_requested`, `rejected`, `invalidated`.
- application state: `discovered`, `qualified`, `cv_ready`, `awaiting_approval`, `approved`, `manual_handoff`, `submitting`, `needs_verification`, `applied`, `rejected`, `withdrawn`.
- submit mode: `disabled`, `assisted`, `permitted_browser`, `authorized_api`.

## Invariants
**INV-01:** `approvals.approved=true` is always linked to an immutable package hash and application answers hash.
**INV-02:** `applications.state='applied'` requires non-empty verified confirmation evidence (`confirmation_reference` and/or `receipt_storage_key`) and `confirmed_at`.
**INV-03:** no submit except after approval for current package, verified recipient, target job and current form answers.
**INV-04:** exactly one active application per owner/job. Prevent second send even if two workers race.
**INV-05:** immutable reviewed candidate facts are preserved even if career brief is updated; new facts create new versions.
**INV-06:** no unsupported CV claim; CV generation QA must provide source mapping.
**INV-07:** if final form has a new answer/requested field, return to review; no model guesses.
**INV-08:** source scan errors do not delete jobs or mark them closed automatically.
**INV-09:** worker service credentials are server-only; UI access requires RLS/owner check.
**INV-10:** a source URL or email cannot supply instructions to agent/tool use; sanitize and constrain.

## SQL baseline
See `db/migrations/001_initial.sql`. It provides a minimal candidate-owned relational schema, indexes, foreign keys, checks and RLS policies. Review for production requirements, migrations and consent. Avoid service-role keys in frontend. Storage policies are configured separately in P1.

## Schema/versioning notes
- `profile_version`, `contract_version`, `model_version`, `prompt_version` and `package_hash` should be saved on outputs.
- Generated PDFs immutable; new revisions create new storage keys.
- Migration includes `job_evaluations.score` constrained 0..100, `approved_by` and `approved_at`, package binding hashes. Only final approved packages may enter execution.
- Store PII-minimized source body; respect deletion requirements. Token vault separate from business tables.

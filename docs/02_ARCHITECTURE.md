# 02 — Architecture & System Design

## Decision
Monorepo: Next.js TypeScript UI/API on Vercel; PostgreSQL/Supabase Auth + private storage; Python worker for crawling, AI reasoning and PDF generation. Durable queue/scheduler runs outside a request/response timeout; frontend never accesses service secrets.

## Logical architecture
```mermaid
flowchart TD
 A[Scheduler / manual scan] --> Q[Durable job queue / worker]
 Q --> B[Greenhouse public GET]
 Q --> C[Lever public GET]
 Q --> D[Gmail alert ingestion optional]
 B --> N[Normalize, dedupe, persist]
 C --> N
 D --> N
 N --> E[Deterministic eligibility + AI scoring]
 E --> F[Evidence grounded Resume Tailor]
 F --> G[QA + private PDF storage]
 G --> H[Next.js private approval dashboard]
 H --> I{Explicit approval for exact package?}
 I -->|Reject or revise| F
 I -->|Approve| J[Permitted execution gate]
 J -->|No site permission or unknown form| K[Manual handoff]
 J -->|Permitted after separate enablement| L[Controlled executor]
 L --> M[Confirmation verifier]
 M --> O[(Applications + Audit Events)]
 K --> O
 N --> P[(Supabase Postgres)]
 E --> P
 F --> P
 H --> P
```

## Component boundaries
- **Next.js**: UI, Supabase user authentication and signed API calls, validation, reviewing and immutable approval endpoint. No long agent processing or browser automation in edge functions.
- **Postgres**: source of truth for jobs, candidate facts, evaluations, resumes, approvals, applications, run records; RLS for user-facing API.
- **Private storage**: original CV, generated CV/cover letter/receipts; signed short-lived server URLs, never public buckets.
- **Worker**: bounded concurrent sources, structured Claude calls, deterministic hard rules, PDF generator, scheduler, safe execution mode. Private service account; no interactive auth browser creds in logs.
- **Queue**: durable jobs with unique idempotency keys and lease. MVP can use Postgres-backed queue or pg-boss-like strategy; upgrade if scale warrants.
- **Notification**: email and/or Telegram only to owner-configured verified destination; digest and urgent approval requests; never claim sent without provider receipt.

## Source adapters (read-only first)
- `Greenhouse`: `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` where available. Board tokens are configurable and validated, not assumed.
- `Lever`: `GET https://api.lever.co/v0/postings/{site}?mode=json`; parse paginated results, company site name configurable. No global cross-company search promise.
- `Gmail`: when authorized, search user's alerts with provider filters, then verify alert sender and extract source job URL; treat emails as untrusted data.
- Company pages / university sources: postponed until provenance and access rules reviewed.
- Each connector returns `items[]`, `attempted_at`, `status in ok/partial/blocked/error`, counts, errors and original URL. A blocked source is not interpreted as zero jobs in market.

## Job identity and freshness
- Per-source immutable `source_job_key` (board + posting ID) unique; optional canonicalized URL fingerprint for cross-source dedupe.
- Keep raw body hash + normalized JD text and `last_seen_at`, `first_seen_at`, `last_verified_at`.
- Revalidate posting URL and critical constraints before package approval and before any submit.
- Do not assume absent from a temporary API response means job is closed; require observed closure or repeated trustworthy evidence.

## Candidate & resume provenance
Each candidate claim has `evidence_fact_id`, `source_document`, `verified_by_owner_at`, content hash. Tailoring model may select, reorder and paraphrase facts, never generate new facts. Save JD requirement -> evidence fact IDs -> output bullet mapping. Unverified facts blocked from export or explicitly marked as pending for review.

## Orchestration & model contracts
Structured JSON Schema outputs. LLM handles semantic extraction and framing; state transitions, hard filter, URL allowlist, hash checks and submission gate are in code.
1. scan `source-run-id`; commit per-source results.
2. evaluate each new or materially updated job; save eligibility and score.
3. generate up to configured N priority packages; store PDF, docx, hashes.
4. create notification + review queue.
5. on approval request validate authenticated user and package fingerprint.
6. enqueue `submit` only after approval and only if execution enabled and allowed; otherwise human handoff.

## Idempotency & concurrency
- Unique job `(source_id, external_job_id)` and canonical dedupe key; scan-run per idempotency key.
- Unique active application `(owner_id, job_id)`; draft versioning separated from submit attempts.
- Acquire DB lock / atomic compare-and-set before transitioning to `submitting`; use unique `(application_id, approved_package_hash, attempt_key)`.
- Retry **GET** on 429/5xx bounded with jitter. For POST, never retry when outcome uncertain; reconcile receipt first.
- Two simultaneous daily/priority checks must not create two job records or emails.

## Time and scheduling
- Store all timestamps UTC; render in `Asia/Singapore`.
- Daily local 08:00 SGT == `00:00 UTC`; use `0 0 * * *` for UTC-based cron where applicable.
- Vercel Hobby cron permits daily schedules but has **hourly precision**; never promise exact 08:00 there. For priority checks 2–4/day use a worker/scheduler that supports frequency, or paid scheduler if needed.
- Heartbeat for missed runs and per-source errors, alert owner when scan stale >36h.

## Offline-first demo
- Synthetic candidate fixture + 12 fake job records + mock ATS confirmation engine. No live application network call by default.
- A read-only Greenhouse/Lever scan can be integrated after connector validation; fake data clearly flagged.

## Architecture decisions to verify during P0
- Choose an actual durable worker hosting mode (container service / managed job runner) and cost/limits; avoid assuming Next.js Vercel functions can host Python/Playwright forever.
- Choose owner auth strategy and OAuth refresh-token vault.
- No private CVs in repo, build logs or edge cache; files names should use opaque identifiers.

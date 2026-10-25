# ADR_DECISIONS — InternPilot AI (P0 Architecture & Contract Freeze)

**Status:** Proposed for owner approval | **Date:** 2026-10-25 | **Phase:** P0 (design only, no code scaffolded)
**Evidence key:** `VERIFIED` = checked in this P0 session with recorded evidence (see `docs/PHASE_ACCEPTANCE.md` → P0 record). `KIT` = taken from the kit as-is. `UNVERIFIED` = owner or a later phase must confirm; nothing was invented to fill it.

## 0. Architecture summary (one paragraph)
Three processes, one database. **Next.js (TypeScript, App Router) on Vercel** renders the private UI and exposes a thin, authenticated action API; it holds **no service-role key**. **Supabase** provides Auth (single owner), Postgres (source of truth, RLS on every user table), private Storage, and the durable queue table. **One always-on Python worker container** (concurrency 1 for execution, small bounded pool for discovery) performs every long-running or privileged operation: public job-board GETs, structured Claude calls, PDF/DOCX rendering, notifications, and — only in a later, separately enabled phase — application execution. Scheduling is owned by the database (`pg_cron` enqueues) plus the worker's own interval loop; Vercel cron is not on the critical path. Every privileged state change (approve, reject, revise, confirm receipt, enqueue) is a Postgres function executed under the owner's JWT, so the browser can never set state directly and a compromised Vercel deployment cannot bypass RLS. `SUBMISSION_MODE=disabled` everywhere until P6 go-live for one named channel.

## 1. Decision table
| ADR | Decision | Kit position | Status |
|---|---|---|---|
| ADR-001 | Runtime topology: Next.js/TS on Vercel + Supabase (Auth, Postgres, private Storage) + Python worker + Postgres-backed durable queue | Accepted as in `docs/02_ARCHITECTURE.md` | KIT, accepted |
| ADR-002 | Worker hosting: one always-on Docker container on **Railway** (alternate: Fly.io Machines), concurrency=1 for execution queue | Kit left open ("select and validate in P0") | Decided; cost UNVERIFIED |
| ADR-003 | Durable queue: `work_items` table in Postgres claimed with `FOR UPDATE SKIP LOCKED` + lease; no external broker | Kit allowed "Postgres-backed queue or pg-boss-like" | Decided |
| ADR-004 | Scheduling: `pg_cron` enqueues daily scan at `0 0 * * *` UTC (08:00 SGT); worker-internal interval for priority refresh; Vercel cron only optional heartbeat | Kit: Vercel Hobby limits documented | Decided; Vercel limits VERIFIED |
| ADR-005 | Process ownership matrix (§3) | Kit partial | Decided |
| ADR-006 | Secrets topology: service-role key **only in the worker**; Vercel holds publishable key + `CRON_SECRET` only; privileged writes are `SECURITY DEFINER` Postgres functions bound to `auth.uid()` | Kit: "security-sensitive writes server-side" (ambiguous where) | **Change proposed** |
| ADR-007 | Bounded AI execution: fixed-step pipelines, no agentic tool loops, per-call and per-day caps, pinned model IDs, code-validated structured outputs | Kit: "reject unbounded AI loops" | Decided |
| ADR-008 | Single-owner auth: Supabase Auth with public sign-ups disabled, owner created manually, `OWNER_USER_ID` enforced in DB functions; OAuth refresh tokens in Supabase Vault, readable by worker only | Kit: "choose owner auth strategy and OAuth vault" | Decided; Vault availability UNVERIFIED |
| ADR-009 | Content hashing and immutability: canonical hash definitions; approvals, audit events, resume artifacts immutable by trigger; approval binds `(package_id, package_sha256, cv_sha256, answers_sha256, job_snapshot_sha256, version, execution_mode)` | Kit: INV-01/INV-06/INV-10 | **Change proposed** (gaps VERIFIED in SQL probe) |
| ADR-010 | Application state machine enforced by DB trigger transition table + code; "one active application per job" as partial unique index | Kit INV-04 says active; SQL enforces one-ever | **Change proposed** (VERIFIED) |
| ADR-011 | No-live-submission development policy; 0 authorized employer sends; egress allowlist in worker | Kit `SUBMISSION_MODE=disabled` | Accepted and made explicit (`docs/SUBMISSION_POLICY.md`) |
| ADR-012 | Notifications: in-app first; email/Telegram only to an owner-verified destination | Kit | Accepted; destination UNVERIFIED |
| ADR-013 | Repository hygiene: new private repo for the kit; `.gitignore`; secret scan in CI; the kit folder is currently inside a stray home-directory git repo | Not in kit | **Blocker found** (VERIFIED) |
| ADR-014 | Naming freeze between JSON contracts and SQL columns | Mismatches found | **Change proposed** (see `docs/DB_REVIEW.md` §5) |

## 2. ADR details

### ADR-001 Runtime topology — accepted
**Decision.** Keep the kit's split. Next.js owns UI, session handling and a small action API. Supabase owns identity, data, files, queue. The Python worker owns everything long-running. Nothing with a browser (Playwright) or a model call runs inside a Vercel function.
**Why no change.** The kit's reasons hold: Vercel functions are request-bounded and cannot host a persistent Python process; Supabase Edge Functions are Deno and unsuitable for the PDF/Python toolchain; a separate worker is the only place where a durable, serialized execution queue can live.
**Consequence.** Two deployables plus a managed DB. P1 must produce a Dockerfile for the worker even though the worker does little in P1.

### ADR-002 Worker hosting — Railway (alternate Fly.io)
**Decision.** Deploy `agents/` as a single always-on Docker container on Railway, from the private GitHub repo, with env vars set in the platform UI. Process model: one process, an asyncio loop with (a) a queue poller and (b) an in-process scheduler. Concurrency: `execute_application` items are processed strictly one at a time; `scan_*`/`evaluate_job`/`tailor_package` items up to 4 in flight, bounded by rate limits.
**Why.** Single user, low volume, needs Python + PDF libs + (later, flag-gated) Playwright with Chromium; needs a persistent process to hold the queue lease and to run priority checks more often than once per day; needs the simplest possible operations for a solo owner (GitHub → Docker → env vars → logs). Fly.io Machines is an equivalent alternate if Railway is unavailable or over budget.
**Rejected.** Vercel functions (timeouts; no persistent browser; Python/Playwright hosting not a supported pattern for this). Supabase Edge Functions (Deno only). GitHub Actions schedules (ephemeral, delayed under load, not a queue consumer, logs are public-ish to repo collaborators). Owner laptop (not durable; secrets on a personal machine).
**UNVERIFIED.** Monthly cost and free-tier/credit terms of Railway and Fly.io were not checked in this session. Owner budget is an input (`docs/OWNER_INPUTS_UNVERIFIED.md`).
**Consequence.** Worker image: Python 3.12, `anthropic` SDK, PDF toolchain chosen in P4, **no Playwright in the base image until P6** (keeps the image small and makes "no browser automation exists yet" literally true).

### ADR-003 Durable queue — Postgres `work_items`
**Decision.** Add table `public.work_items` in migration 002 (spec in `docs/DB_REVIEW.md` §6):
`id, owner_id, kind, payload jsonb, idempotency_key text unique per owner, status (queued|leased|succeeded|failed|dead), attempts, max_attempts, lease_expires_at, leased_by, run_after, last_error, created_at, finished_at`.
Claim: `UPDATE work_items SET status='leased', leased_by=$worker, lease_expires_at=now()+interval '10 min', attempts=attempts+1 WHERE id = (SELECT id FROM work_items WHERE status='queued' AND run_after<=now() ORDER BY run_after FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *`.
Kinds: `scan_daily`, `scan_priority`, `scan_manual`, `evaluate_job`, `tailor_package`, `render_package`, `send_notification`, `execute_application` (never enqueued while `SUBMISSION_MODE=disabled`; the enqueue function refuses), `reconcile_application`.
Idempotency: `scan_daily:{owner}:{yyyy-mm-dd}`, `evaluate_job:{job_id}:{description_sha256}:{profile_version}:{contract_version}`, `tailor_package:{job_id}:{profile_version}:{n}`, `execute_application:{application_id}:{approval_id}`. Duplicate enqueue is a no-op.
**Why.** One fewer managed service; transactional with the business rows it touches; RLS gives the owner read-only visibility of their own queue in the Activity Log.
**Consequence.** The worker is the only writer with the service key; Next.js enqueues via `enqueue_work_item()` (SECURITY DEFINER, owner-checked). Dead items are visible, never silently dropped.

### ADR-004 Scheduling constraints
**VERIFIED (Vercel docs fetched 2026-10-25).** Hobby: cron minimum once per day, precision per-hour (±59 min), deployment fails for more frequent expressions. Pro/Enterprise: per-minute. Cron timezone is always UTC. Vercel triggers crons by HTTP GET to the production deployment.
**Decision.**
1. Daily discovery is enqueued by `pg_cron` inside Supabase: `select cron.schedule('internpilot_daily_scan','0 0 * * *', $$select public.enqueue_system_work('scan_daily')$$)`. 00:00 UTC = 08:00 Asia/Singapore (UTC+8, no DST). `pg_cron` availability on the chosen Supabase plan is **UNVERIFIED** and is a P1 check; fallback is the worker's in-process scheduler (which runs anyway).
2. Priority refresh (2–4/day) runs only from the worker's in-process scheduler when `ENABLE_PRIORITY_REFRESH=true`; never from Vercel Hobby cron.
3. Vercel cron, if used at all, calls `GET /api/cron/heartbeat` once a day with `CRON_SECRET`, which only records a heartbeat row and flags "no successful scan in 36h". It executes nothing.
4. All timestamps stored UTC; UI renders `Asia/Singapore`.
**Rejected.** Running LLM/PDF/scan work inside the cron-triggered Vercel function.

### ADR-005 Process ownership matrix
| Operation | Browser (owner session) | Next.js server (Vercel) | Postgres function (DB) | Worker (service key) | pg_cron |
|---|---|---|---|---|---|
| Sign in / session | ✔ | ✔ (cookie exchange) | | | |
| Read own rows (jobs, packages, runs, audit) | ✔ via RLS | ✔ via RLS | | | |
| Upload original CV to private bucket | ✔ (signed upload, path = own prefix) | | | | |
| Create/verify evidence facts, edit career brief | ✔ via RLS insert/update policies | | `verify_fact()` audits | | |
| Create/update job_sources | | ✔ validates allowlist, then RLS insert | | | |
| Signed download URL for a PDF | | ✔ under owner JWT + storage RLS | | | |
| Enqueue scan / tailor / notification | | ✔ calls RPC | `enqueue_work_item()` owner-checked | ✔ (system items) | ✔ (daily) |
| Fetch Greenhouse/Lever/Gmail | | | | ✔ only | |
| Normalize, dedupe, persist jobs, agent_runs | | | | ✔ | |
| Claude calls (extract, evaluate, tailor, QA) | | | | ✔ only | |
| Render PDF/DOCX, write to private bucket | | | | ✔ | |
| Transition package → awaiting_approval | | | | ✔ via `set_package_awaiting_approval()` | |
| Approve / reject / request revision | ✔ clicks | ✔ validates, calls RPC | `approve_package()` etc. (atomic, immutable row) | | |
| Handoff-confirm (owner supplies receipt) | ✔ | ✔ calls RPC | `confirm_application_receipt()` | | |
| Execute application (P6, flag-gated) | | | | ✔ only, concurrency 1 | |
| Send owner notification | | | | ✔ | |
| Write audit_events | | | ✔ (from every function) | ✔ | |
| Mutate approvals / audit / resume bytes | ✘ | ✘ | ✘ (trigger blocks) | ✘ (trigger blocks) | |

### ADR-006 Secrets topology — change proposed
**Context.** The kit says privileged writes are "server-side" but does not say which server. If Vercel holds `SUPABASE_SECRET_KEY`, any SSRF/XSS/route bug on the web tier can bypass RLS over the whole database and storage.
**Decision.** Vercel gets `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `CRON_SECRET`, `OWNER_USER_ID`, `APP_BASE_URL`. It never gets `SUPABASE_SECRET_KEY`, `SUPABASE_DATABASE_URL`, `ANTHROPIC_API_KEY` or Gmail tokens. Privileged business writes are `SECURITY DEFINER` functions (owner: a dedicated `internpilot_app` role, `search_path` pinned, `revoke all ... from public`, `grant execute to authenticated`) that read `auth.uid()` and refuse if it ≠ `OWNER_USER_ID`. The worker alone holds the service key and must set `owner_id` explicitly on every write (it bypasses RLS).
**Consequence.** `.env.example` splits into `web` and `worker` sections in P1. `CLAUDE_API_KEY` is renamed `ANTHROPIC_API_KEY` (the SDK's documented variable). `MODEL_CALLS_ENABLED` (mentioned in the runbook, missing from `.env.example`) is added to the worker section.

### ADR-007 Bounded AI execution
**Decision.**
- Every model interaction is a **single structured request** inside a worker work item; the worker never runs a model-driven tool loop and never lets the model choose tools. Request handlers on Vercel never call the model.
- Fixed step counts per item: `evaluate_job` ≤ 2 calls (JD extraction, fit scoring); `tailor_package` ≤ 3 calls (requirement mapping, draft, QA critique). Deterministic eligibility rules run **before** any call and short-circuit `ineligible`.
- Per call: pinned model id, `max_tokens` bounded (≤ 16 000 non-streaming), request timeout 120 s, SDK retries ≤ 2 on 429/5xx only, structured output via `output_config.format` with the JSON Schemas in `contracts/` (plus `strict: true` where tools are used), response re-validated in code, `stop_reason` checked (`max_tokens`/`refusal` → item fails, never partial write). Adaptive thinking with an explicit `effort` per step.
- Model pins (recorded in `job_evaluations.model_version` / `resume_versions.qa_report.model_version`): default `claude-opus-5-5` for evaluation, tailoring and QA. A cheaper model for bulk JD extraction only (`claude-sonnet-5-5` or `claude-haiku-5-5`) is an **owner cost decision**, not a default. Pricing and limits are checked at P3 from live docs, not assumed.
- Daily caps enforced in code and recorded in `agent_runs`: `DAILY_CV_DRAFT_LIMIT` (kit default 5), `MAX_EVALUATIONS_PER_RUN` (proposed 60), `DAILY_MODEL_COST_CAP_USD` (owner input, UNVERIFIED). Exceeding a cap ends the run `partial`, never silently.
- Untrusted text (JD, email body, uploaded CV text) is passed as a delimited data block in the user turn with a fixed system prompt; any instruction-like content is data. Evidence IDs returned by the model are joined against `evidence_facts where verified_by_owner` in code; unknown IDs → `SCHEMA_INVALID`/`UNSUPPORTED_CLAIM`.
**Rejected.** Managed/agentic loops, open-ended "apply until done" behaviour, model-selected tools, model calls in Vercel routes.

### ADR-008 Single-owner auth and token vault
**Decision.** Supabase Auth email+password or magic link; **public sign-ups disabled** in the Supabase dashboard; the owner user is created manually and its UUID set as `OWNER_USER_ID` on both deployables and stored in a one-row `app_owner` table (migration 002). Every `SECURITY DEFINER` function checks `auth.uid() = (select owner_id from app_owner)`. Browser sessions via `@supabase/ssr` cookies; CSRF defence = `SameSite=Lax` cookies + Origin/Host check on every mutating route. A second *test* identity exists only in the disposable test project for RLS tests (T21).
Gmail OAuth refresh token (P1-optional, P2+ at earliest) lives in **Supabase Vault** (`vault.secrets`), readable only by the worker through a `SECURITY DEFINER` accessor; never in business tables, env files or the repo. Vault availability on the plan is **UNVERIFIED** (P1 check); fallback is the hosting platform's secret store with manual rotation.
**Consequence.** No multi-user features; "wrong user" tests use the test identity.

### ADR-009 Content hashing and immutability — change proposed (SQL gaps VERIFIED)
**Definitions (freeze).**
- `cv_sha256` = SHA-256 of the exact PDF bytes stored at `pdf_storage_key`.
- `answers_sha256` = SHA-256 of canonical JSON of `application_packages.answers` (RFC 8785-style: UTF-8, sorted keys, no insignificant whitespace, numbers as shortest round-trip).
- `job_snapshot_sha256` = SHA-256 of canonical JSON of `job_snapshot` (title, employer, original_url, description_sha256, observed question set).
- `package_sha256` = SHA-256 of the ASCII string `cv_sha256 + "." + answers_sha256 + "." + job_snapshot_sha256 + "." + version + "." + cover_letter_sha256_or_empty`.
Hashes are **computed in the database** inside `approve_package()` from the stored rows using `pgcrypto.digest`, compared to the client's `expected_*` values; mismatch → 409 `HASH_MISMATCH`, no row written.
**Immutability.** Triggers in migration 002: `approvals` and `audit_events` reject UPDATE/DELETE for every role; `resume_versions` reject changes to `pdf_storage_key, docx_storage_key, cv_sha256` once `qa_status='passed'`; `application_packages` reject changes to content columns once status ∈ {`awaiting_approval`,`approved`,`rejected`,`invalidated`} (a new version row is created instead). Storage buckets get no UPDATE policy; new bytes = new object key.
**Binding.** `approvals` gains `job_id`, `execution_mode`, `job_snapshot_sha256`, `package_version`; a CHECK that `(package_sha256, cv_sha256, answers_sha256)` equal the package's stored values is enforced inside `approve_package()` and by a trigger on insert.

### ADR-010 Application state machine — change proposed (VERIFIED)
**Decision.** Transition table enforced by a `BEFORE UPDATE` trigger on `applications.state` (and `application_packages.status`); any other transition raises `INVALID_TRANSITION`. Allowed edges:
`discovered→qualified→cv_ready→awaiting_approval→{approved, rejected}`; `approved→{manual_handoff, submitting}`; `manual_handoff→{needs_verification, applied, withdrawn}`; `submitting→{applied, needs_verification, manual_handoff}`; `needs_verification→{applied, withdrawn}` (owner reconciliation only); `{applied, rejected, withdrawn}` terminal (withdrawn re-entry = new application row).
`unique(owner_id, job_id)` becomes a **partial unique index** `where state not in ('rejected','withdrawn')` (one *active* application per job, INV-04). `approved`+ states require **both** `package_id` and `approval_id`, and `approval_id` must reference an approval with `decision='approved'` **for that same `package_id`** (composite FK `(owner_id, package_id, approval_id)`). `submitting` requires a non-null `attempt_key` set in the same statement (compare-and-set).

### ADR-011 No-live-submission development policy — see `docs/SUBMISSION_POLICY.md`
`SUBMISSION_MODE=disabled` in every environment through P5. Authorized employer sends to date: **0**. Enablement is a later, separate, channel-specific owner decision with its own gate.

### ADR-012 Notifications
In-app notifications (table `notifications`, channel `in_app`) are the only channel until the owner supplies and verifies an email address or Telegram chat id (UNVERIFIED). Provider message id is required before `status='sent'`. Dedupe key per `(kind, entity_id, day)`.

### ADR-013 Repository hygiene — blocker found (VERIFIED)
`<kit folder>` is **not** its own git repository. `git rev-parse --show-toplevel` from inside it returns `~` (the home directory), which is an uncommitted git repo with `origin` pointing at an unrelated project. Any `git add .` from the kit would stage the entire home directory, including shell history and tool config files. **P1 may not start until** the kit is copied into a fresh private repository (`git init` inside a new folder, or a new GitHub private repo), with a `.gitignore` covering `.env*`, `node_modules`, `.next`, `__pycache__`, `*.pdf`, `*.docx`, `storage/`, `fixtures/private/`. The stray home-directory repo should be removed by the owner (`rm -rf ~/.git` after confirming nothing valuable is in it) — not done in P0 because it is destructive and outside the kit.

### ADR-014 Naming freeze
JSON contracts and SQL use different names for the same fields (e.g. `company`↔`employer`, `rationale`↔`fit_rationale`, `receipt_key`↔`receipt_storage_key`, `source.status: failed` vs architecture doc `error`). The mapping is frozen in `docs/DB_REVIEW.md` §5; contracts are the wire format, SQL columns stay as in 001 unless listed there.

## 3. Proposed changes to kit documents (not applied in P0)
1. `docs/02_ARCHITECTURE.md` source status enum: use `failed` (matches contracts and SQL), drop `error`.
2. `docs/03_DATA_MODEL.md`: "approved_at" → `decided_at`; INV-04 wording → partial unique index.
3. `.env.example`: split web/worker; rename `CLAUDE_API_KEY`→`ANTHROPIC_API_KEY`; add `MODEL_CALLS_ENABLED`, `OWNER_USER_ID`, `MAX_EVALUATIONS_PER_RUN`, `DAILY_MODEL_COST_CAP_USD`, `WORKER_EGRESS_ALLOWLIST`.
4. `docs/04_AGENT_CONTRACTS.md`: unify the three mode vocabularies (`WORKER_MODE`, call `mode`, `execution_mode`) — see `docs/API_ENDPOINTS.md` §0.
5. `db/migrations/001_initial.sql`: keep as reviewed baseline; all fixes go in `002_p0_review.sql` (spec in `docs/DB_REVIEW.md` §6).
6. `README.md` contents table: add the P0 documents created here.

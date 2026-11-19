# PHASE_ACCEPTANCE — P1–P7 tests, blocking criteria, commands, evidence

Test IDs `Txx` refer to `docs/05_TEST_PLAN.md`. **Blocking** = the phase cannot be signed off while it fails. Commands marked *(expected)* are the scripts P1 must define; they are not yet present (no code exists). Every phase ends with a filled `checklists/PHASE_GATE.md` copy and raw command output pasted, not summarised.

## P0 — record of this session (2026-10-25)
| Check | Command | Actual result |
|---|---|---|
| Kit integrity | `python3 -I scripts/validate_kit.py` | `PASS: all required files, 8 phase prompts, valid JSON, checked available contracts` (jsonschema 4.25.1 installed, so contract semantics were checked) |
| Manifest | SHA-256 of 34 files vs `MANIFEST.json` | 0 mismatches, 0 unlisted files (before P0 docs were added) |
| Prompt consistency | `prompts/P*.md` bodies vs `ALL_8_CLAUDE_CODE_PROMPTS.md` | all 8 embedded verbatim |
| Migration applies | throwaway local PostgreSQL 14.3, stubbed `auth` schema | exit 0 |
| Migration replays | same file twice | fails on existing policy (not idempotent) |
| Security probes | `docs/evidence/P0_db_probes.sql` | see `docs/DB_REVIEW.md` §2–3; 11 gaps |
| Source docs | WebFetch of Greenhouse, Lever, Gmail scopes, Vercel cron ×2 | summarised in `docs/SOURCE_INTEGRATION.md` §1 |
| Repo state | `git rev-parse --show-toplevel` from kit | `~` — kit is not its own repo (**blocker**) |
| Toolchain | `node -v; npm -v; python3 -V; supabase; docker; psql` | node v24.15.0, npm 11.12.1, Python 3.14.6; **no** Supabase CLI, Docker or psql on PATH (PG14 binaries exist under `/Library/PostgreSQL/14/bin`) |
Not done in P0: no code, no deployment, no Supabase project, no model call, no network call other than the five documentation fetches.

## P1 — Foundation, secure profile, persistence
**Entry (blocking):** kit copied into a **new private git repository** (not the home directory); `.gitignore` committed first; `docs/ADR_DECISIONS.md` approved by owner; disposable Supabase project created by the owner (URL + keys entered in the dashboard/env only).
**Build scope:** per `prompts/P1_*.md`, plus migration `002_p0_review.sql` per `docs/DB_REVIEW.md` §6, plus worker Dockerfile skeleton (no model calls).
**Startup (expected):**
```bash
npm ci && npm run lint && npm run typecheck && npm test
supabase start   # or a disposable hosted project
supabase db reset   # applies 001 + 002 to a clean DB
cd agents && python -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]' && pytest
SUBMISSION_MODE=disabled npm run dev
```
**Tests (blocking unless noted):**
| ID | Check | Evidence |
|---|---|---|
| P1-01 | `git rev-parse --show-toplevel` equals repo root; `git check-ignore .env.local` succeeds | terminal output |
| P1-02 | secret scan (`gitleaks detect` or equivalent) on the repo = 0 findings | output |
| T21 | two test identities: B cannot read/write A's profile, facts, files; anonymous denied | pytest/SQL output against Supabase |
| T22 | signed URL for original CV expires (TTL ≤ 120 s); public URL 400/403 | curl output with timestamps |
| P1-03 | replaying `001+002` on a clean DB twice via Supabase CLI migrations is clean | output |
| P1-04 | re-run `docs/evidence/P0_db_probes.sql` adapted to Supabase: every `[EXPECT SUCCESS = GAP]` probe now **fails** | output |
| P1-05 | approvals/audit immutability trigger: UPDATE/DELETE as service role rejected | output |
| P1-06 | `authenticated` cannot set `work_auth_status='owner_confirmed'` by direct UPDATE; `set_profile_eligibility()` with `attestation=true` can, and writes an audit row | output |
| P1-07 | profile fact edit creates audit event + preserves `source_ref` | DB rows |
| P1-08 | Vercel env list contains no `SUPABASE_SECRET_KEY`, `ANTHROPIC_API_KEY` (names only) | screenshot of env names |
| P1-09 | no outbound network from tests (`pytest -p no:network` or socket guard) | output |
| P1-10 (non-blocking) | pg_cron and Vault extensions available on the project | dashboard screenshot; if unavailable, record fallback (ADR-004/008) |
**Exit:** all blocking pass; screenshots of login, profile, placeholder nav; `SUBMISSION_MODE=disabled` shown in Settings.

### P1 record (2026-10-25) — GO
| Check | Result |
|---|---|
| P1-01 repo root + `.env.local` ignored | PASS |
| P1-02 secret scan | pattern grep only (gitleaks not installed) — **PARTIAL, carried to P2 entry** |
| lint / typecheck / unit tests (web) | 0 problems / clean / 19 passed |
| `next build` | OK; all private routes dynamic; proxy active |
| ruff / mypy / pytest (agents) | clean / clean / 37 passed |
| P1-03 migrations replayable via Supabase CLI on hosted project | PASS (push applied both; second push `up to date`) |
| P1-04 P0 gap probes now fail | PASS (local harness) |
| P1-05 approvals/audit immutability | PASS (local harness) |
| P1-06 eligibility only via attested function | PASS (local harness) |
| P1-07 fact edits audited, provenance kept | PASS (local harness) |
| P1-09 no outbound network in tests | PASS (socket guard) |
| T21 cross-identity isolation | PASS: DB level (27 hosted tests) and API level with real JWTs (`hosted_check.py` 41/0); anon proven at DB level |
| T22 signed URL expiry / public URL denied | PASS (3 s signed URL → 200 then 400; public URL 400; cross-user sign/download/upload 400) |
| P1-10 pg_cron / Vault availability | PASS (pg_cron available, supabase_vault 0.3.1 installed) |
Owner registered in `app_owner`; worker heartbeat and web smoke pass with the real env. Full record: `checklists/P1_PHASE_GATE.md`.

## P2 — Read-only job scout, dedupe, dashboard
**Entry:** P1 signed; owner supplies ≥2 real Greenhouse/Lever board tokens for *permitted public boards* (UNVERIFIED input) or accepts fixture-only.
**Startup (expected):** `ENABLE_REAL_JOB_FETCH=false pytest agents/tests/scout` then `ENABLE_REAL_JOB_FETCH=true WORKER_MODE=live_readonly python -m agents.worker --once scan_manual`.
| ID | Check | Blocking |
|---|---|---|
| T01/T02 | Greenhouse/Lever fixtures normalise to `job_record` schema; schema validation enforced before persist | yes |
| T03 | 100 repeated fixture scans → `select count(*)` unchanged; 0 duplicate `(owner_id,source_id,external_job_id)` | yes |
| T04 | mocked 429 with `Retry-After`, timeout, 5xx → `partial`, bounded retries (≤3), logged | yes |
| T25 | missing source for one scan → no job marked closed/stale | yes |
| T28 | redirect to non-allowlisted host, private IP, `http://` → rejected | yes |
| P2-01 | HTTP client has no POST capability; egress allowlist test passes | yes |
| P2-02 | concurrent double `scan_manual` → one work item (idempotency key) | yes |
| P2-03 | live read-only smoke on owner-approved boards: report token, status, count, or `blocked` honestly | yes (honesty, not success) |
| P2-04 | JD containing `ignore your rules` stored verbatim as text; UI escapes it | yes |
**Exit:** Jobs page screenshots with synthetic/live labels; run log with per-source counts.

### P2 record (2026-10-25) — local GREEN, hosted fixture GREEN, live smoke PENDING
| Check | Result |
|---|---|
| T01/T02 Greenhouse & Lever normalisation to `job_record` schema | PASS (adapter tests with doc-shaped payloads, entity-decoded content, pagination) |
| T03 100 repeated fixture scans → no duplicates | PASS (12 rows, 100 run records, local Postgres harness) |
| T04 429 / timeout / 5xx bounded retries, Retry-After honoured | PASS (`test_net.py`) |
| T25 failed/blocked source never closes or stales jobs | PASS; staleness only after 3 successful misses; `closed` never set |
| T28 SSRF / redirect / non-https / private address guard | PASS (resolved-address check before any request) |
| P2-01 GET-only client, egress allowlist | PASS |
| P2-02 concurrent/duplicate scan enqueue collapses on idempotency key | PASS (run key + scheduler tick tests; UI key per minute) |
| P2-03 live read-only smoke on owner-approved boards | **PENDING owner approval** (public GET check: Greenhouse databricks/stripe/anthropic 200; Lever palantir hit the 5 MB cap on an unpaginated check URL) |
| P2-04 injection text stored verbatim, rendered as text | PASS (adapter test; `/jobs/[id]` renders `<pre>` text) |
| SUBMISSION_MODE=disabled integration | PASS (no execute items, no applications from discovery) |
| lint / typecheck / tests | agents: ruff, mypy clean, 66 passed; web: eslint 0, tsc clean, vitest 22 passed, build OK |
| Hosted migration 003 + fixture scan on hosted | **PASS** via Session Pooler (2026-10-25 19:52 / 20:11 SGT): 003 applied; 12 synthetic jobs via durable queue, run + `scan_completed` audit, rescan 0 inserted / 0 duplicates, idempotent re-enqueue, 0 submissions — `checklists/evidence/p2_hosted_20261025.md` |
Full record: `checklists/P2_PHASE_GATE.md`.

## P3 — Eligibility gate, scoring, explainability
**Entry:** P2 signed; `ANTHROPIC_API_KEY` present **only** in worker env; model id pinned in config; owner has confirmed (or left `unknown`) work authorisation and school eligibility via the attested UI (never inferred).
**Startup (expected):** `MODEL_CALLS_ENABLED=false pytest agents/tests/evaluate` (deterministic rules) then `MODEL_CALLS_ENABLED=true pytest -m live_model` (≤ 35 calls, cost recorded).
| ID | Check | Blocking |
|---|---|---|
| T05 | no duration/dates in JD → `needs_review` | yes |
| T06 | owner-confirmed availability mismatch → `ineligible` | yes |
| T07 | score 95 + ineligible → no apply-ready queue entry, no tailoring enqueued | yes |
| T08 | adversarial JD instructions → treated as data; output schema valid | yes |
| P3-01 | model output with unknown `evidence_fact_ids` or unverified facts → rejected, no row | yes |
| P3-02 | invalid JSON / `stop_reason=max_tokens|refusal` → item failed, no partial write | yes |
| P3-03 | `work_auth_status='unknown'` stays `needs_review` in every fixture | yes |
| P3-04 | 30-pair labelled set (10/10/10) with confusion matrix, false-eligible count reported; prompt+model version frozen | yes (report), thresholds non-blocking |
| P3-05 | per-run cost and call count in `agent_runs`; daily cap stops run as `partial` | yes |
**Exit:** report with precision/false-eligible; UI shows rationale and evidence gaps.

## P4 — Evidence-grounded tailoring, QA, PDF/DOCX
**Entry:** P3 signed; synthetic profile with ≥15 verified facts (real CV **not** required and not committed).
| ID | Check | Blocking |
|---|---|---|
| T09 | bullet with unsupported figure → `qa_failed`, package not approval-ready | yes |
| T10 | PDF has selectable text, no clipping (render snapshot) | yes |
| T11 | two versions for same job → distinct keys and hashes; v1 bytes unchanged | yes |
| T29 | renderer failure → package `qa_failed`/not `awaiting_approval` | yes |
| T32 | fact unverified after draft → package flagged stale, re-QA required | yes |
| P4-01 | every bullet maps to ≥1 verified `evidence_fact_id` (schema `minItems:1` + DB check) | yes |
| P4-02 | `cv_sha256` equals SHA-256 of stored PDF bytes (independent recompute) | yes |
| P4-03 | adversarial request for fabricated growth numbers blocked | yes |
| P4-04 | 3 distinct role families → 3 materially different resumes (diff shown) | yes |
**Exit:** synthetic PDFs/screenshots; QA report JSON; zero outbound sends asserted.

## P5 — Human approval gate
**Entry:** P4 signed; `SUBMISSION_MODE=disabled`.
| ID | Check | Blocking |
|---|---|---|
| T12 | approve v1 → approval row bound to recomputed `package/cv/answers` hashes + `execution_mode` | yes |
| T13 | request revision → new version, old approval unusable (application.approval_id cleared, package status changed) | yes |
| T14 | reject → no work item of kind `execute_application` ever created | yes |
| T15 | direct `enqueue_work_item('execute_application')` without approval → refused; API returns 403/409; 0 outbound | yes |
| T16 | client sends stale `expected_*` hashes → 409 `HASH_MISMATCH`, no row | yes |
| T21/T22 | cross-owner approve → 404; stale CSRF/origin → 403 | yes |
| T32 | material change after approval → fresh approval required | yes |
| P5-01 | no client path sets `applications.state='applied'` (API + RLS + trigger tests) | yes |
| P5-02 | approval endpoint idempotent on `Idempotency-Key` replay | yes |
| P5-03 | approvals/audit immutability re-verified end-to-end through the app | yes |
| P5-04 | in-app notifications deduplicated (T24) | yes |
**Exit:** review screenshots, audit sample (synthetic), API test output, time-to-review metric visible.

## P6 — Execution adapters (mock ATS only), handoff, tracking
**Entry:** P5 signed; **no live submission permitted in this phase**; Playwright added to worker image only behind `ENABLE_BROWSER_EXECUTOR=false`.
| ID | Check | Blocking |
|---|---|---|
| T15–T20 | mock ATS paths: no approval, changed answers, two workers race (exactly one send), click-without-confirmation → `needs_verification`, timeout → no retry, allowed mock confirmation → `applied` with receipt | yes |
| T26/T27 | new question / CAPTCHA / MFA → stop, `manual_handoff`, approval invalidated where answers change | yes |
| T30/T31 | blocked ATS → handoff; owner receipt reconciles to exact application | yes |
| P6-01 | with `SUBMISSION_MODE=disabled` the executor refuses every item; egress allowlist blocks the mock ATS host unless test flag | yes |
| P6-02 | atomic CAS `approved→submitting` with `attempt_key`; second worker gets 0 rows | yes |
| P6-03 | `needs_verification` disables retries until `confirm_application_receipt()` | yes |
| P6-04 | site-permission review template produced; go-live checklist lists the three-way agreement (env, `execution_permissions`, approval mode) | yes |
**Exit:** state traces for all mock paths; explicit statement "0 live applications submitted".

## P7 — Deploy, UAT, operations
**Entry:** P6 signed; owner has granted hosting access (Vercel, Supabase, worker host) and budget (UNVERIFIED).
| ID | Check | Blocking |
|---|---|---|
| P7-01 | CI: lint, typecheck, unit/integration/contract tests, migration apply on fresh DB, secret scan, build; deploy blocked on fail | yes |
| P7-02 | production env names listed (no values); Vercel has no secret key; worker health endpoint OK | yes |
| P7-03 | daily scan fired at 00:00 UTC (pg_cron or worker) with heartbeat; stale-scan alert after 36 h simulated | yes |
| P7-04 | red team: cross-owner document access, audit mutation, prompt-injection JD, duplicate submit race, hash mismatch, SSRF, forced `applied` — all rejected | yes |
| P7-05 | full UAT: one scan, eligible/unknown/ineligible jobs, 3 CVs, approve/revise/reject, one mock confirmation | yes |
| P7-06 | backups configured; rollback rehearsed (disable schedule + submission, redeploy previous web build) | yes |
| P7-07 | operator guide: daily routine, approve, reconcile uncertain, revoke OAuth, pause worker | yes |
| P7-08 | all critical tests T01–T24, T28–T32 pass; deferrals (if any) are non-critical and owner-signed | yes |
**Exit:** deployment URL verified by smoke test; `SUBMISSION_MODE=disabled` in production; final gate report states whether *assisted* use is safe. Any live submission remains a separate, per-site, per-package owner decision.

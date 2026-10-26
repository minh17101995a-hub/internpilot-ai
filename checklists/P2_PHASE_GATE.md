# Phase Gate Sign-off — P2 Read-only Job Scout, Schedule & Dashboard (2026-10-25)
> **Current status (2026-10-26 final): P2 FINAL GO. All mandatory exit criteria pass: backend, live discovery, performance, cleanup and data integrity verified by evidence; five UI checks screenshot-backed; three browser checks owner-attested (manual UAT, no screenshots). See "P2 Final GO" at the end. Earlier sections are kept as history.**
- Phase/prompt: P2 — `prompts/P2_Job_Scout_and_Deduplication.md` on branch `p2/job-scout` (from `p1/foundation-profile`)
- Commit SHA / PR / deployment URL: see `git log`; no PR, no deployment.
- Files changed:
  - Worker: `agents/src/internpilot/net.py` (GET-only SafeHttpClient: https-only, hostname allowlist, SSRF guard on resolved addresses, ≤2 same-allowlist redirects, 5 MB cap, ≤3 attempts with Retry-After/backoff+jitter, 1 req/s politeness), `text.py` (entity decode, HTML→text, hashing, evidence-based internship classification), `sources/{base,greenhouse,lever,fixture}.py` (adapters → `contracts/job_record.schema.json`, validated with jsonschema; packaged schema copy asserted identical), `scan.py` (idempotent runs by key, per-source savepoints, upsert on `(owner_id, source_id, external_job_id)`, cross-source canonical-key collisions counted not duplicated, `consecutive_misses` only on successful scans, `stale` at 3, `closed` never set, failures never touch jobs), `scheduler.py` (daily 00:00 UTC + optional priority buckets, idempotent keys), `worker.py` (scan handlers, `--once scan`, loop scheduler), `data/mock_jobs.json` (12 synthetic jobs incl. the kit's 3 verbatim and one prompt-injection posting kept as data).
  - DB: `supabase/migrations/20261025000200_003_p2_scout.sql` (additive: `jobs.consecutive_misses`, `job_sources.last_error/last_run_id`, two indexes).
  - Web: `/jobs` (filters, source badges, synthetic-vs-live labels, JD availability, latest run, Scan now), `/jobs/[id]` (verbatim JD as text, provenance, limitations), `/settings/sources` (add/enable read-only sources through `upsert_job_source`), `/api/jobs`, `/api/scans`, dashboard latest-run card; `lib/db/jobs.ts`, `lib/validation/sources.ts`, `lib/format.ts` (UTC→SGT).
- Commands executed / raw results (local, 2026-10-25):
  - `agents`: `ruff check` clean, `ruff format --check` clean, `mypy src` clean (15 files); `pytest` **66 passed** — includes `tests/scout/test_net.py` (T04: 429 Retry-After honoured then RATE_LIMITED after 3 attempts; 5xx/timeouts bounded; T28: http://, non-allowlisted hosts, credentials in URL, private/loopback/link-local/CGNAT/IPv6-local resolutions all refused before any request; redirects only within allowlist and ≤2; size cap; GET-only), `test_adapters.py` (T01 Greenhouse with doubly entity-encoded content and script stripped, injection sentence retained as text; T02 Lever pagination 100+1, EU host, mid-pagination failure → partial not zero; fixture identity with the kit; packaged schema identical to `contracts/`), `tests/db/test_scan_pipeline.py` on the local Postgres harness (T03: 100 repeated scans → 12 rows, 100 run records, no duplicates; run idempotent per key; T25: failed/blocked sources never close/stale/delete jobs and are reported as blocked, not zero; stale only after 3 successful misses and reopen without duplication; same canonical key under two sources counted as cross-source duplicate; live providers blocked while `ENABLE_REAL_JOB_FETCH=false`; discovery never creates applications or execute items; scheduler tick idempotent).
  - `apps/web`: `eslint` 0 problems, `tsc --noEmit` clean, `vitest` **22 passed**, `next build` OK (`/jobs`, `/jobs/[id]`, `/settings/sources`, `/api/jobs`, `/api/scans` dynamic).
- Demonstrated user flow / screenshots: no signed-in screenshots (owner credentials are not available to the agent). Jobs page rendering verified by build only; owner walk-through requested.
- Data sources and evidence status: fixtures only in this run. **No live board was contacted**: `ENABLE_REAL_JOB_FETCH=false` and no Greenhouse/Lever tokens were supplied (owner input, `docs/OWNER_INPUTS_UNVERIFIED.md` #7). Live smoke is pending those tokens.
- Candidate data used: none.
- Safety checks: GET-only client with egress allowlist; JD text stored and rendered verbatim as data (never HTML, never executed); `SUBMISSION_MODE=disabled` integration test; no model calls (`MODEL_CALLS_ENABLED=false`); no applications created by discovery.
- Acceptance criteria met / blocked: T01–T04, T25, T28, 100-scan idempotency, failed-source isolation, blocked-not-zero reporting, SUBMISSION_MODE test — **met locally**. Hosted: see record below. Live read-only smoke on two permitted boards — **blocked on owner tokens**.
- Open risks / severity / mitigations: Greenhouse `company_name` is the board token unless the owner sets a display name (low); Lever `createdAt` not used (undocumented) (low); staleness threshold fixed at 3 (tunable later); daily schedule depends on the worker being always-on (ADR-002) — pg_cron alternative documented, not enabled.
- Rollback / recovery: branch only; migration 003 is additive.
## Hosted record (2026-10-25 ~12:2x SGT)
- `supabase db push` for `003_p2_scout` **did not apply**: the direct database host (`db.<ref>.supabase.co`) resolves to an AAAA record only, and this machine currently has no IPv6 default route (it had one at 11:59 when P1's hosted run succeeded). The project's REST API resolves over IPv4 and answers HTTP 200, so the project itself is up. Nothing on the hosted project changed in P2.
- Unblock options (owner): restore IPv6 on this network, or put the **Session pooler** connection string (IPv4, Dashboard → Connect → Session pooler, user `postgres.<ref>`) into `SUPABASE_DATABASE_URL` in `agents/.env`. Then: `npx supabase db push --db-url …` (003 only), add `fixture:synthetic-board` under Settings → Sources, press Scan now, and run the worker (`python -m internpilot.worker --once drain`).
- Owner review decision (approve / changes required): superseded by the hosted validation record below.

## Hosted validation record (Session Pooler, 2026-10-25 19:36–20:12 SGT)
Evidence: `checklists/evidence/p2_hosted_20261025.md` (redacted; written by `scripts/p2_hosted_validate.py`, run by the owner from macOS Terminal; the agent cannot reach the database from its sandbox and only read the evidence).
- Connection: `SUPABASE_DATABASE_URL` in `agents/.env` is the Session Pooler URL (`aws-<n>-<region>.pooler.supabase.com:5432`, user `postgres.<ref>`, ref matches `SUPABASE_URL`); PostgreSQL 17.11; policy flags on disk `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `ENABLE_REAL_JOB_FETCH=false`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0`.
- Migration 003 (19:52:51): 001 and 002 already recorded; 003 statically additive; dry run listed exactly `20261025000200_003_p2_scout.sql`; target confirmed (hosted `app_owner` = `OWNER_USER_ID`, 001+002 present); `supabase db push --yes` exit 0; second dry run nothing pending; columns and indexes present; all public tables still have RLS — **23 passed, 0 failed**. No reset, repair, `--include-all` or force used.
- Earlier failures, recorded truthfully: (a) 19:40 push cancelled by the CLI's interactive prompt in a non-TTY subprocess (nothing applied) → fixed with `--yes` on the real push only, exact pending-list check, target-project check, stdin closed; (b) 19:53 fixture run "drained 0 item(s)", work item status None → root cause in the validation script, not the worker: its connection used `autocommit=False`, so after read-only checks every `transaction()` block was an uncommitted SAVEPOINT; the worker's separate connection saw an empty queue and the script's rollback discarded the source and work item. Read-only `--phase diagnose` (20:11:42) confirmed nothing persisted (fixture source absent, 0 work items, 0 runs, 0 jobs). Fix: autocommit connection, `require_idle()` guard before writes, cross-connection visibility check before starting the worker. Worker, scan, scheduler and migrations unchanged.
- Hosted fixture scan through the durable queue (20:11:49–20:12:41) — **39 passed, 0 failed**:
  - scan 1: `scan_manual` item committed and seen as `queued` from a second connection; worker claimed it (attempt 1), run `success`, fixture source fetched 12 / inserted 12; work item `succeeded`; `agent_runs` row keyed `run:<work_item_id>`; one `scan_completed` audit event; `job_sources.last_status=ok`, `last_run_id` set.
  - 12 jobs stored for `fixture:synthetic-board`, all `provider=fixture` (rendered with the "synthetic" badge), employers all "Example …" placeholders.
  - scan 2: new item committed/claimed/`succeeded`; inserted 0, updated 12; still 12 rows; 0 duplicate `(source_id, external_job_id)`, 0 duplicate `canonical_key` (checked only after 12 rows were persisted); `consecutive_misses` all 0; none stale/closed.
  - same idempotency key re-enqueued: same work item id, row count for the key stays 1, status stays `succeeded` (not re-run).
  - safety: `applications`, `application_packages`, `approvals` = 0 rows; 0 `execute_application` work items; no model calls; no live board contacted (live sources enabled: 0).
  - totals after the run: jobs 12 (synthetic 12, live 0).
- Notes (low): run summaries count re-seen jobs as `updated` (`unchanged` is never incremented; consistent with `test_scan_pipeline.py`); the evidence line "prompt-injection fixture stored verbatim: 0" was a regex miss in the script ("Ignore your previous instructions" in `fixture-007`), not a missing job — all 12 fixture jobs including `fixture-007` are stored; regex fixed for future runs. P2-04 remains covered by the adapter test and verbatim `<pre>` rendering.
- Local suites (owner-run on macOS, 2026-10-25 23:04 SGT; evidence `checklists/evidence/p2_local_pytest.txt`, `p2_local_vitest.txt`): agents `pytest` **90 passed** (90 result markers, no F/E/s; = 66 P2 + 21 `tests/scripts` + 3 `tests/db/test_validator_queue_visibility.py` on the local Postgres harness; summary line suppressed by `-q` addopts), web `vitest` **22 passed** (5 files). Earlier note: the first post-fix run was not captured. In the agent sandbox: `tests/scripts` 19 passed, ruff check/format clean on new test files. `tests/db/test_validator_queue_visibility.py` (3 tests: root-cause reproduction, end-to-end queue → worker → 12 jobs → dedupe → idempotency, idle guard) requires the macOS Postgres harness.
- Live read-only source check (19:37:50, public GETs only, nothing stored): Greenhouse `databricks` HTTP 200 (897 jobs), `stripe` HTTP 200 (719), `anthropic` HTTP 200 (682); Lever `palantir` refused by our own `SafeHttpClient` 5 MB cap on an unpaginated check URL (`INVALID_RESPONSE`) — a limitation of the check, not evidence the board is unavailable. HTTP 200 means public read access, not permission to apply.

### Acceptance status after hosted validation
| Check | Status |
|---|---|
| T01–T04, T25, T28, P2-01, P2-02, P2-04, SUBMISSION_MODE | PASS locally (P2 commit) |
| Final local suites | **PASS** — pytest 90, vitest 22 (23:04 SGT); adapter/net/config tests re-run by the agent in an isolated venv: 28 passed, 1 environment-only failure (DNS-less sandbox) |
| Hosted migration 003 | **PASS** (19:52:51) |
| Hosted fixture scan via durable queue, 12 jobs, run + audit, dedupe, idempotency, 0 submissions | **PASS** (20:11:49) |
| P2-03 live read-only smoke on owner-approved boards (blocking: honesty, not success) | **PENDING owner approval** — boards identified above; not yet scanned into the DB |
| Exit: Jobs page screenshots with synthetic/live labels | **PENDING** owner signed-in walk-through |
| Remote backup of branch | **DONE** (owner-verified 2026-10-25, see GitHub backup record) |

- Owner review decision: **NO-GO (pending)** — hosted engineering criteria met; P2-03 and the exit screenshots outstanding.

## GitHub backup record (owner-verified, 2026-10-25 ~22:41–22:48 SGT)
- Primary repository (ongoing development): `github.com/minh17101995a-hub/internpilot-ai` — private; default branch `p2/job-scout`; contains `p1/foundation-profile` at `93a81ca` and `p2/job-scout` at `c7d5d30`; P2 is 3 commits ahead of P1, 0 behind. Verified by the owner on GitHub; the agent has no GitHub access in this session and relied on the owner's check plus local git metadata.
- Remote `main` in the primary repository holds an unrelated starter-kit history. The local `main` push was rejected (non-fast-forward) and nothing was forced; local `main` (`1cfbbec`) and the remote starter kit are both preserved.
- Secondary repository `github.com/minh17101995a-hub/minhnguyen-mbai-internpilot-ai` — private; received pushes at 22:41–22:45 SGT before `origin` was repointed (local `FETCH_HEAD` shows its `main`=`1cfbbec`, `p2/job-scout`=`c7d5d30`). Owner decision: keep untouched; not used for development.
- Local remote-tracking ref `origin/main` was recorded by the push to the secondary repository and does not describe the primary repository's `main` until `git fetch origin` is run.
- History-wide secret scan before/after the push (agent, 2026-10-25): no `.env` file ever committed (only `.env.example`); none of 17 actual secret values (DB URL/password, secret and publishable keys, project ref, owner id, cron secret) present in any of 177 blobs across all branches.
- Making `main` canonical later (not done; requires an owner decision): tag the starter kit, compare trees, rename the remote starter-kit branch, then promote `p1` → `p2` into a new `main` through pull requests and protect it. No force-push, no unrelated-history merge. Until then `p2/job-scout` is the development branch.
- Next prompt to execute after P2 GO: `prompts/P3_Eligibility_Scoring_and_Explainability.md` (not started).

## Greenhouse bounded fallback (owner-approved Option A; implemented 2026-10-25, not yet run live)
- Trigger: the 23:11 SGT probe showed `?content=true` exceeds the 5 MB cap for databricks, stripe and anthropic; Lever palantir page 1 = 1.86 MB (fits).
- Behaviour (`agents/src/internpilot/sources/greenhouse.py`): full-board request kept for boards that fit; only on the client's own size-cap refusal (`net.is_size_cap`) → `GET /v1/boards/{token}/jobs` listing; every valid posting stored; descriptions fetched individually via `GET /v1/boards/{token}/jobs/{id}` for prioritised titles (internship → early-career / AI / innovation / strategy / growth → same with seniority markers; Singapore, then regional, then remote/unknown locations first); hard limit 50 detail requests per board per run (config can only lower it); stored descriptions with unchanged source `updated_at` are not re-fetched; rate-limit/block stops further detail requests.
- Description status per job in `jobs.raw_metadata.jd_status`: `included`, `fetched`, `unchanged`, `not_fetched`, `limit_reached`, `fetch_failed`, `fetch_deferred`, `missing`; plus `fetch_mode`, `jd_priority_tier`, `source_updated_at`, `jd_source_updated_at`, and `location_signal` (`singapore` / `regional` / `remote_unspecified` / `unknown` / `elsewhere`, explicit text evidence only). Human-readable reasons in `limitations` (shown on `/jobs/[id]`).
- Persistence (`scan.py`): a record without a description never erases a stored one (freshness marker kept, `jd_preserved`); partial runs record their reason in `job_sources.last_error` and the `source_scanned` audit note; misses are counted only when the listing is complete (a fallback run can be `partial` for descriptions while its listing is complete; a Lever mid-pagination failure never counts misses). Lever now reports `partial` instead of silently stopping at 2,000 postings.
- Unchanged: `net.MAX_BYTES` (5 MB), allowlist, SSRF guard, https-only, GET-only client, bounded retries, 1 req/s per host; frozen `job_record` contract (no new fields); no migration (uses existing `jobs.raw_metadata` jsonb); web unchanged (reads `provider`/`limitations` as before). Discovery does not assess eligibility or fit (P3).
- Verification (agent, isolated venv + local PostgreSQL 16 harness): ruff check/format clean, mypy clean (15 files), pytest **138 passed** (89 baseline + 49 new: 40 adapter/helper tests in `tests/scout/test_greenhouse_fallback.py`, 8 DB pipeline tests in `tests/db/test_greenhouse_fallback_pipeline.py`, 1 live-scope test) + 1 environment-only failure (`test_network_guard_blocks_outbound`: no DNS in the agent sandbox; passes on macOS). Mutation checks: reverting description preservation, the complete-listing miss rule, or the freshness skip each makes the new DB tests fail.
- Validator: `--phase live-check` also probes the listing URL when the full board exceeds the cap; `--phase live` refuses unless exactly the four authorised sources are enabled and reports per-source description status, location signal and internship-type distributions.

## Pre-live readiness (2026-10-26 00:06 SGT)
- macOS agents suite after the fallback (`checklists/evidence/p2_local_pytest_fallback.txt`): **139 passed** (139 result markers, no F/E/s; = 138 in the agent sandbox + `test_network_guard_blocks_outbound`, which needs real DNS).
- Probe (`checklists/evidence/p2_hosted_20261026.md`, exact adapter URLs, public GETs, nothing stored): Greenhouse full boards exceed the 5 MB cap and the listing fallback fits — databricks HTTP 200, 896 jobs, 0.73 MB; stripe HTTP 200, 719 jobs, 0.43 MB; anthropic HTTP 200, 682 jobs, 0.47 MB. Lever palantir page 1 HTTP 200, 100 postings, 1.86 MB, more pages follow. 4 passed, 0 failed.
- Live phase hardened before execution: enabled sources must be exactly the four authorised boards plus the local synthetic fixture (any other enabled source → worker not started); live (network) sources are disabled in a `finally` on a fresh connection after normal completion, guard refusal, worker failure/timeout or any exception, and a failed disable is reported as FAIL with an action line; the `--keep-live-sources-enabled` option was removed; report adds totals (postings, Singapore-location, internship-classified, description available/missing) and sources grouped by status. Script tests: 26 passed (4 new for these paths).

## Open item tracked separately (not resolved)
- **Next.js `Date.now()` blocking-route issue** — status: **FIXED IN CODE, awaiting owner signed-in UAT** (2026-10-26). Root cause (reproduced in `next dev` on the pre-fix tree, local Linux copy, placeholder env): the Supabase server client reads the wall clock while loading the cookie session (constructor) and in `auth.getClaims()` (expiry check). With `cacheComponents: true` that read happened during the prerender of `AppLayout`, `/login` and every owner page (`requireOwner()` builds the client before verifying), so Next raised `blocking-prerender-current-time`; `instant = false` does not clear it (per Next docs). Fix: `await connection()` from `next/server` at the top of `createClient()` (`lib/supabase/server.ts`) and of `getVerifiedUserId()` (auth always request-time, never in a static shell or `use cache`); `relativeAge(iso, now)` and new `isHeartbeatStale(startedAt, now)` take an explicit `now`; pages take one request-bound clock read via `requestNow()` (`lib/request-time.ts`). `cacheComponents` unchanged; owner checks, RLS and submission safeguards unchanged. Verification: pre-fix dev log shows the error for `/login` and `/dashboard` (AppLayout); post-fix dev log shows zero `unstable value` errors on `/login`, `/dashboard`, `/jobs`, `/jobs/[id]`, `/settings/sources` (anonymous, fake-cookie, and proxy-bypassed AppLayout path); tsc 0, eslint 0, vitest 30/30, `next build` exit 0; partial-prerender shells contain no page text. Signed-in render of real data still needs the owner's Mac browser UAT.

## Live ingestion status (checked 2026-10-26 00:12–00:19 SGT)
- Owner reported the one-time live read-only run complete. **No live-run entry exists in `checklists/evidence/p2_hosted_20261026.md`** (last entry: the 00:06 probe; file unchanged since 00:06). The script tests ran on macOS at 00:11:49 SGT; no live result could be verified. P2-03 remains **PENDING evidence**; no live counts are recorded here.
- Hardening after this check: a Ctrl-C now records the interruption in the evidence file (exit 130) instead of exiting silently; `--phase diagnose` (read-only) now reports every source's enabled state and last status, jobs per provider with description counts, the five latest scan runs, unfinished work items, and checks that no live source is enabled. Script tests: 27 passed.

## Interrupted live scan — root cause, fixes, recovery status (2026-10-26)
- Evidence (`checklists/evidence/p2_hosted_20261026.md`, live entry 00:12:04 SGT): worker drain `TimeoutExpired … after 900 seconds`; `subprocess.run` SIGKILLed the worker (~00:27 SGT); the scan held one transaction, so nothing was committed (all four sources `last_status=never`, 0 live jobs); live sources disabled by the finally (`disabled=4 still_enabled=0`). Work item `051cd0d1-85b5-4b9c-ab2e-c96a373ed9b4` left `leased` (attempts 1, lease expired 00:22:19 SGT — while the worker was still alive) and run `84cb9eef-5e8d-4ab6-a58f-d7c8c82f9bba` left `running`.
- Why > 900 s (inferred, strongly supported; worker output was lost with the kill): fixture scans of 12 rows with no network took 11.6–12.7 s (~1 s per row: ~3 round trips per row to the ap-southeast-2 pooler); the live scan had ~2,300 Greenhouse listings plus Palantir → ~38 min of writes alone.
- Defects found and fixed: per-row round trips (now batched `executemany` per 500 rows, per-row fallback on a unique race); single transaction (now commit + progress record per source); lease renewal only between sources (now a background heartbeat on its own connection every 60 s, hard per-scan deadline 2,400 s → run `failed` DEADLINE, item `dead`); expired lease could be double-processed (now per-owner session advisory lock + fenced complete/fail); retry reused the stale run key and would have marked the item `succeeded` (now per-attempt run keys `run:<item>:a<n>`, earlier unfinished runs closed as `failed`); SIGTERM/Ctrl-C now record INTERRUPTED (run failed, item dead, no implicit retry), shutdown is a BaseException so adapter error isolation cannot swallow it; `--once scan` now goes through the queue (lock, lease, heartbeat, fencing, attempt tracking); worker output redacted at the source (crash/SIGKILL cannot leave credentials in a log); validator streams the worker log, SIGTERM then SIGKILL after 60 s, timeout 2,700 s, refuses to drain while another item is claimable, recovery prefix must be 8–36 hex (no LIKE wildcards).
- Tests: agent sandbox 178 passed + 1 DNS-only; macOS **179 passed** (`checklists/evidence/p2_local_pytest_recovery.txt`). Mutation checks: disabling per-attempt run keys, per-source durability, no-retry-on-interrupt, scan lock, heartbeat, item-scoped claim or source redaction each fails the new tests.
- Read-only investigation (09:46:05) and recovery dry run with the exact UUID (10:03:21): all preconditions PASS (item `scan_manual`, `leased`, lease expired 34,866 s; 0 worker sessions; scan lock free; no live source enabled); plan = item `leased→dead`, run `running→failed` (INTERRUPTED), 2 audit events; nothing deleted.
- **Recovery executed with owner approval** for exactly work item `051cd0d1-85b5-4b9c-ab2e-c96a373ed9b4` and agent run `84cb9eef-5e8d-4ab6-a58f-d7c8c82f9bba` (10:24:30 SGT, 22/22): preconditions re-checked immediately before execution (lease expired 36,135 s; 0 worker sessions; scan lock free; no live source enabled; unfinished runs = exactly the approved run); post-checks: item `dead`, no unfinished run remains, item not claimable. Read-only investigation (10:24:47, 17/17): 0 unfinished work items; all four live sources `enabled=False`, `last_status=never`; jobs = 12 synthetic (fixture) only; 0 worker sessions; scan lock free; applications, application_packages, approvals = 0; no execute_application items. Executed with the script version before the `--expect-run` binding (commit `49668f3`); the executed run set matched the approval exactly. Pending: owner-run `--phase investigate --work-item <uuid>` to display the final item/run values and the two audit events.
- P2 decision: **NO-GO** — pending a new owner-approved one-time live run, the Next.js `Date.now()` fix and signed-in screenshots (benchmark: see below).

## Hosted synthetic write benchmark (owner-approved, 2026-10-26 10:32:57 SGT; 33 passed, 0 failed)
Evidence: `checklists/evidence/p2_hosted_20261026.md` (phase=bench) and redacted worker logs `checklists/evidence/p2_worker_bench-20261026T023257Z-{1,2}.txt`. No network; source `fixture:synthetic-bench` (2,400 generated rows, "Example Benchmark Co", `example.invalid` URLs); the always-on `fixture:synthetic-board` (12 rows) was scanned in the same runs.

| Run | Work item / run | Status | Bench rows | Bench discover | Bench write | Throughput | Run wall |
|---|---|---|---|---|---|---|---|
| 1 insert | `8526ae36…` / `98932444…` | succeeded / success (attempt 1) | inserted 2,400 | 0.24 s | 7.10 s | ~338 rows/s | 15.4 s |
| 2 rescan | `394fd42e…` / `3d356107…` | succeeded / success (attempt 1) | updated 2,400, inserted 0 | 0.18 s | 6.57 s | ~365 rows/s | 15.9 s |

- Integrity: bench source holds exactly 2,400 rows; 0 duplicate `(source_id, external_job_id)`; 0 duplicate `canonical_key`; applications / application_packages / approvals = 0; no execute_application items.
- Per-source fixed overhead ≈ 3 s (the 12-row source took 2.9–3.2 s to write; ~8 statements per source over the Sydney pooler).
- Projection for the live scan: ~2,500 rows × ~3.0 ms/row ≈ 7 s of row writes + ~4 sources × ~3 s overhead ≈ 20 s total writes (previously ~1 s/row ≈ 2,500 s; ~120× faster), plus ~3–5 min of rate-limited fetching (≈150 Greenhouse detail requests at 1 req/s, 3 listings, 3 oversize refusals, Lever pages) → roughly 4–6 min per run, against WORKER_SCAN_MAX_SECONDS 2,400 s and validator timeout 2,700 s (headroom > 30 min).
- Gaps in that run's checks (script version `f04fc21`): the benchmark source's disabled state, absence of unfinished items/runs/sessions, and run status `success` were not asserted by the bench phase itself (the runs did report `success`; the source-disable ran in a finally). These checks are now built in (commit after `f04fc21`) and should be confirmed for this run with the read-only `--phase diagnose`.
- Data quality: benchmark rows are provider `fixture` (UI "synthetic" badge), employer "Example Benchmark Co", `example.invalid` URLs, limitation "synthetic benchmark record". Scans now write `raw_metadata.synthetic=true` for **fixture** records only (rows written before that change rely on provider `fixture`). Manually added jobs are **not** treated as synthetic.
- **P3 entry requirement (owner decision 2026-10-26):** AI matching must exclude synthetic fixtures (source provider or `raw_metadata.provider` = `fixture`, or `raw_metadata.synthetic` true). Manual jobs must not be auto-classified as synthetic; they are matched only after a future, controlled owner-verification workflow marks them verified (until that exists, unverified manual records are not evaluated). Note: the web UI currently badges `manual` as "synthetic" (`apps/web/src/lib/db/jobs.ts`); align it with this rule when the manual workflow is built (no manual jobs exist today).

## Benchmark-row cleanup procedure (implemented; NOT executed — requires separate owner approval)
- Command (dry run by default): `agents/.venv/bin/python scripts/p2_hosted_validate.py --phase cleanup-bench`; execute only with `--i-approve-cleanup`.
- Scope: `public.jobs` rows of the `fixture:synthetic-bench` source with employer `Example Benchmark Co`, `external_job_id like 'bench-%'` and provider `fixture` — must be exactly 2,400.
- Preconditions (all must pass, re-checked at execution): benchmark source disabled; exactly 2,400 rows in scope and no other rows on that source; **no rows in `job_evaluations`, `resume_versions`, `application_packages`, `applications` or `approvals` reference those jobs** (applications and job_evaluations would otherwise be cascade-deleted; the others would block); no queued/leased work items; no running agent run; no worker session; scan lock free; no live source enabled.
- Execution: one transaction; delete the scoped rows, roll back unless exactly 2,400 were deleted; append one `benchmark_rows_deleted` audit event; keep the disabled benchmark source row, the 12 `synthetic-board` rows, all other jobs, work items, agent runs and audit history. Post-checks: scope empty, other jobs unchanged, source row kept.
- Tests (local harness): dry run changes nothing; exact deletion with audit; refusal on count mismatch, on a referencing `job_evaluations` row, and while the source is enabled.

## Post-benchmark pre-flight (owner-run, 2026-10-26 10:55 SGT; diagnose 12/12, investigate 17/17)
- `fixture:synthetic-bench` enabled=False; `greenhouse:{anthropic,databricks,stripe}` and `lever:palantir` enabled=False, last_status=never; no live source enabled.
- Work items: 6 succeeded, 1 dead (`051cd0d1…`, the recovered interrupted scan); claimable now 0; investigate: unfinished work items 0. (Diagnose labels non-succeeded items "unfinished"; `dead` is terminal — label to be corrected.)
- Agent runs (7): 6 success, 1 failed (`84cb9eef…`, finished 10:24:35 SGT by the approved recovery); none running.
- Worker database sessions 0; per-owner scan lock free.
- Jobs: 2,412, all provider `fixture` (2,400 benchmark + 12 synthetic-board), all with descriptions; applications, application_packages, approvals = 0; no execute_application items.
- Safeguards on disk unchanged: SUBMISSION_MODE=disabled, WORKER_MODE=dry_run, ENABLE_REAL_JOB_FETCH=false, MODEL_CALLS_ENABLED=false, DAILY_APPLICATION_LIMIT=0.
- Pre-flight result: **PASS** — database safe for the second one-time live read-only scan, subject to a macOS test run of the current code and explicit owner approval.

## Second one-time live read-only scan — execution brief (NOT executed; requires explicit owner approval)
- Pre-flight (read-only, required first): `--phase diagnose` must show: `fixture:synthetic-bench enabled=False`; all four live sources `enabled=False`; 0 unfinished/claimable work items; no `running` agent run; no live source enabled. (`--phase investigate` adds worker sessions, scan lock and application counts.)
- Scope: Greenhouse `databricks`, `stripe`, `anthropic` (listing fallback + ≤ 50 description requests per board per run) and Lever `palantir` (us region, pages of 100, ≤ 20 pages). The local `fixture:synthetic-board` (12 rows, no network) is scanned in the same run; the disabled benchmark source is not.
- Requests: public GET only, allowlisted hosts `boards-api.greenhouse.io` and `api.lever.co`, ≤ 176 requests (3 × (1 full-board refusal ≈ 5 MB + 1 listing + ≤ 50 details) + ≤ 20 Lever pages), 1 request/s per host, bounded retries.
- Expected duration ≈ 4–6 min (writes ≈ 20 s per the benchmark); hard limits: worker scan deadline 2,400 s (recorded as DEADLINE), validator SIGTERM at 2,700 s then SIGKILL after 60 s.
- Writes: ≈ 2,300 Greenhouse listings + Palantir postings to the dev database, labelled by provider; descriptions for prioritised titles; Greenhouse boards will likely report `partial` (detail limit reached) — recorded truthfully with reasons.
- Guards: refuses unless exactly the four boards (+ local fixture) are enabled and no other work item is claimable; real fetching enabled only in the one worker process; per-owner scan lock, lease heartbeat, per-attempt run, per-source commits; live sources disabled afterwards in a finally (on a fresh connection), including on failure; worker log streamed and redacted at source.
- Acceptance: work item `succeeded`; run `success` or `partial` with per-source reasons; per-source postings / Singapore / internship-classified / description available–missing reported; 0 duplicates; 12 fixture rows intact; 0 applications/packages/approvals/execute items; live sources disabled; no unfinished items or runs.
- Stop conditions: any guard refusal, worker non-zero exit, SIGTERM/SIGKILL, run `failed`, duplicates, or live sources not disabled → stop and report; no retry without a new approval.
- Command (only after approval): `agents/.venv/bin/python scripts/p2_hosted_validate.py --phase live --i-approve-live-read-only-fetch`; then `--phase diagnose` and `--phase investigate`.
- Next.js `Date.now()` blocking-route issue: fixed in code 2026-10-26, signed-in owner UAT pending (see "Open item tracked separately").

## Second one-time live read-only scan — RESULT (owner-approved, 2026-10-26 11:00:46 SGT)
Evidence: `checklists/evidence/p2_hosted_20261026.md` (phase=live 11:00:46; diagnose 11:04:36, 12/12; investigate 11:04:43, 17/17), redacted worker log `checklists/evidence/p2_worker_live-20261026T030046Z.txt`, pre-run macOS tests `checklists/evidence/p2_local_pytest_prelive.txt` (196 passed).

| Source | Status | Persisted (inserted) | Singapore (explicit location) | Internship-classified | Full JD | Listing-only | Discover | DB write |
|---|---|---|---|---|---|---|---|---|
| greenhouse:databricks | partial | 896 | 31 | 13 | 50 | 846 (limit_reached 99, not_fetched 747) | 52.0 s | 4.7 s |
| greenhouse:stripe | partial | 720 | 52 | 14 | 50 | 670 (limit_reached 57, not_fetched 613) | 51.8 s | 3.9 s |
| greenhouse:anthropic | partial | 682 | 11 | 0 | 50 | 632 (limit_reached 81, not_fetched 551) | 51.6 s | 4.3 s |
| lever:palantir | ok | 309 | 4 | 48 (259 non_internship, 2 unknown) | 309 | 0 | 9.6 s | 3.2 s |
| **Total** | 1 ok / 3 partial | **2,607** | **98** | **75** | **459** | **2,148** | | 16.1 s |

- Partial reason (each Greenhouse board): full board with descriptions exceeds the 5 MB cap → listing fallback; detail requests 50/50; prioritised titles beyond the per-run limit recorded `limit_reached`; non-prioritised titles `not_fetched` (listing-only, by policy). Palantir: all descriptions included in the paginated listing.
- Counts: inserted 2,607 live + updated 12 (synthetic board); 0 duplicate `(source_id, external_job_id)`, 0 duplicate `canonical_key`. Stripe listed 720 (probe 00:06 saw 719 — the board changed).
- Execution: work item `73e53e9c-c2dd-4428-95d4-dffc77455d9f` claimed attempt 1 → `succeeded`; run `6ff830fd-0ca6-45df-9faf-1beaccda0ed3` → `partial` (truthful); run wall time 194.2 s; worker exited on its own, code 0; live DB writes 16.1 s (+2.9 s synthetic board); fetching ≈ 165 s.
- Versus benchmark-based estimates (estimates, not measurements): estimated ≈ 20 s of writes and ≈ 4–6 min per run; measured 16.1 s of live writes and 3 min 14 s.
- After the run: all four live sources `enabled=False` (`disabled=4 still_enabled=0`); 0 unfinished/claimable work items; no running run; 0 worker sessions; scan lock free; jobs = 2,412 fixture + 2,298 Greenhouse + 309 Lever.
- Safety: applications, application_packages, approvals = 0; no execute_application items; no CV delivery or employer communication (GET-only client; no submission code path); safeguards on disk unchanged.
- One FAIL in that run was a stale check in the validator, not a data problem: "fixture jobs still 12" counted all fixture-source rows (12 board + 2,400 benchmark = 2,412). Replaced by per-source checks (`fixture_integrity_checks`: synthetic-board = 12, every fixture-source row labelled `fixture`) with a regression test.
- Observations: Anthropic titles carry no explicit internship marker (0 classified); Greenhouse internship type is title-only, Lever also uses the commitment field; Singapore counts use explicit location text only (location-unknown postings are not counted as Singapore). Descriptions for `limit_reached` titles backfill on later runs (unchanged descriptions are not re-fetched).
- **P2-03 (live read-only smoke on owner-approved boards): PASS.** P2 overall: **NO-GO** pending benchmark-row cleanup (owner-approved), the Next.js `Date.now()` fix, and signed-in `/jobs` and `/jobs/[id]` screenshots.

## 2026-10-26 — Next.js request boundary fix and read-only data breakdown
- Frontend fix committed locally (not pushed); details under "Open item tracked separately".
- New validator phase `--phase breakdown` (read-only: runs in a `READ ONLY` transaction, SELECT-only queries checked at runtime): real vs synthetic vs manual, per-source counts, Singapore ∩ internship intersection, Singapore postings with a JD, missing-JD listings by recorded `jd_status`/`fetch_mode`. Discovery facts only; no eligibility or fit inference (P3). Local DB tests: `agents/tests/db/test_breakdown_phase.py` (3 passed).
- P2 decision unchanged: **NO-GO** pending owner signed-in UAT of `/login`, `/dashboard`, `/jobs`, `/jobs/[id]`, `/settings/sources`, the breakdown run, and the approval-gated benchmark cleanup.

## 2026-10-26 — breakdown result, synthetic-flag mismatch root cause, cleanup readiness
- Owner ran `--phase breakdown` (12:06 SGT): real (public ATS) 2,607; synthetic 2,412 (bench 2,400 + board 12); real Singapore 98 (14 with JD); real internship-classified 75; **real Singapore ∩ internship = 4, all with JD** (Palantir 1, Stripe 3). 13 passed, 1 failed: synthetic-flag mismatches = 2,400.
- Root cause (confirmed from evidence + git): `raw_metadata.synthetic` was introduced in commit `85b728c` (10:35 SGT), the same commit that recorded the benchmark run of 10:32–10:33 SGT and first added the bench check "rows flagged synthetic" — that check is absent from the 10:32 bench evidence (33/33). The 2,400 bench rows were therefore written without the key and never rewritten (bench source disabled since). The 12 board rows were rewritten with the flag by the live scan at 11:01 SGT (updated=12); live rows were written then with `synthetic=false`. Mismatches are confined to `fixture:synthetic-bench`. Not a classification bug: every bench row is still identified as synthetic by its fixture source.
- Resolution chosen by the owner: approval-gated benchmark cleanup (no backfill). `cleanup-bench` dry run (12:10 SGT, 25/25): scope = 2,400 rows on the disabled bench source, 0 out-of-scope rows, 0 referencing job_evaluations / resume_versions / application_packages / applications / approvals, keeps 2,619 other jobs.
- Hardened before execution (tests: `test_cleanup_flag_mismatch.py` 6 passed, `test_breakdown_phase.py` 3 passed, agents suite 193 passed + 5 environment-only failures in the partial cloud copy): FK coverage read from the catalogue; precondition that every flag mismatch lies inside the cleanup scope; keep-set fingerprint (non-bench jobs, per-source counts, job_sources incl. config, work_items, agent_runs, existing audit rows) compared inside the delete transaction (rollback on any change) and again after commit; breakdown gains mismatch detail, the 12-row fixture checks, `--expect-real`, `--post-cleanup`.
- Status: cleanup **NOT executed** — awaiting separate owner approval. Acceptance after cleanup: `--phase breakdown --expect-real 2607 --post-cleanup` with 0 failures.
- P3 planning flag (discovery coverage, not eligibility): the four current boards yielded only 4 internship-classified Singapore postings. The 98 Singapore postings and 75 internship-classified postings are discovery counts, not 98 or 75 eligible opportunities; most real rows lack a JD (1,911 `not_fetched`, 237 `limit_reached`, listing fallback) and 2,273 have `internship_type=unknown`. Broader Singapore-relevant sources are needed before P3 conclusions about volume.

## P2 closure review (2026-10-26) — *historical; PENDING items below were later resolved, see "P2 Final GO"*

### Live discovery (one-time, owner-approved, 11:00–11:04 SGT) — P2-03 PASS
- Boards: greenhouse databricks 896 listed / anthropic 682 / stripe 720 (all `partial`: full board with descriptions exceeds the 5 MB cap → bounded listing fallback, 50 detail requests per board) and lever palantir 309 (`ok`, descriptions inline). 2,607 real postings inserted, 12 fixture rows updated; live sources disabled again afterwards (4/4).
- JD coverage (real): 459 with JD; 1,911 `not_fetched`, 237 `limit_reached` (listing fallback). internship_type: 75 internship, 259 non_internship, 2,273 unknown.
- Singapore (explicit `location_signal`): 98 real postings, 14 with JD. **Real Singapore ∩ internship-classified: 4, all with JD** (Palantir "Software Engineer, Internship"; Stripe "Financial Data Analyst Intern, Technical Operations", "Integration Reliability Engineer Intern, Technical Operations", "Software Engineer, Intern"). Discovery facts only — not eligibility or fit (P3).

### Worker recovery and hosted benchmark
- Interrupted first live scan (SIGKILL at 900 s) recovered with owner approval for exactly work item `051cd0d1…` / run `84cb9eef…`; reliability fixes (batched upserts, heartbeat lease, deadline, advisory lock, fenced completion, per-attempt run keys, redaction) recorded above.
- Hosted benchmark: 2,400 synthetic rows inserted in 7.1 s (~338 rows/s), rescan 2,400 updated / 0 inserted (~365 rows/s), 0 duplicates, 33/33.

### Data-quality gate — PASS (evidence `checklists/evidence/p2_hosted_20261026.md`)
- Pre-condition: macOS `pytest agents/tests` 206 tests, all passed, 0 skipped (`p2_local_pytest_precleanup.txt`; the captured file ends at `[100%]` without pytest's summary line).
- Fresh dry run 12:27:56 SGT: 27/27, including catalogue FK coverage (5 tables), 0 references, all 2,400 mismatches inside scope, keep-set fingerprints.
- Approved cleanup executed 12:28:14 SGT: **37/37** — exactly 2,400 benchmark rows deleted in one transaction; keep-set (2,619 other jobs, per-source counts, 6 sources incl. config, 8 work items, 9 agent runs, 37 prior audit rows) unchanged in-transaction and after commit; one `benchmark_rows_deleted` audit event; mismatches after = 0.
- Breakdown 12:28:36 SGT `--expect-real 2607 --post-cleanup`: **20/20** — real 2,607; synthetic 12 (= the original board); mismatches 0; benchmark source kept, disabled, 0 rows; audit event present.
- Later re-run of the chain (12:30–12:31 SGT): the dry run correctly REFUSED (rows in scope = 0, expected 2,400) and nothing executed; breakdown again 20/20.
- Not yet in the post-cleanup evidence: explicit counts applications / application_packages / approvals / submission_receipts / job_evaluations / resume_versions = 0 and "no live source enabled". Last explicit evidence: 0 at 11:04 SGT (live phase); since then only the cleanup ran, and its keep-set shows work items/runs unchanged. The breakdown now asserts these counts — **PENDING one read-only re-run** (`--phase breakdown --expect-real 2607 --post-cleanup`).

### Signed-in UI acceptance (owner, macOS, `npm run dev`; screenshots `docs/p2_*.png`)
| Check | Result | Evidence / note |
|---|---|---|
| `/dashboard` renders signed in, no Blocking Route | PASS | `docs/p2_dashboard.png`; DB owner configured; submission disabled; latest run partial 2,607/12 |
| `/jobs` list, provenance, type, status, JD availability | PASS | `docs/p2_jobs.png`; sources panel labels synthetic vs live and disabled |
| `/jobs/[id]` real job detail | PASS | `docs/p2_job_detail_real.png` (Databricks, greenhouse provenance, https original link, ext id, canonical key, JD hash, verbatim JD, P3/P4 "Not built yet") |
| `/settings` | PASS | `docs/p2_settings.png`; names only; worker secrets absent from web env |
| `/settings/sources` | PASS | `docs/p2_settings_sources.png`; 4 live sources disabled; board enabled; bench disabled |
| `/jobs/[id]` synthetic fixture detail | **PENDING** | needs "synthetic fixture — not a real posting" badge screenshot |
| Anonymous access blocked (real Supabase, browser) | **PENDING** | agent-verified only with placeholder env (`next dev`, 307 → /login, `/api/jobs` 401) |
| No hydration / console errors | **PENDING** | screenshots show the Next dev indicator without an issue badge; console not captured |
| Filters interaction | NOT VERIFIED (non-blocking) | controls render; no interaction evidence |
| `/login` page | NOT CAPTURED (non-blocking) | sign-in succeeded, so the flow works |

### Observations from the screenshots (no code changed in this review)
- Dashboard copy is stale: "The worker only records heartbeats in P1. Discovery runs arrive in P2."
- Heartbeat 25/10/2026 11:59 SGT shown `alive` (36 h threshold): the badge means "a heartbeat within 36 h", not that a worker is running now. Date format differs from the rest of the UI (`toLocaleString` vs `sgt()`).
- `fixture:synthetic-bench` still offers **Enable**; enabling it and scanning would regenerate 2,400 synthetic rows. Keep it disabled (P3 excludes synthetic rows regardless).
- Web UI still labels `manual` as synthetic (`apps/web/src/lib/db/jobs.ts`), unlike the worker (fixture only). No manual rows exist; align when the manual workflow is built.
- Jobs list shows at most 50 rows (`Jobs (50+)`); queue line shows one historical `dead` item (the recovered interrupted scan).
- No secret values, emails or credentials visible; PNG metadata stripped before adding to `docs/`.

### Final automated checks (2026-10-26, unchanged web code since `9bb6466`)
- Web: `tsc` 0, `eslint` 0 (in place on the Mac tree); `vitest` 30/30 and `next build` exit 0 (Linux copy without `.env*`).
- Validator DB tests (local Postgres): breakdown, cleanup and bench suites 21 passed.

### Remaining risks and limitations
- Discovery coverage: four boards → 4 real Singapore internship-classified postings; most rows lack a JD or a type. Not a pool of eligible opportunities; broader Singapore-relevant sources needed (P3 planning input, not a P2 defect).
- Greenhouse boards exceed the response cap; descriptions are bounded to 50 per board per scan.
- Single owner, dev database; no deployment; branch not pushed since the earlier owner-approved push.

### Decision
- **P2: NO-GO (pending)** until: (1) synthetic job detail screenshot PASS; (2) browser check that an anonymous window is redirected from `/dashboard`, `/jobs`, `/jobs/<id>`, `/settings/sources` and that the console/terminal show no hydration or Blocking Route errors; (3) read-only breakdown re-run passes with the new safety counts. All other mandatory exit criteria are verified. P3 not started.

## P2 final acceptance (2026-10-26)

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1 | Synthetic job detail identifies the posting as a synthetic fixture | **PASS — owner-attested** (manual UAT on the owner's Mac, 2026-10-26; no screenshot) | Screenshot not received by the agent (none attached, none in `docs/`). Expected file `docs/p2_job_detail_synthetic.png` showing "synthetic fixture — not a real posting". |
| 2 | Anonymous visitors redirected to `/login` from `/dashboard`, `/jobs`, `/jobs/<id>`, `/settings/sources` without data | **PASS — owner-attested** (manual UAT on the owner's Mac, 2026-10-26; no screenshot) | Owner browser check reported; no screenshot/notes received. Agent check (placeholder env, `next dev`): all four 307 → `/login`, `/api/jobs` 401 JSON. |
| 3 | Dashboard and Jobs render without Blocking Route, hydration or runtime errors | **PASS — owner-attested** (manual UAT on the owner's Mac, 2026-10-26; no screenshot) | Earlier screenshots show the Next dev indicator with no issue badge; console capture not received. |
| 4 | Post-cleanup breakdown | **PASS** | `--phase breakdown --expect-real 2607 --post-cleanup`, 12:53:31 SGT, **27/27**: real 2,607; synthetic 12 (original board); benchmark source kept, disabled, 0 rows; mismatches 0; read-only transaction. |
| 5 | No applications, CV submissions or employer communications | **PASS** | Same run: applications 0, application_packages 0, approvals 0, execute_application work items 0, job_evaluations 0, resume_versions 0 (no `submission_receipts` table exists). No outbound channel exists in P2: worker is GET-only with an egress allowlist (Greenhouse/Lever/Anthropic API hosts), Gmail ingestion and model calls disabled, `SUBMISSION_MODE=disabled`, `DAILY_APPLICATION_LIMIT=0` (connect checks, every run). |
| 6 | All four live sources disabled | **PASS** | Same run: enabled live sources 0; `docs/p2_settings_sources.png`. |

- Pre-push audit of the 17 local commits ahead of `origin/p2/job-scout` (48 files): no `.env` files tracked (only `.env.example`, empty values); `apps/web/.env.local` and `agents/.env` git-ignored; no untracked files; no real keys, DSNs, project refs or full owner id. Only fake test values (`FAKE_DSN`, `FAKE_KEY` in redaction tests) and `@example.test` addresses. Low-risk note: three evidence files contain the local macOS username in file paths (`/Users/<user>/…`).
- Outstanding limitations (unchanged): discovery coverage (4 real Singapore internship-classified postings from four boards; most rows lack a JD or a type); Greenhouse response cap → 50 descriptions per board per scan; stale dashboard copy and heartbeat-badge semantics; benchmark source still offers Enable (keep disabled); web UI labels `manual` as synthetic.
- **Decision: P2 Final GO recommended**, conditional on adding the owner's screenshots for criteria 1–3 to `docs/` (or the owner explicitly accepting their attestation in place of screenshots). Push of `p2/job-scout` and P3 start await the owner's final approval.

## P2 closure (owner decision record, 2026-10-26)

**Accepted by the owner (verified):** backend and worker reliability, one-time live discovery (P2-03 PASS), hosted write performance, benchmark cleanup (37/37) and post-cleanup data integrity (breakdown 27/27: real 2,607, synthetic 12, benchmark 0, mismatches 0, applications/packages/approvals/evaluations/CV versions 0, live sources enabled 0).

**UI acceptance — evidence class is recorded per check:**
| Check | Status | Evidence class |
|---|---|---|
| `/dashboard` signed in | PASS | screenshot-backed (`docs/p2_dashboard.png`) |
| `/jobs` list | PASS | screenshot-backed (`docs/p2_jobs.png`) |
| `/jobs/[id]` real job detail | PASS | screenshot-backed (`docs/p2_job_detail_real.png`) |
| `/settings` | PASS | screenshot-backed (`docs/p2_settings.png`) |
| `/settings/sources` | PASS | screenshot-backed (`docs/p2_settings_sources.png`) |
| `/jobs/[id]` synthetic fixture detail | PASS | owner-attested (manual UAT, no screenshot) |
| Anonymous redirect to `/login` (4 private pages) | PASS | owner-attested (manual UAT, no screenshot); agent's placeholder-env check is supporting evidence only |
| No Blocking Route / hydration / runtime errors | PASS | owner-attested (manual UAT, no screenshot) |

**Recommendation (superseded by "P2 Final GO" below): P2 Final NO-GO until the three PENDING checks are explicitly confirmed by the owner.** On explicit confirmation, record each as *owner-attested* (or *screenshot-backed* if files are added to `docs/`) and the recommendation becomes **P2 Final GO**. No other blocking item remains.

**Non-blocking limitations carried forward:**
- Discovery coverage: four boards → 4 real Singapore internship-classified postings; 98 Singapore and 75 internship-classified postings are discovery counts, not eligible opportunities; 2,273 real rows have `internship_type=unknown`, 2,148 lack a JD.
- Greenhouse boards exceed the 5 MB cap → listing fallback, ≤50 descriptions per board per scan.
- Dashboard copy is stale ("Discovery runs arrive in P2"); heartbeat `alive` means "heartbeat within 36 h", and its date format differs.
- `fixture:synthetic-bench` remains (disabled, 0 rows) and still offers Enable — keep disabled.
- Web UI labels `manual` as synthetic; the worker does not. No manual rows exist; align with the controlled manual workflow.
- Jobs list capped at 50 rows; filters render but were not interaction-tested.
- Older commits (already pushed and the local ones) contain the local macOS username in three evidence paths; current files are masked (`/Users/<user>`) and the validator now masks the home directory at the source. History is not rewritten.

**Backup:** the owner pushed `p2/job-scout` up to `f3a445e` at 12:56 SGT (ordinary push; `origin/p2/job-scout` = `f3a445e`). The closure commits after it are prepared for the next ordinary push, not executed; no force-push, no merge, `main` untouched. P3 not started.

## P2 Final GO (2026-10-26)

- **Decision: P2 FINAL GO** — owner confirmation of the three remaining browser checks received ("PASS — manually tested on my Mac"), recorded as **owner-attested**, distinct from the five **screenshot-backed** UI checks. No criterion failed.
- Verified results preserved: real (public ATS) jobs **2,607**; synthetic fixture jobs **12** (original board); benchmark rows **0** (source kept, disabled); synthetic-flag mismatches **0**; post-cleanup breakdown **27/27**; applications, application packages, approvals, execute_application items, job evaluations and CV versions **0**; live sources enabled **0**; `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0`, `ENABLE_REAL_JOB_FETCH=false`.
- Known limitations carried into P3 (non-blocking for P2): discovery coverage from four boards yields **4** real Singapore internship-classified postings; 98 Singapore and 75 internship-classified postings are discovery counts, not eligible opportunities; **2,148** real postings lack a JD (1,911 `not_fetched`, 237 `limit_reached`, Greenhouse 5 MB cap → ≤50 descriptions per board per scan); 2,273 real postings have `internship_type=unknown`. Other non-blocking items are listed under "P2 closure (owner decision record)".
- Next phase: P3 not started; it requires the owner's separate authorization. Push of `p2/job-scout` awaits owner approval.

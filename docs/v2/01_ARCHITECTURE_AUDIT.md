# InternPilot AI 2.0 — Architecture audit (Stage 0)

Date: 18 Nov 2026. Branch audited: `p3/eligibility-scoring` at `5e93a44`. Work branch: `p4/internpilot-2.0`.
Nothing was deleted, reset, pushed, deployed or applied to the hosted database during this audit.

## 1. How this audit was done

| Evidence | What it covers | Date |
|---|---|---|
| Git bundle of the Mac repository, cloned in an isolated workspace | Every tracked file and all history at `5e93a44` | 18 Nov 2026 |
| Test runs in that workspace: Python 3.13.17, PostgreSQL 16.15, Node 22.23.4 | Runtime behaviour of the worker suite, the local database harness and the web checks | 18 Nov 2026 |
| Read-only listing of the Mac: branch, status, names in `private/` and Downloads | Handoff files, private packages, deployment markers | 18 Nov 2026 |
| Phase gates, checklists and evidence files in the repository | Hosted database state, macOS runs, browser UAT | recorded 25 Oct – 1 Nov 2026, **not re-verified** |

Statements below marked **verified** were observed on 18 Nov 2026. Statements marked **recorded** come from the
repository's own documents and were not re-checked: the hosted database was not queried and no browser session was used.

## 2. Repository

- 336 tracked files, 127 commits on the audited branch. Branches: `main`, `p1/foundation-profile`, `p2/job-scout`,
  `p3/eligibility-scoring`. `main` is 2 commits ahead of and 2 behind `origin/main`; the audited branch has no upstream.
  Nothing from P3 has been pushed. (verified)
- Layout: `apps/web` (Next.js 16, 81 files), `agents/` (Python worker, 80 files), `packages/contracts`, `contracts/`,
  `supabase/migrations` 001–006, `db/proposals`, `scripts/` (12), `checklists/` (27 documents, 65 evidence files),
  `docs/` (25), `prompts/` P0–P7. (verified)
- Deployment configuration: `agents/Dockerfile` only. No Vercel, Railway, Fly, Render, Netlify or CI configuration, and
  no `.vercel` folder on the Mac. No evidence of a deployed web app or an always-on worker. (verified)
- Phases: P0–P3 have phase gates with evidence. P4 (CV tailoring), P5 (approval dashboard), P6 (execution adapters) and
  P7 (deployment) had prompts only; no code. (verified)

## 3. Test results at `5e93a44` (verified, 18 Nov 2026)

| Check | Command | Result |
|---|---|---|
| Worker tests | `cd agents && python -m pytest` | 503 collected: 502 passed, 1 failed |
| The one failure | `tests/test_config.py::test_network_guard_blocks_outbound` | Environment only: the sandbox has no DNS, so the lookup fails before the guard is reached. With the host name resolvable the file passes 8/8 |
| Local database harness | part of the suite | Throwaway PostgreSQL 16.15 cluster, migrations 001–006 apply, RLS and owner functions pass |
| Types | `mypy src` (strict) | clean, 27 files |
| Lint | `ruff check src` | clean. `ruff check .` reports style findings in tests and scripts under the newer default rules of ruff 0.17 (not in the source tree) |
| Web typecheck / lint / tests | `npm run typecheck`, `npm run lint`, `npm test` | clean / clean / 76 passed |
| Web build | `npm run build` | completes. The first run stops with a notice from the Next.js CLI that version 16.4.3 has a known security advisory and should be upgraded; a second run finishes. Not upgraded here |

The repository records 503 tests with no failures on macOS on 1 Nov 2026 (recorded).

## 4. Component inventory before 2.0

| Area | Status | Evidence |
|---|---|---|
| Authentication, single-owner guard, RLS | Implemented and tested locally; hosted checks recorded | `require-owner.ts`, migrations 001–002, `test_rls_isolation.py`, P1 gate |
| Private storage for uploaded documents, 60-second signed download | Implemented; hosted use recorded (1 document) | `api/profile/documents/[id]/download`, migration 004 |
| Job discovery: Greenhouse and Lever, read-only | Implemented and tested with fixtures; one real listing scan recorded (26 Oct, 2,607 rows) | `sources/`, `scan.py`, `net.py` (GET-only, allowlist, SSRF guard) |
| Durable queue, worker, daily scheduler | Implemented and tested; runs only when the owner starts the worker | `worker.py`, `scheduler.py`, `test_worker_queue.py` |
| Stale detection (3 missed scans) | Implemented. A posting is never marked closed by the scanner | `scan.py` |
| Candidate profile, evidence facts with trust and review trail | Implemented; hosted: 45 facts, mostly unreviewed (recorded) | migrations 004–006, Profile pages |
| Prior application history | Implemented; hosted: 46 rows from the October package (recorded) | migration 004, History pages |
| Eligibility engine (nine gates) and fit score | Implemented as a pure library with 203 tests; **never run against the hosted data** (`job_evaluations` 0 rows, recorded) | `eligibility/`, P3-B review |
| Fast-Track shortlist script (F1) | Built and locally validated; the hosted run was never authorised | `scripts/f1_shortlist.py` |
| CV tailoring, document QA | **Missing** (`resume_versions` table exists, 0 rows) | P4 prompt only |
| Review and approval dashboard | **Missing** (placeholders at `/review`, `/pipeline`) | P5 prompt only |
| Notifications | **Missing** (`notifications` table exists; no sender, no templates) | — |
| Application state tracking for discovered jobs | **Missing** (`applications` table exists, 0 rows, designed for a submitting agent) | — |
| Automatic submission | Refused in three places: worker start-up, queue function, worker dispatch | `config.py`, migration 002, `worker.py` |
| Deployment | **Missing** | P7 prompt only |

## 5. Gaps against the 2.0 brief

| Requirement | Finding at `5e93a44` |
|---|---|
| Mandatory-language exclusion | The posting-requirements gate (G9) looks only for phrases such as "fluent in" and by design never fails, so a mandatory-Mandarin posting could not be excluded |
| "Unknown is not eligible" | Held by the engine. But work authorisation needs documents the owner has not uploaded, so every job is needs-review and nothing could ever be tailored automatically. 2.0 needs a second, narrower question: may a CV be prepared? |
| Mandatory technical gaps | Skills were scored, not gated |
| Five-dimension relevance | The existing score has other dimensions (skills, track, experience, preferences, completeness) and needs hosted facts that are unreviewed |
| Job snapshots and change detection | Only the latest row is kept; no history; no "closed" |
| Schedule at 09:00 Asia/Singapore | The scheduler fires on the first tick of the UTC day (08:00 SGT) |
| User-confirmed submission without a receipt | `applied` needs a receipt or confirmation id. The history table accepts the owner's dated statement; discovered jobs have no equivalent |
| The 16 owner-reported submissions | Not in the hosted history (the 46 rows are the October package). Submission dates were never stated, and the database rightly needs a date |
| Languages and screening constraints on the profile | Not stored; availability dates are not saved on the hosted profile (recorded) |
| Handoff files of 16 Nov | Market report and tracker found in Downloads. `InternPilot_AI_Handoff_2026-11-16.md` and `InternPilot_AI_Seed_Data_2026-11-16.json` were not found; nothing was taken from them |

## 6. Decisions taken for 2.0

1. Build on the existing schema, queue, sources and owner guard. No parallel system and no rewrite.
2. Keep the P3-B engine unchanged and add a screening layer beside it that answers one question, "may a CV be prepared
   for this posting?", with deterministic checks. Work authorisation stays with the owner in both.
3. Keep all candidate data out of git. Tests use a fictional candidate and fictional employers.
4. New storage is additive (proposal 007); nothing existing is altered. It is not applied to the hosted database.
5. Email exists as templates, an outbox and a dry-run sender. There is no live sender in the code.

## 7. Observations outside the brief

- The Next.js CLI reports a security advisory for the pinned version (see section 3). Upgrading is a dependency change
  for the owner to approve.
- Two test files written in earlier phases name a real employer in sample data. They were not changed on this branch.
- On the Mac, `private/` contains a folder named `Singapore_Internship_Group_C_Phase1_4_CVs_20261118 2`. Its 16 files
  are byte-identical to the original folder. It was not created by this work and was left alone.

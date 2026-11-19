# 09 · Final pre-merge checks

> Followed by [10_SANITIZED_INTEGRATION_REPORT.md](10_SANITIZED_INTEGRATION_REPORT.md): the sanitized integration branch
> and one live-read rule (`WORKER_MODE=live_readonly` and `ENABLE_REAL_JOB_FETCH=true`) for every entry point.

18 Nov 2026 · branch `p4/internpilot-2.0` · follows [08_PRE_MERGE_REPORT.md](08_PRE_MERGE_REPORT.md). Sanitised: postings are V1–V8 as in 08.

Nothing was merged, migrated, deployed, scheduled or sent. No application status, CV, private document or hosted row was changed.

## 1. Owner confirmations recorded

| Item | Confirmation | Where it is used |
|---|---|---|
| Experience | 6+ years of relevant crypto/fintech experience (Sep 2020 – Nov 2026) | private screening profile, `experience_years = 6` (a floor) |
| Internship programme record | approved as an opportunity/programme record only | settles "role type: internship" for that programme's titles. It never marks a role as submitted, accepted or legally eligible |
| Relevance weights | approved provisionally for testing: evidence match 35, career alignment 25, industry advantage 15, skill readiness 15, seniority and scope 10 | `screening/relevance.py` `WEIGHTS` (previously 35/20/15/20/10). Eligibility gates do not depend on the score |

The per-family track weights inside career alignment (product 1.0 … sales 0.6) are a separate setting and stay provisional.

## 2. Correction A: experience range (V5)

**How the earlier V5 CV was made:** automatically, with no override. Every transition was recorded with actor `system`, no override field exists in any payload, and the daily run calls the CV builder without overrides. The policy reason was "score 95.2 at or above 80; eligibility and JD clear". At that time a range mismatch was only an open point, so eligibility stayed "clear".

**Rule now (R-EXPERIENCE):**

- If the record is above a stated maximum or below a stated minimum, the check raises **EXPERIENCE RANGE MISMATCH**. This is a blocking check: the role goes to NEEDS_CONFIRMATION and no CV is prepared automatically, whatever the score.
- It becomes an open point only when the employer's own words support another reading: "preferred", "ideally", "or equivalent", or a statement that more experienced candidates are welcome.
- An unrecorded experience cannot be compared, and the role also waits for the owner.
- The CV never shortens or hides experience.

| Check | Result |
|---|---|
| V5 screening | needs_confirmation; NEEDS_CONFIRMATION; score 95.4 kept for ranking but it changes nothing; no CV |
| Test | a high score cannot override an explicit experience requirement (synthetic posting, score ≥ 80 → NEEDS_CONFIRMATION, no automatic CV) |
| Database simulation (throwaway, rolled back) | V5's recorded reason starts with EXPERIENCE RANGE MISMATCH. The system cannot move it to SHORTLISTED (OWNER_REQUIRED). The owner can, but only with a written reason (REASON_REQUIRED without one). A later replay keeps the owner's decision |
| End-to-end re-run | 27 of 27 checks. Day 1 now makes no CV (V5 waits; the others have earlier records) and sends one dry-run digest that shows the mismatch |

The CV made in P4.1 stays unchanged in the owner's private P4.1 folder. It was produced under the superseded rule and is not approved for use.

## 3. Correction B: EU-hosted Greenhouse boards

Greenhouse's Job Board API documentation names one API host, `boards-api.greenhouse.io`, and no EU API host. Two independent public reports (Oct and Nov 2026) state that `boards-api.eu.greenhouse.io` does not resolve, and that EU-hosted boards are served by the documented host. The EU distinction applies only to the viewer domain `job-boards.eu.greenhouse.io`.

The P4.1 statement that the adapter "cannot read EU boards" was an untested assumption. Corrected implementation, inside the existing adapter:

- `parse_board_ref` accepts a board token, or an official board, job or embed URL on the US or EU viewer domain. Any other host, `http`, embedded credentials or a missing token is refused.
- EU boards use the same documented requests. Each record keeps the viewer region of its `absolute_url`, and a viewer URL that names another board is recorded as a limitation.
- Identity stays `greenhouse:<token>:<id>`. That is also what `pipeline.identity` derives from either viewer URL, so a job found by the adapter and the same job entered by URL (with tracking parameters) are one opportunity.
- `pipeline.discovery` turns adapter records into daily-run postings:
  - duplicates within one response collapse;
  - a complete listing marks missing jobs as not listed, so the daily run closes them;
  - a failed, blocked or incomplete run closes nothing and is tried again on the next run. Transient HTTP errors are retried a bounded number of times inside a run.
- The daily run has a new option, `--greenhouse BOARD[=Company]`. It is GET only, refused unless `WORKER_MODE=live_readonly`, and the terminal shows counts only.

Tests cover references and refusals, documented-host-only requests, identity across adapter and URL, entity-decoded descriptions, the other-board limitation, and retries (503 twice then 200; persistent 503; 429; 404). They also cover duplicate collapse, closure on a complete listing, no closure on a failed or incomplete run, and the live-mode gate.

**Live verification: NOT TESTED.** Fetching the API listing for the two employers' boards needs the owner's approval of the exact URL in this environment. Until then, EU support rests on the official documentation plus the two public reports.

## 4. Branch diff and migrations

`main` (`1cfbbec`) has never received P1–P3. Merging `p4/internpilot-2.0` therefore brings every phase. `main` is an ancestor of the branch, so the merge has no conflicts.

| Range | Commits | Files | Lines | Migrations added |
|---|---|---|---|---|
| main → P1 | 5 | 81 | +13,447 / −12 | 001_initial, 002_p0_review |
| P1 → P2 | 24 | 75 | +9,497 / −60 | 003_p2_scout |
| P2 → P3 (`5e93a44`) | 96 | 169 | +26,629 / −188 | 004, 005, 006 |
| P3 → P4 (this work, up to `1421e30`) | 20 | 92 | +10,818 / −77 | none |
| **main → branch (up to `1421e30`)** | **145** | **370** | **+60,066 / −12** | 001–006 |

Counts are exact up to the last code commit `1421e30`. The documentation commit that adds this file changes only
`docs/v2/`.

Recorded gate status of the earlier phases: P1 GO; P2 FINAL GO; P3-A CONDITIONAL GO; P3-B CONDITIONAL PASS; P3-C G-1 not executed (hosted steps only).

Migrations:

- `supabase/migrations` 001–006 are unchanged by P4. The 006 closure record states that hosted migration history is exactly 001–006.
- Proposal 007 is in `db/proposals/` only. It was reviewed and hardened in P4.1, is not applied anywhere, and has a tested rollback.
- No CI workflow, Vercel configuration or cron file is in the repository. Dashboard-level integrations (for example automatic deploys from `main`) cannot be seen from the repository and should be checked before pushing `main`.

## 5. Live automation and email

| Control | State | Evidence |
|---|---|---|
| Applications | `SUBMISSION_MODE=disabled`; the worker refuses any other value; `execute_application` refused in the database (002) | config, `.env.example`, P1 gate |
| Daily run | `Mode = Literal["dry_run"]`; a live mode is refused | `pipeline/run.py`, test `test_run_refuses_a_live_mode_and_a_naive_clock` |
| Email | `EMAIL_DELIVERY_MODE` accepts only `disabled` (default) or `dry_run`; only `DryRunSender` exists; no email provider code | `config.py`, `notify/outbox.py` |
| New board discovery | `--greenhouse` refused unless `WORKER_MODE=live_readonly` (default `dry_run`) | test `test_the_daily_run_reads_a_board_only_in_live_read_only_mode` |
| Schedules | no workflow or cron configuration in the repository; the v2 daily run is not wired into the worker; the P2 worker's daily scan runs only if that worker process is started | repository scan, `worker.py` |
| Hosted database | untouched; 007 not applied | this run |

## 6. Test results (final branch)

| Suite | Result |
|---|---|
| Worker, all (incl. 201 database tests, local PostgreSQL 16, unprivileged user) | 747 passed, 1 skipped (private test without private data) |
| Private real-posting test with the owner's data | 7 passed |
| Private regression on the owner's records | PASS |
| End-to-end dry run with the corrected rules / database replay | 27 of 27 / passed |
| Web: typecheck, lint, tests, production build | pass (83 tests) |
| Worker lint and types | `ruff check src` clean; `mypy` strict, no issues in 56 files |
| Production dependency audit | 0 vulnerabilities |

## 7. Remaining security and privacy issues

1. **Private data in earlier-phase commits (pre-existing, P3).**
   - Evidence and checklist files committed during P3 contain the owner's employment facts (employer, titles, dates, achievement figures) and a local macOS username. Examples: `checklists/evidence/p3_fact_history_post006_20261027.txt`, `checklists/evidence/p3a_uat_20261026.md`, `checklists/evidence/f1_macos_20261101.txt`, `checklists/P3_CANDIDATE_IMPORT_DRYRUN.md`.
   - P4 did not add them. Merging would put them on `main`.
   - This needs an owner decision before merge. Options: redact them in a new commit (history still holds them), or rewrite history only on explicit instruction and before any push.
2. **P4-introduced real names removed.** Two were removed in this pass: a real careers URL and a real Lever posting in tests, and employer names in the CV builder comment. The builder's template id is unchanged and its file fingerprint changes (comment only).
3. **`WORKER_MODE` is not enforced by the P2 scan (pre-existing).** It gates only the new daily-run discovery. Enforce it before any schedule is enabled.
4. **Development tooling advisories:** picomatch ≤4.0.7 through eslint, vite and vitest, plus minimatch. No patched release is published, and they are not shipped to production.
5. **Database residual risks (proposal 007):** privileged sessions can still make system transitions directly or set JWT claims. Erasure of tracked history needs a deliberate maintenance step.
6. **EU live verification pending** (section 3).

## 8. Merge and rollback plan

Merge (owner only):

1. Record the current tip with `git tag pre-merge-main-1cfbbec main`.
2. On `main`, run `git merge --no-ff p4/internpilot-2.0`. A single merge commit keeps every phase's history and gives one revert point.
3. Run all suites on `main` again.
4. Push only after the privacy decision in 7.1 and a check of dashboard integrations.

Rollback:

- Before any push: `git checkout main && git reset --keep pre-merge-main-1cfbbec`. This touches only the local branch pointer and leaves untracked files alone.
- After a push: `git revert -m 1 <merge-commit>`. History is not rewritten.
- Nothing in the database needs rolling back, because the merge applies no migration.
- Proposal 007, once applied to a disposable project, has its own compensating script (`db/proposals/007_rollback.proposed.sql`). It refuses while an owner-confirmed submission exists and removes pipeline history, so export first.

## 9. Recommendation

The P4 code is ready for merge approval. The two corrections are in place and tested, the flags are off, and all suites pass.

Merge approval also accepts P1–P3 into `main` with their recorded statuses. It should be given only after the owner decides how to handle the pre-existing private data in P3 evidence files (7.1). With that decision made, the branch is ready.

Next stages as planned: migration 007 on a disposable Supabase project with the validator, then a seven-day real-JD dry run (`EMAIL_DELIVERY_MODE` stays `disabled` or `dry_run`), before any decision on real email.

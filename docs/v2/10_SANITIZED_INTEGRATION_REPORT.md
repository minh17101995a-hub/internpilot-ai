# 10 · Sanitized integration branch (P4.2)

19 Nov 2026 · branch `integration/internpilot-v2-sanitized`, created from `main` at `1cfbbec`. Nothing was pushed, merged, migrated, deployed, scheduled or sent.

## 1. What the branch is

| Commit | Content |
|---|---|
| `f1e23b9` | The complete P1–P4 implementation as one snapshot of `p4/internpilot-2.0` at `3d45ad1`, sanitized |
| `19b34fb` | P4.2 fix: one live-read rule across every discovery entry point |
| docs commit | This report and the operations notes for the live-read rule |

The original branches are unchanged: `p1/foundation-profile` `93a81ca`, `p2/job-scout` `2e2cfbf`, `p3/eligibility-scoring` `5e93a44` and `p4/internpilot-2.0` `3d45ad1`. Private files and application records were not touched. New commits use a neutral author identity (`InternPilot integration <integration@internpilot.invalid>`), so no personal address enters the new history.

## 2. Sanitization (55 files)

A deterministic, idempotent script rewrote tracked text files:

- **Identity:** the owner's name, GitHub handle and repository names, local user name and macOS temporary paths become placeholders.
- **Education:** the school and programme names become neutral terms ("university", "MSc"). The coursework exercise names become "Exercise A/B/C" in records and tests.
- **Employment:** the owner's employers and product names become fictional names.
- **Research and application history:** employer names become `[employer]`. This applies to records only (checklists, docs, root notes).
- **Tests:** synthetic employers replace real ones. Tests of the coursework-exercise rule read the names from the code (web) or from migration 005 (database) instead of repeating them.

Exact-behaviour edits:

- The P3 import script keeps its batch id, stored as the precomputed hash of the original archive name.
- It keeps its exclusion of three coursework exercises, stored as SHA-256 hashes of the normalised names. Results are identical on the original names and on other inputs.

Kept on purpose:

- Applied migrations (`supabase/migrations`) and the proposal copy of 005 stay byte-identical; migration 005 names the three exercises.
- The web guard constant for the same rule.
- The public employer-group rule that counts a parent company and its subsidiary as one group (code and its tests).
- The city "Ho Chi Minh" in the location list.
- Synthetic test DSNs with fake passwords.

## 3. Live-read safety (all entry points)

Reading real job boards now needs both switches for the run: `WORKER_MODE=live_readonly` and `ENABLE_REAL_JOB_FETCH=true` (`Settings.live_reads_allowed`).

Before, each entry point checked something different:

- the P2 scan checked only `ENABLE_REAL_JOB_FETCH`;
- the daily-run discovery checked only `WORKER_MODE`;
- the validator's live-check phase checked nothing.

| Entry point | Behaviour without both switches | Test |
|---|---|---|
| Worker scans, scheduled or manual (`scan.py`) | live sources blocked; no request; message names both settings | one switch alone never reads a real board |
| Daily run `--greenhouse` | refused before any request | the gate needs both switches |
| Validator `--phase live-check` / `--phase live` | refused; no request, no database access | both phases refuse for each incomplete combination |
| Web app | only queues work; the worker applies the rule | (covered by the worker) |

## 4. Privacy scan

The scan covered every commit tree on the branch, the commit messages and the author/committer fields. It looked for name, contact, school, programme, own employers and achievements, employers from research and history, user names, local paths, hosted project references and credential patterns.

| Scope | Result |
|---|---|
| New commits (snapshot, fix) | only the intended items in section 2 ("kept on purpose"); no credentials (the two DSN matches are synthetic test values); neutral author |
| Branch head (tracked files) | same as above |
| Inherited from `main` (2 commits, accepted base) | P0 documents name the school, the programme and the three coursework exercises; commit author and committer fields carry the owner's personal GitHub handle and email |

## 5. Functional equivalence with `p4/internpilot-2.0`

**Tree:** the only differences are the sanitization in section 2 and the live-read fix (8 files). No dependency file changed.

**Tests:** the sanitized branch collects 753 tests against 748 on P4. None were removed; the 5 added are the live-read tests.

**Real data:** the owner's private inputs were run through both code bases.

| Check | Result |
|---|---|
| Screening of the seven captured postings | identical (eligibility, scores, checks, open points, history) |
| End-to-end dry run, 5 stores | identical opportunities and event sequences; 27 of 27 checks on both |
| Generated CV text | identical |
| Database replay with the simulated owner options | identical results |
| Private regression and private real-posting test | PASS, 7 of 7 |

**Suites on the sanitized branch:**

| Suite | Result |
|---|---|
| Worker (incl. 201 database tests) | 752 passed, 1 skipped (private test without private data) |
| Lint, types | `ruff check src` clean; `mypy` strict clean (56 files) |
| Web: typecheck, lint, tests, build | pass (83 tests) |
| Production dependency audit | 0 |

## 6. Remaining decisions for the owner

1. **Inherited history on `main`.** The two base commits contain the school, programme and exercise names, and the personal GitHub identity. Removing them means rewriting `main`, which needs the owner's explicit instruction.
2. **Exercise names in migration 005.** A future migration could store the rule as hashes; the applied file itself must stay as applied.
3. **Old branches.** `p1`–`p4` keep the original history with personal data. Push only the sanitized branch. The P2 gate records that `p1` and `p2` already exist in the private GitHub repository; deleting them there is a separate owner decision.
4. **Still open from 09:** the live check of the EU-hosted boards and the development-tool advisories.

## 7. Proposed merge procedure (owner only)

1. Review this branch: `git log main..integration/internpilot-v2-sanitized` and `git diff p4/internpilot-2.0 integration/internpilot-v2-sanitized`.
2. Run `git tag pre-merge-main-1cfbbec main`.
3. On `main`, run `git merge --ff-only integration/internpilot-v2-sanitized`. `main` is this branch's parent, so `main` simply moves forward and keeps the clean history.
4. Run all suites on `main`. Push `main` only, after checking dashboard integrations (automatic deploys) and deciding on item 6.1.
5. Rollback before a push: `git reset --keep pre-merge-main-1cfbbec`. After a push: `git revert` of the three commits, newest first. The merge applies no migration, so nothing in the database needs rolling back.

Next gate: review of this sanitized integration branch. Production deployment is not part of it.

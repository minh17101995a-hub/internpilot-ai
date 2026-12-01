# 56 · Go-live readiness: the builder's package (Application Mode, 1 Dec 2026)

- **What this is:** the builder's part of the go-live readiness work the owner asked for on 26 Nov 2026 (report 55,
  section 31): six tasks, each with its status, its blockers and the exact steps. The P4.4 session reviews it and
  writes the owner's single readiness report.
- **Status: prepared for review.** Code and helpers are built and tested locally. **Nothing here ran on a live
  system:** no production access, no job board, no GitHub, no email, no application. Nothing is installed.
- **Every owner-run block below is NOT APPROVED** until the owner approves that step.
- **The freeze holds:** the minimum score of 50, 10 CVs a day, the relevance weights, the eligibility and duplicate
  checks, evidence-based CVs, versioning and reuse, owner review, and no automatic submission are unchanged.
- **The builder did not touch `private/`,** apart from listing file names and reading traces in
  `private/internpilot2/live_evidence/`, as before.
- **The owner's acceptance, the history remediation, the five postings' status and the application package** are
  recorded in report 55, section 31.
- **After the P4.4 review (1 Dec 2026): section 10.** A privacy fix in two tests, revision 2 of the scan tool, and
  the owner's direction. Section 5.2's expected result is corrected there.
- **The owner's decision on the two earlier lines (1 Dec 2026): section 11.** Accepted in the history, no rewrite.
  The P4.4 rescans and the second read of the pull request text are there too. The push is not approved yet.

## 1. In short

| | Task | Status | Blocker or decision | Section |
|---|---|---|---|---|
| (a) | Finder metadata in the seed folder | **Done:** helper v4, rehearsed | none | 3 |
| (b) | The daily CV cap in the database | **Built and tested locally:** proposal 010 and the run's database mode. Applied nowhere | applying it needs its own live gate, which does not exist yet; and a decision on how the sandboxed daily run uses it | 4 |
| (c) | Secure GitHub synchronization | **Prepared:** scan tool, scans of the range and tree, the pull request text, the push commands | the full scan against the private term lists is the P4.4 session's; the push needs the owner's approval | 5 |
| (d) | Controlled live discovery | **Prepared:** discovery helper v2 with the profile pinned, rehearsed offline; the blocks | the owner's board choice and approval | 6 |
| (e) | Notification testing | **Dry-run outbox checked.** A real test email is **blocked** | no provider is chosen (E1) and no live sender exists (E2) | 7 |
| (f) | Daily automation | **Prepared:** scheduler wrapper v1, rehearsed; the launchd entry and its commands. **Not installed** | supervised runs first (A2); it automates the offline daily run only | 8 |

## 2. What was built and checked

**Commits (local, after `9516428`):**

| Commit | Scope |
|---|---|
| `7f40ab8` | proposal 010 (the daily CV cap in the database, not applied), the run's database mode, their tests. **The final code commit** |
| `1f86ff6` | proposal 010 and its rollback listed as planned in `db/release/sequence.json`; the manifest test updated |
| this commit | this report, the pull request text, report 55 section 31, plan 43 and the index |

**Tests and checks:**

| Check | Result |
|---|---|
| The worker suite (legacy grants, PostgreSQL 17) | 1,377 passed, 40 skipped, 0 failed. It was 1,366 and 35: 11 new tests pass here, and 5 new ones need 009 and are skipped on this picture |
| Database tests, legacy grants with 009 | 343 passed, 3 skipped |
| Database tests, 2026 grants with 009 | 343 passed, 3 skipped |
| Database tests, 2026 grants without 009 | 302 passed, 24 skipped, **20 failed**: the 20 older tests known since 24 Nov to need 009, in six older files. None is new; the 010 tests pass in this picture too |
| Database tests on PostgreSQL 16 | 316 passed, 30 skipped |
| `mypy --strict` | clean, 78 files |
| `ruff` | clean on the source and the touched test folders; the helpers clean on the error rules |
| Helper v4 rehearsal | 16 of 16 scenarios, 175 of 175 checks |
| Scheduler wrapper v1 rehearsal | 10 of 10 scenarios, 73 of 73 checks |
| Discovery helper v2 rehearsal | 28 of 28 scenarios, 382 of 382 checks |

- The suite's command is the usual one (`env -i`, the venv Python, `-B`, no extra `-q`).
- The rehearsals use synthetic data, the real document tools inside the pinned sandbox, and no network. Nothing new
  appeared in `~/Library`.

**The owner blocks in this report, as checked by the builder** (each block was taken from this file's text):
- **Syntax:** all 23 blocks pass `zsh -n`.
- **Run as written, offline:** the check blocks N-1, D-1 and A-1 (every checksum `OK`, every name present, `+0800`,
  no entry installed); the local 010 test block of section 4.4 (`10 passed`); A-3's first command, with `P` set to
  a scratch file.
- **Run against a stand-in interpreter that only prints what it receives:** N-2, D-2 and A-2. Each passes exactly
  its ten settings and nothing else, starts the helper with `-I -B`, and uses only flags that the helper it reaches
  defines.
- **Not run by the builder:** N-2, D-2 and A-2 for real; every S6 block from S6-1 on; the `launchctl` lines; the
  purge of section 5.5; the scan block of section 5.2 with the private files (it was run without them).

**The frozen copy:** `build/p52-item4/7f40ab8`, made by `git archive` of `agents/src` and `packages/cv-builder`.
- Digest `15749aa97f95db3e919221ce4867a57ca2e44279f002ec2292b1c5fefea9ff5d`, 90 files, no bytecode caches.
- Against `9ea55a5`: one module added (`pipeline/cap.py`); five changed (`cli/daily_run.py`, `pipeline/run.py`,
  `dbcheck.py`, `privileges.py`, `privprobe.py`). `9ea55a5` is superseded.
- `9ea55a5` names the earlier export's folder. That commit was folded into `cefc258` by the history remediation
  (report 55, section 31.3); the code in the folder is `cefc258`'s.

**The pinned helpers** (in `build/`, which git ignores; copies in the notes folder):

| Helper | File | SHA-256 |
|---|---|---|
| Daily run helper v4 | `build/p52-item4/helper/c2_daily_run_v4.py` | `9344f3b709587a1b0fed21d57abd1011b55f2066850541baa33e505fac0c4bd9` |
| Scheduler wrapper v1 | `build/p52-item4/helper/daily_scheduled_v1.py` | `d75c499f8274bdf664cc2634baa7f67df899813b218ecbf793849ee80aba6a4e` |
| Discovery helper v2 | `build/p51-v2-discovery/helper/discovery_run_v2.py` | `cba3565eac68b1e51be02b2acf31f7acc2ff60f9b745cdf72997d028dafc95bf` |
| Sandbox profile (unchanged) | `build/p52-item4/t2/c2-offline.sb` | `a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085` |

## 3. Task (a): Finder metadata in the seed folder (helper v4)

**The change.** Helper v3 refused a run when the seed run's `cv/` folder held any file its trace did not account for,
and Finder writes such files when a folder is opened (report 55, section 26). Helper v4 is v3 with one change:
- in the seed folder it **skips** `.DS_Store`, AppleDouble files (`._` plus a name) and `.localized`: they are never
  copied and never compared, and the trace counts them (`finder_metadata_skipped`) without naming them;
- **any other unexpected file still refuses the run,** before anything is copied;
- its trace says "helper v4" and has trace version 4. Everything else is v3: the checks, the sandbox, the limits, the
  seed comparison with the trace, the trace's content.

The exact difference from v3 is in appendix B.

**Rehearsed** on export `7f40ab8`, with the v3 scenarios plus two:
- H: a real seed run folder with four Finder files in it. The run completes; the files are counted (4), not named and
  not copied; they stay where they were; every earlier CV is carried over and reused.
- R08: a text file in the seed's `cv/` folder, beside a `.DS_Store`. Refused: "the seed run's folder differs from its
  trace".

**The blocks for the next supervised run** (NOT APPROVED). The seed is the last completed run, C3's.

Block N-1 (checks; names only):

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "9344f3b709587a1b0fed21d57abd1011b55f2066850541baa33e505fac0c4bd9  ${H}/helper/c2_daily_run_v4.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/c2_postings.json ${R}/private/internpilot2/screening_profile.c3-20261126T112812Z.json ${R}/private/internpilot2/evidence_registry.json ${R}/private/internpilot2/c2_run/20261126T115307Z ${R}/private/internpilot2/live_evidence/c3-daily_20261126T115307Z.json /Applications/LibreOffice.app ${H}/node_modules/docx ${H}/7f40ab8 ${R}/private/internpilot2/owner_resolutions.json
```

Block N-2 (the run):

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v4.py --root ${R} --export ${H}/7f40ab8 --expect-digest 15749aa97f95db3e919221ce4867a57ca2e44279f002ec2292b1c5fefea9ff5d --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.c3-20261126T112812Z.json --expect-profile-sha 9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb --postings c2_postings.json --seed-trace c3-daily_20261126T115307Z.json --resolutions owner_resolutions.json
```

**What that run should do, and what the P4.4 session should check first:**
- **No CV is regenerated.** The five postings with CVs are compared with what positioning would plan now. A changed
  plan is only counted as "revision available"; a new version is made only on a new `redraft_cv` decision, and the
  one for posting 3 was already used in C3. This matches the owner's instruction to keep posting 3's version 2 and
  not to regenerate existing CVs.
- **The registry changed since C3** (version `2026-11-26.4`, with two pending, unplaced drafts). So the postings
  without a CV (2, 4 and 8) are screened again; their results should not change, because relevance and eligibility
  are untouched.
- **Expected:** seen 8, unchanged 8, CVs planned 0, created 0. The read-only `preview_positioning` (report 55,
  section 29.9) shows this before any run.

## 4. Task (b): the daily CV cap in the database (proposal 010)

### 4.1 What it is

`db/proposals/010_daily_cv_cap.proposed.sql`, the next number after 009. **Proposed; applied nowhere.**

| Part | What it does |
|---|---|
| `cv_daily_counts` | one row per owner and local date: how many CV versions were reserved that day (0 to 10) |
| `cv_daily_ledger` | one row per reserved CV version (owner, job key, version) |
| `reserve_cv_slot(job_key, cv_version)` | reserves one slot before a CV is made. The 11th of a day is refused (`DAILY_CAP_REACHED`). The same version reserved again returns "already" and takes no second slot |
| `cv_cap_today()` | the local date, the slots used and the cap, for planning |

- **The day** is the local date in Asia/Singapore, computed by the database. **The cap, 10, is fixed in the SQL:**
  raising it needs a new migration, not a worker setting.
- **Atomic.** The day's row is locked by the upsert, so two runs cannot both take the tenth slot. A concurrent
  reservation of the same version waits on the ledger's key and then returns "already". A refused call leaves no row.
- **Privileges.** Both tables have row-level security on and no privilege for any API role. Both functions are
  `SECURITY DEFINER` with a fixed search path, executable by `service_role` only. A self-check at the end of the file
  rolls everything back if the effective privileges or the shape differ.
- **Additive and re-runnable.** It needs 007 (`pipeline_actor`). No existing table, policy or function changes.
  `010_rollback.proposed.sql` removes it. Both files are listed as planned in `db/release/sequence.json`, pinned by
  their SHA-256, with no version (a version is assigned only on approval).

### 4.2 The run's database mode

- **Offline (the default, and every sandboxed helper run):** nothing changes. The state file's count for the day is
  the cap, cumulative across same-day runs (report 55, section 25.4).
- **Database mode** (`run_daily(cap=...)`; on the command line, `--cap-dsn-env NAME`, the name of the environment
  variable holding the connection string):
  - the run plans against the larger of the state file's and the database's count for the day;
  - it reserves a slot **before** making each CV, and stops at the database's cap;
  - a reservation is committed at once, so a CV whose build then fails still counts.
- **Fail closed.** If database mode is on and the database cannot be reached, the command refuses to start; if it
  fails during the run, no further CV is made. The roles stay shortlisted with the CV owed.
- **The database driver is imported only in database mode,** so the helpers' "no database driver loaded" check still
  holds for offline runs.

### 4.3 Tests (all local)

- **On the throwaway PostgreSQL:** apply, re-run and rollback; ten a day and the eleventh refused; a version counted
  once; the Singapore date; only the worker's role can call; no API role can touch the tables; the grant picture and
  every role's probe after 009, 007, 008 and 010; **14 concurrent reservations in a scratch database take exactly ten
  slots.**
- **In the pipeline** (with stand-in caps): offline unchanged; the database's count planned and reserved first; a
  refused reservation stops; an unreachable database makes no CV; the command refuses database mode without a
  reachable database.

### 4.4 Applying it later: the owner-run steps, and what is missing

Migrations 009, 007 and 008 went live through one reviewed tool, one gate each (reports 35 to 40). 010 would follow
the same five steps:

| Step | What | Exists today |
|---|---|---|
| A | a fresh backup, its restore test and the encrypted copy, on the day | the tool exists (`scripts/live_backup.py`) |
| B | the preflight, read-only: the state 008 left, the history, quiet, the probes, the backup | **no:** the live tool has no gate for 010 |
| C | the dry run, read-only: the pinned CLI must list exactly 010 as pending | **no** |
| D | the execution, after the owner types the phrase; then the post-checks (`verify_010`, the grant matrix, the whole-database comparison) | **no:** the checks exist (`dbcheck.verify_010`, `privileges.TARGET_010`), the gate does not |
| E | the validation, read-only | **no** |
| Rollback | `010_rollback` pushed as a new migration with a later version (roll forward) | the file exists; its gate does not |

**So 010 cannot be applied yet. Three things are missing, and each needs the owner:**
1. **A gate for 010 in the live tool** (`scripts/live_rollout.py`: preflight, dry run, execution, validation), with
   its rehearsal and an independent review, as for 008. The rehearsal starts the pinned Supabase CLI, which looks up
   its own latest version on GitHub, so that rehearsal is an outside contact and needs the owner's OK.
2. **A live connection for that gate.** The live password file was retired when P4.5 closed (25 Nov 2026). A new
   gate needs a new one, set up by the owner, never pasted into a chat.
3. **A decision on the daily run** (section 4.5).

Until then the cap stays what it is today: cumulative per day in the run's state, carried from run to run by the
helper's seed.

**What can be run today, locally only:** the proposal applied, checked and rolled back on the throwaway database, on
the picture the live project has (2026 grants with 009):

```zsh
cd ${HOME}/code/internpilot-ai/build/p44-gate-d-tooling
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin PYTHONPATH=${PWD}/agents/src PYTHONDONTWRITEBYTECODE=1 INTERNPILOT_STUB_PROFILE=2026 INTERNPILOT_AFTER_MIGRATIONS=db/proposals/009_least_privilege.proposed.sql ${HOME}/code/internpilot-ai/agents/.venv/bin/python -B -m pytest agents/tests/db/test_010_daily_cv_cap.py
```

- **Expected:** `10 passed`. It starts a local PostgreSQL in a temporary folder and removes it; it contacts nothing.

### 4.5 A decision: the sandboxed daily run cannot use the database

The supervised and scheduled daily runs happen inside a deny-network sandbox, and the helper refuses a run if a
database driver or credential is present. That is by design (report 54). So database mode cannot be switched on
inside those runs. The choices:

| Choice | What it means |
|---|---|
| 1. Keep the state-file cap for the Mac's chained runs; use the database cap for any other path that makes CVs later (recommended) | no change to the sandbox; 010 is applied only when a second path exists |
| 2. A bridge in the helper's outer part: read the day's count before the run, lower `--max-cv` to what is left, record the versions made afterwards | new work and a review; the reservation happens after the CV, so it is not strictly "before" |
| 3. Run the daily run outside the sandbox in database mode | gives up the deny-network guarantee for CV runs; not recommended |

## 5. Task (c): secure GitHub synchronization (S6)

### 5.1 What would be pushed

- **The branch:** `p44/gate-d-tooling`, from the pushed head `44fc2120fc06cafc2144240157cee006e98bed49` to the
  scanned head. It is a fast-forward: the history remediation (report 55, section 31) rewrote unpushed commits only.
- **Then a draft pull request** into `internpilot-v2`, with the text in `docs/v2/56_S6_PULL_REQUEST_BODY.md`.
- **At `1f86ff6`:** 78 commits after the pushed head; the tree holds 555 files, 5 of them binary. This report's own
  commit adds one commit and two files, so the scans are repeated on the final head (S6-0).
- **Pushing deploys nothing:** the hosting project has no Git connection (approach B, report 47). The blocks check
  again that the repository has no deployment environment, deployment or workflow.

### 5.2 The scans

**The reviewed scanner** (report 44; both owner addresses) over the whole range: no findings, no ref-shaped tokens
and no binary file added or changed, with either address, over the 78 commits at `1f86ff6`.

**A term scan, new for this push** (`push_scan.py`, in the notes folder `p55-ready/`). It reads the local git
objects only. It scans three things: every commit message in the range, every added line of every commit (so text
added and later removed still counts), and every text file of the final tree. It prints categories, counts and
locations, never the matched text.

| List | Source |
|---|---|
| e-mail addresses | the owner's two addresses, and any other address that is not on a synthetic or fixture host |
| home paths | `/Users/<name>` and `/home/<name>`, any user |
| employers | a terms file; with `--postings`, every posting's employer; with `--registry`, every employer, project and school of the candidate's record, and the candidate's name |
| CV phrases | with `--registry`, every seven-word run of a statement, summary or skills line; with `--postings`, every posting title of three or more words |
| registry ids | the masked ids from the terms file; with `--registry`, every summary and skills-block id, listed for review |

**The builder's run** used only the terms the builder already knows from the sessions' notes (8 employer terms, 3
masked ids, 5 probe phrases), not the private files: `RESULT: CLEAN` at `1f86ff6`.
- 0 hits for employers, CV phrases, the masked ids, e-mail addresses and home paths, in the 78 commits' messages and
  added lines and in the tree's 550 text files.
- Without the allow-lists below, the same scan reports 37 locations: 9 with fixture strings shaped like addresses,
  27 with documentation or test paths and 1 with a city name. Each was looked at; none is private data.
- This section names the two documentation paths itself, so the final head shows a few more locations of that kind.

**The full run is the P4.4 session's,** because it reads the private registry and postings file (read only):

```zsh
N="${HOME}/Library/Application Support/Claude/side-session-notes/local_5355269f-4413-4181-b6cb-c813bfb419ef/p55-ready"
R=${HOME}/code/internpilot-ai
/usr/bin/python3 -I "${N}/push_scan.py" --repo ${R}/build/p44-gate-d-tooling --base origin/p44/gate-d-tooling --head HEAD --owner-email "${OWNER_EMAIL}" --terms "${N}/push_terms_known.json" --registry ${R}/private/internpilot2/evidence_registry.json --postings ${R}/private/internpilot2/c2_postings.json --allow Stripe --allow-email-host supabase.co --allow-email-host supabase.com --allow-email-host greenhouse.io --allow-email-host lever.co --allow-home /Users/Shared --allow-home /Users/alice --reviewed "${N}/push_scan_reviewed.txt"
```

- `OWNER_EMAIL` is set first to the owner's school address; git's own address is added by the tool.
- **Expected:** `RESULT: CLEAN`, with two locations reviewed as benign. `registry_ids_review` lists where registry ids
  appear, for a look: reports 55 and 56 use them on purpose, except the two masked ones.
- **The allow-lists, and why:**
  - `user@host` strings on the four hosts are connection-string and URL fixtures in tests, not mailboxes;
  - `/Users/Shared` and `/Users/alice` are documentation and test paths, not the owner's home;
  - the two reviewed locations (`push_scan_reviewed.txt`) are a generic list of city names in older location code,
    and a synthetic sign-in address in an older test.
- **Stop on any finding.** A finding in an old commit cannot be fixed by a new commit: it needs a decision first.

### 5.3 One known point: the commit identity

All commits in the range carry the owner's own address as author and committer. That was decided at S2 ("Keep it",
25 Nov 2026) and is unchanged.

### 5.4 The push blocks (NOT APPROVED; the owner runs them)

**S6-0: the scanned head.** The P4.4 session gives the full SHA its scans covered. The owner types it after `SCANNED=`:

```zsh
R=${HOME}/code/internpilot-ai
WT=${R}/build/p44-gate-d-tooling
SCANNED=
```

**S6-1: offline checks.**

```zsh
test "$(git -C ${WT} rev-parse p44/gate-d-tooling)" = "${SCANNED}" && echo "the branch is the scanned head"
git -C ${WT} status --short | wc -l
git -C ${WT} merge-base --is-ancestor 44fc2120fc06cafc2144240157cee006e98bed49 ${SCANNED} && echo "a fast-forward from the pushed head"
```

- **Expected:** `the branch is the scanned head`, `0`, `a fast-forward from the pushed head`. Anything else: stop.

**S6-2: the remote refs, read** (contacts GitHub, read-only).

```zsh
git -C ${WT} ls-remote origin refs/heads/internpilot-v2 refs/heads/p44/gate-d-tooling
```

- **Expected:** `internpilot-v2` at `8cf8985897c10668d470a14331424adcc2fa3dd1` (pull request #1's merge commit) and
  `p44/gate-d-tooling` at `44fc2120fc06cafc2144240157cee006e98bed49`. Another SHA on either line: stop.

**S6-3: nothing deploys on a push** (contacts GitHub, read-only).

```zsh
( cd ${WT} && gh api 'repos/{owner}/{repo}/environments' --jq '.total_count' )
```

```zsh
( cd ${WT} && gh api 'repos/{owner}/{repo}/deployments' --jq 'length' )
```

```zsh
( cd ${WT} && gh api 'repos/{owner}/{repo}/actions/workflows' --jq '.total_count' )
```

- **Expected:** `0`, `0`, `0`. Anything else: stop.

**S6-4: the dry run** (contacts GitHub; writes nothing).

```zsh
git -C ${WT} push --dry-run --porcelain origin p44/gate-d-tooling:refs/heads/p44/gate-d-tooling
```

- **Expected:** the `To` line; one line starting with a space, the refspec and `44fc212..` followed by the scanned
  head's short SHA; then `Done`. A `+` (forced) or `!` (rejected) flag, or `[new branch]`: stop.

**S6-5: the push,** its own go-ahead.

```zsh
git -C ${WT} push --porcelain origin p44/gate-d-tooling:refs/heads/p44/gate-d-tooling
```

- No `--force`, no `--tags`, no `--all`, no other branch.

**S6-6: the check** (read-only).

```zsh
test "$(git -C ${WT} ls-remote origin refs/heads/p44/gate-d-tooling | cut -f1)" = "${SCANNED}" && echo "GitHub has exactly the scanned head"
```

**S6-7: the pull request, as a draft.**

```zsh
( cd ${WT} && gh pr create --draft --base internpilot-v2 --head p44/gate-d-tooling --title "Plan 43 items 2 to 4 and go-live readiness: deployment records, discovery, the CV pipeline, positioning" --body-file docs/v2/56_S6_PULL_REQUEST_BODY.md )
```

- **The merge** is a later step with its own approval, as for pull request #1 (report 46): a merge commit with
  `--match-head-commit`.

### 5.5 Optional: removing the remediated commit from the local object store

The commit removed by the history remediation survives only in the local reflog. A push never sends it: git sends
only what the pushed branch reaches. Removing it locally is optional, repository-wide and cannot be undone:

```zsh
git -C ${R} reflog expire --expire-unreachable=now --all
git -C ${R} gc --prune=now
```

- **What it also removes:** every other unreachable commit in the repository and its worktrees, which is all the
  "undo" history of every branch. Branches, tags and stashes are kept.
- **What it does not reach:** copies of the repository folder made by a backup between the remediation and the purge.
- **Not needed for the push.** It is the owner's choice.

## 6. Task (d): controlled live discovery

### 6.1 The helper: v2, with the profile pinned

The V2 helper (report 51) screens with whatever `screening_profile.json` holds. The approved profile is now a
versioned file. Discovery helper v2 is the V2 helper with one change: `--profile` and `--expect-profile-sha` name and
pin the profile, as the daily run helpers do. It refuses before any request if the file is missing or its
fingerprint differs. Everything else is V2's: one board, GET only, at most 60 requests, one a second, 10 minutes, the
stop rules, the counts-only trace. The exact difference is in appendix B.

**Rehearsed offline** against the fake job-board API of report 51, on export `7f40ab8`: V2's 26 scenarios, plus two
for the pinned profile.

### 6.2 The boards to choose from

One board per run. The figures are report 51's, from the scan of 26 Oct; boards change daily.

| Board | Listed (26 Oct) | In Singapore | Internship-classified | Both |
|---|---|---|---|---|
| `stripe` (read on 26 Nov, V2) | 720 | 52 | 14 | 3 |
| `databricks` | 896 | 31 | 13 | 0 |
| `anthropic` | 682 | 11 | 0 | 0 |
| An EU-hosted board, or another board the owner names | not read | | | |

- **Public, documented job-board API only:** Greenhouse's Job Board API, on `boards-api.greenhouse.io`. The helper
  refuses any other host.
- **For another board,** the owner takes the official board URL from the employer's own careers page.

### 6.3 The blocks (NOT APPROVED; the owner runs them)

Block D-1 (checks; offline):

```zsh
R=${HOME}/code/internpilot-ai
B=${R}/build/p44-gate-d-tooling/build
PY=${R}/agents/.venv/bin/python
print -r -- "cba3565eac68b1e51be02b2acf31f7acc2ff60f9b745cdf72997d028dafc95bf  ${B}/p51-v2-discovery/helper/discovery_run_v2.py" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/live_evidence ${R}/private/internpilot2/screening_profile.c3-20261126T112812Z.json ${B}/p52-item4/7f40ab8/agents/src/internpilot
```

Block D-2 (the run; the only step that contacts a job board). The first line holds the board; for another board the
owner types its token or official URL between the quotes, with nothing from a `?` onward (report 51, section 8).

```zsh
D_BOARD='stripe=Stripe'
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin WORKER_MODE=live_readonly ENABLE_REAL_JOB_FETCH=true SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled WORKER_EGRESS_ALLOWLIST=boards-api.greenhouse.io ${PY} -I -B ${B}/p51-v2-discovery/helper/discovery_run_v2.py --root ${R} --export ${B}/p52-item4/7f40ab8 --expect-digest 15749aa97f95db3e919221ce4867a57ca2e44279f002ec2292b1c5fefea9ff5d --profile screening_profile.c3-20261126T112812Z.json --expect-profile-sha 9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb --board "${D_BOARD}"
```

- **The two live-read switches** exist only on that one command line: never exported, never in a file.
- **What it writes,** all private: a new folder `private/internpilot2/discovery_v2/<stamp>/` (the store, the run
  report, the review queue, the day's digest as a file) and the trace `v2-discovery_<stamp>` in `live_evidence/`.
- **No database write, no CV, no email.** The helper refuses a database driver or credential, and passes `--no-cv`.
- **Stop rules** (report 51, section 10, unchanged): any refused check before the run; any response other than
  success; a redirect to another host; more than 60 requests; a request outside the three documented endpoint
  shapes; 10 minutes; Ctrl-C.
- **Exit codes:** 0 completed; 3 stopped; 2 refused before any request; 1 failed.
- **Afterwards** the P4.4 session reads the two trace files. No second run without a new approval.
- **A limit to know:** a discovery run finds and screens postings. It does not feed the daily run's postings file:
  that file stays the owner's pick.

## 7. Task (e): notification testing preparation

### 7.1 The dry-run outbox check (done, on synthetic data)

The synthetic demo run (`--demo --no-cv`, fictional candidate and postings) on the current code wrote one message,
and sent nothing:

| What | Found |
|---|---|
| Messages | 1 file in the run's `outbox/`, kind `daily_digest` |
| `To` | `owner:owner;`: an opaque reference, no address |
| `X-InternPilot-Delivery` | `dry-run (not sent)` |
| Idempotency key | present, 64 hex characters |
| Body | text and HTML alternatives |
| The run's own line | "messages: 1 written as files (dry run, nothing sent)"; real emails 0 |

**The same check on the real runs' outboxes is for the owner or the P4.4 session** (it reads private files; headers
only, no subject lines, because a subject can name an employer):

```zsh
R=${HOME}/code/internpilot-ai
cat ${R}/private/internpilot2/c2_run/20261126T115307Z/outbox/*.eml | grep -E '^(To|X-InternPilot-Kind|X-InternPilot-Delivery):' | sort | uniq -c
```

- **Expected:** three lines, each counted 4: `To: owner:owner;`, `X-InternPilot-Delivery: dry-run (not sent)` and
  `X-InternPilot-Kind: cv_ready`. C3's trace records four message files, all CV alerts, and the command line always
  passes the opaque reference `owner`.

### 7.2 One real test email: blocked, and what it needs

**Nothing can send today.** `EMAIL_DELIVERY_MODE` accepts only `disabled` and `dry_run`; a test pins that `live` is
refused. A test email through "the configured provider" is not possible yet, because no provider is configured.

| Gate (plan 43) | What | State |
|---|---|---|
| E1 | the provider: the owner's decision | **open** |
| E2 | the live sender: new code, with tests | **not built.** It is new development, so under the freeze it needs the owner's explicit go-ahead |
| E3 | the provider's secret in a secret manager; the provider's API host on the egress allowlist | open |
| E4 | one supervised message to the owner's own address | open |

**What to look for in a provider (E1):** an HTTPS API on one host; a key that can be limited to sending; a sender
address the owner controls; and, where offered, a sandbox or a restriction to one recipient.

**The sender's limits (E2), as plan 43 already sets them:** only to the owner's own address; only messages a run
recorded; at most three attempts each; each attempt appended to `notification_attempts`; a CV alert only after the
CV's checks passed.

**The test itself (E4), once E1 to E3 exist:**
1. The owner runs one command that sends one synthetic message ("InternPilot test message"), with the live mode and
   the provider's host on that one command line only.
2. Expected: one accepted response with the provider's message id; one outbox row `sent`; one attempt recorded; the
   message arrives at the owner's address.
3. The same command again sends nothing (the idempotency key).

**Rollback:** delivery is a per-run setting, so there is nothing persistent to switch off. To withdraw the ability
completely: revoke the key at the provider, delete it from the secret manager, and take the host off the allowlist.

**Until then** notifications stay files from the dry-run sender. The scheduler wrapper raises a local macOS
notification instead (section 8).

## 8. Task (f): daily automation readiness

### 8.1 What the entry would automate, and what it would not

- **It automates the offline daily run:** helper v4, in the sandbox, on the owner's postings file, once a day at
  09:00 on the owner's Mac. That run screens again what changed, makes the CVs the policy allows (at most 10 a day,
  cumulative), and writes the review queue and the notification files.
- **It does not fetch postings.** Live discovery stays a supervised step with its own approval (section 6); new
  postings enter through the owner's postings file. A scheduled, unattended live read would be a separate decision.
- **Every pin stays in force.** The entry carries the same pins as block N-2: the helper, the export, the sandbox
  profile, the profile's fingerprint. If any input changes, the run refuses and alerts; the entry is then printed
  again with the new pins.

### 8.2 The wrapper (`daily_scheduled_v1.py`, quoted in full in appendix A)

What it does at each start, in order:

| | Step | Result |
|---|---|---|
| 1 | Pause switch: the file `private/internpilot2/PAUSE_DAILY` exists | nothing runs; exit 0 |
| 2 | Lock: the folder `private/internpilot2/locks/daily.lock`, created atomically | held by a live process and younger than two hours: exit 4, nothing runs. Otherwise a run may not have finished: exit 5, alert, nothing runs until the owner removes the lock |
| 3 | Unfinished run: a daily-run text trace without its JSON trace | exit 5, alert, nothing runs until the owner marks it checked |
| 4 | Seed: the newest `COMPLETED` daily-run trace | none: exit 2, alert |
| 5 | Once a day: that run completed on today's date in Asia/Singapore | nothing runs; exit 0 |
| 6 | The helper's SHA-256 is the pinned one | otherwise exit 2, alert |
| 7 | It starts helper v4 with `-I -B`, its own exact environment, the arguments given, plus `--seed-trace` | the helper's checks, sandbox, limits and trace apply unchanged |
| 8 | Afterwards | the helper's exit code is the wrapper's. Not 0: alert. New CVs: a notice |

- **Alerts are local:** a macOS notification without personal data, and a one-line file in
  `private/internpilot2/alerts/`.
- **Its own trace:** `live_evidence/daily-scheduled_<stamp>.txt`: decisions, trace names, counts, exit codes.
- **The cap:** unchanged. The helper passes at most 10, and the day's count travels in the seed.
- **A stop from launchd or Ctrl-C** is passed to the helper as an interrupt, so the helper ends its own run cleanly.
- **It makes no network connection** and reads no posting, profile or CV content.

**Rehearsed** with the real helper v4, the real document tools and the sandbox, on synthetic data:
**10 of 10 scenarios, 73 of 73 checks.**
- A first start runs the helper and completes (3 synthetic CVs), seeded from the newest completed run. A second start
  the same day runs nothing. The pause switch runs nothing.
- A lock held by a live process: exit 4, nothing runs, no alert. A lock whose process is gone, or older than two
  hours: exit 5, an alert, and the lock left for the owner.
- A cut-off run stops the next start. After it is marked checked, the run goes ahead.
- Refused, each with an alert and no run: a helper that is not the reviewed one; a helper that refuses a wrong export
  digest; no completed run to seed from; a seed trace given by hand.
- The printed entry: `env -i` with exactly the ten settings; the wrapper with `-I -B` and the same arguments; 09:00,
  not at load. Printing it runs and writes nothing, and `plutil` accepts it.
- In every scenario: the wrapper's trace and alerts hold no fact, posting text, name or home path; it writes only its
  trace, alerts, lock and the helper's run; nothing new appears in `~/Library`.
- The first rehearsal found one fault, since fixed: two starts in the same second collided on the trace's name. The
  wrapper now waits for the next second, and never overwrites a trace.

### 8.3 The launchd entry

The wrapper prints its own entry (`--print-launchd-plist`), so the entry always carries exactly the pinned arguments:

| Setting | Value |
|---|---|
| Kind | a user agent (`~/Library/LaunchAgents/ai.internpilot.daily.plist`): it runs only while the owner is logged in |
| Schedule | `StartCalendarInterval` 09:00 in the Mac's time zone, which is +0800; not at load |
| A missed start | if the Mac is asleep at 09:00, launchd starts the job at the next wake, and several missed starts become one (`man launchd.plist`, `StartCalendarInterval`). The once-a-day rule keeps it to one run |
| Program | `/usr/bin/env -i` with exactly the run's ten settings (both live-read switches off, `SUBMISSION_MODE=disabled`, email disabled), then the venv Python with `-I -B`, the wrapper and its arguments |
| Output | `live_evidence/launchd-daily.out.log` and `.err.log`: counts only |

### 8.4 The blocks (NOT APPROVED; nothing is installed)

Block A-1 (checks; offline):

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
P=${HOME}/Library/LaunchAgents/ai.internpilot.daily.plist
print -r -- "d75c499f8274bdf664cc2634baa7f67df899813b218ecbf793849ee80aba6a4e  ${H}/helper/daily_scheduled_v1.py" | shasum -a 256 -c
print -r -- "9344f3b709587a1b0fed21d57abd1011b55f2066850541baa33e505fac0c4bd9  ${H}/helper/c2_daily_run_v4.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
date +%z
ls ${P}
```

- **Expected:** three `OK` lines; `+0800`; and `ls` reporting no such file, because nothing is installed.

Block A-2 (one supervised start by hand, in the Terminal; gate A2, its own approval). It is block N-2 through the
wrapper:

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/daily_scheduled_v1.py --root ${R} --helper ${H}/helper/c2_daily_run_v4.py --expect-helper-sha 9344f3b709587a1b0fed21d57abd1011b55f2066850541baa33e505fac0c4bd9 --export ${H}/7f40ab8 --expect-digest 15749aa97f95db3e919221ce4867a57ca2e44279f002ec2292b1c5fefea9ff5d --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.c3-20261126T112812Z.json --expect-profile-sha 9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb --postings c2_postings.json --resolutions owner_resolutions.json
```

Block A-3 (install; gate A3, its own approval). The first command prints the entry into place; it runs nothing:

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin ${PY} -I -B ${H}/helper/daily_scheduled_v1.py --print-launchd-plist --root ${R} --helper ${H}/helper/c2_daily_run_v4.py --expect-helper-sha 9344f3b709587a1b0fed21d57abd1011b55f2066850541baa33e505fac0c4bd9 --export ${H}/7f40ab8 --expect-digest 15749aa97f95db3e919221ce4867a57ca2e44279f002ec2292b1c5fefea9ff5d --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.c3-20261126T112812Z.json --expect-profile-sha 9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb --postings c2_postings.json --resolutions owner_resolutions.json > ${P}
```

```zsh
/usr/bin/plutil -lint ${P}
launchctl bootstrap gui/$(id -u) ${P}
launchctl print gui/$(id -u)/ai.internpilot.daily | grep -E "state =|runs =|last exit code"
```

- **Expected:** `OK` from `plutil`; no output from `bootstrap`; then the state (`not running`), `runs = 0`.
- **Not tried by the builder:** the two `launchctl` lines, because nothing may be installed. The first command and
  `plutil` were tried as written, with `P` set to a scratch file: 10 settings, `-I -B`, 09:00, not at load.

Block A-4 (uninstall: the stop switch; gate A4, tried once):

```zsh
launchctl bootout gui/$(id -u)/ai.internpilot.daily
mv ${HOME}/Library/LaunchAgents/ai.internpilot.daily.plist ${HOME}/.Trash/ai.internpilot.daily.plist
```

**The softer switches,** which need no `launchctl`:

| To | Command |
|---|---|
| pause the daily run | `touch ${R}/private/internpilot2/PAUSE_DAILY` |
| resume | `rm ${R}/private/internpilot2/PAUSE_DAILY` |
| mark a cut-off run as checked | `touch ${R}/private/internpilot2/live_evidence/c3-daily_<stamp>.checked` |
| remove an earlier run's lock, after checking its trace | `rm -r ${R}/private/internpilot2/locks/daily.lock` |

### 8.5 Risks and limits

- **The Mac is off at 09:00:** the run is skipped that day; asleep: it runs at the next wake.
- **The owner is logged out:** a user agent does not run.
- **Finder files in a run folder:** no longer a problem (section 3).
- **An input changes** (the profile, the registry's pinned parts, the export, the helper): the run refuses and
  alerts until the entry is printed again with the new pins. That is deliberate.
- **Notifications from `osascript`** may need the owner to allow them once in System Settings. The alert file and
  the trace are written either way.
- **A run that may not have finished is never repeated blindly:** steps 2 and 3 stop the next start until the owner
  has looked.

## 9. Blockers and decisions, in one list

| | What | Who |
|---|---|---|
| 1 | Review this package, the 010 proposal and the three helpers | the P4.4 session |
| 2 | The full term scan with the private lists (section 5.2), then the scanned head for S6-0 | the P4.4 session |
| 3 | The push and the draft pull request (S6) | the owner, own approval |
| 4 | The optional local purge of the remediated commit (section 5.5) | the owner |
| 5 | The next supervised run with helper v4 (N-1, N-2), after a read-only preview | the owner, own approval |
| 6 | A board for the controlled discovery, and the run (D-1, D-2) | the owner, own approval |
| 7 | The email provider (E1) and a go-ahead for the live sender (E2): **blocks any real test email** | the owner |
| 8 | Supervised starts through the wrapper (A-2), then installing the entry (A-3) and trying the stop switch (A-4) | the owner, each its own approval |
| 9 | The database cap: which of section 4.5's choices; if 010 is to be applied, a live gate for it and a new live connection | the owner |
| 10 | Still open from before: R1, the browser check of the review pages; posting 1's duration before any application | the owner |

## 10. After the P4.4 review (1 Dec 2026): the owner's direction, a privacy fix, and the scan

**Appended on 1 Dec 2026.** Sections 1 to 9 and the appendices stay as written. Recorded from the P4.4 session's
message, with the builder's own checks where stated. Positions only: no employer, title or posting text.

### 10.1 In short

| What | Result |
|---|---|
| The P4.4 review of `9516428..5caeb5b` | the package is sound; one privacy fix was needed before any push |
| The fix | commit `5d53812`: two posting texts in the screening tests replaced with new synthetic wording. Tests only |
| The source and the frozen copy | unchanged: no file under `agents/src` or `packages/cv-builder` differs from `7f40ab8`; the export's digest stands |
| Section 5.2's expected result | **did not hold as written.** The full scan printed findings; the triage found all of them false or already public. The scan tool is now revision 2 (section 10.4) |
| S6 | **waits** for the owner's decision on the two earlier lines (section 10.3) and for the P4.4 session's scans of the new head |

### 10.2 The owner's direction

Pasted in the P4.4 session on 1 Dec 2026, received before 10:40 (+08). Verbatim as relayed, with the employer
bracketed:
- "I accept the latest progress report and the completion of the C3 CV content review."
- "Keep the following items closed: C3 CV content acceptance. CV positioning optimization. Pending CV drafts and
  summaries. [Posting 3] CV V2 selection. Existing reviewed application package. Do not reopen CV optimization
  unless there is a material factual, privacy, eligibility or document integrity issue. Preserve all approved CV
  versions and application history."
- "Continue the already approved feature-freeze tasks: 1. Database-level daily CV cap of 10, using Singapore local
  time, counting new and revised versions but not reused CVs. Ensure concurrency safety and idempotency. 2. Safe
  Finder metadata handling without weakening existing validation. 3. Secure GitHub synchronization preparation. 4.
  Controlled live discovery preparation. 5. Notification testing preparation. 6. Daily automation preparation."
- "Before GitHub synchronization, verify that all commits, trees and refs intended for push are free of private
  candidate data, private JD text, credentials and generated personal CVs. Confirm that the rewritten history
  preserves the intended final code and frozen build integrity. Do not push backup refs or obsolete branches. No
  unnecessary local history destruction is required."
- "Do not start a new major architecture or feature-development cycle. Prepare the simplest safe workflow for
  reviewing externally researched opportunities alongside InternPilot's native discovery results. Where possible,
  use existing supported input mechanisms and local review queues. If an opportunity falls outside the currently
  supported Singapore internship eligibility model, preserve it in a separate conditional review queue rather than
  bypassing hard eligibility gates. Do not change scoring weights, mandatory requirements or production eligibility
  logic in this readiness phase."
- "The primary objective is now to increase qualified application volume, not to maximize CV customization. Do not
  regenerate CVs unnecessarily."
- "Do not mark any application as submitted without my confirmation. Do not push, deploy, write to production, send
  external notifications, enable scheduled execution or submit applications without the required owner approval."

**The business context, as the P4.4 session relayed it:**
- The search now also covers business, marketing and growth internships, remote and overseas roles, professional
  roles, and fixed-term and project work.
- An external research database holds 81 records, with a shortlist of 14 that needs an application-history review.
- "Academic recognition and employment authorization for alternative working arrangements remain subject to
  confirmation. Do not automatically classify overseas remote professional jobs as eligible internships."

**Who does what:**
- The one consolidated readiness report (parts A to J) is the P4.4 session's.
- The owner's expanded research is handled by the P4.4 session privately, with no code.
- The five postings' package stays closed.

**What it means for this package:**

| The owner's wording | In this package |
|---|---|
| a cap of 10, Singapore local time, new and revised versions counted, reused CVs not; concurrency-safe and idempotent | proposal 010 as built (section 4): one slot per CV version, so a reused CV reserves nothing. Confirmed by the review (section 10.5) |
| Finder metadata handled without weakening validation | helper v4 (section 3): any other unexpected file is still refused |
| commits, trees and refs free of private data, private JD text, credentials and generated CVs | **not yet true for JD text:** two earlier lines (section 10.3). Everything else checked clean (sections 10.4, 10.5) |
| no backup refs or obsolete branches pushed | the S6 blocks push one explicit refspec (section 5.4): no tag and no other branch goes |
| no unnecessary local history destruction | the purge of section 5.5 stays unused unless the owner asks for it |
| no scheduled execution, push, deploy, production write or notification without approval | unchanged: every block here is NOT APPROVED until the owner approves that step |

### 10.3 The privacy fix: two test lines

**What the P4.4 session's supplementary scan found.** Two lines added inside the push range shared eight-word runs
with the descriptions of real shortlisted postings:

| Line, at `5caeb5b` | Added by | What it was |
|---|---|---|
| `agents/tests/screening/test_c3_credit_bearing.py:30` | `40012bf` | the duration text of one test: nearly a posting's sentence |
| `agents/tests/screening/test_c3_parser.py:101` | `282244e` | the text of the OR-group test: the first 13 words of a posting's sentence |

- **How they got there:** both go back to phrases quoted to the builder during the C3 work, which the builder then
  used as test text. Both files' headers said their wording was synthetic; for these two lines that was wrong.
- **The older matches in the tree** are a generic degree phrase in synthetic cases and Stripe text in the P3
  fixtures, both on GitHub already.

**The fix, commit `5d53812` (tests only):**

| File | Change | The test's intent, unchanged |
|---|---|---|
| `test_c3_credit_bearing.py` | a new synthetic duration sentence: another duration, another start month, another sentence shape, still credit-bearing. The title used with it is now a constant with the matching period | the period check does not read the credit-bearing status, and the school check infers no duration from it |
| `test_c3_parser.py` | a new lead-in and another tool list for the "one or more of" group | the group is met by its one verified member; the other members become examples; the skill check passes |

- Both new texts take the same paths through the parser as the old ones. The first: a stated period inside the
  availability, and a stated minimum duration. The second: one OR group met by a verified member (the old text
  named five tools, two of them verified; the new one names four, one of them verified).
- **Checks:** the whole suite 1,377 passed, 40 skipped, 0 failed; `mypy --strict` clean on 78 files; `ruff` clean.
  The database tests on the other grant pictures were not run again: no source file and no database test changed.

**What the fix does not do.**
- The two earlier lines are still in the two commits that added them, and those commits are in the push range. A
  new commit cannot take them out.
- Rewriting those two commits is **the owner's decision**, which the P4.4 session is putting to them. History is
  not rewritten here.
- Until that is decided, the range is not free of that wording, and S6 does not start.
- The pull request text (`56_S6_PULL_REQUEST_BODY.md`) says the branch holds no posting. It is to be read again
  after the decision.

**Left as they are:** lines 110 and 125 of the parser test share a six-word generic lead-in with the earlier line.
That is below the eight-word rule, and they were not flagged.

**The builder's lesson,** which widens report 55, section 31.3: wording quoted from a real posting or CV never
becomes test text, even lightly reworded. Test text is written new, with other numbers, tools and sentence shape.

### 10.4 The scan: section 5.2's expected result, and revision 2 of the tool

**The full run did not print `RESULT: CLEAN`.** With the private registry and postings file, the command of section
5.2 printed `FINDINGS: cv_phrases 22, employers 83, other 4`. The P4.4 session's triage:

| Category | Count | What they were |
|---|---|---|
| employers | 53 | one posting's three-letter employer name, matched without regard to case, found inside lower-case regex text |
| employers | 30 | the product's own name, which the candidate's record lists as a project organisation |
| CV phrases | 16 | one Stripe posting title in old checklist evidence (Stripe's public board; on GitHub already) |
| CV phrases | 6 | a generic seven-word skills or project run, shared with the synthetic registry fixture (on GitHub since `f1e23b9`) and with one new synthetic test constant |
| other | 4 | one Stripe job id in the same old checklist evidence |

- **So: no identity, employer, CV statement or contact data.** The command's rules were too coarse, and section
  5.2's expectation was the builder's error: it had been tried only without the private files.

**Revision 2 of `push_scan.py`** (notes folder `p55-ready/`; not in git; revision 1 is kept beside it as
`push_scan_rev1.py`). Exactly four changes:

| | Change | Why |
|---|---|---|
| 1 | An employer or organisation name of five characters or fewer, all capitals, is matched case-sensitively | a three-letter name no longer matches the same letters in lower-case text |
| 2 | New `--allow-containing WORD`: an organisation whose name contains the word is allowed | for the product's own name |
| 3 | A posting whose employer is allowed adds nothing: not its employer, its title or its requisition id | the titles and job ids of an allowed board (Stripe) may appear |
| 4 | New `--all-locations`: every distinct location on its own line, in the form the reviewed file takes | revision 1 printed only the first twelve of a category |

- It also prints how many names rule 1 covered, how many organisations were allowed and how many postings rule 3
  skipped. Everything else is revision 1: the three things scanned, the lists, locations without the matched text.
- **Tried on a throwaway repository with planted synthetic cases:**
  - the lower-case letters of a short name inside a regex: no match; the short name in capitals: a match;
  - a long all-capital name written in mixed case: still a match;
  - an allowed board's employer, title and job id: no match; another posting's: all three match;
  - the product's name: a match without the new option, none with it.
- **On this repository, without the private files:** the same result as revision 1, `RESULT: CLEAN`.

**The reviewed file** (`push_scan_reviewed.txt`) now has six lines: the two earlier ones and four new ones.

| Location | Why it is there |
|---|---|
| `tree agents/tests/cv/fixtures/registry_synthetic.json:349` and `:378` | the generic skills run in the synthetic registry fixture |
| `commit 059bb5e +agents/tests/cv/test_c3_owner_evidence.py:30` and `tree …:30` | the same run in the new synthetic test constant the triage named |

- **The builder could place four locations, not six.** The two fixture lines follow from the run they share with
  the named test line. Any other location shows only in a run with the private registry.
- **For the rest:** `--all-locations` prints each remaining location in the reviewed file's form, for the P4.4
  session to add after its own look.

**The corrected command** (it replaces section 5.2's; the P4.4 session runs it, because it reads private files):

```zsh
N="${HOME}/Library/Application Support/Claude/side-session-notes/local_5355269f-4413-4181-b6cb-c813bfb419ef/p55-ready"
R=${HOME}/code/internpilot-ai
/usr/bin/python3 -I "${N}/push_scan.py" --repo ${R}/build/p44-gate-d-tooling --base origin/p44/gate-d-tooling --head HEAD --owner-email "${OWNER_EMAIL}" --terms "${N}/push_terms_known.json" --registry ${R}/private/internpilot2/evidence_registry.json --postings ${R}/private/internpilot2/c2_postings.json --allow Stripe --allow-containing InternPilot --allow-email-host supabase.co --allow-email-host supabase.com --allow-email-host greenhouse.io --allow-email-host lever.co --allow-home /Users/Shared --allow-home /Users/alice --reviewed "${N}/push_scan_reviewed.txt" --all-locations
```

- **Expected:** employers 0 and other 0. `cv_phrases` lists only the generic lines the triage has not yet put on
  the reviewed file, if any; once they are there, `RESULT: CLEAN`.
- **This scan does not look for posting descriptions.** It checks employers, titles and job ids from the postings
  file. The two lines of section 10.3 were found by the P4.4 session's supplementary scan, which stays part of
  the check before a push.

### 10.5 The review's other results, as relayed

| Checked by the P4.4 session | Result |
|---|---|
| The suite, an independent clean run on `5caeb5b` | 1,377 passed, 40 skipped, 0 failed; the 010 tests on 2026 grants with 009: 10 passed |
| Proposal 010 against the owner's wording | meets it: the Singapore date is computed in the database; one slot per CV version; the eleventh is refused under a row lock (14 concurrent callers take 10); a repeated reservation returns "already" |
| The run's wiring | plans against the larger count, reserves before each CV, fails closed |
| Helper v4 against v3 | only the Finder-metadata skip; any other extra file is still refused; the copy uses the filtered list |
| Discovery helper v2 against V2 | only the pinned profile |
| Scheduler wrapper v1, read in full | the lock, the cut-off rule, once a day, the pinned helper, the alert text made safe for `osascript`: no finding |
| The helpers' and the sandbox profile's SHA-256 | equal section 2's |
| The frozen copies `bcab860`, `1ddfc18`, `9ea55a5` and `7f40ab8` | each equals its commit's `agents/src` and `packages/cv-builder`, and its pinned digest (`9ea55a5` equals `cefc258`'s tree) |
| The rewritten history | the trees of `cefc258` and `9516428` equal the former ones; the branch is a fast-forward of `44fc212`; `agents/src` is unchanged from `7f40ab8` to the head |
| Credentials | no secret-shaped string is added by any commit in the range; the live project ref 0; deployment ids 0 |
| Generated documents | no binary change in the range; none of the 42 added files is a document, archive, image or key file |
| Identity | 0 for the candidate's name, login names, surname, phone, profile handle and contact address |
| The redraft claim of section 3 | holds: a used `redraft_cv` decision is skipped, so posting 3 stays at version 2 |

**Refs, checked by both sessions (read-only, local):**
- no push setting exists: no `push.*`, no push refspec, no mirror;
- one tag, an annotated backup tag, already reachable from the pushed head;
- eight local branches, five of them local-only;
- the S6 blocks push one explicit refspec, so no tag and no other branch goes.

### 10.6 Where S6 stands, and what changes in the earlier sections

| Section | As written | Now |
|---|---|---|
| 5.1 | 78 commits after the pushed head at `1f86ff6` | 81 with this note's commit; the scans are repeated on the final head |
| 5.2 | the full run is expected to print `RESULT: CLEAN` | corrected in section 10.4: revision 2, a new command, and the reviewed file |
| 5.4, S6-0 | the P4.4 session names the scanned head | unchanged, but only after the owner's decision on the two earlier lines |
| 5.5 | the purge is optional | the owner: no unnecessary local history destruction; it stays unused unless they ask |
| 9 | ten open points | two more, below |

| | What | Who |
|---|---|---|
| 11 | Whether the two earlier lines in `40012bf` and `282244e` need a history rewrite before the push | the owner; the P4.4 session puts the question |
| 12 | The private-list scan and the supplementary scan on the new head; the remaining generic lines onto the reviewed file | the P4.4 session |

## 11. The P4.4 rescans, the owner's decision on the two earlier lines, and the pull request text (1 Dec 2026)

**Appended on 1 Dec 2026.** Sections 1 to 10 and the appendices stay as written. Recorded from the P4.4 session's
messages, with the builder's own read-only checks where stated. Positions only: no employer, title or posting text.

### 11.1 In short

| What | Result |
|---|---|
| The P4.4 rescans of `0cc6d79` | the fix holds; the full term scan prints `RESULT: CLEAN`; the supplementary scan finds only the two old commit lines |
| The owner's decision on those two lines | **"Accept them":** they stay in the history; no rewrite; the fix `5d53812` stands |
| The pull request text | read again and corrected (section 11.4) |
| S6 | **waits** for the scans of this commit's head and for the owner's own approval of the push. The decision above is not that approval |

### 11.2 The rescans of `0cc6d79`

The P4.4 session, 1 Dec 2026, between 11:08:16 and 11:15 (+08) by `date`, on
`0cc6d79f52552ab397fc768c5bbea6199a45d70a`. It first gave the window as 11:08 to 11:20; the end was an estimate,
which it corrected.

| Check | Result |
|---|---|
| The suite, an independent clean run | 1,377 passed, 40 skipped, 0 failed |
| The fix `5d53812` | tests only: `agents/src` and `packages/cv-builder` are unchanged from `7f40ab8`; the export's digest stands; the helpers' SHA-256 are unchanged |
| The term scan, revision 2, with the private registry and postings (section 10.4's command) | `RESULT: CLEAN`, after two more reviewed lines: employers 0, e-mail addresses 0, home paths 0, other 0, masked ids 0; 8 reviewed locations |
| The supplementary scan: credentials | no secret-shaped string is added in the range |
| The supplementary scan: documents | no document, archive, image or key file is added; no binary change |
| The supplementary scan: identity | 0 for the name in both orders, login names, surname, phone, profile handle and contact address |
| The supplementary scan: posting text | the final tree no longer holds the two lines; the only matches added in the range are the two old commit lines of section 10.3 |
| The replacement lines of `5d53812` | 0 shared runs of 5, 6 or 8 words with the eight postings' text |
| The 24 command blocks of this report | all parse; every 40- or 64-character hex token is a known pin; no `!` and no `#`; the push block has no force, tags or all flag |
| The builder's two scanners on `0cc6d79` | clean: 81 commits, 557 files, with both addresses |

- **The two reviewed lines the P4.4 session added:** `tree agents/tests/cv/fixtures/registry_synthetic.json:256` and
  `:273`: generic process wording in the synthetic fixture, on GitHub since `f1e23b9`. They are the two locations
  section 10.4 left to it. The reviewed file now has eight lines.
- **It read the difference between revisions 1 and 2 of the scan tool:** the four rules are as section 10.4 says.

### 11.3 The owner's decision on the two earlier lines

- **The question shown to the owner:** "Accept the two old test lines in local history, or rewrite before pushing?"
- **The owner's answer:** "Accept them". Given in the P4.4 session on 1 Dec 2026 at about 11:15 (+08); the P4.4
  session read the clock at 11:15:31.

| | |
|---|---|
| What it covers | the two lines of section 10.3 stay in the history, in `40012bf` and `282244e`. The fix forward, `5d53812`, stands. No rewrite |
| What it does not cover | the push itself. S6 still needs the owner's own approval, which the P4.4 session asks for next |

**What the owner had in front of them** (the P4.4 session's report, its Git section):
- each line is one fragment, of 9 and of 13 words, of a public posting sentence, with no employer named;
- a rewrite would change 30 commit ids, from `40012bf` to the head;
- the P4.4 session recommended accepting.

**Also in that report, as the owner's to accept with the push:** the reports quote the owner's approvals, and those
quotes state a few non-identifying facts: an availability window, a term end, a credit-bearing status and an
office-tools level. No name, contact, school, employer, CV statement or metric is in the range.

**The builder's check (read-only, local):** from `40012bf` to `0cc6d79` there are 30 commits, 28 of them from
`282244e` on.

### 11.4 The pull request text, read again

`docs/v2/56_S6_PULL_REQUEST_BODY.md` is changed in this commit, so that it stays true with the two fragments in the
history and claims no more than the scans covered:

| Part | As written | Now | Why |
|---|---|---|---|
| What this is | "every commit was scanned before it was made" | before the push, the exact range and every file of the final tree were scanned | not every commit was scanned before it was made: reports 54 and 55 record scans run after a run had ended. And the scans of that time did not look for posting text |
| What it contains | | one more line: the privacy fix `5d53812` | it is part of the range |
| What it does not contain | "No CV, evidence registry, profile, posting, trace or run folder" | the same list as files: no CV file, profile file or postings file | the history holds two posting fragments, and the reports quote a few facts, so only the files are absent |
| What it does not contain | "No secret, token or connection string" | "other than synthetic fixtures in tests" | the tests hold synthetic ones |
| Two things to know (new) | | the two accepted fragments, with no commit named beyond the fix; and the quoted approvals with the kind of facts they state | so that the text hides neither |
| Checks | two privacy scans | three scans, each with what it looks for; what they found; their limit | the supplementary scan is the one that found the fragments |

- **"What they found" repeats the P4.4 session's results on `0cc6d79`.** It is true at the push only if the scans of
  the pushed head give the same results; S6-0 exists for that.
- **The text names no employer other than Stripe,** whose public board the discovery run read.

### 11.5 Status facts

- **The postings,** 1 Dec 2026, 10:53 to 10:55 (+08), one request per posting to the official page or feed:

| Posting | Status |
|---|---|
| 5, 6 and 7 | open |
| 3 | the page returns "not found", twice: likely closed |
| 1 | could not be verified: its site refused automated access |

- **The application package of 26 Nov is unchanged.** A dated private status note sits beside it.
- **The owner's external research file** was handled privately by the P4.4 session, read only: all its records are
  Singapore internships; history and exclusion matches were computed; nothing from it is in git.
- **The read-only preview of the next supervised run,** on the same eight postings, confirms section 3's prediction:
  seen 8, no CV made. Five revisions are available and not made; the redraft decision is recorded as used.
- **The C3 run folder's `cv/` now holds one Finder file** (the builder counted one, by name). So the next run needs
  helper v4 (section 3).

### 11.6 Where S6 stands, and what changes in the earlier sections

| Section | As written | Now |
|---|---|---|
| 3 | the next run's result is a prediction | confirmed by the P4.4 session's read-only preview |
| 5.1 | 78 commits after the pushed head at `1f86ff6`; 81 in section 10.6 | 82 with this commit |
| 10.4 | the reviewed file has six lines; the remaining generic lines are the P4.4 session's to add | eight lines; the full run prints `RESULT: CLEAN` |
| 10.6, point 11 | the owner's decision on the two earlier lines | decided: accepted, no rewrite (section 11.3) |
| 10.6, point 12 | the private-list scan and the supplementary scan on the new head | done on `0cc6d79`; to be repeated on this commit's head |
| Report 55, section 31.5 | posting 3 is priority 2 in the package | the package is unchanged; the posting is likely closed |

**What S6 still needs:**

| | What | Who |
|---|---|---|
| 13 | The scans of this commit's head: the builder's two scanners, then the private-list scan and the supplementary scan; then the scanned head for S6-0 | both sessions |
| 14 | The approval of the push, with the quoted facts of section 11.3 as theirs to accept | the owner |

- **The builder's scans of this commit's head** are run right after it is made. Their result is in the notes folder
  (`p55-ready/`) and in the reply to the P4.4 session; recording it here would need another commit.
- **Every new commit resets the scanned head.** The builder commits nothing more on this branch before the push
  without telling the P4.4 session first.

## Appendix A: the scheduler wrapper, in full

`build/p52-item4/helper/daily_scheduled_v1.py`, 244 lines, SHA-256
`d75c499f8274bdf664cc2634baa7f67df899813b218ecbf793849ee80aba6a4e`. The block below is the file, byte for byte; the
notes folder (`p55-ready/`) holds the same file and its rehearsal.

```python
#!/usr/bin/env python3
"""Scheduled daily run, wrapper v1 (docs/v2/56, section 8): what a launchd entry starts once a day on the owner's Mac.

It decides whether a run is due and safe, picks the seed, starts the reviewed daily-run helper unchanged, and tells the
owner when something needs them. It makes no network connection and reads no posting, profile or CV content.

In order:
  1. pause switch   if private/internpilot2/PAUSE_DAILY exists, nothing is run (exit 0).
  2. lock           private/internpilot2/locks/daily.lock (a folder, created atomically). Held by a live process and
                    younger than two hours: another run is in progress (exit 4). Otherwise a run may not have finished:
                    nothing is run until the owner has checked it and removed the lock (exit 5, alert).
  3. unfinished     a daily-run text trace without its JSON trace means a run was cut off: nothing is run until the owner
                    marks it checked with an empty file c3-daily_<stamp>.checked (exit 5, alert).
  4. seed           the newest COMPLETED daily-run trace; none: refused (exit 2, alert).
  5. once a day     if that run completed on today's local date (Asia/Singapore), nothing is run (exit 0).
  6. helper         its SHA-256 must be the pinned one (exit 2, alert otherwise). It is started with `-I -B` and this
                    process's exact environment, its arguments as given here plus --seed-trace. Its own checks, sandbox,
                    limits and trace apply unchanged.
  7. after          the helper's exit code is this wrapper's; anything but 0 raises an alert; new CVs raise a notice.

Alerts are local: a macOS notification (no personal data) and a one-line file private/internpilot2/alerts/ALERT_<stamp>.txt.
The wrapper's own trace (decisions, trace names, counts, exit codes) is live_evidence/daily-scheduled_<stamp>.txt.
Exit codes: 0 nothing to do, or completed; 1 failed; 2 refused; 3 stopped; 4 another run in progress; 5 owner check needed.

`--print-launchd-plist` prints the launchd entry for exactly these arguments and exits: `env -i` with the run's ten
settings (both live-read switches off), this interpreter with `-I -B`, this file, and the arguments given. It runs
nothing and writes nothing; the owner redirects it into ~/Library/LaunchAgents and loads it (report 56, section 8).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TRACE = re.compile(r"^c3-daily_(\d{8}T\d{6}Z)\.(txt|json)$")
LOCK_MAX_AGE = 2 * 3600          # the helper's own limit is 30 minutes; a lock older than this is never "in progress"
OSASCRIPT = "/usr/bin/osascript"
SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
RUN_ENV = ("LC_ALL=en_US.UTF-8", "PATH=/usr/local/bin:/usr/bin:/bin", "WORKER_MODE=dry_run", "ENABLE_REAL_JOB_FETCH=false",
           "SUBMISSION_MODE=disabled", "DAILY_APPLICATION_LIMIT=0", "MODEL_CALLS_ENABLED=false",
           "EMAIL_DELIVERY_MODE=disabled", f"SOFFICE_BIN={SOFFICE}")


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def traces(evidence: Path) -> tuple[set[str], set[str]]:
    txt, js = set(), set()
    for f in evidence.iterdir():
        m = TRACE.match(f.name)
        if m:
            (txt if m.group(2) == "txt" else js).add(m.group(1))
    return txt, js


def launchd_plist(a: argparse.Namespace, passthrough: list[str], home: str) -> bytes:
    """The launchd entry (a user agent) that starts this wrapper once a day with exactly the given arguments."""
    root = Path(a.root).resolve()
    evidence = root / "private" / "internpilot2" / "live_evidence"
    args = ["/usr/bin/env", "-i", f"HOME={home}", *RUN_ENV, sys.executable, "-I", "-B", str(Path(__file__).resolve()),
            "--root", str(root), "--helper", str(Path(a.helper).resolve()), "--expect-helper-sha", a.expect_helper_sha,
            "--timezone", a.timezone, *passthrough]
    return plistlib.dumps({
        "Label": a.label, "ProgramArguments": args, "StartCalendarInterval": {"Hour": a.hour, "Minute": a.minute},
        "RunAtLoad": False, "ProcessType": "Background",
        "StandardOutPath": str(evidence / "launchd-daily.out.log"), "StandardErrorPath": str(evidence / "launchd-daily.err.log"),
    }, sort_keys=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--print-launchd-plist", action="store_true", help="print the launchd entry for these arguments and exit")
    ap.add_argument("--label", default="ai.internpilot.daily")
    ap.add_argument("--hour", type=int, default=9, help="local hour of the daily start (the Mac's time zone)")
    ap.add_argument("--minute", type=int, default=0)
    ap.add_argument("--root", required=True, help="repository folder whose private/ holds the inputs")
    ap.add_argument("--helper", required=True, help="the reviewed daily-run helper")
    ap.add_argument("--expect-helper-sha", required=True, help="its SHA-256 named in report 56")
    ap.add_argument("--timezone", default="Asia/Singapore")
    ap.add_argument("--notify", choices=("osascript", "none"), default="osascript", help="'none' writes the alert file only")
    a, passthrough = ap.parse_known_args(argv)
    root = Path(a.root).resolve()
    inputs = root / "private" / "internpilot2"
    evidence = inputs / "live_evidence"
    home = os.environ.get("HOME", "")
    if a.print_launchd_plist:
        if not (0 <= a.hour <= 23 and 0 <= a.minute <= 59) or not home or "--seed-trace" in passthrough or "--inner" in passthrough:
            print("REFUSED: give an hour 0-23, a minute 0-59 and HOME, and no --seed-trace or --inner", file=sys.stderr)
            return 2
        sys.stdout.buffer.write(launchd_plist(a, passthrough, home))
        return 0
    if not evidence.is_dir():
        print("REFUSED: private/internpilot2/live_evidence/ was not found under --root; nothing was run")
        return 2
    log = None
    for _ in range(3):              # a trace is never overwritten: a start in the same second waits for the next one
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        try:
            log = open(evidence / f"daily-scheduled_{stamp}.txt", "x", encoding="utf-8")  # noqa: SIM115 (kept open)
            break
        except FileExistsError:
            time.sleep(1.1)
    if log is None:
        print("other scheduled starts in the same seconds; nothing was run")
        return 4

    def say(text: str) -> None:
        text = text.replace(home, "~") if home else text
        log.write(text + "\n")
        log.flush()
        print(text, flush=True)

    def notify(text: str) -> None:
        if a.notify == "osascript":
            clean = re.sub(r"[^A-Za-z0-9 .,:;()_-]", " ", text)[:180]
            subprocess.run([OSASCRIPT, "-e", f'display notification "{clean}" with title "InternPilot"'],
                           check=False, timeout=15, capture_output=True)

    def alert(text: str) -> None:
        (inputs / "alerts").mkdir(exist_ok=True)
        (inputs / "alerts" / f"ALERT_{stamp}.txt").write_text(f"{stamp} {text}\n", encoding="utf-8")
        say("ALERT: " + text)
        notify("Daily run needs you: " + text)

    try:
        say(f"Scheduled daily run, wrapper v1 (report 56), trace daily-scheduled_{stamp}")
        say(f"wrapper sha256 {sha_file(Path(__file__).resolve())}")
        if not (sys.flags.isolated and sys.dont_write_bytecode):
            alert("REFUSED: start the wrapper with python -I -B")
            return 2
        if (inputs / "PAUSE_DAILY").exists():
            say("paused: private/internpilot2/PAUSE_DAILY exists; nothing was run")
            return 0
        if "--seed-trace" in passthrough or "--inner" in passthrough:
            alert("REFUSED: the seed trace is chosen by the wrapper; do not pass --seed-trace or --inner")
            return 2

        lock = inputs / "locks" / "daily.lock"
        lock.parent.mkdir(exist_ok=True)
        try:
            lock.mkdir()
        except FileExistsError:
            pid_file = lock / "pid"
            try:
                pid, age = int(pid_file.read_text().strip()), time.time() - pid_file.stat().st_mtime
            except (OSError, ValueError):
                pid, age = 0, float("inf")
            if pid and alive(pid) and age < LOCK_MAX_AGE:
                say("another run is in progress (the lock is held by a live process); nothing was run")
                return 4
            alert("a run may not have finished: an earlier run's lock is still there. Check the newest trace, then remove "
                  "private/internpilot2/locks/daily.lock")
            return 5
        (lock / "pid").write_text(str(os.getpid()), encoding="utf-8")
        try:
            return run(a, passthrough, root, evidence, say, alert, notify)
        finally:
            (lock / "pid").unlink(missing_ok=True)
            lock.rmdir()
    finally:
        log.close()


def run(a: argparse.Namespace, passthrough: list[str], root: Path, evidence: Path, say, alert, notify) -> int:  # type: ignore[no-untyped-def]
    txt, js = traces(evidence)
    cut_off = sorted(s for s in txt - js if not (evidence / f"c3-daily_{s}.checked").exists())
    if cut_off:
        alert(f"a run may not have finished: trace c3-daily_{cut_off[-1]} has no result. Check it, then mark it checked")
        return 5
    done: list[str] = []
    for s in sorted(js):
        try:
            if json.loads((evidence / f"c3-daily_{s}.json").read_text(encoding="utf-8")).get("verdict") == "COMPLETED":
                done.append(s)
        except (OSError, ValueError):
            continue
    if not done:
        alert("REFUSED: no completed daily run to seed from")
        return 2
    seed = done[-1]
    tz = ZoneInfo(a.timezone)
    today = datetime.now(tz).date()
    seed_day = datetime.strptime(seed, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).astimezone(tz).date()
    if seed_day == today:
        say(f"a run already completed today ({today}, {a.timezone}): c3-daily_{seed}; nothing was run")
        return 0
    helper = Path(a.helper).resolve()
    if not helper.is_file() or sha_file(helper) != a.expect_helper_sha:
        alert("REFUSED: the daily-run helper is missing or is not the reviewed one")
        return 2
    say(f"seed: c3-daily_{seed} (completed on {seed_day}); helper sha256 {a.expect_helper_sha[:12]}…: the reviewed one")
    cmd = [sys.executable, "-I", "-B", str(helper), "--root", str(root), *passthrough, "--seed-trace", f"c3-daily_{seed}.json"]
    proc = subprocess.Popen(cmd, env=dict(os.environ))

    def stop(_sig: int, _frm: object) -> None:      # launchd's stop or Ctrl-C: let the helper end its own run cleanly
        proc.send_signal(signal.SIGINT)

    old = {s: signal.signal(s, stop) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        code = proc.wait()
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    new = sorted(traces(evidence)[1] - js)
    name, verdict, made = (f"c3-daily_{new[-1]}" if new else "none"), "no verdict", 0
    if new:
        try:
            d = json.loads((evidence / f"{name}.json").read_text(encoding="utf-8"))
            verdict = str(d.get("verdict"))
            made = len(((d.get("outputs") or {}).get("run_report") or {}).get("cv_packages") or [])
        except (OSError, ValueError):
            pass
    say(f"helper exit code {code}; trace {name}; verdict {verdict}; CV versions made {made}")
    if code != 0:
        alert(f"the daily run ended with {verdict} (exit code {code}); see trace {name}")
    elif made:
        notify(f"{made} new CV version(s) are ready for your review")
    return code


if __name__ == "__main__":
    sys.exit(main())
```

## Appendix B: the two helper changes, as differences

**Daily run helper v4 against v3** (`c2_daily_run_v3.py`, `d67040b4…`; v4 `9344f3b7…`):

```diff
--- c2_daily_run_v3.py
+++ c2_daily_run_v4.py
@@ -1,6 +1,10 @@
 #!/usr/bin/env python3
-"""C3 run helper v3 (docs/v2/55): one supervised daily run on the C3 code, all local, with CVs, inside a deny-network
-sandbox. As C2 v2 (docs/v2/54), with three changes: the CV cap may be up to 10; the owner's resolutions file is an
-optional input; and the run is seeded from the last completed run folder (its state.json and cv/ folder, checked
-against that run's trace) instead of V2's, so CVs already made are known and not made again.
+"""Daily run helper v4 (docs/v2/56, section 3): one supervised daily run, all local, with CVs, inside a deny-network
+sandbox. As helper v3 (docs/v2/55, section 19), with one change: operating-system metadata in the seed run's cv/ folder
+(Finder's `.DS_Store`, AppleDouble `._*` files and `.localized`) is skipped: never copied, never compared, and counted
+in the trace. Any other file the seed trace does not account for is still refused (requirement (b), section 26.5).
+
+As in v3: the CV cap may be up to 10; the owner's resolutions file is an optional input; and the run is seeded from the
+last completed run folder (its state.json and cv/ folder, checked against that run's trace), so CVs already made are
+known and not made again.
 
@@ -64,2 +68,10 @@
 PROBE_TARGETS = ("remote:*:9", DNS_SOCKET)
+
+
+FINDER_NAMES = (".DS_Store", ".localized")     # with AppleDouble files ("._" + a name): operating-system metadata
+
+
+def finder_metadata(name: str) -> bool:
+    """Finder's view settings and AppleDouble resource forks: written by macOS when a folder is opened, never CV data."""
+    return name in FINDER_NAMES or name.startswith("._")
 
@@ -320,4 +332,5 @@
         raise Refused("the seed trace does not record a completed run with its state.json")
-    seed_files = ["state.json"] + sorted(p.relative_to(seed_dir).as_posix() for p in (seed_dir / "cv").rglob("*")
-                                         if p.is_file()) if (seed_dir / "cv").is_dir() else ["state.json"]
+    listed = sorted(p for p in (seed_dir / "cv").rglob("*") if p.is_file()) if (seed_dir / "cv").is_dir() else []
+    skipped = [p for p in listed if finder_metadata(p.name)]
+    seed_files = ["state.json"] + [p.relative_to(seed_dir).as_posix() for p in listed if not finder_metadata(p.name)]
     before = {f: _sha_file(seed_dir / f) if (seed_dir / f).is_file() else None for f in seed_files}
@@ -330,4 +343,6 @@
     # counts and a digest only: CV file paths name the candidate, the employer and the role, so they never enter the trace
-    data["seed"] = {"trace": a.seed_trace, "folder": seed_rel, "files": len(seed_files), "tree_sha256_before": tree_digest(before)}
-    ok("seed run", f"state.json and {len(seed_files) - 1} CV files match the seed trace ({seed_rel}); it is only read")
+    data["seed"] = {"trace": a.seed_trace, "folder": seed_rel, "files": len(seed_files), "tree_sha256_before": tree_digest(before),
+                    "finder_metadata_skipped": len(skipped)}
+    ok("seed run", f"state.json and {len(seed_files) - 1} CV files match the seed trace ({seed_rel}); it is only read"
+       + (f"; {len(skipped)} Finder metadata file(s) skipped, not copied" if skipped else ""))
 
@@ -504,3 +519,3 @@
     ap.add_argument("--export", required=True, help="the reviewed export (agents/src and packages/cv-builder)")
-    ap.add_argument("--expect-digest", required=True, help="the export digest named in report 55")
+    ap.add_argument("--expect-digest", required=True, help="the export digest named in report 56")
     ap.add_argument("--sandbox-profile", required=True, help="the deny-network profile (build/p52-item4/t2/c2-offline.sb)")
@@ -523,5 +538,5 @@
     trace = Trace(evidence / f"{TRACE_PREFIX}_{stamp}.txt", os.environ.get("HOME", ""))
-    data: dict[str, Any] = {"trace_version": 3, "stamp": stamp, "run_folder": f"c2_run/{stamp}", "checks": [],
+    data: dict[str, Any] = {"trace_version": 4, "stamp": stamp, "run_folder": f"c2_run/{stamp}", "checks": [],
                             "helper_sha256": _sha_file(Path(__file__).resolve())}
-    trace.line(f"C3 supervised daily run, helper v3 (report 55), trace {TRACE_PREFIX}_{stamp}")
+    trace.line(f"Supervised daily run, helper v4 (report 56), trace {TRACE_PREFIX}_{stamp}")
     trace.line(f"helper sha256 {data['helper_sha256']}")
@@ -543,3 +558,3 @@
         trace.line(f"seed: the seed run's state.json and {len(ctx['seed_files']) - 1} CV files copied into the new folder "
-                   "(the seed folder only read)")
+                   f"(the seed folder only read; Finder metadata skipped: {data['seed']['finder_metadata_skipped']})")
         inner_env = {**os.environ, "SOFFICE_BIN": f"{SOFFICE} -env:UserInstallation=file://{run_dir}/lo-profile"}
```

**Discovery helper v2 against the V2 helper** (`v2_discovery_run.py`, `8c483365…`, quoted in full in report 51,
appendix A; v2 `cba3565e…`):

```diff
--- v2_discovery_run.py
+++ discovery_run_v2.py
@@ -1,3 +1,6 @@
 #!/usr/bin/env python3
-"""V2 supervised discovery run (docs/v2/51): one Greenhouse board through the daily run's own path, GET only.
+"""Supervised discovery run, helper v2 (docs/v2/56, section 6): one Greenhouse board through the daily run's own path,
+GET only. As the V2 helper (docs/v2/51), with one change: the screening profile is named and pinned (`--profile`,
+`--expect-profile-sha`), as the daily run helpers do, so a discovery run screens with the approved profile version and
+not with whatever `screening_profile.json` holds.
 
@@ -43,3 +46,3 @@
 ENV_PLAIN = {"HOME", "LC_ALL", "PATH"}
-INPUTS = ("screening_profile.json", "evidence_registry.json", "history_manifest.json")
+INPUTS = ("evidence_registry.json", "history_manifest.json")       # the profile is named by --profile
 MAX_REQUESTS = 60          # 1 full board + 1 listing + 50 descriptions = 52 at most in a normal run
@@ -213,4 +216,5 @@
     import internpilot.privacy as privacy
+    import internpilot.screening.profile as prof
     import internpilot.sources.greenhouse as gh
-    for mod in (internpilot, dr, config, net, privacy, gh):
+    for mod in (internpilot, dr, config, net, privacy, prof, gh):
         if src not in Path(str(mod.__file__)).resolve().parents:
@@ -244,2 +248,16 @@
     inputs = root / "private" / "internpilot2"
+    try:
+        profile_path = privacy.private_path(inputs / a.profile, root / "private", must_exist=True)
+    except privacy.PrivatePathError as e:
+        raise Refused(str(e)) from e
+    if profile_path.parent != inputs.resolve():
+        raise Refused(f"{Path(a.profile).name} must be directly in private/internpilot2/")
+    try:
+        profile = prof.load_profile(profile_path)
+    except prof.ProfileError as e:
+        raise Refused(str(e)) from e
+    data["profile"] = {"file": profile_path.name, "version": profile.profile_version, "sha256": profile.sha256()}
+    if profile.sha256() != a.expect_profile_sha:
+        raise Refused("the profile fingerprint differs from --expect-profile-sha")
+    ok("profile", f"{profile_path.name}, version {profile.profile_version}, fingerprint {profile.sha256()}")
     missing = [n for n in INPUTS if not (inputs / n).is_file()]
@@ -262,3 +280,4 @@
     ok("database", "no database driver loaded; no database credential in the environment")
-    return {"dr": dr, "net": net, "settings": s, "token": token, "ref": ref, "inputs": inputs, "run_dir": run_dir}
+    return {"dr": dr, "net": net, "settings": s, "token": token, "ref": ref, "inputs": inputs, "run_dir": run_dir,
+            "profile": profile_path}
 
@@ -341,3 +360,5 @@
     ap.add_argument("--export", required=True, help="the reviewed export (holds agents/src)")
-    ap.add_argument("--expect-digest", required=True, help="the export digest named in report 51")
+    ap.add_argument("--expect-digest", required=True, help="the export digest named in report 56")
+    ap.add_argument("--profile", required=True, help="a profile file name in private/internpilot2/ (the approved version)")
+    ap.add_argument("--expect-profile-sha", required=True, help="the approved profile's fingerprint")
     ap.add_argument("--board", action="append", required=True, metavar="BOARD[=Company]")
@@ -353,5 +374,5 @@
     trace = Trace(evidence / f"v2-discovery_{stamp}.txt", os.environ.get("HOME", ""))
-    data: dict[str, Any] = {"trace_version": 1, "stamp": stamp, "checks": [],
+    data: dict[str, Any] = {"trace_version": 2, "stamp": stamp, "checks": [],
                             "helper_sha256": _sha_file(Path(__file__).resolve())}
-    trace.line(f"V2 discovery run (report 51), trace v2-discovery_{stamp}")
+    trace.line(f"Supervised discovery run, helper v2 (report 56), trace v2-discovery_{stamp}")
     trace.line(f"helper sha256 {data['helper_sha256']}")
@@ -368,4 +389,4 @@
         inputs = ctx["inputs"]
-        argv2 = ["--greenhouse", ctx["ref"], "--profile", str(inputs / INPUTS[0]), "--registry", str(inputs / INPUTS[1]),
-                 "--history", str(inputs / INPUTS[2]), "--state-dir", str(ctx["run_dir"]), "--no-cv"]
+        argv2 = ["--greenhouse", ctx["ref"], "--profile", str(ctx["profile"]), "--registry", str(inputs / INPUTS[0]),
+                 "--history", str(inputs / INPUTS[1]), "--state-dir", str(ctx["run_dir"]), "--no-cv"]
         data["daily_run_options"] = ["--greenhouse <board>", "--profile", "--registry", "--history", "--state-dir", "--no-cv"]
```

# 30 · P4.4 Gate F: the staging project is deleted — closure report

24 Nov 2026 · local branch `p44/gate-d-tooling`. Tool commit `9f51708`, run from the git-ignored export
`build/p44-staging-validator/9f51708`; manifest commit `c4b05f6`; this report is in the following docs commit. Nothing
was pushed, merged or deployed. The live project was not contacted.

**Decision: THE STAGING PROJECT IS DELETED, AND THE DELETION IS CONFIRMED BY EVIDENCE.** Two local steps remain, both
prepared and both the owner's to run: removing the local staging secrets, and the final archive (section 6). G-F is
fully closed once they are done; an addendum will record them.
*Both were done the same day and verified: G-F IS CLOSED, and with it P4.4 (section 12).*

## 1. Runs

Every command that contacted staging was run by the owner. Everything below was read from the files afterwards.

| When (UTC, 24 Nov) | Step | Result | Evidence |
|---|---|---|---|
| 01:38:28 | Final read-only record, `ge-status` | 78/78; end state unchanged | `ge-status_20261124T013853Z.json` |
| 01:41:16 and 01:41:25 | First archive and branch bundle | written; `verify` 9 of 9 | `p44_staging_20261124T014116Z.tar.gz`, `p44_branch_20261124T014125Z.bundle` |
| about 01:42 | READY TO DELETE reported | | report 29, section 10 |
| about 01:44 | Owner: a first statement that the project was deleted | | |
| 01:44:48, 01:46:25, 01:53:26 | `gone`, three times | **not passed**: the project still answered | three `staging-gone_…` records |
| between 01:53:26 and 01:56:44 | The project stopped answering | | the records before and after |
| 01:56:44 | `gone` | **11/11 PASS** | `staging-gone_20261124T015653Z.json` |
| afterwards | Owner: `internpilot-staging-db` (`fhesnztfbkaadowriabk`) deleted through the Supabase Dashboard | | the owner's request for this report |

The two page views that report 27 left open were attempted once more before the final record and left no trace (report
29, section 9). They can no longer be done and are closed as **not done**.

## 2. Identity and deletion evidence

| Question | Answer | Source |
|---|---|---|
| Which project did the owner approve as staging? | ref `fhesnztfbkaadowriabk`, pooler host `aws-0-ap-southeast-1.pooler.supabase.com` (Singapore), user `postgres.<ref>` | the approval record of 20 Nov, unchanged since |
| Which project did every check target? | the same one: 9 of 9 checks before connecting, in all four runs, with "not a production identifier" among them | the four records |
| What did the database endpoint answer at 01:56:44? | `(ENOTFOUND) tenant/user postgres.fhesnztfbkaadowriabk not found`, on all four connection attempts | `db_probe` |
| What did the API host answer? | HTTP 410, "Project removed." | `api_probe` |
| What did they answer three minutes earlier? | the database accepted the connection; Auth returned its settings (HTTP 200) | the record of 01:53:26 |

- **The change is the deletion.** The same two addresses went from serving normally to "no such tenant" and "Project
  removed" within about three minutes, at the time the owner deleted the project.
- **Deleted, not paused.** Plan 28 expected that the check could not tell the two apart. Here the platform says it
  itself: the API host answers "Project removed." The owner's statement says the same.
- **The three earlier records are kept.** They show that a statement alone was not taken as proof: the first one was
  made before the project was gone.
- **No record holds a secret,** by value or by shape.

## 3. The live project stayed outside

- **Nothing here ever contacts it.** Every staging command first checks that its target is not a production
  identifier, against the owner's denylist and the production env files. All four `gone` runs passed that check.
- **The clean-up cannot reach it.** It removes five named things inside `private/internpilot2/staging/` and nothing
  else (section 5). A test fails if that list grows.
- **Its files are untouched,** by modification time and without reading them: `agents/.env` and `agents/.env.save`
  (25 Oct), `apps/web/.env.local` (26 Oct), and the production denylist (20 Nov).
- **What only the owner can see:** that `internpilot-dev` (Sydney) is still in the dashboard's project list. The
  evidence shows that the project removed was staging; it cannot show anything about another project.

## 4. What is saved

| Piece | State |
|---|---|
| Evidence index, `docs/v2/P44_EVIDENCE_INDEX.json` | committed in `c4b05f6`: 45 files (43 evidence, 2 config), 2,101,697 bytes, 29 run records |
| First archive, `p44_staging_20261124T014116Z.tar.gz` | verified before the deletion: the 39 evidence files of that moment and both config files, byte for byte |
| Branch bundle, `p44_branch_20261124T014125Z.bundle` | verified: this branch at `ee467af` |
| Final archive and bundle | to be written after the clean-up (section 6); they add the four `gone` records, the clean-up record and the later commits |
| Second copy, on a medium of the owner's choosing | the owner's; not verifiable from here unless `verify --archive <path>` is run on it |

The evidence folder itself is never modified or removed. The audit reports are in git: reports 11 to 30.

## 5. The local clean-up: what goes, what stays

Prepared, not run. As a dry run on the real files it passes all four of its conditions: plain files only, a passing
`gone` record for this project, an archive that holds every earlier evidence file unchanged, and no secret in any of
the 45 evidence and config files.

**Removed by `retire --execute-retire`. All of it belongs to the deleted project:**

| File or folder, under `private/internpilot2/staging/` | What it holds | Why it can go |
|---|---|---|
| `staging.env` | the database password, the publishable key and the secret key | the project and its keys no longer exist |
| `ge_owner_login_4bcdc49c.json`, `ge_owner_login_ede09ab0.json` | the passwords of the two synthetic owners | those users were deleted with the project |
| `ge_files_4bcdc49c/`, `ge_files_ede09ab0/` | five synthetic test files each | the tool regenerates them at any time |

**Kept, unmodified:**

| What | Why |
|---|---|
| `private/internpilot2/staging_evidence/` (43 files, and the clean-up's own record) | the audit evidence |
| `staging/APPROVED_TARGET.json` | the owner's approval of the staging target: identifiers only, no secret |
| `staging/prod-ca-2021.crt` | Supabase's public root certificate |
| `private/internpilot2/archive/` | the archives and bundles |
| `private/internpilot2/targets/production_targets.json` | the production denylist, needed by every future staging tool |
| the other folders under `private/` | earlier phases; outside G-F and never read by it |

**Also temporary, outside `private/`:**

- **The exports.** Seven folders under `build/p44-staging-validator/`, each reproducible from its commit. Their
  removal was approved for the end of the gate (plan 28, item 8); `9f51708` is needed until the final archive.
- **The session's scratch folder,** which the system clears: helper scripts, test logs, and copies of the web app's
  page lists. It holds no secret.

**No other copy** of the staging env file or of a login file exists in the repository by name, and no tracked file
contains a staging secret (478 files scanned on 24 Nov).

**After the clean-up** every staging command refuses with "the staging env file does not exist". A later staging
project starts again at gate B, with a new approval.

## 6. The two remaining steps (owner-run, local, no contact)

1. **The clean-up.** Expected: 6 checks, and a record `staging-retired_<UTC>.json` naming what was removed.

   ```bash
   PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/9f51708/scripts/staging_close.py --repo-root ~/code/internpilot-ai --expect-ref fhesnztfbkaadowriabk retire --execute-retire
   ```

2. **The final archive and bundle:** the same command line with `archive`, then with `bundle`, in place of
   `retire --execute-retire`. The archive then takes only files whose hashes the clean-up recorded as scanned.

Then I regenerate and commit the index, run `verify`, remove the exports, and add the closing addendum.

## 7. Records updated with this report

- **`db/release/sequence.json`:** "applied on staging" is now "validated on the disposable staging project (gate,
  date), deleted at G-F (24 Nov 2026)". 009, 007 and 008 remain "not applied to the live project"; 001-006 are on the
  live project by its last recorded read. Its test follows. 740 worker tests and the 312 database tests of the staging
  profile pass.
- **The operations notes** say that the staging project is gone and where a later one starts.

## 8. P4.4 in one table

| Gate | What | Result on staging | Date | Reports |
|---|---|---|---|---|
| A | Offline safety hardening | no hosted contact | 20 Nov | 11 |
| B | Disposable project; read-only connection | 16/16 | 20 Nov | 12 |
| C1 | Staging marker | 44/44 | 20 Nov | 13, 14 |
| C2 | Migrations 001-006 | 59/59 | 21 Nov | 15 |
| C3 | 009, least privilege | 83/83 | 21 Nov | 16 to 18 |
| D | 007, the 2.0 pipeline tables | 135/135 | 23 Nov | 19 to 21 |
| 008 | Upload verification | 218/218 | 23 Nov | 22 to 24 |
| E | Behaviour with synthetic users | preflight 82/82; write runs 229/229 and 226/226; status 78/78 | 23 and 24 Nov | 25 to 27 |
| F | Evidence saved; project deleted | final record 78/78; archive 9 of 9; `gone` 11/11 | 24 Nov | 28 to 30 |

Every count is in the evidence index. Each gate's dry run had passed before its execution.

## 9. What remains before InternPilot AI 2.0 is deployed or used with real candidate data

Nothing below is approved or started. The live project already holds the owner's real data from P1 to P3; "used"
here means the 2.0 pipeline working on it.

**A. The live database (its own plan and approvals)**

1. A backup of the live project before any change (operations notes, section 9).
2. A plan for 009, 007 and 008 on the live project. It differs from staging in three ways:
   - it has real data, while the 007 and 008 commands require an empty project;
   - it was created with the older default privileges, so the expected results differ (report 12);
   - its sign-up setting, its API keys and its storage version were never read by these tools. Staging had sign-ups
     on until G-E found it.
3. If another rehearsal is wanted: a new disposable project, built to resemble the live one, from gate B.
4. Then, per migration: a read-only dry run, the owner's instruction, the execution, the post-checks.

**B. The code**

5. Nothing of P4.4 is on GitHub: reports 11 to 30 and all tooling are on this Mac, with the bundle as a second form.
   Review, push and merge are separate decisions.
6. The web fix for removed files is on this branch only.
7. Deployment has not been started: no hosting configuration exists (report 07).

**C. Functions that are not built or not enabled (report 07)**

8. The link from the discovery tables to the daily run.
9. Storing generated CVs in the database and the buckets, with download links.
10. Real email: a provider, the secret in a secret manager, an allowlist entry, one supervised message.
11. The 09:00 Singapore schedule, after one supervised run.
12. The history import, which needs the owner's dates for the reported submissions.
13. The review pages against real tables, with a browser check of each owner decision.

**D. Findings carried from the gates**

14. F1: owner functions refuse service calls made through the Data API. Confirmed on Supabase; nothing depends on it
    today.
15. F3: the worker connects as the table owner, so the column grants do not bind it. A dedicated least-privilege
    role is the fix.
16. F2: the database tests were never run in hosted mode.
17. `agents/.env.save` is an extra copy of the live credentials (report 12).
18. The CLI's telemetry setting is still undecided (report 20).

**E. Owner decisions about real data (report 07)**

19. The track weights, the wording of prepared CVs, the posting links of three submitted roles.
20. Real discovery stays off until the owner turns it on, with reviewed sources.

**Unchanged throughout:** `SUBMISSION_MODE=disabled`. The system prepares; the owner reviews and applies.

## 10. Open items of G-F itself

- The two local steps of section 6.
- The second copy of the archive and the bundle, which is the owner's.
- That `internpilot-dev` is still listed, which only the owner can see.

## 11. Not authorised and not done

Anything on the live project, removing any audit record, real data, GitHub push or merge, deployment, email,
scheduling, automation and applications. No local file under `private/` was removed.

## 12. Closing addendum, 24 Nov 2026: the two local steps are done

| When (UTC) | Step (owner-run, local) | Result | Evidence |
|---|---|---|---|
| 02:05:21 | `retire --execute-retire` | 6/6 PASS; five things removed | `staging-retired_20261124T020521Z.json` |
| 02:05:25 | Final archive | written; `verify` 7 of 7 | `p44_staging_20261124T020525Z.tar.gz` |
| 02:05:29 | Final bundle | written; `verify` 2 of 2 | `p44_branch_20261124T020529Z.bundle` |

**Decision: G-F IS CLOSED. THE P4.4 STAGING VALIDATION IS COMPLETE.**

Read from the files afterwards:

- **The clean-up removed exactly what section 5 lists:** `staging.env`, the two login files and the two folders of
  synthetic files. The staging folder now holds the approval record and the CA certificate. All 44 evidence files are
  in place, the clean-up's own record among them.
- **No tool can target staging any more.**
  - The target resolver refuses with "the staging env file does not exist".
  - `gone` refuses the same way, before contacting anything.
  - A second `retire` finds nothing to remove.
- **The final archive equals the committed index:** 46 files (44 evidence, 2 config), 2,108,170 bytes, 30 run records.
  - Checked by `verify`, and independently against the files on disk, byte for byte.
  - Every file in it was scanned by value while the secrets still existed, at exactly these bytes: 45 of 45.
  - The one exception is the clean-up's own record, which holds names and hashes only.
- **The bundles.** The first holds this branch at `ee467af`, the final one at `75fe937`. This addendum and the last
  index commit came after it; one more `bundle` run would include them, and is optional.
- **All four archive files equal their checksums.** The first archive and bundle were kept.
- **The seven exports are removed** (622 MB), as approved in plan 28, item 8. Each was first compared with its commit:
  an exact copy, plus only installed web packages or bytecode caches. All seven commits remain in the repository.
- **The live project's files are untouched** by modification time, as in section 3.

**What P4.4 leaves on this Mac:**

| What | Where |
|---|---|
| Reports 11 to 30 and all tooling | local branch `p44/gate-d-tooling`, not on GitHub |
| The evidence: 44 files | `private/internpilot2/staging_evidence/` |
| Two archives, two bundles, four checksum files | `private/internpilot2/archive/` |
| The approval record, the CA certificate, the production denylist | `private/internpilot2/staging/` and `targets/` |
| PostgreSQL 17 and the PDF library, installed for the rehearsals | Homebrew and `agents/.venv` |

**Still the owner's:**

- a second copy of the final archive and bundle with their checksum files, on another medium;
- a look at the dashboard: `internpilot-dev` is still listed;
- the decisions of section 9, the first being whether and how to plan the live project.

## 13. Note, 24 Nov 2026: the optional bundle run was made

| When (UTC) | Step (local) | Result | File |
|---|---|---|---|
| 02:18:20 | `bundle`, a third time | written; `verify` 2 of 2 | `p44_branch_20261124T021820Z.bundle` |

- **It holds this branch at `5b109ad`,** the commit of the closing addendum. The P4.4 record is now complete in
  bundle form: reports 11 to 30, all tooling and the final index.
- **Checked afterwards, offline:** `verify` passes 9 of 9 for the final archive and this bundle, and all five
  checksum files match.
- **The archive folder now holds** two archives, three bundles and five checksum files. The table in section 12 was
  written before this run.
- **Found on disk, not reported.** The command had been offered to the owner as optional. The file's name and time
  are the trace; the run was not announced in the conversation.
- **Written after that bundle, and in the repository only:** this note, and the P4.5 review plan
  (`31_P45_LIVE_ROLLOUT_REVIEW_PLAN.md`, commit `d984f74`), which was written in a separate planning session and is
  not approved. No further bundle is needed for P4.4.

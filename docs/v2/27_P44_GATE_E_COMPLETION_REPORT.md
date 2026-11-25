# 27 · P4.4 Gate E: behaviour on staging with synthetic users — completion report

24 Nov 2026 · local branch `p44/gate-d-tooling`. Code commit `b7a6597`, run from the git-ignored export
`build/p44-staging-validator/b7a6597` (byte-identical to the commit before each command). This report is in the
following docs commit. Nothing was pushed, merged or deployed. The live project was not contacted.

**Decision: G-E DONE.** Every scripted part passed and was verified from its evidence. The browser part has traces
for sign-in, three pages, an upload, a download and a rejection with removal. Two page views of its checklist, the
activity page and the settings page, were not opened in the confirmed run (section 4).

## 1. Runs

Every hosted command was run by the owner. Everything below was read from the evidence files, the database counts in
them, and the app's own files on this Mac; the terminal output was not seen.

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 23 Nov 09:14:23 | `ge-preflight` | 81 passed, 1 failed: new sign-ups were on | `ge-preflight_20261123T091452Z.json` |
| 23 Nov, between | Owner: sign-ups turned off in the dashboard | | |
| 23 Nov 09:18:17 | `ge-preflight` | 82/82 PASS, read-only | `ge-preflight_20261123T091842Z.json` |
| 23 Nov, about 09:21 | Owner: **"EXECUTE G-E ON STAGING"** | | |
| 23 Nov 09:21:30 | `ge-run --execute-ge`, tag `ede09ab0` | **229/229 PASS** | `ge-run_20261123T092222Z.json` |
| 23 Nov 09:39:04 | `ge-run --execute-ge` again, tag `4bcdc49c` | **226/226 PASS** | `ge-run_20261123T094005Z.json` |
| 23 Nov 09:44:22 | Browser, first attempt: the app started | no page was opened; nothing reached staging | the app's files; the next row |
| 23 Nov 09:54:29 | `ge-status` | 78/78 PASS, read-only | `ge-status_20261123T095458Z.json` |
| 23 Nov, about 10:05 | Browser, second attempt | the app was not started | process and file checks |
| 23 Nov 10:05:54 | `ge-status` | 78/78 PASS; not one count changed | `ge-status_20261123T100621Z.json` |
| 24 Nov 00:49 to 00:55 | Browser, third attempt | pages opened; upload, download, rejection | the app's page list; the next row |
| 24 Nov 00:57:43 | `ge-status` | **78/78 PASS**; the browser's changes are there | `ge-status_20261124T005806Z.json` |

The preparation, the tooling and each addendum are in `26_P44_GATE_E_TOOLING_REPORT.md`.

## 2. What G-E showed

All of it with synthetic users and files only. The numbers in brackets are sections of report 26.

- **Sign-in.** Users created confirmed through the admin API, so no email was sent; password sign-in with the
  publishable key works; new sign-ups are refused once switched off (13, 14).
- **Data API.** Per role and per table, exactly the 009 + 007 + 008 matrix:
  - without a session, every read is refused;
  - a signed-in stranger reads nothing but the 51 reference rows;
  - the owner reads only its own rows;
  - the secret key reads only what 009 grants it (14).
- **Owner functions.** Profile, fact and review work for the owner. A stranger is refused with `NOT_OWNER`.
  `execute_application` cannot be queued, by the owner or by the system (14).
- **Storage.**
  - Uploads go only to a key the database registered.
  - Signed links expire, public links are refused, and a stranger can neither read nor sign nor upload.
  - Supabase enforces 008's limits: a file one byte over 10,485,760 bytes and a type outside the bucket's list are
    refused; PNG and JPEG are accepted for receipts only (14).
- **008's rejection path.** Only the owner can mark a pending upload failed; its file can then be deleted. An uploaded
  document's file cannot: Storage deletes nothing and returns an empty list without an error (14).
- **007's pipeline.** The synthetic replay goes through `pipeline_transition()`. One owner-only decision through the
  Data API is accepted, a repeat is idempotent, and a move the state machine forbids is refused (14).
- **Worker.** A heartbeat and one queued item, from the export's own code, with submissions disabled (14).
- **Web app.** From an export on `127.0.0.1`, with only the browser-safe settings (section 4).
- **F1 is confirmed on Supabase:** a service call through the Data API is refused as unauthenticated (14).

## 3. End state on staging

From `ge-status_20261124T005806Z.json`. Schema, grants and everything outside `public` are exactly what 008 left; only
data changed.

| What | Count | From |
|---|---|---|
| Auth users, all under `example.test` | 4 | two write runs, 2 each |
| Documents | 14: 3 uploaded, 3 failed, 8 pending | 6 per write run; 2 from the browser test |
| Stored files | 7: 3 in `candidate-originals`, 4 in `application-receipts` | 3 per write run; 1 from the browser test |
| Audit events | 25 | 10 per write run; 5 from the browser test |
| Jobs, snapshots, pipeline rows | 18 each | 9 per write run |
| Pipeline events | 70 | 35 per write run |
| Profiles, facts, fact reviews, job sources | 2 each | 1 per write run |
| Notifications; delivery attempts (dry run) | 2; 4 | per write run: 1; 2 |
| Worker runs; work items | 2; 2 | 1 each per write run |
| App owner | user A of the second run (`4bcdc49c`) | |

No application was submitted, no employer was contacted and no email was sent.

## 4. The browser part

Third attempt, 24 Nov, with the launcher's app and A's login of the second run.

| # | Check | Result | Trace |
|---|---|---|---|
| | Sign-in as the owner | confirmed | the owner functions below only work in the owner's session |
| 1 | Dashboard, profile and pipeline load | opened | built on first request: 00:51:16, 00:52:01, 00:52:15 |
| 1 | Activity page | **not opened** | not in the app's page list |
| 2 | `valid.pdf` is recorded as uploaded | confirmed | uploaded 2 to 3; CV files 2 to 3 |
| 3 | It downloads | confirmed | download route built 00:54:47; the audit count fits one download event |
| 4 | `broken.pdf` is rejected and removed | confirmed | failed 2 to 3, pending unchanged; no fourth CV file stored |
| 5 | Settings page: submissions disabled, no secret | **not opened** | not in the app's page list; see below |

- **The audit events fit exactly.** 20 became 25: two registrations, one upload record, one rejection, one download.
- **Check 4 is the web fix at work** (plan 22, item 6). The server read the stored file back, found it malformed and
  marked the row failed. The file is no longer in Storage, so the removal really happened.
- **What stands in for check 5.** The launcher's 11 checks passed before the app started, and the app got nine settings
  without the secret key. Every file the app built in this run was scanned afterwards: 351 files, 58 of them
  browser-side. None contains the secret key, the database password or a synthetic password. The publishable key is in
  7, one of them browser-side, as designed.
- **Also opened, beyond the checklist:** the jobs and review pages.
- **What the pages displayed** is the owner's report; the traces show which pages were requested and what changed.

## 5. Agreement with the rehearsal

- **Check lists.**
  - The first write run is the rehearsal's 220 checks in the same order, plus the 9 made before connecting.
  - The second is the first minus the three "no data yet" checks.
  - The preflight is 73 + 9, and each status run 69 + 9.
- **Predictions.** 82, 229 and 78 were stated before each run and matched.
- **Row counts.** After the two write runs every table held exactly twice what one rehearsed run creates.
- **Answers the rehearsal could only model** (status codes, the limits, signed links, the delete that a policy blocks)
  came back as modelled (report 26, section 14).

## 6. Findings on the way

- **New sign-ups had been on since G-B.** The preflight caught it; no user existed; they are off now.
- **The staging env file had no API keys.** They were added with the hidden-input helper. Only the `sb_` formats are
  accepted, and a swapped pair or a legacy key is refused offline.
- **The write run was run twice.** Both passed. The tool treated the second as a later run: new users, and its A
  replaced the first run's A as the app owner.
- **Two browser attempts left no trace** although reported as passed: no page was opened in the first, and the app was
  not started in the second. Staging showed no change either time. The third attempt is the one recorded here.
  **Rule kept from this:** a manual result is recorded as passed only with a trace: an evidence file, a database
  count, or the app's page list.
- **One unusable grant, as accepted in report 16:** the secret key's read of `confirmed_prior_applications` answers 403.

## 7. State now

- **Staging (Singapore).** History 001-006, 009, 007, 008. Synthetic data as in section 3. New sign-ups off.
- **The 007 and 008 validator commands now refuse,** by design: they require an empty project (plan 25, option A).
- **Live project (Sydney).** Not contacted. 001-006 by its last recorded read on 31 Oct 2026.
- **On this Mac,** under the git-ignored `private/`:
  - the evidence files of section 1;
  - two login files with synthetic passwords and two folders of synthetic files, all mode 600;
  - `staging.env`, now with the two API keys, mode 600.
- **The export `b7a6597`** matches its commit again: the app's build cache was removed after the scan.
- **Git.** Everything is local. `p44/gate-d-tooling` holds gates D, 008 and E on top of `p44/staging-validation`
  (unchanged at `2d10cd6`). The Mac checkout is still on `p3/eligibility-scoring` with its untracked files.

## 8. Open items and risks

- **Two page views** of the browser checklist (activity, settings) were not opened in the confirmed run.
- **The secret key** bypasses row-level security on staging and sits in `staging.env`. No remaining step needs it:
  the owner can revoke it in the dashboard. `ge-status` still runs afterwards, because it uses the database only.
- **Synthetic users stay on staging** until G-F deletes the project. Their passwords are in the two login files.
- **F1** remains: owner functions refuse service calls made through the Data API. Nothing depends on it today.
- **The web fix** (count the removed files) is on this branch only; nothing is deployed.
- **Before the live project:** its sign-up setting and its API keys were never checked by these tools, and the hosted
  database tests (F2) were not run.
- **Worker identity.** The worker still connects as the table owner (F3).
- **Nothing is on GitHub.** The P4.4 work exists only in this Mac's repository and its `private/` evidence.

## 9. Next decisions (none approved)

- **G-F:** save the evidence and delete the disposable staging project (report 11, section 9, step 10).
- **The live project:** a separate decision, with its own plan.

## 10. Not authorised and not done

G-F, anything on the live project, real data, GitHub push or merge, deployment, email, scheduling, automation and
applications.

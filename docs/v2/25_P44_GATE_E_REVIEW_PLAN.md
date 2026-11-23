# 25 · P4.4 Gate E: behaviour on staging with synthetic users — review plan

23 Nov 2026 · local branch `p44/gate-d-tooling` (head `7037c4a` when written). Plan only: nothing was run, no hosted
connection was opened, no user was created and nothing was installed. The live project is not part of G-E.

**Decision requested:** the owner checklist in section 9. Nothing in this plan is approved yet.

## 1. What G-E is, and why now

- **Defined in report 11, section 9, step 9:** the hosted check against staging, a replay of a `--demo` store, the
  web app run locally against staging (never deployed), then the triage of findings F1 and F2.
- **What it proves that no earlier gate could.** Gates C1 to 008 checked the database itself: catalogue, grants,
  policies and digests. None of them used Supabase's services. G-E does, with synthetic users and files only:
  - Auth: synthetic users signing in with a password;
  - the Data API: what each role really gets through PostgREST after 009, 007 and 008;
  - Storage: private buckets, signed URLs, the 002 policies, 008's delete policy, and the bucket limits, which only
    the Storage service enforces;
  - the pipeline tables of 007, filled by a synthetic replay and read as the owner;
  - the web app's own flows, including the server-side upload check and 008's rejection path.
- **It is the first gate that leaves data on staging.** Every earlier gate required an empty project and kept it so.

## 2. Starting point

| Item | State | Source |
|---|---|---|
| Staging history | 001-006, 009, 007, 008 | report 24 |
| Whole database; inventory | `df5add7c3678…`; S2 `85180c7f982a…` | `migrate-008_20261123T075011Z.json` |
| Data | 51 reference rows; 0 auth users; 0 storage objects; `app_owner` empty | the same evidence |
| `STAGING_OWNER_USER_ID` | left empty at G-B | report 11, section 9, step 4 |
| New sign-ups off | recommended at G-B, never confirmed | report 12, section 8, item 5 |
| API URL and keys in `staging.env` | needed by G-E; no recorded check has read them yet | G-B evidence holds database checks only |
| Local Supabase stack | not possible on this Mac: Docker is not installed | checked 23 Nov |
| Web app | Node 24.15 and npm 11.12 are installed. This branch pins Next 16.4.6; the packages installed in the main checkout are the p3 branch's (16.4.3). An export holds no packages | checked 23 Nov |

## 3. Findings from reviewing the existing tools

1. **`scripts/hosted_check.py` predates 009, 007 and 008.** It was written for P1 and pointed at staging in G-A.
   - Its check "storage policies select+insert only" would now fail: 008 added a DELETE policy.
   - Since 009 the API roles have no table-level writes. Checks that expect a row-filtered `200` for a direct write
     will see `401` or `403` instead. Every expectation needs restating against section 4.
   - It has no check for 007's tables, 008's function and policy, or the bucket limits.
   - It prints its results but writes no evidence file.
   - Its worker step starts `<repo>/agents/.venv/bin/python`. From an export that path does not exist. From the main
     checkout, the virtual environment's editable install would load the p3 branch's code. The step must use the
     running interpreter and name the export's `agents/src` explicitly.
   - It sends the secret key as a bearer token. Which key format staging uses is not recorded, and newer Supabase
     keys are meant for the `apikey` header. The new tool sends server keys there only, and the preflight checks
     that each key is accepted.
   - Its cleanup deletes audit rows through a trigger bypass (`alter table … disable trigger`). That is DDL on
     staging and removes append-only records. Section 5.1 avoids it.
2. **`scripts/v2_db_replay.py`** replays a `--demo` state folder as the table owner, with every state change going
   through `pipeline_transition()`. It needs an `app_owner` row, refuses folders inside `private/`, and prints counts
   only.
3. **The web app** signs in with a password and uses only the publishable key. The secret key is forbidden on the
   web. Uploads register the document, go through a signed URL, are read back on the server, and are then marked
   uploaded, or rejected through 008's `reject_candidate_document()` with the object removed.
   - **A blocked removal is reported as done.** Storage answers a delete that a policy blocks with no error and an
     empty list, and the app then reports "marked_failed_and_removed". This is plan 22, item 6 (count the removed
     files). Until it is fixed, G-E must confirm removals in Storage, not from the app's message.
4. **Next.js loads `.env.local` from the app folder.** In the main checkout that file holds the live project's
   settings, so the app must never be started there against staging. An export holds no env file, so the app runs
   from an export with explicit settings only.
5. **F1** (report 11): owner functions treat service calls through the Data API as unauthenticated and refuse them.
   The web app never uses the secret key and the worker connects directly, so no current path depends on this. G-E
   records the platform's actual answer.
6. **F2** (report 11): the database tests in hosted mode insert into `auth.users` and switch roles, while on Supabase
   `postgres` is not a superuser. They also run DDL inside rolled-back transactions. Section 5.3 keeps them separate.

## 4. The G-E matrix (expected results)

Restated from the privilege target staging matches today (`privileges.TARGET_008`; the audit was empty in the 008
evidence). It replaces the earlier matrix, which predates 009. PostgREST answers a missing privilege with `401`
without a session and `403` with one. Row-level security returns `200` with no rows.

**Data API**

| Role | Reads | Writes | Functions |
|---|---|---|---|
| No session (publishable key) | none | none | `is_owner()` only, which returns false |
| Owner A (signed in, registered in `app_owner`) | 21 tables, own rows only | INSERT on 5 and UPDATE on 3 columns of `evidence_facts`; UPDATE on `job_sources.config` | 34, `reject_candidate_document()` included |
| Stranger B (signed in, not the owner) | the same grants; every row filtered out | the same grants; refused by row-level security and owner checks | owner functions refuse with `NOT_OWNER` |
| Secret key | 3 relations, plus `owner_id` and `job_id` of `opportunity_pipeline` | UPDATE on 11 evaluation columns of `opportunity_pipeline` | 35, not `reject_candidate_document()`; functions that require a service context refuse (F1) |

**Storage**

| Who | `candidate-originals` | `application-receipts` | `tailored-resumes` |
|---|---|---|---|
| Owner A | upload only to a key the database registered as pending; read own; delete own while pending or failed (008) | the same | read own; no upload |
| Stranger B | nothing of A's | nothing of A's | nothing of A's |
| No session | nothing; public URLs refused | the same | the same |
| Limits on any upload | 10,485,760 bytes; PDF or DOCX | 10,485,760 bytes; PDF, DOCX, PNG or JPEG | 10,485,760 bytes; PDF or DOCX; not tested, users cannot upload |

The secret key bypasses Storage's policies; that is the platform's design. G-E uses it in Storage only to read the
bucket settings.

**Behaviour checks** (scripted, except the last row)

| Area | Checks |
|---|---|
| Sign-in | users created confirmed through the admin API, under the reserved `example.test` domain, so no email is sent; password sign-in works; new sign-ups are refused |
| Owner functions | a profile version, a synthetic fact and its review, the eligibility attestation rule; B is refused; `execute_application` cannot be queued |
| Uploads (002) | signed upload to the registered key; a signed download URL expires; the public URL is refused; B can neither read, sign nor upload |
| Bucket limits (008) | a file one byte over the limit is refused by Storage; a type outside the bucket's list is refused even when the database registered the document; PNG and JPEG are accepted for receipts only |
| Rejection (008) | the owner marks a pending upload failed and deletes its object, and the object is gone in Storage; an uploaded document's object cannot be deleted; B, the secret key and no session cannot call `reject_candidate_document()` |
| Pipeline (007) | a `--demo` replay for owner A; A reads its opportunities, snapshots, events and notifications; B and no session read nothing; an owner transition through the Data API is accepted only where the state machine allows it |
| Worker | one heartbeat and one queued heartbeat item drained, with `SUBMISSION_MODE=disabled` and `WORKER_MODE=dry_run` |
| Web app (the owner, in the browser) | sign in as A; dashboard, profile, pipeline and activity load; a valid synthetic PDF is marked uploaded and downloads; a broken file is rejected and its object removed; the settings page shows no secret |

## 5. Design decisions

**5.1 Synthetic data after G-E**

| Option | What happens | Cost |
|---|---|---|
| **A. Keep it (recommended)** | Users, rows and files stay until G-F deletes the project | The 007 and 008 validator commands refuse from then on, because they require an empty project: `validate-008` and `revert-008` stop being available. A later migration gate needs a new staging project and the rehearsed sequence |
| B. Purge it | The P1-style cleanup: objects and users through the APIs, rows directly, audit and event rows through trigger bypasses | DDL on staging, deletion of append-only records, and more steps that can fail half-way. Auth keeps its own log of the users. Whether the validator commands work again afterwards is not rehearsed |

Option A keeps every append-only record and needs no DDL, and staging is disposable by design.

**5.2 The web app run**

| Option | What happens |
|---|---|
| **W1. From an export (recommended)** | Export the G-E code commit and install its packages from the committed lockfile (`npm ci`: a download from the npm registry into the export only, which needs the owner's OK). Start `next dev` on `localhost` with only the staging URL, the publishable key, `OWNER_USER_ID` set to A, and `SUBMISSION_MODE=disabled`. A launcher refuses production identifiers and any `.env*` file in the app folder; `staging.env` is not edited |
| W2. Skip it | G-E covers the APIs only. The web flows stay untested until the live project, a worse place to find a problem |

**5.3 Hosted-mode database tests (F2).** Not part of the G-E run. If wanted, they need their own approval for each
run (`INTERNPILOT_STAGING_ROLLED_BACK_DDL`), because they run DDL inside rolled-back transactions. Every refusal by
the platform is written up; none is skipped silently.

**5.4 Plan 22, item 6 (count the removed files).** Recommended before the web part, so that the app's message
matches what Storage did. A small change with a test.

## 6. Tooling changes (offline, to approve)

| Change | Where |
|---|---|
| G-E commands on the validator's pattern: `ge-preflight` (read-only), `ge-run` (writes only with `--execute-ge`), `ge-status` (a read-only record of the end state). Fingerprint required; target, marker and denylist checks as in every phase; evidence files in the staging evidence folder; no automatic retry | new `scripts/ge_validate.py`, which takes over from `hosted_check.py` |
| `ge-preflight` writes nothing. It reads: identity, marker and fingerprint; the state 008 left, by both digests in the 008 execute evidence; the API URL and both keys, present and accepted; new sign-ups off, from Auth's public settings (if they do not report it, the owner confirms in the dashboard); the three bucket limits as Storage reports them; and that the Data API knows 008's function (a call without a session is refused for permission, `401`, not unknown, `404`) | the same |
| `ge-run`: section 4's checks in order. Users get random passwords; A is registered as the owner; the `--demo` replay and the worker step run from the export with `SUBMISSION_MODE=disabled`. A's password goes only to a git-ignored file with mode 600, for the browser part, and is never printed | the same |
| Synthetic files made at run time and never committed: minimal PDF, DOCX, PNG and JPEG; a broken PDF; a file one byte over the limit | the same |
| Local web launcher (option W1) | new `scripts/staging_web.py` |
| Plan 22, item 6, if approved | `apps/web/src/lib/db/profile.ts` and a test |
| Tests: refusals before connecting, target and denylist rules, the launcher's settings rules, the file generator, and the API checks against a fake HTTP layer | `agents/tests/` |
| Offline rehearsal of what a database alone can show: the owner registration, the replay, and the reads per role through a PostgREST-like session on the staging-like PostgreSQL 17 cluster | new `scripts/ge_rehearsal.py` |

**What cannot be rehearsed offline.** Auth, PostgREST and Storage need Supabase's services, and this Mac cannot run
the local Supabase stack. The first hosted run is therefore the first real test of those layers, which is why the
read-only preflight comes first. Check counts are measured where the rehearsal can, and stated as expectations
elsewhere.

## 7. Gate procedure

Each hosted step is run by the owner in the owner's Terminal. I read the evidence afterwards.

1. **Offline:** the approved tooling, its tests and its rehearsal, with a report like 20 and 23.
2. **Read-only preflight** (its own approval): `ge-preflight`. Nothing is written. If new sign-ups are on, the owner
   turns them off in the dashboard and runs the preflight again.
3. **The write run**, on the instruction **"EXECUTE G-E ON STAGING"**: `ge-run --execute-ge`. It creates the
   synthetic users, rows and files. On any failure it stops, keeps its evidence and leaves what it created. No
   automatic retry or cleanup; a second run uses new users under a new tag.
4. **The browser part** (option W1, after the install approval): the owner starts the local app and works through a
   short checklist as A.
5. **`ge-status`** (read-only): records the end state for the completion report.
6. **Stop.** G-F (save the evidence and delete the project) and the live project are separate decisions.

## 8. Risks

- **Staging stops being empty.** With option A, the 007 and 008 commands refuse afterwards, by design. A later
  migration gate needs a fresh project.
- **The service layers cannot be rehearsed.** Section 4's expectations come from the grants and policies; Supabase's
  services may differ in detail, such as status codes or error texts. The checks accept documented alternatives only,
  and any difference is written up, never skipped.
- **Email.** None should be sent: users are created confirmed by the admin API; no sign-up, password reset or magic
  link is used; the addresses are under `example.test`. If Auth rejects that domain, the run stops before any other
  write.
- **Credentials.** The secret key is used only by the owner-run script, read from `staging.env`, never printed. A's
  password is synthetic and staging-only, kept in one git-ignored file with mode 600.
- **The web run** binds to `localhost`, uses the publishable key only and is never deployed. Starting it in the main
  checkout would load the live project's settings; the launcher refuses that.
- **A package install** (option W1) downloads from the npm registry into the export, from the committed lockfile.
- **Partial runs** leave some synthetic data; the evidence names everything created.
- **F1** remains a known limit: owner functions refuse service calls made through the Data API.

## 9. Owner checklist

- [ ] 1. Approve G-E's scope and the matrix of section 4.
- [ ] 2. Choose what happens to the synthetic data: A, keep it until G-F (recommended), or B, purge it.
- [ ] 3. Approve creating two synthetic users on staging (owner A and stranger B) and registering A as the app owner
  there.
- [ ] 4. Choose the web part: W1, from an export with a package install (recommended), or W2, skip it.
- [ ] 5. Approve plan 22, item 6 (count the removed files), before the web part.
- [ ] 6. Approve the section 6 tooling changes, their tests and their offline rehearsal (no hosted contact).
- [ ] 7. Leave the hosted-mode database tests out of G-E (recommended), or plan them separately.

Each hosted step remains a separate approval later: the read-only preflight, the instruction "EXECUTE G-E ON
STAGING", and the browser part.

## 10. Not authorised and not done

Any hosted connection, creating users, any write on staging, installing packages, the web change, anything on the
live project, real data, GitHub push or merge, deployment, email, scheduling, automation and applications.

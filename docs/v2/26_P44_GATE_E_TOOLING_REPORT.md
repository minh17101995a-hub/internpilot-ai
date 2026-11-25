# 26 · P4.4 Gate E: tooling for behaviour on staging — offline report

23 Nov 2026 · local branch `p44/gate-d-tooling`. Code commits `68a0551` and `05661cc`; this report is in the
following docs commit. Offline only: no hosted connection was opened, no user was created, and nothing was written on
staging or on the live project. Nothing was pushed, merged or deployed.

**Decision: TOOLING READY; G-E WAITS FOR ONE OWNER STEP.** The staging env file lacks the two API keys that only G-E
needs (section 6). Once the owner adds them, the next step is the read-only preflight, which needs its own approval.

## 1. What the owner approved (23 Nov 2026)

Plan 25, section 9, as recommended:

1. G-E's scope and the matrix of section 4.
2. Option A: the synthetic data stays until G-F deletes the project.
3. Two synthetic users on staging, with user A registered as the app owner there.
4. Option W1: the web app from an export, with a package install.
5. Plan 22, item 6: count the removed files.
6. The section 6 tooling changes, their tests and their offline rehearsal.
7. The hosted-mode database tests stay out of G-E.

**Not approved:** the read-only preflight, the instruction "EXECUTE G-E ON STAGING", the browser part on staging,
anything on the live project, GitHub push, deployment, email, scheduling and automation.

## 2. What was built

| Piece | What it does | Where |
|---|---|---|
| `ge-preflight` | Read-only: the state 008 left, by both digests in the 008 execute evidence; Auth, Storage and the Data API answering; new sign-ups off; Storage reporting 008's limits; the Data API knowing 007's tables and 008's function | `scripts/ge_validate.py` |
| `ge-run --execute-ge` | Plan 25, section 4, in order, after repeating the entry checks. Stops at the first failed check, keeps what it created, never retries or cleans up | the same |
| `ge-status` | Read-only record of the end state: no schema change since 008, nothing outside `public` changed, only the counts of users and stored objects differ, A is the owner | the same |
| Key check (new) | Offline, before any contact: each API key is the kind its name says, so a swapped pair or another project's legacy key is refused | the same, and the launcher |
| Synthetic files | PDF, DOCX, PNG and JPEG that pass the web check, a broken PDF, and a PDF of an exact size | `agents/src/internpilot/ge_files.py` |
| Emulator | Supabase's Auth, Data API and Storage over a local database, for the rehearsal only (section 5) | `scripts/ge_emulator.py` |
| Rehearsal | Setup through the real commands to 008, then every G-E phase and refusal: 20 steps | `scripts/ge_rehearsal.py` |
| Web launcher | Starts the app from an export on 127.0.0.1 with only the browser-safe settings | `scripts/staging_web.py` |
| Validator option | `g008_state_checks(data_allowed=...)`, for G-E only; the 008 commands keep the strict default | `scripts/staging_validate.py` |
| Web fix (plan 22, item 6) | After a rejection the app reports the file removed only if Storage lists it as deleted | `apps/web/src/lib/db/profile.ts`, a test |
| Tests | 39 new offline Python test cases and one web test | `agents/tests/test_p44_gate_e.py`, `apps/web/tests/uploads.test.ts` |

**How a write run behaves.**

- **Users.** Two users under `example.test`, created already confirmed through the admin API, so no email is sent.
  Passwords are random.
- **Owner.** A is registered as the app owner. A later run uses new users under a new tag, and replaces only an owner
  that an earlier recorded G-E run created. Any other owner stops the run.
- **Browser files.** A's login and five synthetic files go to `private/internpilot2/staging/` with mode 600. No password
  or session token is printed or kept in the evidence; the rehearsal checks this.
- **Worker.** The run first confirms that the worker imports this tree's code, not the main checkout's installed copy.

## 3. The G-E commands

Each takes `--expect-server-fingerprint` and a staging env file that also holds the API URL and both keys.

| Command | Session | Checks, rehearsal | Expected on staging |
|---|---|---|---|
| `--phase ge-preflight` | read-only | 73 | 82 |
| `--phase ge-run --execute-ge` (first run) | writes synthetic data | 220 | 229 |
| `--phase ge-status` | read-only | 69 | 78 |

On staging each command adds 9 checks before connecting: the six identity and TLS checks of every hosted command, the
API URL, and the two keys. The staging numbers are expected, not measured. A second write run has 3 fewer checks,
because it skips the "no data yet" ones.

## 4. Offline results on this Mac

Python 3.14.6, PostgreSQL 17.12 and 16.15 from Homebrew, `env -i`, a scratch HOME. "Before" is report 23, section 6.

| Suite | Before | Now |
|---|---|---|
| Worker tests without a database | 643 passed, 16 skipped | 682 passed, 16 skipped |
| Database 17.12, 2026 defaults + 009 (staging's profile) | 312 passed, 2 skipped | 312 passed, 2 skipped |
| Database 17.12, legacy defaults | 295 passed, 19 skipped | 295 passed, 19 skipped |
| Database 17.12, legacy defaults + 009 | 312 passed, 2 skipped | 312 passed, 2 skipped |
| Database 17.12, 2026 defaults without 009 | 276 passed, 18 skipped, 20 failed | 276 passed, 18 skipped, 20 failed |
| Database 16.15 (pinned), 2026 defaults + 009 | 307 passed, 7 skipped | 307 passed, 7 skipped |
| Database 16.15 (pinned), legacy defaults | 290 passed, 24 skipped | 290 passed, 24 skipped |
| Web app: type check (`tsc --noEmit`) | not run | clean |
| Web app: tests (vitest, 12 files) | not run | 102 passed |
| Web app: lint of the two changed files | not run | clean |

- **Nothing fails that did not fail before.** The only failures are on the pre-009 profile: the same 20 tests, compared
  name by name. Staging has 009.
- **Where each ran.** The database profiles and the earlier rehearsals ran on the content of `68a0551`; `05661cc`
  changes only the G-E script, the launcher and their tests. The worker suite and the G-E rehearsal ran again on
  `05661cc`. The web checks ran inside the export of `05661cc`, after the install.
- **Lint and types.** `ruff` clean on every new and changed Python file. `mypy --strict`: no finding in the new files;
  the same 15 older findings in `staging_validate.py` (3) and `gc0_rehearsal.py` (12).

| Rehearsal on PostgreSQL 17.12 | Result |
|---|---|
| `ge_rehearsal.py`, `en_US.UTF-8` | 20 of 20 |
| `ge_rehearsal.py`, `C.UTF-8` | 20 of 20 |
| `ge_rehearsal.py`, again after the key check | 20 of 20 |
| `g008_rehearsal.py` | 28 of 28 |
| `gd_rehearsal.py` | 31 of 31 |
| `gc3_sequence_rehearsal.py` | 22 of 22 |
| `gc0_rehearsal.py` | 32 of 32 |
| `gc3_rehearsal.py` | 32 of 32 |

**What the G-E rehearsal covers.**

- **Refusals before connecting:** no fingerprint, `ge-run` without `--execute-ge`, the flag on another phase, and a
  local target without the emulator.
- **Preflight:** it passes and changes nothing. It is refused when sign-ups are on, after an extra table, without the
  008 evidence, and with data that no recorded G-E run wrote. That last case writes nothing.
- **The write run:** every check passes. Independently afterwards:
  - two users, and A is the owner;
  - documents: uploaded 1, failed 1, pending 4;
  - Storage holds the valid PDF and the two receipts; the rejected, oversize and wrong-type files are absent;
  - 9 replayed opportunities, one owner decision recorded as an owner event, and the heartbeat item succeeded;
  - no secret in the output or the evidence;
  - the six browser files have mode 600.
- **ge-status:** only data changed.
- **A second write run** replaces the first run's synthetic owner. An owner that no recorded G-E run created is never
  replaced; the run stops at that check.

## 5. What the rehearsal can and cannot show

- **Real.** The emulator connects as `authenticator` and switches to `anon`, `authenticated` or `service_role` with the
  claims in `request.jwt.claims`, as Supabase's API does. Grants, row-level security, policies and functions are
  therefore the database's own. That includes finding F1: a service call through the Data API is refused as
  unauthenticated, and the rehearsal reproduces it.
- **Modelled, so confirmed only on staging:**
  - HTTP status codes and error bodies;
  - Auth's user and token handling;
  - signed URLs;
  - the bucket limits, which the Storage service enforces outside the database.
- **Tolerances.** The checks accept only documented alternatives. A size refusal may be `413`, or `400` with `413`
  inside. B's upload may be refused when the URL is requested or when the file is sent, provided nothing is stored.
  The F1 probe accepts "unauthenticated" or "not found"; neither writes anything.

## 6. Finding: the staging env file has no API keys

The three G-E command lines were run once from the export with database connections and web requests blocked. All
three stopped before contacting anything:

`REFUSED: missing in the staging env file: STAGING_SECRET_KEY, STAGING_PUBLISHABLE_KEY`

`STAGING_SUPABASE_URL` is present. No gate before G-E needed the keys, and report 11 asked for them at G-B.

**Owner step, before the preflight.**

1. Open the staging project's dashboard. Check that it is the Singapore project whose ref starts `fhes`, not the live
   project.
2. Under its API keys, copy the publishable key into `STAGING_PUBLISHABLE_KEY` and a secret key into
   `STAGING_SECRET_KEY` in `private/internpilot2/staging/staging.env`.
3. Never paste them into chat. The file stays git-ignored with mode 600.

The secret key bypasses row-level security on the staging project. Only the owner-run `ge_validate.py` uses it: to
create the two users, to read the bucket settings, and for the checks that it is refused where it should be. The web
launcher never passes it on, and the new key check refuses a swapped pair before anything is contacted.

## 7. Exports and the package install

- **`build/p44-staging-validator/05661cc`** (git-ignored): 473 files, byte-identical to the commit, plus `node_modules`
  from the approved `npm ci`. The web type check left one cache file, which was removed; the export was then
  identical again.
- **The install:** 477 packages from `registry.npmjs.org`, exactly as the committed lockfile pins them, Next.js 16.4.6.
  The lockfile marks two packages as having install scripts: `unrs-resolver`, and the optional macOS package
  `fsevents`. npm's only warning: eslint 9.39.5 is no longer supported.
- **The first export, `68a0551`,** was superseded by the key check before any use and was deleted. Its commit stays.

## 8. Next steps (prepared; none approved)

1. **Owner:** add the two keys (section 6).
2. **On approval, the read-only preflight**, from the export in the owner's Terminal:
   ```bash
   PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/05661cc/scripts/ge_validate.py --repo-root ~/code/internpilot-ai --staging-env ~/code/internpilot-ai/private/internpilot2/staging/staging.env --expect-ref fhesnztfbkaadowriabk --expect-server-fingerprint 7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f --phase ge-preflight
   ```
   Expected: 82 checks, 0 failed. If new sign-ups are on, it says so; the owner turns them off and runs it again.
3. **Only after "EXECUTE G-E ON STAGING":** the same line with `--phase ge-run --execute-ge`. Expected: 229 checks.
4. **The browser part**, on its own approval: `scripts/staging_web.py` from the same export, with the login file the
   run wrote.
5. **`ge-status`** afterwards, then the completion report. G-F and the live project are separate decisions.

## 9. Risks

- **Staging stops being empty after the write run.** The 007 and 008 commands then refuse, by design (option A).
- **The service layers are modelled offline.** The first hosted run is their first real test; the preflight comes
  first for that reason.
- **The secret key** sits in one git-ignored file and is used only by the owner-run script.
- **The package install** allowed third-party install scripts, from a pinned lockfile and the public registry, into
  the export only.
- **A partial run** leaves synthetic data; its evidence names everything it created.

## 10. Not authorised and not done

Any hosted connection, creating users, any write on staging, the browser part, anything on the live project, real
data, GitHub push or merge, deployment, email, scheduling, automation and applications. `agents/.env` and `private/`
were not read or changed by these steps; the offline command check read the staging env file to resolve the target, as
every hosted command does, and changed nothing.

## 11. Addendum, 23 Nov 2026: the key helper

The owner accepted this report and asked for a safe way to add the two keys, under seven requirements. Code commit
`b7a6597`. Export `build/p44-staging-validator/b7a6597`: byte-identical to the commit, its web packages installed
again with `npm ci` (477), web type check clean, 102 web tests passed. The export `05661cc` was never used and was
deleted; its commit stays. **Use the export `b7a6597` for every G-E command from now on**, including the command of
section 8.

| Requirement | How it is met |
|---|---|
| 1. Hidden input into the existing git-ignored `staging.env` | `scripts/staging_keys.py` asks for both keys with hidden input, from a terminal only: it refuses a pipe and never falls back to echoed input |
| 2. Everything else preserved | Before writing, the existing configuration must resolve: database URL, CA certificate, approval, production denylist and password. Only the two key lines change. The new file is read back and compared, line by line and setting by setting, before it replaces the old one. Afterwards the approval, CA certificate and denylist files are compared byte for byte |
| 3. Mode 600 | The new file is created with mode 600 and replaces the old one atomically; the mode is set again and verified |
| 4. Keys never printed or stored elsewhere | The output shows each key's kind and length only. No log, no evidence file, no key in the source. Tests check every output and every refusal message |
| 5. Prefixes; legacy keys and a swapped pair refused | `sb_publishable_` and `sb_secret_` only. A legacy JWT key, a swapped pair or two identical values are refused, and nothing is written. The same rule now applies in `ge_validate.py` and the web launcher, from one module: `agents/src/internpilot/api_keys.py` |
| 6. The secret key stays server-side | Next.js puts into the browser bundle only `NEXT_PUBLIC_` variables and what `next.config` maps. The web source reads two public settings and names secrets only in its forbidden lists, and `next.config.ts` maps nothing; a test now checks both. The launcher gives the app only the public settings, and refuses to start if the secret key is among them or a `NEXT_PUBLIC_` value has the secret format |
| 7. Offline checks only | `--check-only` writes nothing and contacts nothing |

- **Before any key is typed:** if keys are already set, the helper asks first whether to replace them.
- **Keys go only in the `apikey` header** when `ge_validate.py` calls Supabase. Only a signed-in user's session is sent
  as a bearer token.
- **Tests:** 694 passed, 16 skipped without a database. 12 of them are new, for the helper, on a fictional repository.
  The G-E rehearsal passes 20 of 20 again. Two deliberately broken rules made tests fail, and were restored: a secret
  key accepted as publishable, and the file left at mode 644.
- **On the real `staging.env`, nothing written:** `--check-only` reports `missing in the staging env file:
  STAGING_SECRET_KEY, STAGING_PUBLISHABLE_KEY`. The three G-E command lines, with connections and web requests
  blocked, refuse the same way before contacting anything. Nothing under `private/` changed.
- **What offline checks cannot show.** Keys in the new formats name no project, so no offline check can prove a key
  belongs to the staging project. The read-only preflight proves it, because staging's services accept only its own
  keys.

**Owner step.**

1. In the dashboard of the staging project, the one whose ref starts `fhes`, open the API keys. Copy the publishable
   key. For the secret key, a new secret key created only for this tool is better: it can be revoked on its own after
   G-E.
2. In your own Terminal, run:
   ```bash
   PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/b7a6597/scripts/staging_keys.py --repo-root ~/code/internpilot-ai --expect-ref fhesnztfbkaadowriabk
   ```
3. Paste each key when asked; nothing is shown. Afterwards, copy something harmless so the clipboard no longer holds
   the secret key.
4. It ends with `done: both keys are in the staging env file; nothing was contacted`.

Then I run `--check-only` and the blocked command check, and report whether G-E is ready for the read-only preflight.
The preflight itself still needs its own approval.

## 12. Addendum, 23 Nov 2026: the keys are in; offline checks

The owner ran the helper; `staging.env` was rewritten at 17:11:57 local time with mode 600. Then, offline, from the
export `b7a6597`:

| Check | Result |
|---|---|
| `staging_keys.py --check-only` on the real file | 6 of 6: the API URL of this project; a publishable key (46 characters); a secret key (41 characters); mode 600; two different values; database URL, CA certificate, approval and denylist resolve as approved |
| The three G-E command lines, connections and web requests blocked | 9 of 9 pre-connection checks each, then stopped at the one blocked connection; no web request |
| Approval, CA certificate, production denylist | unchanged since 20 Nov (modification times) |
| Temporary files left by the helper | none |
| `private/` during these checks | unchanged |
| The evidence the blocked runs wrote, to a scratch folder | no key and no database password in it; removed afterwards |

**Decision: READY FOR THE READ-ONLY G-E PREFLIGHT.** It needs the owner's approval. Two things only the preflight
can show: that the keys belong to the staging project (its services accept only its own keys), and that new sign-ups
are off.

**The preflight (owner's Terminal):**

```bash
PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/b7a6597/scripts/ge_validate.py --repo-root ~/code/internpilot-ai --staging-env ~/code/internpilot-ai/private/internpilot2/staging/staging.env --expect-ref fhesnztfbkaadowriabk --expect-server-fingerprint 7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f --phase ge-preflight
```

- **Expected:** 82 checks, 0 failed: the rehearsal's 73 plus the 9 checks made before connecting. Expected, not
  measured.
- **What it touches:** a read-only database session. Four calls to the services, each of which only reads or is
  refused before anything runs: Auth's public settings, the bucket list with the secret key, one function call and
  one table read without a session.
- **What it writes:** only evidence files under `private/internpilot2/staging_evidence`: `ge-preflight_<UTC>.json`, and
  `G-E_snapshot_before.json` the first time.
- **If new sign-ups are on,** it says so. The owner turns them off in the dashboard and runs it again.
- **Not part of it:** creating users, uploading documents, writing application or pipeline data, the live project.

## 13. Addendum 3, 23 Nov 2026: the read-only preflight on staging (owner-run)

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 09:14:23 | `ge-preflight` | 81 passed, 1 failed: new sign-ups were on (`disable_signup=False`) | `ge-preflight_20261123T091452Z.json`, `G-E_snapshot_before.json` |
| between the runs | Owner: new sign-ups turned off in the staging dashboard | | |
| 09:18:17 | `ge-preflight` | **82/82 PASS; nothing written on staging** | `ge-preflight_20261123T091842Z.json` |

**Decision: G-E EXECUTION READY.** Writing synthetic data needs the owner's separate instruction **"EXECUTE G-E ON
STAGING"**.

The owner ran the command of section 12. The points below were read from the evidence files afterwards, not from the
terminal output.

- **Target.** 9 of 9 pre-connection checks, the API URL and both keys included.
- **Read-only.** The server reported `transaction_read_only=on` for the session.
- **The state is exactly what 008 left.**
  - History 001-006, 009, 007, 008, with the pinned digests.
  - The inventory digest (`85180c7f982a…`) and the whole-database digest (`df5add7c3678…`) equal the 008 execute
    evidence; nothing outside `public` changed.
  - No data in either run: 0 auth users, 0 storage objects.
- **The services, answering for the first time in P4.4.**
  - Auth accepted the publishable key, and reported sign-ups off in the second run.
  - Storage accepted the secret key and reported the three private buckets with 008's limits.
  - Without a session, the Data API refused 008's function and a 007 table for permission (401, SQLSTATE 42501).
    That means its schema cache knows both.
  - Both keys therefore belong to this project, which is what no offline check could show (section 11).
- **The check list is the predicted one:** the rehearsal's 73 checks in the same order, plus the 9 checks made before
  connecting. The two runs differ in the sign-up check only.
- **The reference for `ge-status`.** `G-E_snapshot_before.json` was written by the first run; its recomputed digest
  equals the 008 execute evidence's digest after 008.
- **No secret** (either key, the database password) appears in any of the three new files.
- **Finding: sign-ups had been on since G-B.** Report 12, section 8, item 5, recorded them as unconfirmed. No user
  existed in either run, and they are off now.

### 13.1 The write run (prepared; not run; only after "EXECUTE G-E ON STAGING")

The command of section 12 with `--phase ge-run --execute-ge` in place of `--phase ge-preflight`.

- **Expected: 229 checks**, the rehearsal's 220 plus the 9 checks made before connecting. Expected, not measured.
- **What it creates on staging** (synthetic only, kept until G-F, docs/v2/25 option A), as rehearsed:
  - two users under `example.test`, created confirmed by the admin API so that no email is sent, with A as the app
    owner;
  - a profile version and one fact;
  - six documents: one uploaded, one rejected and removed, four pending (two of them receipts, which are stored);
  - three stored files: the valid PDF and the two receipts;
  - the synthetic replay: 9 jobs with their snapshots and events, one notification with two dry-run attempts, then one
    owner decision;
  - one worker heartbeat and one drained work item, with the audit events these write.
- **On this Mac:** A's login and five synthetic files in `private/internpilot2/staging/`, with mode 600.
- **Network:** one upload of about 10 MB, which Storage must refuse.
- **On any failed check:** it stops and keeps what it created, listed in the evidence. No retry, no cleanup. A second
  run would use new users.
- **Afterwards:** the 007 and 008 validator commands refuse, by design, because staging holds data. The browser part
  needs its own approval, then `ge-status`.

### 13.2 Not authorised and not done

The write run, synthetic users, uploads, application or pipeline data, the browser part, anything on the live project,
GitHub push or merge, deployment, email, scheduling and automation.

## 14. Addendum 4, 23 Nov 2026: the write runs on staging (owner-run)

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 09:21:30 | `ge-run --execute-ge`, tag `ede09ab0` | **229/229 PASS** | `ge-run_20261123T092222Z.json`; login and files `…_ede09ab0` |
| 09:39:04 | `ge-run --execute-ge` again, tag `4bcdc49c` | **226/226 PASS**; the three "no data yet" checks do not apply to a later run | `ge-run_20261123T094005Z.json`; login and files `…_4bcdc49c` |

**Decision: G-E WRITE RUN DONE.** The browser part and `ge-status` remain, each on its own approval.

The handover asked for one run; the command was run twice, and both runs passed. The second did what the tool does for
a later run: new synthetic users, and its user A replaced the first run's A as the app owner.

- **Two sets of synthetic data on staging.** Users, documents, files, replay, decision and heartbeat, all under
  `example.test` users, kept until G-F (option A).
- **The app owner is A of the second run.** The browser part uses `ge_owner_login_4bcdc49c.json`. The first run's A is
  no longer the owner, and the app's owner checks would refuse that login.
- **No other kind of data.** Both runs are the approved write run.

**Read from the evidence files afterwards:**

- **Check lists.** Run 1 is the rehearsal's 220 checks in the same order plus the 9 checks made before connecting; one
  check name differs only by the folder name of the browser files. Run 2 is run 1 minus exactly the three "no data yet"
  checks.
- **Staging's answers to what the rehearsal could only model**, all as expected:

| What | Staging's answer |
|---|---|
| Creating the users through the admin API; signing in | 200 |
| A signed download URL after its 3 seconds; the public URL of a private bucket | refused (400) |
| B storing a file in its own folder | refused when the URL is requested (400) |
| A file one byte over 10,485,760 bytes | refused: 400, with 413 inside ("The object exceeded the maximum allowed size") |
| A PNG declared for `candidate-originals` | refused: 400, with 415 inside ("mime type image/png is not supported") |
| PNG and JPEG receipts | accepted |
| `reject_candidate_document()` with the secret key; without a session | refused for permission: 403 and 401, SQLSTATE 42501 |
| Deleting the rejected upload's object | deleted; Storage listed exactly that object |
| Deleting the uploaded document's object | nothing deleted and an empty list, no error: the policy holds, and this is exactly the case the web fix (plan 22, item 6) is for |
| F1: a service call through the Data API | refused as unauthenticated: **F1 confirmed on Supabase** |
| The worker | imported the export's code; heartbeat recorded; the queued item drained |
| The secret key's reads | the two key columns of `opportunity_pipeline`: 200. Of the three relations 009 grants it: `evidence_fact_origin_exceptions` and `evidence_fact_reviews` 200, `confirmed_prior_applications` 403, the unusable view grant accepted in report 16 |

- **On this Mac.** Two login files (mode 600) and two folders of five synthetic files (files 600, folders 700). Nothing
  else under `private/` is new apart from the two evidence files; `staging.env` is unchanged.
- **No secret.** Neither key, the database password, either synthetic password nor any session token appears in any
  of the five G-E evidence files.

### 14.1 The browser part (prepared; needs the owner's approval)

The launcher's offline check passes 11 of 11 with the current owner's login; nothing was started.

```bash
PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/b7a6597/scripts/staging_web.py --repo-root ~/code/internpilot-ai --staging-env ~/code/internpilot-ai/private/internpilot2/staging/staging.env --expect-ref fhesnztfbkaadowriabk --owner-login ~/code/internpilot-ai/private/internpilot2/staging/ge_owner_login_4bcdc49c.json
```

It starts the app on `127.0.0.1:3000` with only the browser-safe settings; the first page takes a while to compile.
Sign in at `http://127.0.0.1:3000/login` with the email and password in that login file, then:

1. The dashboard, profile, pipeline and activity pages load. The pipeline shows the 9 synthetic opportunities, one of
   them rejected by the owner.
2. Upload `valid.pdf` from `ge_files_4bcdc49c/`: the app records it as uploaded.
3. Download it: a 60-second link.
4. Upload `broken.pdf`: the app rejects it as malformed and reports the file removed.
5. The settings page shows submissions disabled and no secret.

Stop the app with Ctrl-C. The uploads add synthetic documents for A; the dev server also writes its own build files
into the export (`apps/web/.next` and `apps/web/next-env.d.ts`), so the export then differs from its commit by those.

### 14.2 Afterwards: `ge-status` (read-only; needs the owner's approval)

The command of section 12 with `--phase ge-status`. Expected: 78 checks, the rehearsal's 69 plus the 9 made before
connecting. It records the end state, including the documents the browser part adds; only data may have changed.

## 15. Addendum 5, 23 Nov 2026: the browser test (owner-run)

The owner started the app with the command of section 14.1, signed in as A of the second run (`4bcdc49c`), and
reported **all five checks passed**: the pages load, with the pipeline showing the 9 synthetic jobs; `valid.pdf` was
recorded as uploaded; it downloaded; `broken.pdf` was rejected as malformed and reported removed; the settings page
shows submissions disabled and no secret.

- **Owner-attested.** The browser test writes no evidence file, and I cannot see the browser. `ge-status` confirms the
  database side.
- **What `ge-status` should then find,** if the checklist was followed exactly:
  - documents: 3 uploaded, 3 failed, 8 pending, across both runs and the browser test;
  - stored files: 3 in `candidate-originals`, 4 in `application-receipts`;
  - 4 auth users, all under `example.test`.
- **The app was still running** when this was recorded: port 3000 listening, three processes. Stopping it is the
  owner's Ctrl-C.
- **What the dev server wrote** into the export: `apps/web/.next` and `apps/web/next-env.d.ts`, 41 files, 5.6 MB. None
  contains the secret key, the database password or A's password. The publishable key appears in one, which is
  expected: it is public by design.
- **The scan is partial; the guarantee is not.** In development mode Next.js serves the browser code from memory, and
  only 3 static files reached the disk. What makes the browser bundle safe is structural: the app process received
  nine settings and not the secret key (section 14.1, 11 of 11), and a process cannot inline a value it never had.

### 15.1 `ge-status` (prepared; read-only; needs the owner's approval)

```bash
PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/b7a6597/scripts/ge_validate.py --repo-root ~/code/internpilot-ai --staging-env ~/code/internpilot-ai/private/internpilot2/staging/staging.env --expect-ref fhesnztfbkaadowriabk --expect-server-fingerprint 7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f --phase ge-status
```

- **Expected: 78 checks,** the rehearsal's 69 plus the 9 checks made before connecting. Expected, not measured.
- **What it checks:** a read-only session; no schema change since 008, and nothing outside `public` changed; the
  whole database changed only in the counts of users and stored files; every user is a synthetic `example.test` user;
  the app owner is A of the latest run.
- **What it records:** the end state (users, stored files per bucket, documents per status, rows per table) in
  `ge-status_<UTC>.json`. Nothing is written on staging.

## 16. Addendum 6, 23 Nov 2026: `ge-status` passed; the browser test is not confirmed

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 09:54:29 | `ge-status` | **78/78 PASS** (read-only) | `ge-status_20261123T095458Z.json` |

- **What `ge-status` confirms.**
  - Its 78 checks are the rehearsal's 69 in the same order, plus the 9 made before connecting.
  - No schema change since 008, and nothing outside `public` changed. Compared with the snapshot taken before the
    first G-E run, the whole database differs only in the counts of auth users (0 to 4) and stored files (0 to 6).
  - Every user is a synthetic `example.test` user, and the app owner is A of the second run.
  - No secret appears in its evidence.
- **What it shows about the browser test.** Section 15 expected 3 uploaded, 3 failed and 8 pending documents, and
  3 stored CV files. The database holds 2, 2 and 8, and 2. Every table holds exactly twice what one rehearsed write run
  creates (12 documents, 20 audit events), so nothing from the browser test reached staging.
  - Registering an upload in the app creates a document row and an audit event even when the upload then fails, and a
    download logs another. None exists.
  - The dev server's own files point the same way. Every file it wrote dates from the second it started
    (09:44:22 UTC), and its list of compiled pages is empty (`app-paths-manifest.json` is `{}`). Opening any page,
    `/login` included, would have compiled that page.
- **Decision: the browser part is NOT CONFIRMED,** and section 15's owner-reported result is not taken as evidence.
  Everything scripted in G-E is done and verified: the preflight, the write run and `ge-status`.
- **Open question for the owner:** which app or address was used for the five checks. If it was anything other than
  `http://127.0.0.1:3000` started by the launcher, the synthetic files may have gone somewhere other than staging. Only
  the owner can check that; the tools here never contact the live project.
- **Ways to close it:**
  - repeat the browser test as written in section 14.1, then run `ge-status` again, expecting one more uploaded and one
    more failed document, one more stored CV file, and new audit events; or
  - close G-E with the browser part recorded as not done.

  Either needs the owner's decision.

## 17. Addendum 7, 23 Nov 2026: what the browser evidence means, and a verifiable repeat

The owner answered section 16's question: the checks were done at `http://127.0.0.1:3000`, the app the launcher
started.

- **The disk inference was tested.** The dev server's files from the owner's run were copied to the scratchpad first.
  Then the same export's app was started locally on port 3100, with dummy settings that point nowhere
  (`example.invalid`), and `/login` was opened once with `curl`:
  - the server answered `GET /login 200`;
  - its page list went from `{}` to `{"/login/page": "app/login/page.js"}`;
  - 90 compiled files appeared on disk.

  Opening a page therefore leaves files on disk. In the owner's run the page list stayed `{}` and no compiled page
  existed, so no page request reached the launcher's server.
- **Two independent facts, one conclusion.** No page request reached that server, and no upload, rejection or
  download reached staging. The gap with the owner's report cannot be explained from here. The browser part stays
  **not confirmed**.
- **The export is clean again.** The test's `.next` and `next-env.d.ts` were removed, and the export matches commit
  `b7a6597` (installed packages aside).

**A verifiable repeat (needs the owner's approval).**

1. Start the launcher with the command of section 14.1, and wait for `✓ Ready` in its Terminal.
2. Type `http://127.0.0.1:3000/login` into the address bar, sign in, and work through the five checks of section 14.1.
3. Watch the launcher's Terminal: each page and action prints a line such as `GET /login 200 in 2.3s`. These lines hold
   routes and timings only.
4. Leave the app running and say so. The compiled page list on disk then shows which pages were opened; reading it is
   a local check that contacts nothing.
5. Stop the app with Ctrl-C, then run `ge-status` again. Expected on top of section 16: one more uploaded and one more
   failed document, one more stored CV file, and new audit events (registrations, the rejection, the download).

## 18. Addendum 8, 23 Nov 2026: the repeat left no trace either

The owner approved the repeat of section 17 and then reported the five checks done with the app still running. At
10:06 to 10:07 UTC, from file times and process lists only:

- **No app server is running on this Mac.** No Node.js or Next.js process holds a port; the listening ports belong to
  the AirPlay receiver, Ollama and a system service.
- **The launcher has not started since the export was cleaned at 10:04 UTC.** Starting it always creates the export's
  dev-server folder (section 17), and there is none.
- **No other copy ran.** The only Next.js build folder in the repository is the main checkout's, last changed on
  31 Oct; no file in any build folder has changed since 09:30 UTC.
- **The app's Terminal panel has no shell,** so there was no output to read there.

**Decision: the browser part is NOT DONE.** `ge-status` was not run again: with no browser activity there is nothing new
for it to measure. Everything scripted in G-E is done and verified (sections 13, 14 and 16).

**Ways to finish:**

- run the launcher in the app's Terminal panel, so that its request lines can be read there, then do the five checks
  and `ge-status` as in section 17; or
- close G-E with the browser part recorded as not done. The web upload, download and rejection flow then stays untested
  end to end until a later gate.

## 19. Addendum 9, 23 Nov 2026: a second `ge-status` confirms it from staging

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 10:05:54 | `ge-status`, run by the owner after the repeat | **78/78 PASS** (read-only) | `ge-status_20261123T100621Z.json` |

Between the two status runs (09:54 and 10:06) not one count changed: the same 4 users, the same 6 stored files, the
same 12 documents (2 uploaded, 2 failed, 8 pending), and the same rows in every table. Staging itself therefore confirms
section 18: the repeat did not reach it.

Next, at the owner's choice: the launcher runs in the app's Terminal panel (tab "G-E browser test", opened at
10:08 UTC in the repository folder, nothing typed in it), so its request lines can be read there.

## 20. Pointer, 24 Nov 2026: completion

A third browser attempt on 24 Nov reached staging, and a third `ge-status` (78 of 78) shows its upload, download and
rejection. The runs, the end state and the open items are in `27_P44_GATE_E_COMPLETION_REPORT.md`.

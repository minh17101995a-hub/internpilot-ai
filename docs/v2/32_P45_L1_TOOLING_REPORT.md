# 32 · P4.5 gate L1: tooling for the live rollout — offline report

24 Nov 2026 · local branch `p44/gate-d-tooling`. Code commit `fefd537`, the last of eight from `1bd0cfc`; this
report is in the docs commits that follow. Offline only: no hosted connection was opened, to the live project or
anywhere else. Nothing was pushed, merged, deployed or installed. 009, 007 and 008 are not applied on the live
project.

**Decision: L1 IS BUILT; GATE L2 WAITS FOR THE INDEPENDENT REVIEW.** The owner asked the P4.4 session for a review of
this tooling before any hosted step. Until that review is back and its findings are settled, nothing of section 11
is to be run. L2 itself is not approved and was not run.

*This report was first committed at `cd06054` for the code commit `ba9b9f3`. It was revised the same day for the
early review of the first commit (section 5, rows 10 to 15) and for the review that is now pending.*

## 1. What the owner approved (24 Nov 2026)

Plan 31 as revised (`77b2da1`, 14 checklist items), with its recommended choices. That starts **gate L1 only**: the
offline tooling of the plan's section 9.

| Item of plan 31, section 11 | State |
|---|---|
| 1 to 6, 8 to 11, 14 | approved as recommended |
| 7 | the backup as the owner's step, with the restore test and the owner's copy of the stored files: approved. **Where its copies are kept: not decided** |
| 12 | not decided in this session; yes by the P4.4 session's relay (below). No documentation of Supabase was read |
| 13 | the owner's own look at the dashboard: open |

- **How it was given.** Two answers in the session that wrote the plan, by that session's transcript. The first,
  "Approve recommended", came at 11:32 SGT, five minutes before the plan's revision was committed (11:37 SGT).
  Nothing was built on it: I asked which text was meant. The second, "Approve here", came at 11:42 SGT and answered
  "Approve the revised 14-item plan 31 here, with its recommended choices?". The first code commit is from 11:58
  SGT.
- **What the P4.4 session relays** (its own record; I did not see these answers):
  - at about 11:45 SGT the owner also answered its box with "Approve as recommended". That box defined the phrase
    as the plan's marked choices, plus yes on the unmarked items 3, 6, 8, 11 and 12, for gate L1 only;
  - by that definition **item 12 is answered with yes**: Supabase's public documentation may be read. I have not
    relied on it. Nothing was read for L1, and I ask the owner before reading anything;
  - the owner asked there for an independent review of L1 before any hosted step ("Yes, review it").
- **Not approved:** L2, L3, L5, every dry run and every execution; anything on the live project; GitHub push,
  deployment, email, scheduling and automation.

## 2. What was built (plan 31, section 9, row by row)

| Row | State | Where |
|---|---|---|
| The live target | Built. Accepted only if its ref is on the production denylist **and** its connection is the production connection, by identifiers. `LIVE_*` names only, its own approval file, `verify-full`, no staging marker allowed | `agents/src/internpilot/live_target.py`, `scripts/live_target.py` |
| The live commands | Built: `connect`, `inventory`, and for each of 009, 007 and 008 `preflight`, `migrate`, `validate`, `revert` | `scripts/live_rollout.py` |
| Structure and data apart | Built. Structure must equal the record named by `--reference`. Data is recorded as counts and digests and must not move during a push | the same, `agents/src/internpilot/livecheck.py` |
| New read-only checks | Built: object owners; triggers on the two storage tables; stored files against 008's limits; documents per status; open sessions and queued work | `livecheck.py` |
| Expected results for the live profile | The machinery is built. The values come from L3: the inventory records the grant model, the plan of 009 and the default privileges 009 would leave. The rollback of 009 is generated in the dry run | evidence folder |
| Rehearsal | Built: every command through the pinned CLI on a cluster with the older grants and synthetic rows; the refusals; pushes made to fail; each revert; the model check of L4 | `scripts/live_rehearsal.py` |
| Backup helpers | Built: the dump, its record, the restore test, the check of the owner's copy of the stored files | `scripts/live_backup.py` |
| The app in use against the 009 matrix | Built, and required by the 009 phase itself | `scripts/live_app_check.py` |
| Tests | 101 new tests in six files | `agents/tests/test_p45_*.py`, `agents/tests/db/test_p45_*.py` |
| Not changed | Confirmed by git: from `77b2da1` to the code commit, 13 code and test files were added and none that existed was modified. The three migration files and their pins, `targets.py`, the staging tools and `supabase/migrations` are as they were | |

## 3. The commands

Check counts are from the rehearsal on PostgreSQL 17.12 (profile `legacy-functions`). "Read-only" means a session
the server itself keeps read-only. On the live project every command of this table runs only at a terminal
(section 4, line 0).

| Command | Session | What it does | Checks |
|---|---|---|---|
| `live_target.py init`, `set-key`, `check`, `approve`, `bind-fingerprint`, `retire` | none: local files only; a terminal only | The live configuration, its approval, the bound server fingerprint, and at the end the removal of the password file. `approve`, `bind-fingerprint` and `retire --execute-retire` ask for the ref at the tool's own prompt | n/a |
| `live_rollout.py --phase connect` | one READ ONLY transaction | The first contact: proves where it is, records the server fingerprint, writes nothing | 10 |
| `--phase inventory` | read-only | What the project really looks like: history, schema, owners, exact grants, default privileges, storage, data in counts and digests, the plan of 009 | 16 |
| `--phase migrate-009` | read-only | Dry run: entry state, the app in use, the generated rollback, exactly 009 pending | 40 |
| `--phase migrate-009 --execute-009` | writes: one transaction | The push and every post-check | 99 |
| `--phase validate-009` | read-only | The post-checks again, from the record of the execution | 23 |
| `--phase revert-009` | read-only; with `--execute-revert-009` one transaction | The generated rollback as a new migration | 18; 34 |
| `--phase preflight-007`, `migrate-007`, `--execute-007`, `validate-007` | as for 009 | The same for the 2.0 pipeline tables | 20; 24; 99; 56 |
| `--phase revert-007` | as for 009 | `007_rollback` as a new migration; the six tables are exported first | 18; 35 |
| `--phase preflight-008`, `migrate-008`, `--execute-008`, `validate-008` | as for 009 | The same for upload verification | 26; 28; 85; 31 |
| `--phase revert-008` | as for 009 | `008_rollback` as a new migration | 17; 33 |
| `live_backup.py dump` | one REPEATABLE READ, READ ONLY transaction, then `pg_dump` with its snapshot | The backup and its record | 11 |
| `live_backup.py restore-test` | none: offline | The dump restored into a throwaway cluster and compared with the record; the copy of the stored files | 12 |
| `live_app_check.py --ref <branch> --matrix 009` | none: git objects only | The app's statements against the matrix | 8 (11 with `--checkout`) |

## 4. What a write needs, all together

A phase without an execute flag cannot write: the server refuses it. An execution needs every line below, and the
tool checks each one. The checks of lines 5 to 9 are repeated immediately before the push.

0. A terminal. Every command on the live project, the read-only ones included, and every command of the live
   target tool refuses before it reads anything when it is started from a pipe, a script or another process
   (added after the early review; a tightening of plan 31, section 6, rules 9 and 10).
1. The approved live target, on the production denylist, with the six checks before connecting.
2. The server fingerprint the owner bound into the approval after the read-only `connect`.
3. `--expect-ref`, typed for that command, and the execute flag.
4. The owner's phrase, typed at the tool's own prompt in a terminal: "EXECUTE 009 ON LIVE" and so on. A pipe is
   refused.
5. `--reference`: the record that holds the state this gate must find. Structure must equal it exactly.
6. `--backup-record`: the record of a passing restore test of a dump of this server, taken that day.
7. A quiet system: no queued work, no worker session, no live source enabled.
8. For 009: `--app-checkout`, the checkout the app in use runs from, and `--rollback-sha256`, the digest of the
   rollback the dry run generated.
9. For 008: that backup record holds a passing check of the stored files, and the stored-object records are still
   those of the backup.

Nothing retries, resets, repairs or rolls back by itself. An uncertain outcome stops with the evidence kept.

## 5. What L1 found, and what was done about it

| # | Found | What it would have meant | Done |
|---|---|---|---|
| 1 | The committed rollback of 009 does **not** refuse on a database with the older grants. Plan 31, section 4, said it would | Run on the live project it would leave grants that are neither those before 009 nor 009's: the browser role could read nothing and could truncate | The live tool never stages it. `revert-009` uses only the rollback generated from the project's own grants. A test pins the behaviour. Plan 31 has the correction in its section 15.1 |
| 2 | A revert was impossible when a post-check failed after the commit, or when a run ended before recording the state | The undo would have needed a hand-made record at the worst moment | The state after every push is always recorded. `validate-NNN` can record it later. An undo reads the record even when its checks did not all pass |
| 3 | The inventory crashed on a table of another owner | A finding would have looked like a broken tool | Such a table counts as unknown and is reported as a finding |
| 4 | The app check could misplace a statement: an apostrophe in page text, a quote in a regular expression, or a web address in page text can look like a string or a comment | A statement could have been dropped without a word | Every occurrence of `.from(` and `.rpc(` in the raw text is accounted for. One that the reading cannot place for certain fails the check |
| 5 | `pg_dump` 17 writes `CREATE SCHEMA public` when that schema is not the untouched default one, and still writes its grants as changes to the schema a new database starts with | A restore test that dropped the schema first lost a grant; one that kept it saw an "error" | The schema stays. Exactly that one refused statement is expected, once. Any other error fails |
| 6 | A digest of records depends on the session's time zone | A correct restore would have looked wrong on another machine | The dump records the settings that shape the digests; the restore test applies them. The rehearsal restores in another time zone on purpose |
| 7 | The project's own record of "exact grants" covers the API roles | A lost grant to another role would not have shown in a restore test | The restore test also compares every grant of every role in the dumped schemas, with its grantor |
| 8 | Three of my database tests assumed an empty database, and two test files had the same name | They passed alone and failed in the whole suite | Fixed. Found by running the whole suite on four grant pictures and two PostgreSQL versions |
| 9 | Started from an exported copy that lies inside a checkout, the app check read the app's path relative to the export | It found no file and failed, for the wrong reason | Every path is meant from the top of the repository. The checkout named for the 009 gate must be the top of a git checkout. Found by running the tests from the export |

Rows 10 to 15 are from the P4.4 session's early review of the first commit (`1bd0cfc`). It found nothing blocking.
All six are done in `8feac09`, the seventh code commit. Row 10 changes how the tools behave: the owner can ask to have it taken out.

| # | Found by the early review | Done |
|---|---|---|
| 10 | "Owner-run" was a rule for me, not a property of the tools: only `init` and `set-key` refused without a terminal. `approve`, `bind-fingerprint`, `retire` and every `live_rollout.py` phase ran from any process | Every command of the live target tool, every phase on the live project (read-only ones included), `dump` on the live project and `restore-test` of a live backup now refuse without a terminal, before they read anything. `approve`, `bind-fingerprint` and `retire --execute-retire` also ask for the ref at the tool's own prompt. Tried from the export with made-up paths: all three tools refuse in my shell |
| 11 | `init` asked whether `--ca` is a link after resolving the path, so the answer was never yes | It is asked before |
| 12 | `LIVE_SUPABASE_URL` accepted a user, a password and a fragment | The whole authority must be the host, and nothing may follow it |
| 13 | `bind-fingerprint` and `retire` took any `--evidence-dir` | The option is gone. A fingerprint is bound only from the live evidence folder |
| 14 | `retire` removed the password file before it wrote its record; and a `live.env` that was never approved could not be retired | The record is written first, and nothing is removed if it cannot be. Without an approval the ref is checked against the file itself |
| 15 | The refusal of a connection that is not the production one did not say which part differs | It names the parts (host, port, user, database), never a value |

| 16 | Found while preparing the review package, not by the review: the rehearsal script had 17 type-check findings of its own (rows that might be absent; names reused for values of another kind) | Fixed in `fefd537`. No behaviour changed and no tool was touched; the rehearsal passes as before |

**The limit of row 10, said plainly.** A terminal check stops a pipe, a script and an agent's shell. It does not
stop a program that can type into the owner's own Terminal window. The rule that every hosted step is the owner's
therefore stays a rule for me as well.

## 6. Offline results on this Mac

Python 3.14.6, PostgreSQL 17.12 and 16.15, pinned Supabase CLI 2.122.0 from the local cache, telemetry off. Clean
environment, no cache written, temporary files in a scratch folder outside the repository.

The suites were run on `8feac09`. The last code commit, `fefd537`, changes only the rehearsal script (row 16 of
section 5); after it the four rehearsals, `ruff` and `mypy` were run again, and the offline tests from the export.

| What | Result |
|---|---|
| The whole worker suite, PostgreSQL 17.12, the older grants | **1136 passed, 35 skipped, 0 failed** |
| The same without the database tests | 826 passed, 16 skipped |
| Database tests, 17.12, the older grants plus 009 | 326 passed, 3 skipped |
| Database tests, 17.12, the 2026 grants plus 009 | 326 passed, 3 skipped |
| Database tests, PostgreSQL 16.15, the older grants | 304 passed, 25 skipped |
| Database tests, 17.12, the 2026 grants **without** 009 | 290 passed, 19 skipped, **20 failed**: see below |
| The 101 new tests | pass in all five runs. One skips where the grants are not the older ones, and on PostgreSQL 16 |
| Rehearsal, profile `legacy` | 88 of 88 |
| Rehearsal, profile `legacy-functions` | 88 of 88 |
| Rehearsal, `legacy-functions`, locale `C.UTF-8` | 88 of 88 |
| Rehearsal, `--model` of a recorded inventory (the L4 mode) | 88 of 88 |
| `ruff` on the 13 new files | clean |
| `mypy`, project settings, on the two new modules | clean |
| `mypy` on the five new scripts | no finding of their own. It reports only the older ones of two modules they import, which this work did not touch: 3 in `staging_validate.py`, 12 in `gc0_rehearsal.py` |

- **Against the state before this work,** measured the same way from an export of the plan's commit `77b2da1`:

  | Suite | At `77b2da1` | Now | Difference |
  |---|---|---|---|
  | Without the database tests | 740 passed, 16 skipped | 826 passed, 16 skipped | the 86 new offline tests |
  | Database tests, 2026 grants plus 009 | 312 passed, 2 skipped | 326 passed, 3 skipped | the 15 new database tests, one of which skips there |
  | Database tests, 2026 grants without 009 | 276 passed, 18 skipped, 20 failed | 290 passed, 19 skipped, 20 failed | the same 15; the same 20 failures |

  The two baseline figures are also the ones the P4.4 session gave for comparison.
- **The 20 failures are not new and not in a P4.5 test.** They are in six older test files. On the 2026 grants
  without 009 the browser role cannot read, which is what P4.4 found and why 009 exists. The same 20 tests fail
  at the plan's commit `77b2da1`, before any of this code (the table above). It is listed as a follow-up in
  section 9.
- **What the rehearsal drives:** every command of section 3 through the pinned CLI over TLS with `verify-full`, as a
  `postgres` that is not a superuser, on a database with synthetic rows, an Auth user and stored-object records. Of
  the 88 steps, 46 are refusals and failures made on purpose: a wrong or missing reference, fingerprint, phrase,
  backup record or rollback digest; a staging marker; an object of another owner; an app outside the matrix; a copy
  of the files with one file missing or changed; a push that the server cancels before commit.
- **Each revert was executed** in reverse order (008, 007, 009), and the state after it compared with the state
  before the gate: schema inventory, exact grants, default privileges, everything outside `public`, buckets,
  rows, users and stored objects.

## 7. The web app in use against the 009 matrix

`scripts/live_app_check.py --ref p3/eligibility-scoring --matrix 009`, read from git only.

| Question | Result |
|---|---|
| Which app | `p3/eligibility-scoring` at `5e93a44a7381`; 64 source files of `apps/web`, its unit tests left out; 14 page files |
| Statements | 43: 23 reads, 14 function calls, 1 insert, 1 update, 4 storage calls |
| Could every statement be read for certain | yes; no occurrence in a string or in a comment |
| Clients | made with the publishable key only; no secret key name is read |
| Relations it reads | 13, all readable for the signed-in role under 009 |
| Functions it calls | 14, all executable for the signed-in role under 009 |
| Direct writes | 2, both on `evidence_facts`, both inside the column grants: insert (`owner_id`, `profile_id`, `category`, `claim`, `source_ref`), update (`category`, `claim`, `source_ref`) |
| Columns it names | all in the recorded 001-006 inventory |
| **Result** | **8 of 8 checks pass.** The numbers equal the comparison of names in plan 31, section 8.1 |

- **This branch's web code** (`200107efc34e`) passes against the 008 matrix, 8 of 8. Against 009 alone it fails
  two checks, as it must: it reads two tables of 007 and calls two functions of 007 and one of 008.
- **What a pass does not say.**
  - It judges for the signed-in role. A statement sent while signed out runs as `anon`, which 009 gives one
    function and nothing else. The owner's look at the app covers that: signed out, then signed in.
  - A query handed to another function is followed no further than the call.
  - Storage calls are listed, not judged. 009 leaves the storage schema untouched and 007 does not name it. What
    008 adds there is checked by the 008 gate.
  - It is about privileges. Whether a page works is the owner's look at the app after 009 (plan 31, section 8.1).

## 8. What cannot be rehearsed offline

- **The live project itself.** Its grants, default privileges, storage version and triggers were never measured. L3
  reads them. L4 then builds a local model from that record and runs the rehearsal on it (`--model`).
- **`pg_dump` through the pooler.** The rehearsal dumps over TLS with `verify-full` from a local cluster. Whether
  the live pooler lets `pg_dump` use another session's snapshot is not known. If it does not, the dump stops
  before writing a file, and `--no-shared-snapshot` is the owner's explicit fallback.
- **Whether `postgres` may read every table of `auth` and `storage` there.** The dump checks this before it dumps
  and names what is refused. Nothing is skipped.
- **A restore of the real `auth` and `storage` schemas** into a plain PostgreSQL. The rehearsal uses the local
  stand-ins. On the real dump the restore test may report an error or a difference, for example for an extension
  this Mac does not have. It reports; it never hides.
- **The download of the stored files in the dashboard.** It is the owner's step. Names do not matter: the check is
  by content and count.
- **The dev server's trace of the app in use** after 009. It is the owner's look, on its own go-ahead.

## 9. Risks and open items

- **Items 7, 12 and 13 of the plan are open** (section 1). Where the backup copies live is needed before L5.
- **"That day" is this Mac's calendar day.** A backup taken before midnight does not count after it.
- **The restore test holds real rows for a few minutes,** in a private temporary folder that is removed at the end.
  If a run is cut off, the next one refuses to start until `--clear-leftovers` removes what was left.
- **More conditions mean more refusals.** Each one fails closed, and each refusal names what is missing. The
  terminal rule also means the owner cannot start a live command from a script or with input from a file.
- **The evidence of the app check holds the path of the owner's checkout.** It stays in the private evidence folder.
- **Python 3.14 on this Mac.** The owner tools are written for 3.10 to 3.14 and were run on 3.14.6 only.
- **The P4.4 rehearsals were not run again.** Their files are unchanged.
- **Follow-up, not part of L1:** the 20 older database tests that fail on the 2026 grants without 009 (section 6)
  could skip on that picture, as newer tests do. They were left as they are.

## 10. The export

`build/p44-gate-d-tooling/build/p45-live-tools/fefd537` under the main checkout's folder, on this Mac. Both `build/`
folders are git-ignored. It lies inside this branch's own work folder, so nothing was written into the main checkout
itself.

| Check | Result |
|---|---|
| Files | 499, byte-identical to the code commit `fefd537`: content and file modes, none missing, none extra |
| Env files and private data | none, apart from the committed `.env.example`, whose secret keys are empty |
| The four offline P4.5 test files, run from the export | 86 passed |
| `--help` of the five scripts, run from the export | each exits 0 |
| Where the code loads from | the export, scripts and `internpilot` package alike |
| The app check started from the export | `p3/eligibility-scoring` against 009: 8 of 8 |
| The live commands started from the export in my shell, with made-up paths | `live_target.py check`, `live_rollout.py --phase connect` and `live_backup.py dump` each refuse: "run this in a terminal"; nothing was read |
| After these runs | still byte-identical; no cache file was written into it |

The owner's Python is `agents/.venv/bin/python` of the main checkout, as for every hosted step so far. The earlier
exports of `ba9b9f3` and `8feac09` were removed.

## 11. The package for gate L2 (ON HOLD for the review; not approved; not run)

**Do not run anything of this section yet.** The owner asked for an independent review before any hosted step. The
commands stay here for the reviewer to read. They may change with the review's findings, and they are valid only
for the export named in them.

L2 is two things: the live target, made and approved by the owner on this Mac, and the first contact, one
read-only transaction. Nothing below was run. The pre-connection checks could not be tried against the real files:
they read the production env file and `private/`, which I do not open. Each command must be started in the
owner's Terminal: it refuses anywhere else. `approve` and `bind-fingerprint` ask for the ref again at their own
prompt.

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-gate-d-tooling/build/p45-live-tools/fefd537
PY=$REPO/agents/.venv/bin/python
REF=    # after the equals sign: the live project's ref, typed by you; it is never written into a tracked file
CA=     # after the equals sign: the path of the CA certificate downloaded from the project's Database Settings
```

Left empty, `REF` and `CA` make every command below refuse.

Step 1, local, nothing is contacted. `init` asks for the database password at a hidden prompt.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" init --repo-root "$REPO" --confirm-ref "$REF" --ca "$CA"
```

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" check --repo-root "$REPO"
```

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" approve --repo-root "$REPO" --confirm-ref "$REF"
```

Step 2, the first contact: one READ ONLY transaction.

```bash
DO_NOT_TRACK=1 PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --phase connect
```

Step 3, local: bind the fingerprint the database reported. Then I read the record in
`private/internpilot2/live_evidence/` and report.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" bind-fingerprint --repo-root "$REPO" --confirm-ref "$REF"
```

- **What to expect from `connect`:** 10 checks in the rehearsal. On the live project 18, by my count of the code:
  the same ten, the six before connecting, and two that apply only to a Supabase project. It ends with the server
  version, the migration history as names, and the fingerprint. It writes nothing: the transaction is read-only
  and is rolled back.
- **If the project is paused,** `connect` fails to reach it and stops. Restoring it is the owner's act in the
  dashboard.
- **Optional, before L3:** `live_target.py set-key` adds the publishable key at a hidden prompt, for the one read of
  the sign-up setting during `inventory`.

## 12. Next steps (prepared; none approved)

| Gate | Who | Needs |
|---|---|---|
| The review of L1 | the P4.4 session; fixes are mine | the commit range `77b2da1..` the head of this branch; the owner decides on each finding |
| L2 | the owner | the review settled; a go-ahead for L2; section 11 |
| L3 `inventory` | the owner | its own go-ahead; the bound fingerprint |
| L4 | me, offline | the L3 record: the model, the rehearsal on it, the generated rollback |
| L5 the backup | the owner | its own go-ahead; where the copies are kept (item 7); `live_backup.py dump`, the downloads, `restore-test` |
| L6 009 | the owner | a dry run on its own go-ahead; then "EXECUTE 009 ON LIVE"; then the look at the app |
| L7 007, L8 008 | the owner | each a dry run, then its phrase |
| L9 | me, offline; the owner for `retire` | the close-out |

## 13. Not authorised and not done

Any hosted connection; any contact with Supabase or GitHub; the live target file and its approval; a backup of the
live project; anything on the live project; real data; GitHub push or merge; deployment; email; scheduling;
automation and applications; any install. `agents/.env`, `agents/.env.save` and `apps/web/.env.local` were not
read. Nothing under `private/` was opened or written. The main checkout was not switched or edited: the app in use
was read from git objects only. No documentation of Supabase was read.

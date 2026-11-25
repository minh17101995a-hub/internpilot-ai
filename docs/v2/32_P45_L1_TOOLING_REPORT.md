# 32 · P4.5 gate L1: tooling for the live rollout — offline report

24-25 Nov 2026 · local branch `p44/gate-d-tooling`. Code commit `598de23`, the last of twenty from `1bd0cfc` (the probe
fix of section 18; the tools of sections 1 to 17 are those of `79aeb9d`); this
report is in the docs commits that follow. My work was offline only: no connection was opened to the live project
or to any Supabase project. The one outside contact is the pinned CLI's own lookup of its latest version on GitHub
(section 13). The first contact with the live project was the owner's gate L2, one read-only transaction (section
15). Nothing was pushed, merged, deployed or installed. 009, 007 and 008 are not applied on the live project.

**Decision: L1 IS BUILT AND CHECKED. GATES L2 AND L3 ARE DONE BY THEIR EVIDENCE (SECTIONS 15 AND 17). THE BACKUP
PLAN (PLAN 31'S L5, WHICH THE OWNER CALLS L4) IS APPROVED, AND ITS PRACTICE RUN PASSED (REPORT 33); THE REAL BACKUP
WAITS FOR THE DAY OF THE 009 PUSH.**
- The P4.4 session's independent review found nothing that blocks L2 to L5. Its finding for L6 is fixed, and so is
  the case the reviewer added to it: the tool's own connection gone when the push's session must be ended (sections
  14.5 and 14.6). The reviewer checked that fix (section 14.7).
- It raised one more point, to be fixed before L6: how a revert's dry run reads an unknown outcome. The owner said
  "Yes, fix it now", and it is fixed in `79aeb9d` (section 14.8).
- At the owner's "Yes, prepare L2", section 11 holds the L2 commands for the export of `79aeb9d`. The reviewer
  checked both the commit and the commands (section 14.9).
- The owner ran L2 on 25 Nov, from 09:19 to 09:23 SGT. The P4.4 session read the connect record: 18 of 18 checks
  passed in one read-only transaction, the history is 001 to 006, and the fingerprint is recorded. That it was bound
  into the approval is shown only by the approval file's time, until L3's step 2 and its first check prove it
  (sections 15 and 16).
- The owner ran L3 on 25 Nov. Its second run passed 23 of 23 checks and wrote the reference state for 009, which
  belongs to the bound fingerprint (section 17). That also proves the binding of L2. The first run's failure was
  most likely the owner's Ctrl-C, recorded as a database error (section 17.4).
- The probe fix the owner approved before L6 is in the code commit `598de23` (section 18), for the P4.4 session's
  check. No L6 command is prepared.

*This report was first committed at `cd06054` for the code commit `ba9b9f3`. It was revised the same day for the
early review of the first commit (section 5, rows 10 to 15), for the review that is now pending, and for the owner's
eight decisions on the interim review and the documentation reading (section 14), for the final review
(section 14.5), for the case the reviewer added (section 14.6), for the reviewer's check of the fix
(section 14.7), for the point it raised before L6 (section 14.8, 25 Nov), and for the reviewer's check of that
fix and of the L2 commands (section 14.9), for gate L2, run by the owner on 25 Nov (section 15), for the L3
commands (section 16), and for gate L3, run by the owner the same day (section 17).*

## 1. What the owner approved (24 Nov 2026)

Plan 31 as revised (`77b2da1`, 14 checklist items), with its recommended choices. That starts **gate L1 only**: the
offline tooling of the plan's section 9.

| Item of plan 31, section 11 | State |
|---|---|
| 1 to 6, 8 to 11, 14 | approved as recommended |
| 7 | the backup as the owner's step, with the restore test and the owner's copy of the stored files: approved. **Where its copies are kept: not decided** |
| 12 | **yes**: the owner answered "Yes, read it" in this session. The documentation was read the same day (section 14.2) |
| 13 | the owner's own look at the dashboard: open |

- **How it was given.** Two answers in the session that wrote the plan, by that session's transcript. The first,
  "Approve recommended", came at 11:32 SGT, five minutes before the plan's revision was committed (11:37 SGT).
  Nothing was built on it: I asked which text was meant. The second, "Approve here", came at 11:42 SGT and answered
  "Approve the revised 14-item plan 31 here, with its recommended choices?". The first code commit is from 11:58
  SGT.
- **What the P4.4 session relays** (its own record; I did not see these answers):
  - at about 11:45 SGT the owner also answered its box with "Approve as recommended". That box defined the phrase
    as the plan's marked choices, plus yes on the unmarked items 3, 6, 8, 11 and 12, for gate L1 only;
  - by that definition item 12 is answered with yes. I did not rely on the relay: the owner answered "Yes, read it"
    in this session afterwards;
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
| Tests | 117 new tests in six files | `agents/tests/test_p45_*.py`, `agents/tests/db/test_p45_*.py` |
| Not changed | Confirmed by git: from `77b2da1` to `79aeb9d`, 13 code and test files were added and none that existed was modified. The three migration files and their pins, `targets.py`, the staging tools and `supabase/migrations` are as they were. **That held until the probe fix of section 18** (`598de23`): it modifies `agents/src/internpilot/privprobe.py`, a P4.4 module that `staging_validate` also uses. `targets.py`, the migrations and their pins, the release records and every P4.4 test are still untouched | |

## 3. The commands

Check counts are from the rehearsal on PostgreSQL 17.12 (profile `legacy-functions`, code `79aeb9d`). "Read-only"
means a session the server itself keeps read-only; since the eight decisions, the tool's own session is read-only
during executions too, and the CLI writes in its own. On the live project every command of this table asks for a
terminal (section 4, line 0).

| Command | Session | What it does | Checks |
|---|---|---|---|
| `live_target.py init`, `set-key`, `check`, `approve`, `bind-fingerprint`, `retire` | none: local files only; a terminal only | The live configuration, its approval, the bound server fingerprint, and at the end the removal of the password file. `approve`, `bind-fingerprint` and `retire --execute-retire` ask for the ref at the tool's own prompt | n/a |
| `live_rollout.py --phase connect` | one READ ONLY transaction | The first contact: proves where it is, records the server fingerprint, writes nothing | 10 |
| `--phase inventory` | read-only | What the project really looks like: history, schema, owners, exact grants, default privileges, storage, data in counts and digests, the plan of 009 | 16 |
| `--phase migrate-009` | read-only | Dry run: entry state, the app in use, the generated rollback, exactly 009 pending | 40 |
| `--phase migrate-009 --execute-009` | the CLI writes: one transaction | The checks again, the phrase, the checks right before the push, the watched push, every post-check | 105 |
| `--phase validate-009` | read-only | The post-checks again, from the record of the execution | 23 |
| `--phase revert-009` | read-only; with `--execute-revert-009` the CLI writes, one transaction | The generated rollback as a new migration | 19; 40 |
| `--phase preflight-007`, `migrate-007`, `--execute-007`, `validate-007` | as for 009 | The same for the 2.0 pipeline tables | 21; 24; 105; 56 |
| `--phase revert-007` | as for 009 | `007_rollback` as a new migration; the six tables are exported first | 19; 41 |
| `--phase preflight-008`, `migrate-008`, `--execute-008`, `validate-008` | as for 009 | The same for upload verification. In the rehearsal the execution is cut off on purpose right after its commit; `validate-008` then finds out | 26; 28; cut off; 31 |
| `--phase revert-008` | as for 009 | `008_rollback` as a new migration. In the rehearsal its execution is cut off on purpose; the same revert as a dry run finds out | 18; cut off; 10 |
| `live_backup.py dump` | one REPEATABLE READ, READ ONLY transaction, then `pg_dump` with its snapshot | The backup and its record; first the tables it could not read and those where row-level security would stop it | 12 |
| `live_backup.py restore-test` | none: offline | The dump restored into a throwaway cluster and compared with the record; the copy of the stored files | 12 |
| `live_app_check.py --ref <branch> --matrix 009` | none: git objects only | The app's statements against the matrix | 8 (11 with `--checkout`) |

## 4. What a write needs, all together

A phase without an execute flag cannot write: its session is one the server keeps read-only. An execution needs
every line below, and the tool checks each one.

0. A terminal. Every command on the live project, the read-only ones included, and every command of the live target
   tool refuses before it reads anything when started from a pipe or a script that sets up no terminal. This guards
   against mistakes; it is not a barrier, since any process can open a pseudo-terminal (section 5, row 10).
1. The approved live target, on the production denylist, with the six checks before connecting.
2. The server fingerprint the owner bound into the approval after the read-only `connect`.
3. `--repo-root`, `--expect-ref` typed for that command, and the execute flag.
4. `--reference`: the record that holds the state this gate must find. Structure must equal it exactly.
5. `--backup-record`: the record of a passing restore test of a dump of this server, taken that day, that holds
   exactly the data there is now (rows and a digest per table, Auth users, stored-object records).
6. A quiet system: no queued work, no worker session, no live source enabled.
7. For 009: `--app-checkout`, the checkout the app in use runs from, and `--rollback-sha256`, the digest of the
   rollback the dry run generated.
8. For 008: that backup's restore test checked the owner's copy of the stored files.
9. The owner's phrase, typed at the tool's own prompt once every check above has passed: "EXECUTE 009 ON LIVE" and
   so on. A pipe is refused.
10. Right after the phrase, immediately before the push: lines 4 to 8 again; no other session has had a writing
    transaction open for more than a second, or holds a lock on a table in `public` or on `storage.objects` or
    `storage.buckets`; and no other session of the connecting role is running a statement or sits in an open
    transaction.

**During and after the push.**
- **The lock wait is bounded.** The tool's own session watches the push. A statement of the pushed file that waits
  more than 30 seconds for a lock is cancelled, and the file's one transaction rolls back.
- **Nothing keeps running unseen, on the server either.** The CLI sends a migration in one go, so its server session
  could finish it alone after the CLI is gone. When the CLI is stopped (a timeout, Ctrl-C) or a push ends badly, the
  push's server session is ended first, then the CLI and every process it started are stopped.
  - If the tool's own connection is gone at that moment, a new one ends the session. It is proven first exactly like
    the first one (the approved endpoint, the application's own database, the bound fingerprint), and it is
    read-only.
  - If no such connection can be opened, nothing is ended and the outcome stays unknown.
  - A push that writes cannot start without this step.
- **"Not committed" only when certain.** It needs the history to lack the migration and no other session of the
  connecting role to be busy. Otherwise the outcome stays unknown.
- **A record whatever happens.** An intent record is filed before the push. The run's own record is written whatever
  ends the run.
- **An unknown outcome stops everything.** When the push may or may not have committed, the tool says STOP and exits
  with code 3. `validate-NNN`, named with either record, finds out from the history. For a revert, the same revert
  run again without its execute flag does that. Neither reads "not in the history" as "not committed" while another
  session of the connecting role is busy: both then say "not settled yet", and are run again once it has ended.
- **Nothing retries, resets, repairs or rolls back by itself.**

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
All six are done in `8feac09`, the seventh code commit. Row 10 changes how the tools behave: the owner can ask to
have it taken out.

| # | Found by the early review | Done |
|---|---|---|
| 10 | "Owner-run" was a rule for me, not a property of the tools: only `init` and `set-key` refused without a terminal. `approve`, `bind-fingerprint`, `retire` and every `live_rollout.py` phase ran from any process | Every command of the live target tool, every phase on the live project (read-only ones included), `dump` on the live project and `restore-test` of a live backup now refuse without a terminal, before they read anything. `approve`, `bind-fingerprint` and `retire --execute-retire` also ask for the ref at the tool's own prompt. Tried from the export with made-up paths: all three tools refuse in my shell |
| 11 | `init` asked whether `--ca` is a link after resolving the path, so the answer was never yes | It is asked before |
| 12 | `LIVE_SUPABASE_URL` accepted a user, a password and a fragment | The whole authority must be the host, and nothing may follow it |
| 13 | `bind-fingerprint` and `retire` took any `--evidence-dir` | The option is gone. A fingerprint is bound only from the live evidence folder |
| 14 | `retire` removed the password file before it wrote its record; and a `live.env` that was never approved could not be retired | The record is written first, and nothing is removed if it cannot be. Without an approval the ref is checked against the file itself |
| 15 | The refusal of a connection that is not the production one did not say which part differs | It names the parts (host, port, user, database), never a value |

| # | Found while preparing the review package, not by the review | Done |
|---|---|---|
| 16 | The rehearsal script had 17 type-check findings of its own (rows that might be absent; names reused for values of another kind) | Fixed in `fefd537`. No behaviour changed and no tool was touched; the rehearsal passes as before |

**The limit of row 10, said plainly** (corrected after the interim review). A terminal check stops a pipe, or a
script that sets up no terminal. It is not a barrier: any process can open a pseudo-terminal and pass it, as a run
with `script -q /dev/null` and made-up paths showed on 24 Nov. It guards against mistakes. That every hosted step is
the owner's own stays a rule for whoever runs the tools; the code cannot enforce it.

## 6. Offline results on this Mac

Python 3.14.6, PostgreSQL 17.12 and 16.15, pinned Supabase CLI 2.122.0 from the local cache, telemetry off. Clean
environment, no cache written, temporary files in a scratch folder outside the repository.

All numbers below are from runs on the code commit `79aeb9d`.

| What | Result |
|---|---|
| The whole worker suite, PostgreSQL 17.12, the older grants | **1152 passed, 35 skipped, 0 failed** |
| The same without the database tests | 839 passed, 16 skipped |
| Database tests, 17.12, the older grants plus 009 | 329 passed, 3 skipped |
| Database tests, 17.12, the 2026 grants plus 009 | 329 passed, 3 skipped |
| Database tests, PostgreSQL 16.15, the older grants | 307 passed, 25 skipped |
| Database tests, 17.12, the 2026 grants **without** 009 | 293 passed, 19 skipped, **20 failed**: see below |
| The 117 new tests | pass in all five runs. One skips where the grants are not the older ones, and on PostgreSQL 16 |
| Rehearsal, profile `legacy` | 113 of 113 |
| Rehearsal, profile `legacy-functions` | 113 of 113 |
| Rehearsal, `legacy-functions`, locale `C.UTF-8` | 113 of 113 |
| Rehearsal, profile `mixed` (older grants, the new defaults of 30 Oct 2026) | 113 of 113 |
| Rehearsal, `--model` built from the `mixed` run's recorded inventory (the L4 situation) | 113 of 113 |
| `ruff` on the 13 new files | clean |
| `mypy`, project settings, on the two new modules | clean |
| `mypy` on the five new scripts | no finding of their own. It reports only the older ones of two modules they import, which this work did not touch: 3 in `staging_validate.py`, 12 in `gc0_rehearsal.py` |

- **Against the state before this work,** measured the same way from an export of the plan's commit `77b2da1`:

  | Suite | At `77b2da1` | Now | Difference |
  |---|---|---|---|
  | Without the database tests | 740 passed, 16 skipped | 839 passed, 16 skipped | the 99 new offline tests |
  | Database tests, 2026 grants plus 009 | 312 passed, 2 skipped | 329 passed, 3 skipped | the 18 new database tests, one of which skips there |
  | Database tests, 2026 grants without 009 | 276 passed, 18 skipped, 20 failed | 293 passed, 19 skipped, 20 failed | the same 18; the same 20 failures |

  The two baseline figures are also the ones the P4.4 session gave for comparison.
- **The 20 failures are not new and not in a P4.5 test.** They are in six older test files. On the 2026 grants
  without 009 the browser role cannot read, which is what P4.4 found and why 009 exists. The same 20 tests fail
  at the plan's commit `77b2da1`, before any of this code (the table above). It is listed as a follow-up in
  section 9.
- **What the rehearsal drives:** every command of section 3 through the pinned CLI over TLS with `verify-full`, as a
  `postgres` that is not a superuser, on a database with synthetic rows, an Auth user and stored-object records.
- **More than half of its 113 steps are refusals and failures made on purpose** (62 of them; the newest are the
  revert left waiting with no way to end it, and its dry run while it waits):
  - a wrong or missing reference, fingerprint, phrase, backup record or rollback digest;
  - a staging marker, or an object of another owner;
  - an app outside the matrix;
  - a copy of the files with one file missing or changed;
  - a table the role may not read, or row-level security that would stop the dump;
  - a backup that no longer holds the data there is now;
  - a lock or a writing transaction held when the push is due, and a lock taken just as it starts;
  - runs cut off before and after their commit, and pushes stopped while they wait for a lock: by the timeout, by
    Ctrl-C, and by the tool's own connection dropping;
  - a revert left waiting with nobody able to end it, whose dry run then says "not settled yet".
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
- **The watchdog through the pooler.** The push's session is recognised by the statement it runs, not by its client
  name, which a pooler may change. The cancel, and the end of a stopped push's session, go from the tool's own
  session, as the same role, to the server. Not tried through Supabase's pooler. If the end of a session fails there,
  the tool says so and the outcome stays unknown. If the tool's own connection has dropped, the session is ended over
  a new one, proven like the first; that was not tried through the pooler either.
- **How often Supabase's own services write at the moment of a push.** The check right before the push refuses
  while any other writing transaction has lasted more than a second, whatever role runs it. Locally there are none.
  On the live project an occasional refusal is possible, and a retry is the owner's decision.

## 9. Risks and open items

- **Items 7 and 13 of the plan are open** (section 1). Where the backup copies live is needed before L5.
- **The backup must hold the data there is now.** Any write between the backup and the push refuses the push until a
  new backup is taken. That includes the app in use, or a write by Supabase's own services in `auth` or `storage`.
  After 007, 008 needs a new backup. "That day" is also still this Mac's calendar day.
- **The live project is probably a mixed grant picture** since 30 Oct 2026 (section 14.2). The rehearsal covers it,
  and L4 builds the model from what L3 records.
- **The restore test holds real rows for a few minutes,** in a private temporary folder that is removed at the end.
  If a run is cut off, the next one refuses to start until `--clear-leftovers` removes what was left.
- **More conditions mean more refusals.** Each one fails closed, and each refusal names what is missing. The
  terminal rule also means the owner cannot start a live command from a script or with input from a file. The checks
  right before a push may refuse because of another role's writing transaction or an autovacuum on a table; a retry
  is the owner's.
- **The terminal rule is a guard, not a barrier** (section 5, row 10).
- **Another session of the same role keeps an outcome open.** That includes a query in the dashboard's SQL editor,
  which runs as `postgres`. While one is busy, a push is refused, and neither `validate-NNN` nor a revert's dry run
  will settle an unknown outcome until it has ended.
- **A revert's first dry run can speak of an earlier revert that does not exist** (open, wording only). While
  another session of the role is busy, every revert dry run says "not settled yet … an earlier revert … whose outcome
  is unknown", even when there was no earlier execution. It fails closed; only the wording is off (section 14.9).
- **A push whose waiting statement is not one of the file's** (for example one the CLI adds itself) is not
  recognised as the push's: its session is not ended, and the outcome stays unknown until `validate-NNN` settles it.
  The reviewer's probe showed exactly that, and that such a push may commit later (section 14.7).
- **A dropped connection with no way back.** The tool's own connection may drop while no new one can be proven: the
  network is down, or the server is not the approved one. Then the push's session is not ended, and it may still
  commit once its lock is let go. The outcome is unknown: STOP, exit 3. `validate-NNN` settles it, and waits while
  any session of the role is busy (section 14.6, case C of the probe).
- **The look at the app after 009** spoils that day's backup only if a document is downloaded: the download logs an
  event. Then a new backup is needed before 007.
- **The evidence of the app check holds the path of the owner's checkout.** It stays in the private evidence folder.
- **Python 3.14 on this Mac.** The owner tools are written for 3.10 to 3.14 and were run on 3.14.6 only.
- **The P4.4 rehearsals were not run again.** Their files are unchanged.
- **Follow-up, not part of L1:** the 20 older database tests that fail on the 2026 grants without 009 (section 6)
  could skip on that picture, as newer tests do. They were left as they are.

## 10. The export

`build/p44-gate-d-tooling/build/p45-live-tools/79aeb9d` under the main checkout's folder, on this Mac. Both `build/`
folders are git-ignored. It lies inside this branch's own work folder, so nothing was written into the main checkout
itself.

| Check | Result |
|---|---|
| Files | 499, byte-identical to the code commit `79aeb9d`: content and file modes, none missing, none extra |
| Env files and private data | none, apart from the committed `.env.example`, whose secret keys are empty |
| The four offline P4.5 test files, run from the export | 99 passed |
| `--help` of the five scripts, run from the export | each exits 0 |
| Where the code loads from | the export, scripts and `internpilot` package alike, also when a script runs as the owner runs it (no `PYTHONPATH`) |
| The app check started from the export | `p3/eligibility-scoring` against 009: 8 of 8 |
| The live commands started from the export in my shell, with made-up paths | `live_target.py check`, `live_rollout.py --phase connect` and `live_backup.py dump` each refuse: "run this in a terminal"; nothing was read |
| The L2 commands of section 11, exactly as written, with made-up values | all six (and `set-key`) parse their options and refuse without a terminal; a misspelled option, as a control, is rejected; nothing was created |
| After these runs | still byte-identical; no cache file was written into it |

The owner's Python is `agents/.venv/bin/python` of the main checkout, as for every hosted step so far. The earlier
exports of `ba9b9f3`, `8feac09`, `fefd537`, `cf5db8c`, `61db6d8` and `a3be365` were removed.

## 11. Gate L2: the owner's commands (prepared 25 Nov 2026; run by the owner the same day, section 15)

**Prepared at the owner's "Yes, prepare L2"** (relayed by the P4.4 session). That covers preparation only. Run these
when you choose to start L2, in your own Terminal: every command below refuses anywhere else. The P4.4 session read
them against the tools on 25 Nov and found them right (section 14.9).

- **The code they name: `79aeb9d`**, export `build/p44-gate-d-tooling/build/p45-live-tools/79aeb9d`, byte-identical
  (section 10). The reviewer checked it (section 14.9). Since `a3be365`, which it checked before, only the revert fix
  of section 14.8 changed: `live_rollout.py`'s revert phase, the rehearsal and one test.
- **What L2 is:** the live target, made and approved by you on this Mac, then the first contact, one read-only
  transaction, then the fingerprint bound. Only step 5 contacts the live project.
- **Steps 2 to 6 first prove that the target is the production project.** Each reads your denylist file
  `private/internpilot2/targets/production_targets.json` and the host, port, user and database of the production
  connection in `agents/.env` and `apps/web/.env.local`, never the passwords there. The reads listed per step come on
  top of that.
- **The full live ref never goes into a tracked file.** You type it into `REF` below and at two prompts.
- **What I could not try:** the steps read `agents/.env`, `apps/web/.env.local` and `private/`, which I do not open.
  In my shell, from the export, with made-up values, each command parses its options and refuses before it reads
  anything, because there is no terminal.

Set these once in the Terminal window you use for L2:

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-gate-d-tooling/build/p45-live-tools/79aeb9d
PY=$REPO/agents/.venv/bin/python
REF=
CA=
```

- After `REF=`, type the live project's ref. It is never written into a tracked file.
- After `CA=`, type the path of the certificate you download in step 1. Put it in double quotes if it contains a
  space.
- Left empty, `REF` and `CA` make every command below refuse.
- The block has no comments on purpose: zsh, the Mac's default shell, does not treat `#` as a comment when typed at
  its prompt unless `interactive_comments` is set.

**Step 1. The CA certificate (in your browser).** In the live project's dashboard: Project Settings, Database, SSL
configuration, Download certificate. Save the file and put its path into `CA`.
- Contacts: the Supabase dashboard, signed in as you. Nothing in the project changes.
- Writes: the downloaded file, where you save it.

**Step 2. `init`: the live configuration.** It asks for the database password at a hidden prompt.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" init --repo-root "$REPO" --confirm-ref "$REF" --ca "$CA"
```

- Reads: the certificate. The password in `agents/.env` is dropped, never used.
- Refuses unless `REF` is the production project of `agents/.env` and of your denylist, and the connection is the
  Session pooler on port 5432.
- Writes: a copy of the certificate and `live.env`, both in `private/internpilot2/live/`, mode 600. `live.env` holds
  `LIVE_*` names only, with the password you type, `sslmode=verify-full`.
- Contacts: nothing.
- Type the password the worker already uses. **Do not reset it for L2**: Supabase's guides list a reset as a step,
  but a reset would cut the worker off.

**Step 3. `check`: the configuration, read back.**

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" check --repo-root "$REPO"
```

- Reads: `live.env`, the certificate copy; the approval, if any.
- Writes: nothing. Contacts: nothing.
- Expected now: "live configuration OK", the redacted summary (ref shortened, password "set", no secret key), and
  "approved: NO", with exit code 3. That is right before step 4.

**Step 4. `approve`: you approve exactly this target.** It asks you to type the ref again at its own prompt.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" approve --repo-root "$REPO" --confirm-ref "$REF"
```

- Reads: `live.env`, the certificate copy.
- Writes: `private/internpilot2/live/APPROVED_LIVE_TARGET.json`: ref, host, port, user, database, TLS mode, the
  certificate's SHA-256. No secret.
- Contacts: nothing.
- Then run step 3 again: expected "approved: yes", "server fingerprint bound: no", "ready to connect: yes", exit 0.

**Step 5. `connect`: the first contact, one READ ONLY transaction.**

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --phase connect
```

- Before it opens anything, it prints six checks against the approval: ref, user, pooler host, port and database,
  TLS against the approved certificate, and the production denylist.
- Contacts: the live database only, through the Session pooler, port 5432, TLS `verify-full`, as `postgres`. It starts
  no CLI and calls no API.
- In the database: one READ ONLY transaction, rolled back. It reads identity, version, the migration history and the
  fingerprint, and checks that nothing changed and no transaction ID was assigned.
- Writes: `private/internpilot2/live_evidence/live-connect_<time>.json`: the checks, the server version, the history
  as names, the fingerprint. No row content, no secret.
- Expected: 18 checks, all passing. These are the six above plus the ten of the rehearsal and two that apply only to a
  Supabase project. It ends with the server version, the history and the fingerprint.

**Step 6. `bind-fingerprint`: the fingerprint into the approval.** It asks for the ref at its own prompt.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" bind-fingerprint --repo-root "$REPO" --confirm-ref "$REF"
```

- Reads: `live.env` and the newest passing connect record in `private/internpilot2/live_evidence/`.
- Writes: the fingerprint into `APPROVED_LIVE_TARGET.json`. From then on every command must reach that same database
  cluster.
- Contacts: nothing.

Afterwards the connect record in `private/internpilot2/live_evidence/` is read and reported. L2 counts as done only
with that record. On 25 Nov the P4.4 session read it, since the owner ran L2 with that session (section 15).

- **If the project is paused,** `connect` fails to reach it and stops. Restoring it is your act in the dashboard.
- **If `init` refuses because `agents/.env` does not name the Session pooler on port 5432,** stop there and tell me.
  Which connection the worker uses is your decision, and it is not part of L2.
- **If any check fails,** stop and keep the output; nothing is retried.

**Not needed for L2: the publishable key (`set-key`).** Plan 31 uses it once, at L3: `inventory` reads whether new
sign-ups are on, with one GET of `https://<ref>.supabase.co/auth/v1/settings` (rule 11; item 5, approved). Without
the key, L3 runs and notes that sign-ups were not read. If you want that read, do this before L3, at a hidden prompt:

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" set-key --repo-root "$REPO" --confirm-ref "$REF"
```

- The key: Project Settings, API Keys, the publishable key (`sb_publishable_…`). A secret key or a legacy key is
  refused. If the project shows no publishable key, creating one is a settings change and your decision; L3 then
  runs without the read.
- Writes: `LIVE_PUBLISHABLE_KEY` into `live.env`, mode 600; every other line unchanged. Contacts: nothing.

## 12. Next steps (prepared; none approved)

| Gate | Who | Needs |
|---|---|---|
| L2 | the owner | **done** on 25 Nov, by its evidence (section 15) |
| L3 `inventory` | the owner | **done** on 25 Nov, by its evidence (section 17) |
| L4 | me, offline | **done** on 25 Nov at the owner's "Yes, start L4" (report 34): the model is the live picture, 113 of 113 on it; recommendation B; confirmed by the P4.4 session from its own copy (report 34, section 12) |
| L5 the backup (the owner's "L4") | the owner | report 33, approved with option A (item 7) on 25 Nov. The practice run passed (report 33, section 15): dump 19 of 19 with the shared snapshot, restore test 12 of 12; the encrypted copy reported, not verified. The real backup on the day of 009 needs its own go-ahead |
| L6 009 | the owner | **done** on 25 Nov, by its evidence: 009 is applied on the live project (report 36). The commands were report 35 revision 2; the counts as expected (19 and 12, 48, 114, 30); the owner's look at the app, with its trace |
| L7 007 | the owner | **done** on 25 Nov, by its evidence: 007 is applied on the live project (report 38). The commands were report 37; the counts as predicted (28, 32, 114, 63); the encrypted copy by option C, a deviation from report 33 (report 38, section 2) |
| L8 008 | the owner | **done** on 25 Nov, by its evidence: 008 is applied on the live project (report 40). The commands were report 39; the counts as predicted (36, 98, 38), the preflight 29 because it ran without its backup record; the encrypted copy by option C |
| L9 | me, offline; the owner for `retire` | prepared on 25 Nov at the owner's approval and reviewed by the P4.4 session (correct as written; report 41, section 9): the release record and its test (`740bf72`), the operations notes, the completion report (report 41). The owner decides whether to retire the live password file (report 41, section 5) |

## 13. Not authorised and not done

Gate L2 (section 15) was the owner's own: the live target file, its approval and the first read-only connect were
made by the owner, in the owner's Terminal. What follows is what I did not do.

Any connection to the live project or to any Supabase project; any contact with GitHub other than the pinned CLI's
own version lookup (below); the live target file and its approval; a backup of the live project; anything on the
live project; real data; GitHub push or merge; deployment; email; scheduling; automation and applications; any
install. `agents/.env`, `agents/.env.save` and `apps/web/.env.local` were not read. Nothing under `private/` was
opened or written. The main checkout was not switched or edited: the app in use was read from git objects only. Supabase's public documentation was read after the owner's "Yes, read it", with no
project name, ref or other identifier in any request, and nothing was signed in to.

**A correction, after the reviewer's note of 24 Nov.** When it runs, the pinned CLI tries to look up its latest
version online, on GitHub, not on a Supabase project. Every rehearsal and test run that starts the CLI does so.
`DO_NOT_TRACK=1` turns its telemetry off, but not this lookup. It leaves `supabase/.temp/cli-latest` (git-ignored)
in the folder it runs from: in this worktree an empty file, last written by the rehearsal runs of 24 Nov. "Offline"
in this report therefore means no connection to the live project or to any Supabase project, and no request of my
own to any other host apart from the documentation reading above; the CLI's version lookup is the exception. It was
the same in P4.4.

## 14. Addendum, 24 Nov 2026: the owner's eight decisions

The P4.4 session's interim review raised five points. The reading of Supabase's public documentation raised three
more. The owner answered "Yes, all eight" to my recommendations. Each is a new commit on top of `928cda1`, with its
tests and rehearsal steps.

### 14.1 What was decided, and what the tools do now

| # | Decision | Commit | What the tools do now | Shown in the rehearsal |
|---|---|---|---|---|
| 1 | A record whatever happens | `b053cc5` | An intent record before every push; the run's record written whatever ends it (Ctrl-C, SIGTERM, a closed terminal, a timeout, any error); an unknown outcome means STOP and exit code 3; `validate-NNN` finds out from the history, a revert from its own dry run | 009 cut off the moment its push starts, found NOT committed; 007 found committed from its intent record alone; 008 and the revert of 008 cut off right after the commit, found committed; an undo refused until then; a revert never pushed twice |
| 2 | A bounded lock wait | `2630333` | Right before the push: refused while another session's writing transaction has lasted over a second, or another session holds a lock on a table the migrations touch. During it: a statement of the pushed file that waits over 30 s for a lock is cancelled. The CLI runs in its own process group | for each of 009, 007, 008: a lock or a writing transaction held when the push is due refuses it; a lock taken just as it starts is cancelled after 3 s (the rehearsal's limit), nothing committed |
| 3 | The terminal rule worded as it is | `ca20c66` | Docstrings and a message corrected: a guard against mistakes, not a barrier | a run under `script -q /dev/null` passes the check (24 Nov, made-up paths) |
| 4 | The backup holds the data there is now | `61bfd83` | `--backup-record` must also hold exactly the current rows and digests per table, Auth users and stored-object records; an unreadable part never counts as equal | the backup from before 007 refused for 008; a second backup taken; a file stored after it refused |
| 5 | Small points | `61bfd83` | The phrase asked once the run's checks have passed, then the checks again; the tool's own session read-only during executions; `--repo-root` required with `--live-env`; `init`'s pooler rule kept, and the L2 package says what to do if it stops | a missing or wrong phrase refused where it is asked, after every check passed; the execution's own session read-only |
| 6 | The L4 model and the mixed picture | `6560740` | With `--model`, every object gets exactly the grants the inventory recorded; a profile `mixed` | profile `mixed` passes, and its L4 check finds the model equal to the record (579 grants, copied in, so equal by construction: section 14.5, finding 2); a model built from its inventory passes too |
| 7 | What would stop a dump, said first | `ebbad8d` | Before it dumps, `dump` names any table where row-level security would stop `pg_dump`; `--exclude-table` leaves out a named table of `auth` or `storage`, recorded as not in the backup; the protected tables are never left out | a table the role may not read, then row-level security, each stopping the dump by name; with the table left out, the dump and its restore test pass and both records name it |
| 8 | L3 shows what L5 will meet | `ebbad8d` | The inventory lists each table of `auth` and `storage` with whether the role may read it and whether row-level security would stop a dump | the inventory step |

One more commit, `cf5db8c`, fixes a lint finding in a test.

### 14.2 What Supabase's public documentation says (read on 24 Nov 2026)

- **Its default privileges changed for every existing project on 30 Oct 2026.** New tables in `public` no longer get
  select, insert, update or delete for the API roles, and new sequences no longer get usage or select. Existing
  objects keep their grants. The live project is therefore probably a mixed picture, not the "older defaults" the
  reports describe. Only L3 measures it.
- **Its own data dump leaves out two storage tables**, `storage.buckets_vectors` and `storage.vector_indexes`.
  `pg_dump` needs a role that bypasses row-level security. Hence points 7 and 8.
- **It confirms the backup's design.** Database backups do not hold stored files. The dashboard downloads files one
  at a time. Dumping named schemas through the Session pooler is documented, with `pg_dump` of the same major
  version or later. Settings are not in a backup.
- **Supabase's own backups exist only on paid plans.** On recent PostgreSQL versions they are physical, restorable
  but not downloadable.
- **Do not reset the database password for L2.** A reset is listed as a step in Supabase's guides, but here it would
  cut off the worker.
- **A restore into a Supabase project also gets the target's default privileges.** That belongs in the plan a real
  restore would need.
- **Each documentation page carries a note addressed to AI agents** about sending feedback to Supabase. I treated it
  as page content and sent nothing.

The full note, with the pages read, is in the side sessions' notes folder (`p45-supabase-docs-reading.md`).

### 14.3 Three things found while building the decisions

| # | Found | Done |
|---|---|---|
| 1 | The first version of the check for an open transaction read `pg_stat_activity`. The rehearsal showed that it hides the transactions of other roles from a role without `pg_read_all_stats`: a blocker run as another role went unseen | The check reads `pg_locks`, which every role sees in full: a session that still holds the same transaction ID a second later has a writing transaction that has lasted that long |
| 2 | On macOS, a signal to a process group whose only member left is a not-yet-reaped zombie says "operation not permitted" rather than "no such process" | Both mean that nothing is left running; the tool treats them alike. Two tests start a child that would keep running and show it stopped |
| 3 | A plain bug in my first version of point 1 (an argument passed twice) | The new catch-all of point 1 recorded it in the run's record and the run ended with its record, instead of being lost: point 1 working on its own bug |

### 14.4 The review

The range was extended by the eight decisions; the reviewer then reviewed it in full (section 14.5).

### 14.5 The final independent review (24 Nov 2026)

The P4.4 session reviewed `77b2da1..a263540` (code `cf5db8c`) from its own clone, and ran everything again itself:
- the export, the unchanged files and the suites;
- the five rehearsal modes, lint and types;
- the app check.

All matched. **Nothing blocks L2 to L5.** One finding blocked L6. The owner answered "Yes, fix both" to the two that
needed a change.

| # | Finding | What was done |
|---|---|---|
| 1 | **A push the tool stopped could still commit afterwards.** The CLI sends a migration to the server in one go. When the tool stopped the CLI (its timeout, Ctrl-C, a closed terminal, an error), the push's server session could live on, wait for its lock and commit later, while the record said "not committed". The reviewer showed it with a stand-in CLI; I reproduced it with the real pinned CLI (stopped after 4 s, 009 in the history 3 s after the lock was released) | Fixed in `e14308e`. When the CLI is stopped or a push ends badly, the push's own server session is ended first (`pg_terminate_backend`), then the CLI and its processes. "Not committed" is concluded only when no other session of the connecting role is busy, in the run and in `validate-NNN`; otherwise the outcome stays unknown. A busy session of the role also refuses a push. Rehearsed: a push stopped by the timeout and one by Ctrl-C, the lock let go only afterwards, and 009 never lands; `validate-009` refuses to settle while a session of the role is busy, and settles once it has ended |
| 2 | **The L4 check is true by construction for the grants.** With `--model` the recorded grants are copied in | Worded as it is in `61db6d8` (the rehearsal script), here and in plan 31, section 15.6: the check shows the model is the recorded picture, not that the defaults explain the grants |
| 3 | **What the look after 009 does to the backup** (for the owner; no change): opening pages writes nothing, a document download logs an event | Noted in section 9 |
| 4 | **The documentation facts were not verified by the reviewer** (no change) | No tool depends on them; L3 measures |

Found while fixing finding 1: inside an open transaction, PostgreSQL keeps showing `pg_stat_activity` as it was at
its first read. The tool's gate phases run without an open transaction, but the busy check now drops that cached view
before every read. An older database test of mine had passed only because of it, and was corrected.

### 14.6 The case the reviewer added, and its fix (24 Nov 2026)

The owner answered "Yes, fix them first" to the P4.4 session's box "Have the builder fix the findings before L2?"
(relayed by that session). That covers finding 1, parts a to d, and finding 2 (section 14.5). The reviewer added one
case to finding 1: *if the tool's own connection is gone when it has to end the push's session (a dropped connection
is one of the paths), it needs a new one, or it reports "unknown".* Before this fix the tool did report unknown,
which was honest, but nothing ended the push's session, and that session could still commit later.

| What | Now (`a3be365`) |
|---|---|
| The tool's own connection is gone when the push's session must be ended | A new connection ends it. It is proven first exactly like the first one: the approved endpoint over TLS (or this machine, in a rehearsal), the application's own database with its one owner row and its history, and the server fingerprint the approval binds. It is read-only. The record says so (`push_sessions_ended_over_a_new_connection`) |
| No new connection can be opened, or it reaches another server | Nothing is ended. The outcome stays unknown: STOP, exit 3. `validate-NNN` settles it, and waits while any session of the role is busy |
| A push that writes, started without the step that ends its session | Refused before the CLI starts |
| The CLI's timeout message | Says only what was done. Without that step it no longer claims that the server session was ended |

It is shown three ways.
- **The rehearsal.** A new step ends the tool's own session from another session while the push waits for a lock.
  The run says STOP and exits with 3, the push's session was ended over a new connection, and 009 does not land once
  the lock is let go. Then `validate-009`, named with that run's record, settles it: not committed.
- **Offline tests.** The fallback, an unreachable server, no way to reconnect, another server; the guard; the
  message with and without the step.
- **A local probe** built on the reviewer's `orphan_tool_probe.py`, with the tool's own wiring added. It was run
  against the export of `a3be365` on PostgreSQL 17.12 and 16.15, with the same result on both. The probe and its
  output are in the side sessions' notes folder (`p45-L1-fix-probe.py`, `p45-L1-fix-probe-output.txt`).

| Case of the probe | The push's session after the stop | Committed once the lock is let go |
|---|---|---|
| A. The tool's timeout stops the CLI while the push waits | ended | no |
| B. The tool's own connection drops while the push waits | ended, over a new connection | no |
| C. As B, but no new connection can be proven (a wrong fingerprint) | still there; the outcome is unknown | **yes**: what `validate-NNN` is for |
| D. The reviewer's original call: the CLI runner without the step that ends the session | still there | **yes**, as the reviewer showed. The tool never pushes that way (E) |
| E. A push that writes, without that step | refused before the CLI starts | n/a |

The reviewer's own `orphan_tool_probe.py`, unchanged and run against the same export, gives the result of case D: it
calls the CLI runner without the step that ends the session. Its timeout message now says that no such step was
given. Its other probe, `orphan_probe.py`, exercises PostgreSQL alone, so no change to the tool can alter its result.

### 14.7 The reviewer's check of the fix (24 Nov 2026)

The P4.4 session checked `77b2da1..fdc7208` (code `a3be365`) from its own clone at `a3be365`, writing nothing in the
worktree. **Findings 1 and 2 are fixed, and nothing it found blocks L2.** It asked that nothing be prepared for L2
until the owner says so, and it is asking the owner.

| What it checked | Its result |
|---|---|
| The export | byte-identical |
| What must not change | the staging side, migrations, release records, web code and data folder unchanged since `5b109ad`; no file that existed at `77b2da1` changed in code; no P4.4 test changed |
| Suites | 838/16; 1151/35; 329/3 (2026 grants plus 009); 329/3 (older grants plus 009); 307/25 (PostgreSQL 16); the 2026 grants without 009, 293/19 with the same 20 failures as at `fefd537` and `cf5db8c` |
| Rehearsal, the five modes | 110 of 110 each. The steps for a push stopped by the timeout, by Ctrl-C and by a dropped connection pass with the real CLI |
| Lint and types | `ruff` clean on the 13 files; `mypy` clean on the two modules, only the 15 older findings on the scripts |
| Its own probe: the tool's real pieces wired as `phase_migrate` wires them, the lock held by another role | When the waiting statement is part of the pushed file, the push's session was ended, nothing committed after the lock was let go, and the outcome was settled at once. When it is not, the tool could not recognise the session and refused to settle after 30 s (outcome unknown); the push did commit after the lock was let go. "Unknown" was the right answer, and `validate-NNN` settles it |
| Report 32, section 4, and the wording on the L4 check | corrected |

**One point to fix before L6; it does not block L2.**
- A revert of unknown outcome is settled by the same revert's dry run. That dry run does not wait for busy
  sessions, as `validate-NNN` now does.
- If ending the revert's session failed and that session is still waiting, the dry run lists the revert as still
  pending, which reads as "not committed".
- Nothing goes out twice: a second execution is refused while such a session is busy, and once the revert has
  committed it is in the history. Only the reading is wrong.
- The reviewer suggests that the dry run say "not settled yet" while a session of the role is busy, as
  `validate-NNN` does. Done in `79aeb9d` at the owner's "Yes, fix it now" (section 14.8).

**A note, with no change asked:** the pinned CLI's lookup of its latest version on GitHub. The header and section 13
are corrected for it.

### 14.8 The point before L6, fixed (25 Nov 2026)

The owner answered "Yes, fix it now" in this session to "Fix the revert dry run's reading of an unknown outcome now,
offline?". Fixed in `79aeb9d`, a new commit on top of `0adbc62`.

| What | Now (`79aeb9d`) |
|---|---|
| A revert's dry run, when the revert is not in the history | It passes only if no other session of the connecting role is running a statement or sits in an open transaction. Otherwise it says "not settled yet", records that as its outcome, and stops (exit 1). It is run again once that session has ended |
| A revert that is in the history | Committed, whatever else is busy: a commit is final, as in `validate-NNN` |
| An execution | Unchanged: it checks busy sessions right before its push |
| The STOP message for a revert of unknown outcome, and the module's own description | Say so |
| Check counts | Each revert dry run that gets that far has one check more (`revert-009` and `revert-007`: 19; `revert-008`: 18). Nothing else changed |

**Shown in the rehearsal, before the real revert of 009:**
1. The revert's push is left waiting for a lock with nobody able to end it: the tool's own connection is ended from
   another session, and no new connection can be opened. The run says STOP and exits with 3, and its record says
   why the session could not be ended.
2. The same revert's dry run, while that session still waits, says "not settled yet", with that one check failed.
3. Once the session has ended without committing, the same dry run passes: the revert is still pending, so it was
   not committed.

Then the real revert of 009 runs as before. An offline test covers the new check, with a busy session and with none.

**Results on `79aeb9d`:** the whole suite 1152 passed, 35 skipped, 0 failed; the five rehearsal modes 113 of 113 each;
lint and types as before (section 6). The reviewer checked it on 25 Nov (section 14.9).

### 14.9 The reviewer's check of `79aeb9d` and of the L2 commands (25 Nov 2026)

The P4.4 session checked section 11 (at `fba9881`) and `79aeb9d` from its own clone at `79aeb9d`, writing nothing in
the worktree. **Both are right, and the owner can run L2 when they choose.** It asked for no change.

| What it checked | Its result |
|---|---|
| The export of `79aeb9d` | byte-identical |
| Since `a3be365` | only `live_rollout.py`'s revert phase, the rehearsal and one test changed; `live_target.py`, the `live_target` and `livecheck` modules and `live_backup.py` are unchanged |
| The revert fix | correct: after the "already in the history" branch, the dry run refuses to read "pending" while a session of the role is busy; an execution still checks this right before its push |
| Suites, rehearsal, lint, types | 839/16 without the database; whole suite 1152/35; the `legacy` rehearsal 113 of 113, the new revert steps included; `ruff` clean; `mypy` only the 15 older findings |
| The six L2 command lines, taken from the report itself, on a fictional repository with a made-up ref, password and certificate, each in a real pseudo-terminal with its prompts answered | `init`: exit 0, `live.env` and the certificate copy mode 600 in a 700 folder. `check`: exit 3 with "approved: NO", as written. `approve`, with the ref at its prompt: exit 0. `check` again: exit 0, "ready to connect: yes". `connect`: run only without a terminal, refused before reading anything, no evidence folder made (with a terminal it would contact a Supabase pooler host). `bind-fingerprint`, on a connect record written by hand: exit 0, then `check` says bound. `set-key` given a secret key: refused. A misspelled option: rejected by the parser. The password is in no record and not in the approval |
| Preconditions on the real checkout, by name only | the denylist file exists; `private/` is git-ignored; `supabase/migrations` exists |

**One cosmetic point, no change needed before L2.** In an ordinary first dry run of a revert, any busy session of
the role (the dashboard's SQL editor, say) makes it say "not settled yet … an earlier revert whose outcome is
unknown", although there is none. It fails closed; only the wording is off. Left open (section 9). Changing it would
mean a new code commit after this check.

**Who reads the connect record:** I do, after the owner runs step 5, as section 11 says. The P4.4 session does not
report it as well. *(Changed the same day at the P4.4 session's request: the owner ran L2 with that session, which
read the record. Section 15 records it from that session's message.)*

## 15. Gate L2, run by the owner (25 Nov 2026)

**Result: L2 is done by its evidence.** The owner ran the steps of section 11 in their own Terminal. The P4.4
session read the connect record and sent its contents without the full ref. This section records them from that
message: as agreed with that session, I did not read the record a second time.

### 15.1 What happened when (SGT, 25 Nov)

| Time | What | Trace |
|---|---|---|
| about 00:34 | A relayed "L2 steps done" (the time from the P4.4 session's record) | None: no `private/internpilot2/live/` and no `live_evidence/` existed, by my check right after it and by the P4.4 session's. It does not count; the owner then ran L2 with the P4.4 session |
| 09:19:33 | Step 2, `init`: the certificate copied | `live/prod-ca-2021.crt`, mode 600 |
| 09:20:35 | Step 2, `init`: the live configuration | `live/live.env`, mode 600 |
| between | Steps 3 and 4, `check` and `approve` | `check` leaves no file. The approval existed by the time of the connect: its first pre-connection check compares the ref with it |
| 09:22:15 to 09:22:31 | Step 5, `connect` | `live_evidence/live-connect_20261125T012231Z.json` |
| 09:22:52 | Step 6, `bind-fingerprint`, by the file's time | `live/APPROVED_LIVE_TARGET.json`, last written after the connect record. Its content was not read |
| about 09:23 | The owner: "L2 steps done" | |

### 15.2 The connect record

| Item | Value |
|---|---|
| Checks | **18 passed, 0 failed**, not refused: the 18 that section 11 expected |
| The six checks before connecting | all passed: ref `zvgc…`; user `postgres.zvgc…`; host `aws-0-ap-southeast-2.pooler.supabase.com` (the Session pooler, region ap-southeast-2); port 5432 and database `postgres`; TLS `verify-full` against the approved certificate (SHA-256 `700723581420dd1a…`); on the production denylist (1 ref, 2 hosts, 1 identity) |
| The session | READ ONLY; no transaction ID assigned; TLS in use; the snapshot digests before and after are equal |
| The server | PostgreSQL 17.11; a primary (not in recovery); `current_user` postgres; database `postgres` |
| Migration history | exactly `001_initial` to `006_origin_trust`, versions `20261025000000` to `20261029000000`. 009, 007 and 008 are not applied |
| Server fingerprint | `1a11b3c6f4a0e803…`; both fields of the record agree; the approved identity is recorded |
| Started; filed | 01:22:15Z; 01:22:31Z |

### 15.3 Around it

- **The certificate.** The downloads of 20 Nov and 25 Nov in `~/Downloads` are the same file (both `700723581420dd1a…`)
  and match the approved certificate.
- **Unchanged, by name and time:** `agents/.env` (25 Oct), `apps/web/.env.local` (26 Oct); the main checkout
  (`p3/eligibility-scoring`, its five untracked entries); the export of `79aeb9d` (no cache file).
- **Not known from the evidence:**
  - The screen output of the steps: the Terminal tab showed only a prompt when the P4.4 session read it. The files
    are the evidence.
  - Step 6's content: the approval's content was not read. L3's first check before connecting refuses if no
    fingerprint is bound, so L3 proves it before it reads anything.
- **What L2 changed on the live project:** nothing. One read-only transaction, no transaction ID.

### 15.4 Next

- **L3, `inventory`**, needs the owner's own go-ahead. Its command is prepared in section 16 (25 Nov).
- **The publishable key** is optional before L3, for the one read of the sign-up setting (section 11).

## 16. Gate L3: the owner's commands (prepared 25 Nov 2026; run by the owner the same day, section 17)

**Prepared at the owner's "Yes, prepare L3"**, given in this session and relayed by the P4.4 session. That covers
preparation only. Run them when you choose, in your own Terminal (tab c1, as for L2): every command below refuses
anywhere else.

- **Checked by the P4.4 session on 25 Nov: correct as written.** It ran these lines, taken from this section, on a
  fictional repository, each in a real pseudo-terminal, under a guard that blocked any connection, web request or
  name lookup. It found the count of 23 confirmed by the code, and a wrong fingerprint refused before connecting.
  The real live files were untouched.
- **The code they name: `79aeb9d`**, the export used for L2, still byte-identical (section 10). Nothing forces
  another: no code changed since L2.
- **What L3 is:** one read-only run, `inventory`. It measures what the live project really looks like before
  anything is changed (plan 31, section 7). It writes nothing to the live project.
- **Steps 1 and 3 first prove the target**, as in section 11. Each reads your denylist file and the host, port, user
  and database of the production connection, never the passwords there.
- **The full live ref never goes into a tracked file.**
- **The publishable key is your choice.** It does not touch the approval: the approval binds the ref, the database
  endpoint, TLS and the certificate, not the key. So L3's checks are the same either way.
  - **Without the key:** steps 2 and 3. L3 notes "new sign-ups were not read (no publishable key in the live env
    file, or a local rehearsal)", and the record's `signups` is empty.
  - **With the key:** step 1, then steps 2 and 3. L3 makes one GET of Auth's public settings and notes "new sign-ups
    are off", "new sign-ups are ON: the owner decides in the dashboard", or "new sign-ups are not readable (HTTP
    <code>)".

Set these in the Terminal window you use for L3. They are the same as for L2: set them again if that window is
closed.

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-gate-d-tooling/build/p45-live-tools/79aeb9d
PY=$REPO/agents/.venv/bin/python
REF=
```

After `REF=`, type the live project's ref. The block has no comments on purpose (section 11).

**Step 1, with the key only: `set-key`.** It asks for the key at a hidden prompt.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" set-key --repo-root "$REPO" --confirm-ref "$REF"
```

- **The key:** in the dashboard, Project Settings, API Keys: the publishable key (`sb_publishable_…`).
- **Reads:** `live.env`.
- **Writes:** `LIVE_PUBLISHABLE_KEY` into `live.env`, mode 600; every other line unchanged. If the rewritten file does
  not read back exactly, the old one is restored.
- **Contacts:** nothing.
- **Expected:** "LIVE_PUBLISHABLE_KEY written: publishable key, … characters; every other setting is unchanged; file
  mode 0o600; nothing was contacted", exit 0.
- **Stop and go on without the key if** it refuses, or the dashboard shows no publishable key.
  - A secret key or a legacy key is refused: "that value is …; only a publishable key is accepted".
  - Creating a publishable key is a settings change, and your decision.

**Step 2: the fingerprint from the approval, into `FP`.** You don't copy it by hand: `check` shows only its first 16
characters. The tool compares `FP` with the bound fingerprint anyway, before connecting, and then with the server's
own.

```bash
FP=$("$PY" -c 'import json, sys; print(json.load(open(sys.argv[1]))["server_fingerprint"])' "$REPO/private/internpilot2/live/APPROVED_LIVE_TARGET.json")
```

```bash
echo "${FP:0:16}"
```

- **Reads:** `private/internpilot2/live/APPROVED_LIVE_TARGET.json`, the field `server_fingerprint`.
- **Writes:** nothing; a shell variable in this window. **Contacts:** nothing.
- **Expected:** the second line prints `1a11b3c6f4a0e803`, the start of the fingerprint in the L2 connect record.
  That also settles what the L2 evidence could not show: that step 6 of L2 bound it.
- **Stop if** the first line prints an error, or the second prints anything else.
  - `KeyError: 'server_fingerprint'` means no fingerprint is bound.
  - Step 3 would refuse anyway: it needs 64 hexadecimal characters.

**Step 3: `inventory`, one read-only run.**

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase inventory
```

- **Reads:** `live.env`, the approval, the certificate copy. From the export: the pinned statement digests, the
  recorded 001-006 inventory and the 009 matrix that it compares with.
- **Contacts:** the live database only, through the Session pooler, TLS `verify-full`, as `postgres`. With the key,
  also one GET of `https://<ref>.supabase.co/auth/v1/settings`, following no redirect. It starts no CLI.
- **In the database:** a session the server keeps read-only. It reads the catalogue, the grants and default
  privileges, storage, and the data as counts and digests. What each API role may do is probed with EXPLAIN in a
  read-only transaction, so nothing executes.
- **Writes**, in `private/internpilot2/live_evidence/`. None of them holds row content or a secret.
  - `live-inventory_<time>.json`: the checks and the notes, the data as counts and digests, and the other sessions
    as counts per application name.
  - `live-plan-009_<time>.json`: what 009 would revoke and grant on this project.
  - `live-state_inventory_<time>.json`: the reference state for 009. It is written only if every check passed.
  - **A refused run leaves a record too.** Every run that reaches the checks before connecting leaves its own
    `live-inventory_<time>.json`: with a wrong fingerprint, `refused`, 6 passed, 1 failed. A refusal of the
    arguments themselves (a malformed `FP`, a wrong ref) leaves none. Only a run whose checks all passed leaves a
    reference state, and gates start only from that.
- **Expected output:** first the seven checks before connecting, under "pre-connection target verification (nothing
  has been contacted yet)"; then the inventory's checks and notes. It ends with "## summary: 23 passed, 0 failed"
  and "evidence: …/live-inventory_<time>.json", exit 0.
- **The 23 checks**, by my count of the code. Seven come before connecting: the six of L2 and "the expected
  fingerprint is the one the owner bound into the approval". Then the 16 of the rehearsal:
  - identity: the approved endpoint over TLS; no staging marker and one owner row; the server's fingerprint equals
    `FP`;
  - a read-only session, and the role is `postgres`;
  - the history begins with exactly 001 to 006;
  - the schema equals the recorded 001-006 one, grants aside;
  - every table, view, sequence and function in `public` belongs to `postgres`;
  - the three API roles inherit nothing from `postgres` or from the roles that read or write every table, and no
    schema-wide default privileges hand them new tables (four checks);
  - what each API role may do equals the catalogue (three checks);
  - the structure did not change while it ran.
- **Notes, not checks:**
  - the grant model, the exposures, the default privileges and what 009 would change;
  - the plan of 009, and what 008 needs;
  - the storage triggers and buckets; stored files and documents;
  - queued work, worker sessions and live sources;
  - the sign-up note above;
  - which tables of `auth` and `storage` a dump could read (for L5);
  - whether data moved while it ran.
- **The system may be in use.** Data that moves while it runs is a note. Only a change in structure fails the run.
- **Stop, keep the output and tell me if it ends any other way.** Nothing is retried.
  - **Exit 2, "REFUSED: …"**: the target or the fingerprint is not as approved. Nothing was read, or nothing after
    the identity.
  - **Exit 1, a failed check**: a finding about the live project, not a fault of the step. No reference state is
    written, so no gate can start from it. Plan 31 stops the rollout until it is explained.
  - **The server is not reachable** (a paused project, say): the connection error is recorded, with exit 1.
    Restoring the project is your act in the dashboard.

Afterwards I read the three records in `private/internpilot2/live_evidence/` and report. They are the input of L4,
my offline work: the local model, the rehearsal on it, and the rollback of 009. The screen output in tab c1 is a
trace too. L3 counts as done only with the records.

## 17. Gate L3, run by the owner (25 Nov 2026)

**Result: L3 is done by its evidence.** The owner ran the steps of section 16 in their own Terminal. The P4.4
session read the records and sent their contents without the full ref. This section records them from that
message; I read nothing a second time for it. The owner had asked that the three records, the 23 checks, the
reference state and the fingerprint be verified, and that L3 be closed only if everything passed. It did.

### 17.1 What happened when (SGT, 25 Nov)

| Time | What | Trace |
|---|---|---|
| 09:45:20 | Step 1, `set-key` | `live/live.env` rewritten. The sign-up read below (HTTP 200) shows that the key was added |
| — | A first relayed report that L3 was done | No record existed yet: a run writes its record when it ends. It does not count |
| 09:45:38 to 09:53:56 | A first `inventory` run | `live-inventory_20261125T015356Z.json`: 21 passed, 1 failed (section 17.4). Not refused, not interrupted; no reference state |
| 09:54:39 to 10:05:46 | Step 3, `inventory`, run again 43 s later | `live-inventory_20261125T020546Z.json`, `live-plan-009_20261125T015439Z.json`, `live-state_inventory_20261125T015439Z.json` |
| about 10:13 | The owner: "I have completed the L3 commands in Terminal." | |

### 17.2 The three records of the passing run

| Record | What it holds |
|---|---|
| The inventory record | **23 passed, 0 failed**, not refused, not interrupted: the seven checks before connecting; a read-only session; the endpoint over TLS; the fingerprint `1a11b3c6f4a0e803…`, equal to the L2 connect record's; the role `postgres`; the history exactly 001 to 006; the schema equal to the recorded 001-006 one, grants aside; everything in `public` owned by `postgres`; the four isolation checks; the three probes; no change in structure while it ran |
| The reference state | It passes the reference check as gate 009 will call it: passed, this server, and its 10 recomputed digests equal the record's. Its history rows carry statement digests, and none differs from the pins |
| The plan of 009 | 597 grants now, 86 after: 511 revoked, 0 granted, 86 unchanged. Three default-privilege entries of `postgres` in `public` lose the API roles |

The fingerprint check before connecting compares the fingerprint passed in with the one in the approval. It passed,
so the binding of L2's step 6, until now shown only by a file's time (section 15.3), is proven.

### 17.3 What the live project looks like (the findings, for the next gates)

- **Grant model: legacy**, not the mixed picture the documentation reading expected (section 14.2).
  - The default privileges of `postgres` in `public` give `anon`, `authenticated` and `service_role` everything:
    on new tables (`arwdDxtm`), sequences (`rwU`) and functions (`X`). That is the rehearsal's profile
    `legacy-functions`.
  - Exposures include `anon` with DELETE, INSERT, SELECT, TRUNCATE, UPDATE and more on the application tables.
    This is what 009 removes.
- **Sign-ups are ON**: Auth's settings answered HTTP 200 with `disable_signup` false. That is the owner's decision in
  the dashboard, and it touches nothing in the rollout.
- **Quiet**: 0 queued work items, 0 worker sessions, 0 live sources. Other sessions: PostgREST 1, postgres_exporter
  1, Supavisor `auth_query` 1, and 2 with no application name.
- **Data, as counts only:**
  - application tables: `jobs` 2619, `audit_events` 65, `prior_opportunities` 46, `prior_opportunity_events` 46,
    `evidence_facts` 45, `evidence_fact_reviews` 23, `agent_runs` 9, `work_items` 8, `job_sources` 6,
    `candidate_profiles` 5, `app_owner` 1, `import_batches` 1, `candidate_documents` 1; every other table 0;
  - Auth users 1;
  - stored objects 1, in `candidate-originals`, 4648 bytes, uploaded, with its SHA-256 and size recorded.
- **Storage**: `objects` and `buckets` are owned by `supabase_storage_admin`, with row-level security on; 81 storage
  migrations (the latest: vector buckets); no update trigger on the limit columns. All five capabilities 008 needs
  are there.
- **Backup readiness**: 37 tables in `auth` and `storage`; none unreadable, and none where row-level security would
  stop `pg_dump`.

### 17.4 The first run's failure, diagnosed offline

The first run ended after about 8 minutes with one failed check: "database connection and statements: sending query
failed: another command is already in progress". It came during the probe of `service_role`, after the `anon` and
`authenticated` probes had passed. Its record holds the checks but no screen output.

- **Where such a message comes from.** The probe runs each statement as the role inside a savepoint, and its
  clean-up (`ROLLBACK TO SAVEPOINT`) runs in a `finally` block.
  - If a run is stopped while a statement is in flight, the connection can be left busy. The clean-up's own error
    then replaces the stop, and the tool records a database error instead of "interrupted".
  - The probe treats any error without a server code as "past the privilege check", so a client-side error is also
    swallowed there.
- **A local experiment** ran the tool's own probe from the export of `79aeb9d`, inside the same error handling as
  the tool's main loop, on a throwaway cluster:

  | How the probe was stopped | What the record says |
  |---|---|
  | not stopped | the probe completed |
  | one Ctrl-C | **this exact message** |
  | two Ctrl-C, 0.5 ms apart | **this exact message** |
  | two Ctrl-C, 2 ms or 10 ms apart | "interrupted: KeyboardInterrupt" |
  | two Ctrl-C with a cancel that takes 2 s, as through a remote pooler | **this exact message** |
  | the server ending the session | "the connection is closed", a different message |

- **Conclusion.** The first run was most likely stopped by Ctrl-C during the long, silent probes; a dropped
  connection reads differently. The second run, started 43 s later, took 11 minutes, most of it in the probes. They
  make about five round trips per statement over the pooler, and print nothing in between. The owner can confirm.
  The script and its output are in the side sessions' notes folder (`p45-L3-probe-interrupt-experiment.py`, with its
  output).
- **What it means.** The read-only run changed nothing and wrote no reference state. For the backup: `dump` makes far
  fewer round trips, and an interrupted dump leaves a folder that is not a backup. It records the stop the same way,
  so the plan says not to press Ctrl-C during the silent phases.
- **A proposal, done since** in `598de23`, at the owner's "Yes, fix it" (section 18). As proposed:
  - the probe's clean-up should no longer replace a stop or a connection error, so the record says what happened;
  - the probes should print a line per role, so a long silence does not invite a Ctrl-C.
- **When: before L6, not L5** (the P4.4 session's review of report 33). 009's dry run and its post-checks rely on
  those probes, including `allowed()`, which counts an error without a server code as past the privilege check. The
  owner is asked for the fix when L6 comes up.

### 17.5 Next

- **The backup.** The owner asked for "the L4 production backup and restore verification plan". In plan 31 that
  is L5; L4 is my offline model and rehearsal on the inventory, which the owner has not approved, and which I have
  not started. The plan is report 33. The P4.4 session checked it on 25 Nov: correct and complete, with three small
  additions (report 33, section 13). It goes to the owner with them. Nothing of it has run.
- **L4**, the model on the reference state, waits for the owner's approval.

## 18. The probe fix, before L6 (25 Nov 2026)

**At the owner's "Yes, fix it"** (relayed by the P4.4 session): report 34, section 9, items 1 to 5. **Code commit
`598de23`**, on top of `d10a788`, with no history rewritten. Its export is `build/p45-live-tools/598de23`,
byte-identical (503 files). Offline only; nothing was hosted, and nothing under `private/` was written. **No L6
command is prepared** until the owner asks for them.

### 18.1 What changed

| Item | Where | What |
|---|---|---|
| 1. A stop is recorded as a stop | `agents/src/internpilot/privprobe.py`: `_Session.allowed()`, and the outer clean-up of `probe()` and `_probe_read_only()` | No more roll-back in a `finally` block. With an exception in flight (Ctrl-C, a closing terminal, a lost connection), a failing `ROLLBACK TO SAVEPOINT` is dropped and the original is raised again. Without one, a failing clean-up is raised, as before |
| 2. Only the server's answer counts | `privprobe.py`: `_not_an_answer()` | An error without a SQLSTATE (the client's own), or of the classes 08, 53, 57, 58 or XX (connection, resources, a cancel or shutdown, system, internal), is raised and never read as "allowed" or "refused" |
| 3. Progress | `privprobe.PROGRESS`, off by default; `live_rollout.main` turns it on | A line per role and kind of object, for example "probing as anon, read-only: 28 tables and views". The staging tools' output is unchanged |
| 4. Tests | `agents/tests/test_p45_privprobe_stops.py` (14); `agents/tests/db/test_p45_probe_interrupt.py` (4) | Section 18.2 |
| 5. Wording | `scripts/live_rollout.py`, the revert's dry run | "not settled yet: another session of this role is busy. If an earlier run of revert-NNN has an unknown outcome, that session could still commit it." It no longer speaks of an earlier revert as if there were one |

- **L1's rule "no file that existed was modified in code" ends here** (section 2). `privprobe.py` is a P4.4 module
  that `staging_validate` also uses.
- **Still untouched:** `targets.py`, the migrations and their pins, the release records and every P4.4 test (`git
  diff` against `d10a788` lists none of them).
- **Every P4.4 test behaves as before.** The one P4.4 test among the 20 known failures fails exactly as at the
  plan's commit (section 18.3).

### 18.2 The tests

- **14 unit tests, with a fake connection:**
  - six kinds of non-answer (client-side, admin shutdown, query canceled, connection failure, out of memory,
    internal error) are raised;
  - the server's answers are read as before (a denial is "refused", an error after the check "allowed", a wrong
    probe raised);
  - a stop survives a failing clean-up, in `allowed()` and in the outer clean-up, for a Ctrl-C and two kinds of
    connection error;
  - without an exception in flight, a failing clean-up is raised;
  - progress lines only when asked.
- **4 regression tests on a database:** report 32, section 17.4's experiment, on a throwaway database of the test
  cluster with 700 tables. The tool's own probe runs inside the same except clauses as `live_rollout.main`.
  - one Ctrl-C, two Ctrl-C 0.5 ms apart, and two Ctrl-C with a 2 s cancel: "interrupted" in all three;
  - the server ending the session: its own error, never "another command is already in progress".
- **The experiment itself, rerun on the fixed code:**

  | Stopped by | Before (`79aeb9d`) | After (`598de23`) |
  |---|---|---|
  | one Ctrl-C | "another command is already in progress" | interrupted |
  | two Ctrl-C, 0.5 ms apart | "another command is already in progress" | interrupted |
  | two Ctrl-C, 2 ms or 10 ms apart | interrupted | interrupted |
  | two Ctrl-C with a 2 s cancel | "another command is already in progress" | interrupted |
  | the server ending the session | "the connection is closed" | "terminating connection due to administrator command": the error itself |

### 18.3 Results on `598de23`

| What | Result |
|---|---|
| The whole worker suite, PostgreSQL 17.12, the older grants | **1170 passed, 35 skipped, 0 failed** (1152 + the 18 new) |
| Without the database tests | 853 passed, 16 skipped |
| Database tests, 17.12: older grants plus 009; 2026 grants plus 009 | 333 passed, 3 skipped; 333 passed, 3 skipped |
| Database tests, PostgreSQL 16.15, the older grants | 311 passed, 25 skipped |
| Database tests, 17.12, the 2026 grants without 009 | 297 passed, 19 skipped, 20 failed: the same 20 names as at `77b2da1` (276/18/20 there), one of them `test_p44_migration_007.py::test_008_rejects_pending_uploads_…`, which fails there too; no P4.5 test fails |
| Rehearsal, the five modes | 113 of 113 each |
| Rehearsal on the model of the live project (report 34) | 113 of 113. 009's plan, the digests and the rollback (`cad47371c6e9aee6…`) unchanged |
| `ruff`, the 13 files plus `privprobe.py` and the two new tests; `mypy` on `live_target`, `livecheck` and `privprobe` | clean; clean. The five scripts show only the older 3 + 12 findings in imported modules |
| From the export | the offline P4.5 tests 113 passed; `--help` of the five scripts; the app check 8 of 8; the live commands refuse without a terminal; byte-identical, no cache |

**Next.** The P4.4 session checks `d10a788..` this commit and its docs. The L6 commands come only when the owner
asks for them. Report 33's backup steps keep naming the export of `79aeb9d`, which stays: `live_backup.py` and the
dump use no probe.

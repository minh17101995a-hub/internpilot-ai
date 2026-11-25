# 23 · P4.4: tooling for proposal 008, upload verification — offline report

23 Nov 2026 · local branch `p44/gate-d-tooling`. Code commit `023c4a2`; this report is in the following docs commit.
Offline only: no hosted connection was opened, to staging or to the live project. Nothing was pushed, merged or
deployed. 008 is not applied anywhere.

**Decision: READY FOR THE STAGING READ-ONLY DRY RUN** (plan 22, item 7). That dry run is not approved and was not
run. Everything that can be checked without the staging configuration passes, on PostgreSQL 17.12 and 16.15.
*Later the same day the owner approved that dry run (section 12, the package) and ran it: 82 of 82, nothing
changed (section 13). The decision is now 008 EXECUTION READY, with one open point in 13.1. Execution is not
approved.*

## 1. What the owner approved (23 Nov 2026)

Plan 22, section 7, items 1 to 5, as the plan proposes them:

1. 008 as written (option A): the function, the delete policy for pending and failed uploads, the bucket limits.
2. The deployment rule: 008 gets a version later than 007's.
3. "EXECUTE 008 ON STAGING" as the instruction for the execution.
4. Behaviour on staging waits for G-E, because it needs rows and files.
5. The section 5 tooling changes and their offline rehearsal.

**Not approved:** item 6 (the small web change), item 7 (one read-only dry run on staging), item 8 ("EXECUTE 008 ON
STAGING"), anything on the live project, GitHub push, deployment, email, scheduling and automation.

## 2. Deployment version and pins (`db/release/sequence.json`)

| Entry | Before | Now |
|---|---|---|
| 008 | `planned`, no version | in `sequence` after 007: **`20261123070000_008_upload_verification.sql`**; status "next: 008 gate (owner instruction EXECUTE 008 ON STAGING); not applied anywhere" |
| 008 file SHA-256 | `6e65e2a48706…` | unchanged (the SQL was not edited) |
| 008 CLI statement digest | none | `26b4ad807e05f7f4a34308165f2ea8b937d882b2a236fcd9267f83b4cd2796c8` |
| 008_rollback | not in the manifest | pinned in `reverts` (`f1dfd94c92ff…`), no version: chosen when needed |
| `planned` | 008 | empty: every proposal so far has its version |

The version is 23 Nov 2026 07:00 UTC, the hour of the approval, later than 007's `20261123050000`. The statement
digest was measured for plan 22 and measured again in every rehearsal run below, through the validator.

## 3. Tooling changes, row by row (plan 22, section 5)

| Row | State | Where |
|---|---|---|
| Validator phases | `preflight-008`, `migrate-008` (read-only dry run; `--execute-008`), `validate-008`, `revert-008`: fingerprint required, marker provenance, API-role isolation, CLI checks, read-only sessions, everything repeated immediately before a push | `scripts/staging_validate.py` |
| Entry state | Exactly what G-D left: the G-D state checks; whole-database and S1 digests equal to the G-D execute evidence, refusing without it; no 008 object; 008's version later than every applied one | `g008_entry_checks` |
| Capability, read-only | May create policies on `storage.objects`; may update the two limit columns of `storage.buckets`; row-level security on for `storage.objects` (required; `storage.buckets` reported); the signed-in role may read `candidate_documents`; the helper functions exist | `g008_capability_checks` |
| Push folder | 001-006 + 009 + 007 + 008 through `release.stage`; a revert adds `008_rollback` | `files_check` (now shared with 007) |
| Post-checks | History with 008 and its digest; the function's definer, search path, owner and body digest; exactly one new grant; audit against `TARGET_008`; only the reviewed exposure; the policy's definition equal to the recorded one, and no other delete policy; the three bucket rows equal to the expected limits; inventory minus 008 = S1; whole-database comparison; default privileges; no data | `g008_state_checks`, `g008_post_checks`, `dbcheck.verify_008` |
| "Nothing outside `public` changed" | Exactly one policy may differ: the comparison adds the recorded policy row to the "before" side and then requires no difference | `g008_post_checks` |
| 007 phases after 008 | Unchanged on purpose: `validate-007` and `revert-007` refuse once 008 is applied. An undo goes in order, `revert-008` first | rehearsed |
| Behaviour on staging | None in this gate. It stays offline: the database test and 17 checks in the rehearsal | `g008_rehearsal.py` |
| Rollback | `revert-008`: read-only dry run, then execute on its own instruction. No committed rehearsal, no `migration repair` | `phase_revert_008` |
| Recorded expectation (new) | The rows 008 adds to the inventory, with the policy text as PostgreSQL stores it: `data/inventory_008_2026.json`, written by the rehearsal's `--write-expected`; a test fails if it is stale | `dbcheck.expected_008` |
| Tests | Manifest, 11 refusals before connecting, evidence lookup, plan and target, the splits; on the database: recorded rows and rollback, the combined matrix, behaviour per role, both comparisons, capability checks. One test keeps the web's reasons, size and types equal to 008's | `test_p44_release.py`, `test_p44_gate_008.py` |
| Rehearsal | `scripts/g008_rehearsal.py`: every 008 command through the validator on the staging-like cluster after the real G-B to G-D commands. `g008_preview.py` is folded into it and removed | `scripts/` |

## 4. The 008 commands

Every command also takes `--expect-server-fingerprint`. Check counts are from the rehearsal on PostgreSQL 17.12.

| Command | Session | What it does | Checks |
|---|---|---|---|
| `--phase preflight-008` | read-only | Entry state and capabilities; puts the whole-database snapshot, S1, the record fingerprints and the plan on file; manifest and push folder. The CLI is not started | 68 |
| `--phase migrate-008` | read-only | The same, authorization as each API role, CLI checks, CLI dry run: exactly the 008 file pending; proves nothing changed, bucket rows included | 75 |
| `--phase migrate-008 --execute-008` | read-write | Only on "EXECUTE 008 ON STAGING". Repeats the checks immediately before the push; one transaction; second dry run empty; all post-checks | 210 |
| `--phase validate-008` | read-only | The post-checks again, from the files written before the push | 71 |
| `--phase revert-008 --revert-version <UTC>` | read-only | Dry run of the roll-forward undo: exactly the revert file pending | 71 |
| `… --execute-revert-008` | read-write | Separate instruction. Push of `008_rollback` as a new migration, then back at S1 with a history that keeps both | 191 |

On staging each command adds the hosted identity checks. The dry run should show 82 checks (75 + 7) and the execution
218 (210 + 8), by the same arithmetic that predicted 44 and 135 for 007. Expected, not measured.

**An error before commit** applies nothing: the file is one transaction. The validator confirms that history still
ends at 007, that no 008 object exists, that the buckets have no limits and that the grants are unchanged, prints STOP
and keeps the evidence. **An error after commit:** stop and keep the evidence; the owner chooses between `revert-008`
and recreating the disposable project. No automatic retry, reset or rollback.

## 5. A flaw the rehearsal found, and its fix

- **What happened.** In the first rehearsal run, `validate-007` was run after 008 was applied, to show that it
  refuses. It refused, but it had already replaced `S1_catalogue.json` with the later inventory. `revert-008` then
  refused, because the file no longer matched the digest in the G-D evidence. Nothing wrong could have been applied;
  the file was simply no longer what its name says.
- **Fix.** A snapshot file (`S1_catalogue.json`, `S2_catalogue.json`) is now written only when the state checks of that
  run passed. `revert-008` and the 008 post-checks decide by the digest in the G-D execute evidence; the file only
  explains a difference.
- **What it means for staging.** The export `734d6c6`, which ran Gate D, still has the old behaviour. Once 008 is
  applied, the 007 commands should not be run from that export. They would refuse either way; the new code no longer
  depends on that file.

## 6. Offline results on this Mac

Python 3.14.6, Supabase CLI 2.122.0 (macOS build, local npx cache, `DO_NOT_TRACK=1`), `env -i`, a scratch HOME.
"Before" is the code after Gate D (`8c201e1`), from the runs of report 20, section 11.3.

| Suite | Before | Now |
|---|---|---|
| Worker tests without a database | 627 passed, 16 skipped | 643 passed, 16 skipped |
| Database 17.12, 2026 defaults + 009 (staging's profile) | 303 passed, 2 skipped | 312 passed, 2 skipped |
| Database 17.12, legacy defaults | 291 passed, 14 skipped | 295 passed, 19 skipped |
| Database 17.12, legacy defaults + 009 | 303 passed, 2 skipped | 312 passed, 2 skipped |
| Database 17.12, 2026 defaults without 009 | 272 passed, 13 skipped, 20 failed | 276 passed, 18 skipped, 20 failed |
| Database 16.15 (pinned), 2026 defaults + 009 | 298 passed, 7 skipped | 307 passed, 7 skipped |
| Database 16.15 (pinned), legacy defaults | 286 passed, 19 skipped | 290 passed, 24 skipped |

- **Nothing fails that did not fail before.** The only failures are on the pre-009 profile: the same 20 tests as
  before, compared name by name. Staging has 009.
- **New tests:** 16 without a database and 9 with one on the profiles that have 009.
- **Lint and types.** `ruff` clean on the 8 Python files this change added or edited. `mypy --strict` on the
  validator, the changed scripts and everything they import: 15 findings, the same 15 as on the code after Gate D.
  They are 3 in `staging_validate.py` and 12 in `gc0_rehearsal.py`, which this change did not touch. None is new and
  `g008_rehearsal.py` has none.

| Rehearsal on PostgreSQL 17.12 | Result |
|---|---|
| `g008_rehearsal.py`, `en_US.UTF-8` | 28 of 28 |
| `g008_rehearsal.py`, `C.UTF-8` | 28 of 28 |
| `gd_rehearsal.py`, `en_US.UTF-8` (Gate D, unchanged steps) | 31 of 31 |
| `gd_rehearsal.py`, `C.UTF-8` | 31 of 31 |
| `gc3_sequence_rehearsal.py` (one step added: 008's digest) | 22 of 22 |
| `gc0_rehearsal.py` | 32 of 32 |
| `gc3_rehearsal.py` | 32 of 32 |

- **The 008 rehearsal starts from staging's state.** After the real G-B to G-D commands its inventory digest is
  `ab0f925785a3…`, the S1 that staging recorded.
- Covered, each with the script's own before/after measurement:
  - refusals: no fingerprint, another fingerprint, the G-D evidence missing, one extra table since G-D, row-level
    security switched off on `storage.objects` (which no snapshot shows; only the capability check catches it);
  - dry run: read-only, exactly the 008 file pending, nothing changed, bucket rows included;
  - a push made to fail at the policy (lock timeout): nothing committed, the validator stops;
  - execute: every post-check; history ends with 008 under its version, digest equal to the pin;
  - a repeat of `migrate-008`: refused; `validate-008`: same result from the files, and a visible failure when one is
    missing; the 007 commands after 008: refused;
  - behaviour: each API role can do exactly the 009 + 007 + 008 matrix; 17 checks with synthetic rows in a
    rolled-back transaction, as in plan 22;
  - `revert-008`: refusals, dry run, execute; afterwards everything equals the state G-D left, bucket rows included,
    and history shows 008 followed by its revert.

## 7. Not done, and what cannot be rehearsed offline

- **Ownership.** On Supabase the storage tables belong to Supabase's own role. Locally `postgres` owns the stub's
  tables, so "may `postgres` do this there" is answered by the recorded staging evidence (plan 22, section 2) and
  then by the dry run's capability checks, not by the rehearsal.
- **Enforcement of the bucket limits** by Supabase's Storage service. The migration only sets them; proving the
  enforcement needs a real upload, in G-E.
- **Hosted paths.** No hosted connection was allowed, so the staging branches of the new commands have not run.
- **No export and no offline run against the staging configuration.** Both belong to the step the owner approves next.
- **The web change** of plan 22 (count the removed files) was not approved and was not made.

## 8. Behaviour changes to know

- **Once 008 is applied, the 007 commands refuse** on that database, `validate-007` included. `validate-008` covers
  what `validate-007` did, plus 008.
- **New evidence files:** `G-008_snapshot_before.json`, `G-008_outside_before.json`, `G-008_plan.json`,
  `S2_catalogue.json` and `R0b_records.json`. `S1_catalogue.json` is rewritten by a passing preflight or dry run with
  the same content.
- **`scripts/g008_preview.py` no longer exists.** Plan 22 names it; its checks are now in `g008_rehearsal.py`.
- **One check text changed** for the 007 and 008 push folder: "no later proposal, seed or config".

## 9. Risks and open items

- **First write into Supabase-managed tables since the baseline.** One policy and three rows. If the capability
  checks pass and the push still fails, nothing is applied.
- **No data on staging** is assumed by every phase, as in Gate D.
- **After a roll-forward revert the gate does not restart by itself** (history shows 008 and its revert).
- **CLI telemetry** is still the owner's decision (report 20, section 8). The rehearsals ran with `DO_NOT_TRACK=1`.
- **Nothing is on GitHub.** The P4.4 work exists only in this Mac's repository.

## 10. Next steps (prepared; none approved)

1. **On the owner's approval of plan 22, item 7:** export the code commit to `build/p44-staging-validator/`, run the
   dry-run command once with connections blocked, and hand over the command for the owner's Terminal:
   `--phase migrate-008` with the project ref and fingerprint of report 17. Expected: 82 checks.
2. **Only after "EXECUTE 008 ON STAGING":** the same command with `--execute-008`. Then stop: G-E and the live project
   are separate decisions.

## 11. Not authorised and not done

Any hosted connection, the dry run on staging, 008 on staging, anything on the live project, real data, GitHub push or
merge, deployment, email, scheduling, automation and applications. `agents/.env` was not read or changed.

## 12. Addendum, 23 Nov 2026: the dry-run package

The owner approved plan 22, item 7: one read-only 008 dry run on staging. Like every hosted step so far it is run by
the owner, in the owner's Terminal. This section is the package for it. **The dry run had not been run when this was
committed**, and no hosted connection was opened to prepare it. Execution is not approved.

### 12.1 Export

`build/p44-staging-validator/023c4a2` on the Mac (git-ignored): 464 files, byte-identical to the code commit `023c4a2`,
content and file modes. Apart from the committed `.env.example`, whose secret keys are empty, it holds no env file and
no private data.

**Both exports compute the same digests.** Between the Gate D export `734d6c6` and this one, no existing definition
changed in `dbcheck`, `privprobe`, `privileges`, `bootstrap`, `release` or `targets`: there are only additions. In the
validator the whole-database snapshot, the inventory and the history reader are unchanged. Compared by syntax tree,
definition by definition. This matters because the 008 entry checks compare today's digests with the ones the Gate D
export recorded.

### 12.2 Offline check of the command (connections blocked)

The exact command line of 12.3 was run once from the export with database connections blocked inside the process and
the CLI limited to `--version`.

| Check | Result |
|---|---|
| Code loaded from | the export, validator and `internpilot` package alike |
| The six pre-connection checks (ref, pooler user, host, port and database, `verify-full` with the approved CA, production denylist) | 6 of 6 pass |
| Connection attempts | 1, blocked; the run stopped there |
| Evidence folder | untouched: same files, same modification times |
| Fingerprint on the command line | equals the one in the committed G-C1 bootstrap evidence |
| G-C1 and G-D evidence the phase needs | found: `bootstrap-marker_20261120T145652Z.json`, `migrate-007_20261123T064051Z.json` (135 passed, 0 failed, both digests, equal to those in report 21) |
| `S1_catalogue.json` on file | has the S1 digest of that evidence |
| Manifest, pinned 008 and rollback, push folder | pass; 9 files, ending with the 007 and 008 deployment files |
| Pinned CLI as the command starts it | `npx supabase@2.122.0` resolves to 2.122.0 from the local cache |

The pre-connection checks read the staging env file and, for the denylist, the identifiers of the production env files,
as every hosted command does. Nothing was written to either.

### 12.3 Command (owner's Terminal on the Mac)

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-staging-validator/023c4a2
PY=$REPO/agents/.venv/bin/python
ENVF=$REPO/private/internpilot2/staging/staging.env
REF=fhesnztfbkaadowriabk
FP=7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f
export DO_NOT_TRACK=1    # turns the CLI's telemetry off for this shell; delete this line to leave it on
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/staging_validate.py" --repo-root "$REPO" --staging-env "$ENVF" --expect-ref "$REF" --phase migrate-008 --expect-server-fingerprint "$FP"
```

`REF` and `FP` are those of report 17, section 9.1. No `--execute-008`: without it the session is read-only on the
server and the CLI only runs `db push --dry-run`.

### 12.4 What to expect

- **82 checks, 0 failed:** the 75 of the rehearsal plus the 7 hosted identity and TLS checks. The same arithmetic gave
  44 for the 007 dry run, which is what staging showed.
- The line `(read-only dry run only; the owner's instruction 'EXECUTE 008 ON STAGING' is needed for --execute-008)`.
- New files in `private/internpilot2/staging_evidence`: `migrate-008_<UTC>.json`, `G-008_snapshot_before.json`,
  `G-008_plan.json` and `R0b_records.json`. `S1_catalogue.json` is rewritten with the same content. Nothing else there
  is touched.
- **What only this run can show.** The five capability checks against the real project: the connecting role may
  create a policy on `storage.objects` (last read at the baseline), it may update the two limit columns of
  `storage.buckets`, row-level security is on for `storage.objects` (not read on staging before), the signed-in role
  may read `candidate_documents`, and the five helper functions exist.
- **If a check fails** the command prints REFUSED or FAIL and exits non-zero. Nothing is changed on staging either
  way. The likely causes would be a change on the project since Gate D, for example Supabase maintenance, or a missing
  capability. Both block for review by design.
- **READY for execution only if every check passes.** Execution stays a separate instruction: "EXECUTE 008 ON STAGING".

## 13. Addendum 2, 23 Nov 2026: the read-only dry run on staging (owner-run)

| When (UTC) | Step | Code | Result | Evidence |
|---|---|---|---|---|
| 23 Nov 07:30:14 | `migrate-008`, read-only dry run | `023c4a2`, from the export | **82/82 PASS; nothing changed** | `migrate-008_20261123T073046Z.json`, `G-008_snapshot_before.json`, `G-008_plan.json`, `R0b_records.json`; `S1_catalogue.json` rewritten with the same content |

**Decision: 008 EXECUTION READY**, with the open point of 13.1. Every check of the dry run passed. Applying 008 to
staging still needs the owner's separate instruction **"EXECUTE 008 ON STAGING"**. 008 is not applied anywhere.

The owner ran the command of section 12.3 on the Mac. The points below were read from the evidence files afterwards,
not from terminal output.

- **Target.** The Singapore session pooler, port 5432, `verify-full` with the approved CA, not a production
  identifier. The marker is the one G-C1 committed (bootstrap id `03aafecf…`), and the server fingerprint is the
  expected one.
- **Read-only.** The server reported `transaction_read_only=on` for the session before anything else ran.
- **The state is exactly what Gate D left.**
  - History is 001-006, 009, 007, and the statements recorded for all 8 equal the pinned digests.
  - The whole-database digest (`5385283fd5e2…`) and the inventory digest S1 (`ab0f925785a3…`) equal the G-D execute
    evidence.
  - Exact grants are 009's plus the 29 of 007; only the reviewed exposure remains; all 24 default-privilege entries
    are as expected.
  - No 008 object exists and the three buckets carry no limits. No data: the 51 reference rows only, 0 users, 0 objects.
- **Capabilities, read on the real project.**
  - Policies on `storage.objects`: allowed. The table belongs to `supabase_storage_admin`, `postgres` is not a member
    of that role, and Supabase's policy grants list `storage.objects` for it. This is the route the baseline's three
    policies took.
  - The two limit columns of `storage.buckets`: `postgres` may update them.
  - Row-level security is on for `storage.objects`, as the delete policy needs. It is also on for `storage.buckets`.
  - The signed-in role may read `candidate_documents`, and the five helper functions exist.
- **Authorization**, by EXPLAIN only, as `anon`, `authenticated` and `service_role`: equal to the 009 + 007 matrix.
- **CLI.** The pinned 2.122.0; a connection string without password and with `verify-full`; its dry run lists exactly
  `20261123070000_008_upload_verification.sql`.
- **Nothing changed.** The whole-database snapshot, the inventory, the exact grants and the bucket rows are identical
  before and after.
- **The check list is the predicted one:** the rehearsal's 75 checks in the same order, plus the 7 hosted identity
  and TLS checks.
- **The files on disk are consistent.** The digests recomputed from `S1_catalogue.json` and
  `G-008_snapshot_before.json` equal those in the evidence. Staging's S1 file equals the rehearsal's S1 file row for
  row. The record fingerprints equal those taken before 007. The plan on file equals the export's plan.
- **No execution happened.** The evidence holds no push output, and the two files only an execute run writes
  (`S2_catalogue.json`, `G-008_outside_before.json`) do not exist.

Not recorded in the evidence, so not verified: whether the run kept `DO_NOT_TRACK=1`.

**The export after the run.** My own recomputation loaded the export's code and left nine bytecode cache files in the
export folder: Python's isolated mode ignores the setting that prevents them. The owner's run had finished before
that. The files were removed and the export was compared with the commit again: 464 files, byte-identical.

### 13.1 One open point: triggers on `storage.buckets`

- **What the dry run does not cover.** It checks that `postgres` may update the limit columns. It does not read the
  triggers on Supabase's storage tables, and the snapshots do not record them.
- **What staging has.** Its storage schema includes the functions `protect_bucket_control_columns()`,
  `enforce_versioning_status_transition()` and `enforce_bucket_lifecycle_service_role()`. They are in the recorded
  snapshot by name and hash only, not by body.
- **What the public source says.** In Supabase's open storage repository these belong to triggers on
  `storage.buckets`. The update triggers found there fire only when a statement sets the lifecycle columns, the
  versioning status or the bucket name. 008 sets only `file_size_limit` and `allowed_mime_types`. Read on 23 Nov 2026 through a web lookup: 9 of the
  81 migration files (0037, 0068, 0074, 0075, 0079 among them). **Not verified on staging itself**, whose storage
  version may differ.
- **Row-level security on `storage.buckets` is on**, so the update relies on `postgres` bypassing it. The recorded
  role attributes say it does (`rolbypassrls` true), and the baseline inserted these three rows the same way.
- **If the update were refused or matched no row,** the push fails or 008's own post-check raises. Either way the
  single transaction rolls back, nothing is applied, and the validator confirms that and stops.
- **Option before executing.** A read-only check that lists the triggers on the two storage tables can be added to
  the dry run. It needs a code change, the offline tests, a new export and one more owner-run dry run.

### 13.2 Execution (prepared; not run; only after "EXECUTE 008 ON STAGING")

The command of section 12.3 with ` --execute-008` appended to its last line.

1. Every check of the dry run again. Identity, state, capability, CLI and push-folder checks are repeated immediately
   before the push.
2. `supabase db push --yes` applies the single 008 file in one transaction, with its post-check inside; the CLI writes
   the history row in the same transaction.
3. Second dry run: nothing pending.
4. The post-checks of section 3. Expected: 218 checks, the rehearsal's 210 plus 8 hosted ones. Expected, not measured.

New evidence: `migrate-008_<UTC>.json`, `G-008_outside_before.json` and `S2_catalogue.json`.

- **An error before commit:** nothing is applied. The validator confirms that, prints STOP and keeps the evidence.
- **An error after commit:** stop and keep the evidence. The owner decides between `--phase revert-008 --revert-version
  <UTC later than 20261123070000>` (dry run first, then `--execute-revert-008` on a separate instruction) and recreating
  the disposable project. No automatic retry, reset or rollback.
- **Afterwards:** `--phase validate-008` repeats the post-checks read-only at any time. The 007 commands refuse from
  then on, and must not be run from the export `734d6c6` (section 5). Stop after 008: G-E and the live project are
  separate decisions.

### 13.3 Not authorised and not done

008 on staging until the owner's instruction, anything on the live project, real data, the web change, GitHub push or
merge, deployment, email, scheduling, automation and applications.

## 14. Pointer, 23 Nov 2026: execution

The owner gave the instruction "EXECUTE 008 ON STAGING" and ran the command of section 13.2 at 07:49 UTC: 218 of 218
checks, as expected there. The run, what it added and what did not change are in `24_P44_008_COMPLETION_REPORT.md`.

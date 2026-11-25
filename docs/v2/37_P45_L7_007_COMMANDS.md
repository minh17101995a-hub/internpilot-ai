# 37 · P4.5 gate L7: migration 007 on the live project — the owner's command package (prepared; not run)

25 Nov 2026 · local branch `p44/gate-d-tooling` · code `598de23`.
- **Run by the owner on 25 Nov 2026: 007 is applied; the gate's report is report 38.** The steps below are
  unchanged since `253ebbf`, the ones that were run. The encrypted copy of step A was made by option C instead
  (report 38, section 2).
- **Prepared** at the owner's approval, after gate L6 closed (report 36). The owner's words, relayed: "Yes, prepare
  L7".
- **Preparation only. Nothing here has run.** Each hosted step below needs its own go-ahead: the fresh backup, the
  preflight, the dry run, the execution with its phrase, the validation.
- **Reviewed by the P4.4 session** (section 7): correct as written; nothing changed.
- **It reuses the validated tools:** the same export as L6, no new functionality, and no new rehearsal. Every
  expected count comes from the model's run on `598de23`, plus what the live project adds (section 1).

## 1. In short

| | |
|---|---|
| What 007 does | Adds the pipeline. **New objects only:** six tables with their indexes and sequences, seven functions, six triggers on those tables, six policies, **29 grants**, and **51 reference rows** (the allowed state transitions, in `pipeline_transitions`). No existing table, column, grant, default privilege, row, Auth user or stored file changes |
| What changes for you | Nothing visible. Neither the web app nor the worker at your main checkout's commit (`5e93a44`) reads or writes 007's tables or calls its functions |
| The code | The export of L6: `build/p44-gate-d-tooling/build/p45-live-tools/598de23`, byte-identical to the commit (503 files, checked again for this package) |
| The order, on one day | A, the fresh backup, its restore test and the encrypted copy; B, the preflight; C, the dry run; D, the execution; E, the validation |
| Undo | `revert-007`, only while 007's tables hold just the 51 reference rows (section 4, item 3) |

**The expected counts on the live project.** The model's count, plus the seven checks before connecting, plus one
for each time the CLI's connection string is checked. On the live project that check has a second line, as at L6,
where the same rule gave 48, 114 and 30, exactly what the owner's runs showed.

| Step | The model | Before connecting | The CLI's second line | On the live project |
|---|---|---|---|---|
| B, `preflight-007` | 21 | 7 | 0: the preflight starts no CLI | **28** |
| C, `migrate-007`, the dry run | 24 | 7 | 1 | **32** |
| D, `migrate-007 --execute-007` | 105 | 7 | 2: with the first checks, and again right before the push | **114** |
| E, `validate-007` | 56 | 7 | 0 | **63** |
| `revert-007`, its dry run | 19 | 7 | 1 | 27 |
| `revert-007`, its execution | 41 | 7 | 1 | 49 |

The model ran B with `--backup-record` and C without it, as the lines below do. A backup record adds three checks.

**The day.** All five steps belong to the same calendar day, by this Mac's own date. From step A until step E has
ended:
- the worker does not run, and the web app is closed;
- nothing changes the data.

The execution checks that the backup holds exactly the data there is at the push. If anything wrote in between, it
refuses, and the answer is a new backup (step A again), never an override.

**After 007, 008 needs a new backup,** even on the same day. 007 adds its 51 reference rows, so a backup taken before
it no longer holds exactly the data there is; 008's execution would refuse it. The model shows that refusal.

**Please paste each step's summary lines** into the conversation when it ends, and for step A also the two lines of
the encrypted copy. The files in the evidence folder remain the evidence.

## 2. Set these first

The same window for every step. The block has no comments on purpose: zsh does not treat `#` as a comment at its
prompt.

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-gate-d-tooling/build/p45-live-tools/598de23
PY=$REPO/agents/.venv/bin/python
PGBIN=/opt/homebrew/opt/postgresql@17/bin
BACKUPS=/Users/Shared/InternPilot-backups
REF=
```

After `REF=`, type the live project's ref. Then the bound fingerprint, read from the approval, without copying it by
hand:

```bash
FP=$("$PY" -c 'import json, sys; print(json.load(open(sys.argv[1]))["server_fingerprint"])' "$REPO/private/internpilot2/live/APPROVED_LIVE_TARGET.json")
```

```bash
echo "${FP:0:16}"
```

Expected: `1a11b3c6f4a0e803`. Anything else: stop.

**The reference: `live-validate-009_20261125T065049Z.json`, the validation of 009 (L6, step E).**
- `gate_entry` for 007 accepts three kinds of record: a passing inventory, 009's execution, or 009's validation (the
  gate before 007 is 009). It requires the database to be exactly in the state that record holds.
- **Why this one:**
  - it is the last record of the state 009 left: written after the execution, it repeated the post-checks (30 of
    30) and found the structure unchanged since 009. Its state file is
    `live-state_validated-009_20261125T064709Z.json`, the reference state for 007 that L6 named;
  - the model proves such a record is accepted: its `preflight-007` from a passing validation of 009 passed.
- **Why not the others:**
  - the inventory holds the state before 009. On the model, `migrate-007` against it is refused: 13 passed, 2 failed;
  - 009's execution record holds the same state, and the model's dry run and execution of 007 started from it.
    Either 009 record would do; the validation is the later, re-checked one.

## 3. The steps

### Step A: the fresh backup, its restore test and the encrypted copy

Report 33, section 7, steps 3 to 7, with the `TOOLS` above. Steps 1 and 2 are done: the folder exists, and `FP` is
set.

```bash
OUT="$BACKUPS/$(date +%Y%m%d-%H%M%S)"
```

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_backup.py" dump --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --pg-bin "$PGBIN" --out "$OUT"
```

- **Expected:** "## summary: 19 passed, 0 failed — record: live-backup_<time>.json", exit 0. The dump only reads.
- **Then your copy of the stored file**, only after "19 passed, 0 failed":

  ```bash
  mkdir -p "$OUT/files/candidate-originals"
  ```

  Put the one file there, from either source:
  - the dashboard: Storage, bucket `candidate-originals`; download the file and **move** it into that folder
    (report 33, step 5);
  - or the copy in the 009-day backup:

    ```bash
    cp -p "$BACKUPS/20261125-141204/files/candidate-originals/"* "$OUT/files/candidate-originals/"
    ```

  Either way, the restore test compares the file with the SHA-256 and the size the database records for the
  document, and the count with the stored-object records. A wrong or outdated file fails it.
- **Then count the files**, before the restore test (at L6, the first restore test ran on an empty folder):

  ```bash
  find "$OUT/files/candidate-originals" -type f -not -name .DS_Store | wc -l
  ```

  Expected: `1`. Anything else: fix the folder first.
- **Then the restore test**, offline:

  ```bash
  PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_backup.py" restore-test --repo-root "$REPO" --backup "$OUT" --pg-bin "$PGBIN"
  ```

  Expected: "## summary: 12 passed, 0 failed — record: live-backup-restore_<time>.json", exit 0. Put that record's
  name into `BR`; the preflight and the execution take it as `--backup-record`:

  ```bash
  BR=
  ```

  After `BR=`, type the record's name exactly as printed, for example `live-backup-restore_20261126T013000Z.json`.
- **Then the encrypted copy (report 33, step 7). It is a condition before step D:** it was never traced for 009.

  ```bash
  DRIVE=
  ```

  After `DRIVE=`, type the path of your external drive, for example `/Volumes/` followed by its name. If
  `IPBackups.dmg` is not on it yet, create it once with report 33's `hdiutil create` line. Then:

  ```bash
  hdiutil attach "$DRIVE/IPBackups.dmg"
  ```

  ```bash
  ditto "$OUT" "/Volumes/IPBackups/$(basename "$OUT")"
  ```

  ```bash
  diff -r "$OUT" "/Volumes/IPBackups/$(basename "$OUT")" && echo "the copy is identical"
  ```

  ```bash
  shasum -a 256 "/Volumes/IPBackups/$(basename "$OUT")/database.dump"
  ```

  - **Expected:** "the copy is identical". The SHA-256 begins with the 16 characters the dump printed ("dump: …
    bytes, sha256 …").
  - **Please paste both lines.** The P4.4 session reads them before step D's go-ahead.
  - **Optional, while the image is attached:** the same three lines for the 009-day backup trace its copy too, which
    L6 left open (report 36, section 4, item 1):

    ```bash
    OLD="$BACKUPS/20261125-141204"
    ```

    ```bash
    ditto "$OLD" "/Volumes/IPBackups/$(basename "$OLD")"
    ```

    ```bash
    diff -r "$OLD" "/Volumes/IPBackups/$(basename "$OLD")" && echo "the copy is identical"
    ```

    ```bash
    shasum -a 256 "/Volumes/IPBackups/$(basename "$OLD")/database.dump"
    ```

    Expected: "the copy is identical", and a SHA-256 beginning `cffdb4c2ce9968ac`.
  - Then:

    ```bash
    hdiutil detach /Volumes/IPBackups
    ```

- **Stop** on anything else (report 33, section 8).

### Step B: the preflight (read-only)

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase preflight-007 --reference live-validate-009_20261125T065049Z.json --backup-record "$BR"
```

- **What it is:** a session the server keeps read-only. It starts no CLI.
- **What it checks:**
  - the state 009 left, as the reference recorded it, digest for digest. That includes everything outside public,
    the roles and the storage triggers;
  - the history: exactly 001 to 006 and 009, so 007 is next, with the statements the reference recorded;
  - none of 007's objects exists yet, and 007 is additive: nothing existing is dropped, altered or deleted;
  - the probes as each API role, against 009's matrix;
  - the backup: taken today, its restore test passed, and it holds exactly the data there is now.
- **What it writes,** in `private/internpilot2/live_evidence/`: `live-preflight-007_<time>.json`, the plan
  `live-plan-007_<time>.json` and the state `live-state_before-007_<time>.json`.
- **Expected: 28 checks**, all passing, exit 0.
- **Stop if** a check fails.
- **If it stops at "nothing changed in structure since the reference"**, Supabase may have updated its own schemas
  (auth, storage) since L6. Stop and tell us. A passing inventory is also accepted as the reference for 007, so the
  remedy would be a fresh inventory (report 32, section 16, step 3), with its own go-ahead. The model did not run
  that path after 009, so it would need its own look first.

### Step C: the dry run (read-only)

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase migrate-007 --reference live-validate-009_20261125T065049Z.json
```

- **What it checks:** step B's checks without the backup, then the pinned CLI. The CLI must list **exactly 007 as
  pending**: `20261123050000_007_internpilot2_pipeline.sql`.
- **What it writes:** `live-migrate-007_<time>.json`, and again the plan and the state before 007.
- **Expected: 32 checks**, all passing, exit 0.
- **Stop if** a check fails, or anything other than exactly 007 is pending.

### Step D: the execution

**Only after** the encrypted copy's two lines are pasted and read (step A).

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase migrate-007 --reference live-validate-009_20261125T065049Z.json --backup-record "$BR" --execute-007
```

1. **First, every check of step C again,** plus the backup checks.
2. **Then it asks for the phrase:** "Every check above passed. This run now WRITES to the live project zvgc…. Type
   the owner's instruction exactly (EXECUTE 007 ON LIVE) to continue, anything else to stop". Type exactly:
   `EXECUTE 007 ON LIVE`.
3. **Then it repeats the checks immediately before the push:**
   - no other session's writing transaction open for more than a second;
   - no other session holding or awaiting a lock on a table in public or on the storage tables. Three of 007's
     tables reference `public.jobs`, so the push needs a lock there;
   - no busy session of the same role (the dashboard's SQL editor counts).
4. **Then it files an intent record and pushes 007** through the pinned CLI, in one transaction. Its own session
   stays read-only. A statement that waits more than 30 s for a lock is cancelled: nothing is committed, and the
   tool stops.
5. **Then the post-checks:**
   - the history 001 to 006, 009 and 007, with 007's statements equal to the pin (`a39a7839e13e66ef…`);
   - nothing outside 007 changed: the inventory without 007's objects equals the one before, grants included;
   - 007's schema and privileges as reviewed, and the 51 transitions match the state machine;
   - the grants on everything that existed exactly as before; on 007's own objects the 29 reviewed ones, nothing
     else; the matrix exactly 009's plus 007's;
   - every default-privilege entry unchanged; the buckets unchanged; only the reviewed exposure; the grant model
     still `009`;
   - the whole-database comparison: only 007's six tables, their indexes and sequences, seven functions and six
     policies were added. Nothing outside public changed; no existing object changed its owner; the storage
     triggers and the roles are unchanged;
   - the existing records, Auth users and stored-object records exactly as before the push; 007's tables hold the
     51 reference rows and nothing else;
   - the probes as each API role, against 009's and 007's matrix.

**Expected: 114 checks**, all passing, then "## summary: 114 passed, 0 failed". Exit 0.

| Exit | What it means | What then |
|---|---|---|
| 0 | 007 is committed and every post-check passed | Step E |
| 1 | A check failed. Before the push nothing changed: for example a mistyped phrase, a backup that no longer holds the data there is now, a lock or a busy session. A lock wait cancelled during the push ends in "STOP: preserve this evidence" with nothing committed. After a commit, the record says which post-check failed | Keep the output; tell me. Nothing is retried |
| 2 | Refused: nothing was written. Before connecting: a variable, a missing option (for example `--backup-record`), the target. Or after connecting, before any write: another server, a staging marker, a fingerprint that differs | Read the message and tell me. Nothing changed on the live project |
| 3 | **STOP**: the push may or may not have committed | **Do not run it again.** Validate (section 4, item 1) |

**Do not press Ctrl-C** during the silent phases: the probes take minutes over the pooler. They print a line per
role and kind of object.

### Step E: the validation (read-only)

```bash
VR=
```

After `VR=`, type the name of step D's record, `live-migrate-007_<time>.json`, as printed after "evidence:". Then:

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase validate-007 --reference "$VR"
```

**Expected: 63 checks**, exit 0. It repeats the post-checks from step D's record and records the state: the
reference for 008 (L8). After it, the worker and the web app may run again.

**No look at the web app** this time: plan 31's L7 has none. 007 adds new objects only, and the code in use does
not touch them.

## 4. Acceptance and recovery

**007's gate closes** when all of these hold:
- step A: the encrypted copy's two lines pasted, "the copy is identical" and the dump's SHA-256;
- step D: 114 of 114, exit 0;
- step E: 63 of 63.

Then I write the gate's report from the P4.4 session's facts. L8 (008) is not prepared before that.

**Recovery, by case:**
1. **Exit 3, or any unknown outcome.**
   - Run step E with `VR` set to step D's record, or to its intent record, `live-intent-migrate-007_<time>.json`.
   - It finds out from the history: committed or not.
   - While another session of the role is busy it says "not settled yet". Run it again once that session has
     ended.
2. **A failed check before the push** (exit 1, nothing pushed): nothing changed. The cause is fixed first, then a
   new dry run.
3. **Committed, but a post-check failed:** the revert, rolling forward, first as a dry run:

   ```bash
   RV=$(date -u +%Y%m%d%H%M%S)
   ```

   ```bash
   PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase revert-007 --reference "$VR" --revert-version "$RV"
   ```

   Expected: 27 checks (the model's 19, plus seven, plus the CLI's second line), with exactly the revert pending.

   **The revert is possible only while 007's tables hold just the 51 reference rows.** It checks that ("007's
   tables hold nothing but the reference rows: a revert destroys no pipeline history") and refuses otherwise. The
   code in use does not write there, so nothing closes that window until a later version of the code does.

   **The revert's execution needs a new backup first.** 007's reference rows are data the step A backup does not
   hold, and the revert needs a backup that holds exactly the data there is at that moment, taken that day. So
   step A comes first again, and `BR` names its new record.

   Then, on its own go-ahead, the same line with `--execute-revert-007 --backup-record "$BR"` added. Type
   `EXECUTE REVERT 007 ON LIVE` at its prompt.
   - Before anything is dropped, it exports the six tables to `live-export-007-tables_<time>.json`: the one
     evidence file with row content. It can hold only the 51 transitions, since the revert refuses otherwise, and
     they are no personal data.
   - Expected: 49 checks (the model's 41, plus seven, plus the CLI's second line). On the model, the picture after
     the revert equals the one before 007: "differs in: nothing".
4. **The backup is the last resort,** for damage the revert cannot repair. A restore into the live project would
   overwrite everything written after the dump, and needs its own plan and approval (report 33, section 9).

## 5. Not covered, and not approved

- **Nothing here is approved to run.** Each hosted step needs its own go-ahead.
- **Not covered:** 008 (L8), any GitHub push, deployment or automation, and any change to the project's settings,
  for example sign-ups.
- **The full live ref** never goes into a tracked file.
- **What I checked offline for this package:**
  - the expected counts, from the record of the model's run on `598de23` (113 of 113), and which steps add a line
    of the CLI's check, from the code;
  - what 007 adds, from the code and the release record: six tables, seven functions, six policies, 29 grants, 51
    reference rows, the pin `a39a7839e13e66ef…`;
  - that the code in use at `5e93a44` does not touch 007's tables or functions;
  - the export: byte-identical to `598de23`;
  - the command lines, taken from this report, in zsh with made-up values, from the export (section 6).

## 6. The offline check of these lines

From the export of `598de23`, in `zsh -f`, in a made-up repository with made-up values: the ref, the fingerprint,
the record names, a 009-day backup folder and a drive. Nothing hosted was contacted. The export stayed
byte-identical, with no cache written.

| Pass | What ran | Result |
|---|---|---|
| 1, every block as written, in order (27) | the variables, the fingerprint line, the backup lines, the file lines, the copy lines, the five `live_rollout` lines | the fingerprint `1a11b3c6f4a0e803`; the file count `1`; "the copy is identical" for both folders, and `shasum` ran. `dump`, `restore-test` and the five `live_rollout` lines refused without a terminal (exit 2), reading nothing. The `hdiutil` lines were not run (the P4.4 session ran them for report 33) |
| 2, the options of the six `live_rollout` lines | the tool's own parser and its own check before connecting, called directly | all six accepted: the preflight, the dry run, the execution, the validation, the revert's dry run and its execution |
| Controls | the execution without `--backup-record`; the revert's execution without it; the preflight with `--rollback-sha256`; the dry run with `--app-checkout` | each refused, with the tool's own message |

**Not covered here:** anything after connecting. As for report 35, the P4.4 session's review can run each line in a
real pseudo-terminal under its offline guard.

## 7. The P4.4 session's review (25 Nov 2026)

**The verdict** on this report at `253ebbf`, relayed: "correct as written, nothing to change." It is presenting the
package to the owner.

**What the reviewer checked**, by its own account:
- **The code and the export:** no code changed after `598de23`, and the export is identical to a fresh
  `git archive`.
- **The reference:** the tool's own `load_reference`, with the bound fingerprint and the record kinds that
  `gate_entry` accepts for 007, accepts `live-validate-009_20261125T065049Z.json`: passed, this server, the digests
  match. Its history is 001 to 006 and 009, which is what 007 expects to find.
- **007 in the release manifest:** `20261123050000_007_internpilot2_pipeline.sql`, version `20261123050000`, pin
  `a39a7839e13e66ef…`, as this report says.
- **The counts** follow the rule L6 confirmed, where 48, 114 and 30 matched the owner's runs:
  - 28 = 21 + 7, with the backup's three checks inside the model's 21;
  - 32 = 24 + 7 + 1;
  - 114 = 105 + 7 + 2;
  - 63 = 56 + 7;
  - the revert's 27 and 49.
- **The five `live_rollout` lines** (B, C, D, E and the revert's dry run), taken from this report, each in a real
  pseudo-terminal (`zsh -f`), in a made-up repository set up with report 32's L2 lines, under its offline guard.
  Each passed its seven checks before connecting and was stopped by the guard at the connection. That covers what
  section 6 could not, up to the connection.

**What it singled out as good:** the encrypted copy as a condition before step D, with the 009-day copy traced
optionally; the file count before the restore test; the new backup before a revert; the note on the lock that
`public.jobs` needs.

**Nothing changed** in the steps after the review: every command block is byte-for-byte that of `253ebbf`.

# 39 · P4.5 gate L8: migration 008 on the live project — the owner's command package (prepared; not run)

25 Nov 2026 · local branch `p44/gate-d-tooling` · code `598de23`.
- **Run by the owner on 25 Nov 2026: 008 is applied; the gate's report is report 40.** The steps below are the
  ones that were run (from `40873e0`). Step B ran without its backup record (report 40, section 2).
- **Prepared** at the owner's approval, after gate L7 closed (report 38). The owner's words, relayed: "Yes, prepare
  L8".
- **Preparation only. Nothing here has run.** Each hosted step below needs its own go-ahead: the fresh backup, the
  preflight, the dry run, the execution with its phrase, the validation.
- **Option C is approved** for the encrypted copy: report 33, section 16, by the owner's "Approve option C" (25 Nov
  2026, section 9). Option A stays available.
- **Reviewed by the P4.4 session** (section 8): correct as written, apart from one fix to option C, now made.
- **It reuses the validated tools:** the export of L6 and L7, no new functionality, and no new rehearsal. Two
  expected counts are derived from the model's own counts rather than measured (section 7).

## 1. In short

| | |
|---|---|
| What 008 does | Database support for the server-side upload check. **One function,** `reject_candidate_document`, which only the browser role may run: the owner's app marks a pending upload that failed the check as failed. **One policy** on `storage.objects`: the owner may delete a stored file only while its document is pending or failed. **Limits on the three buckets:** 10 MB; PDF and DOCX, and for receipts also PNG and JPEG |
| What does not change | No table, column, existing policy or existing grant; none of your rows, no Auth user and no stored file. The three bucket rows only receive their limits |
| What changes for you | Nothing visible. The web app in use (`5e93a44`) does not call the new function, and its own upload rules are the same 10 MB and the same types per bucket: images only as application receipts |
| The code | The export of L6 and L7: `build/p44-gate-d-tooling/build/p45-live-tools/598de23` |
| The order, on one day | A, the fresh backup, its restore test with the stored file checked, and the encrypted copy; B, the preflight; C, the dry run; D, the execution; E, the validation |
| Undo | `revert-008`: it drops the function and the policy, and takes the limits off the buckets (section 4, item 3) |

**The expected counts on the live project.** The model's count, plus the seven checks before connecting, plus one
for each time the CLI's connection string is checked. That rule gave L6's 48, 114 and 30 and L7's 28, 32, 114 and
63, exactly what the owner's runs showed. The model cut its 008 execution and its revert off on purpose, right
after their commits, to rehearse an unknown outcome. Those two counts are derived from the model's other counts
(section 7).

| Step | The model | Before connecting | The CLI's second line | On the live project |
|---|---|---|---|---|
| B, `preflight-008` | 26 | 7 | 0: the preflight starts no CLI | **33** |
| C, `migrate-008`, the dry run | 28 | 7 | 1 | **36** |
| D, `migrate-008 --execute-008` | 89, derived | 7 | 2: with the first checks, and again right before the push | **98** |
| E, `validate-008` | 31 | 7 | 0 | **38** |
| `revert-008`, its dry run | 18 | 7 | 1 | 26 |
| `revert-008`, its execution | 39, derived | 7 | 1 | 47 |

The model ran B with `--backup-record` and C without it, as the lines below do. For 008 a backup record adds four
checks; the fourth is that its restore test checked the stored files.

**The day is the owner's choice;** it need not be the day this package is read. All five steps belong to that one
calendar day, by this Mac's own date. From step A until step E has ended:
- the worker does not run, and the web app is closed;
- nothing changes the data, and nothing is uploaded to or deleted from Storage. Close the dashboard's Storage page
  once step A has its file.

The execution checks that the backup holds exactly the data there is at the push, the stored files included: 008 is
the first change that lets a stored file be removed. If anything wrote in between, it refuses, and the answer is a
new backup (step A again), never an override.

**The backup must be one taken after 007.** The backup of 15:31 on 25 Nov lacks 007's 51 reference rows, so 008's
execution refuses it. The model shows that refusal.

**A step has ended only when its `## summary` line has printed and the prompt has returned.** The probes are silent
for minutes over the pooler; they print a line per role and kind of object.

**One paste only:** the encrypted copy's output (step A), typed or pasted into the message box. A button sends only
its own label. The P4.4 session reads every other step's record itself.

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

**The reference: `live-validate-007_20261125T083745Z.json`, the validation of 007 (L7, step E).**
- `gate_entry` for 008 accepts three kinds of record: a passing inventory, 007's execution, or 007's validation (the
  gate before 008 is 007). It requires the database to be exactly in the state that record holds.
- **Why this one:**
  - it is the last record of the state 007 left: written after the execution, it repeated the post-checks (63 of
    63). Its state, `live-state_validated-007_20261125T083220Z.json`, is identical in all 10 sections to the state
    after 007 (the P4.4 session's check);
  - the tool reads a validation the same way for every gate. The model proved it for 007, whose preflight from a
    passing validation of 009 passed, and the P4.4 session confirmed it on the live record for 007 with the tool's
    own `load_reference`.
- **Why not the others:**
  - the inventory holds a state before 007. On the model, `migrate-008` against it is refused: 17 passed, 2 failed;
  - 007's execution record holds the same state, and the model's 008 steps started from it. The validation is the
    later, re-checked one.

## 3. The steps

### Step A: the fresh backup, its restore test and the encrypted copy

On the L8 day, after anything that wrote since 007. Report 33, section 7, steps 3 to 6, with the `TOOLS` above.
Steps 1 and 2 are done: the folder exists, and `FP` is set.

```bash
OUT="$BACKUPS/$(date +%Y%m%d-%H%M%S)"
```

```bash
echo "$OUT"
```

The folder's name is now on screen. If the window ever closes, `OUT=` followed by that path sets it again.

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
  - or the copy in the 007-day backup:

    ```bash
    cp -p "$BACKUPS/20261125-153145/files/candidate-originals/"* "$OUT/files/candidate-originals/"
    ```

  Either way, the restore test compares the file with the SHA-256 and the size the database records for the
  document, and the count with the stored-object records. A wrong or outdated file fails it, and 008 needs it
  passed.
- **Then count the files**, before the restore test:

  ```bash
  find "$OUT/files/candidate-originals" -type f -not -name .DS_Store | wc -l
  ```

  Expected: `1`. Anything else: fix the folder first.
- **Then the restore test**, offline. It checks the stored file too:

  ```bash
  PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_backup.py" restore-test --repo-root "$REPO" --backup "$OUT" --pg-bin "$PGBIN"
  ```

  Expected: "## summary: 12 passed, 0 failed — record: live-backup-restore_<time>.json", exit 0. Put that record's
  name into `BR`; the preflight and the execution take it as `--backup-record`:

  ```bash
  BR=
  ```

  After `BR=`, type the record's name exactly as printed, for example `live-backup-restore_20261126T013000Z.json`.
- **Then the encrypted copy. It is a condition before step D.**
  - **Option A:** report 33, step 7, with an external drive, as in report 37, step A.
  - **Option C, approved (report 33, section 16):** a new encrypted image for this backup, in
    Google Drive. L7's image stays as it is. Its lines, as in section 16:
    1. Check `OUT` first. Every line below depends on it: with `OUT` empty, as in a new window, `hdiutil create`
       would quietly make `ip-backups-.dmg`, and the copy lines would get empty paths.

       ```bash
       echo "$OUT"
       ```

       Expected: `/Users/Shared/InternPilot-backups/` followed by the backup folder's name, as step A printed it. If
       the line is empty, type `OUT=` followed by that path first.

    2. Create the new image. macOS asks for its passphrase twice; the deprecation warning is expected.

       ```bash
       hdiutil create -size 64m -fs APFS -encryption AES-256 -volname "IPB-$(basename "$OUT")" "/Users/Shared/InternPilot-backups/ip-backups-$(basename "$OUT").dmg"
       ```

    3. Copy the backup into it, and check the copy:

       ```bash
       hdiutil attach "/Users/Shared/InternPilot-backups/ip-backups-$(basename "$OUT").dmg"
       ```

       ```bash
       ditto "$OUT" "/Volumes/IPB-$(basename "$OUT")/$(basename "$OUT")"
       ```

       ```bash
       diff -rq "$OUT" "/Volumes/IPB-$(basename "$OUT")/$(basename "$OUT")" && echo "the copy is identical"
       ```

       ```bash
       hdiutil detach "/Volumes/IPB-$(basename "$OUT")"
       ```

    4. In the browser, at drive.google.com, signed in as you: upload
       `/Users/Shared/InternPilot-backups/ip-backups-<the backup folder's name>.dmg`, with sharing Restricted. Then
       download it again, into Downloads.
    5. The P4.4 session checks, without opening either image: `hdiutil isencrypted` on the local image, and the
       SHA-256 of the local image and of the downloaded copy, which must be equal.
    6. Open the downloaded copy read-only, and check it. **Paste everything from the attach line to "ejected"** into
       the message box:

       ```bash
       hdiutil attach -readonly "$HOME/Downloads/ip-backups-$(basename "$OUT").dmg"
       ```

       ```bash
       ls "/Volumes/IPB-$(basename "$OUT")"
       ```

       ```bash
       diff -rq "$OUT" "/Volumes/IPB-$(basename "$OUT")/$(basename "$OUT")" && echo "the copy is identical"
       ```

       ```bash
       shasum -a 256 "/Volumes/IPB-$(basename "$OUT")/$(basename "$OUT")/database.dump"
       ```

       ```bash
       hdiutil detach "/Volumes/IPB-$(basename "$OUT")"
       ```

       Expected: `ls` shows the backup folder's name; "the copy is identical"; the dump's SHA-256, which the P4.4
       session compares with its record; then "ejected". If the browser saved the download under another name,
       for example with " (1)", use that name in the attach line.
    7. Afterwards the downloaded copy can go to the Trash: it sits inside the home folder's git work tree.
  - The P4.4 session reads the paste, with its own checks for option C, before step D's go-ahead.
- **Stop** on anything else (report 33, section 8).

### Step B: the preflight (read-only)

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase preflight-008 --reference live-validate-007_20261125T083745Z.json --backup-record "$BR"
```

- **What it is:** a session the server keeps read-only. It starts no CLI.
- **What it checks:**
  - the state 007 left, as the reference recorded it, digest for digest. That includes everything outside public,
    the roles and the storage triggers;
  - the history: exactly 001 to 006, 009 and 007, so 008 is next, with the statements the reference recorded;
  - none of 008's objects exists yet, and what 008 relies on is there: the connecting role may set the buckets'
    limits, row-level security is on for `storage.objects`, the signed-in role may read the documents the policy
    reads, and the functions the policy and the new function use exist;
  - quiet: no queued or leased work item, no worker database session, no live source enabled;
  - the probes as each API role, against 009's and 007's matrix;
  - the backup: taken that day, its restore test passed and checked the stored file, and it holds exactly the data
    there is now.
- **What it writes,** in `private/internpilot2/live_evidence/`: `live-preflight-008_<time>.json`, the plan
  `live-plan-008_<time>.json` and the state `live-state_before-008_<time>.json`.
- **Expected: 33 checks**, all passing, exit 0.
- **Stop if** a check fails.
- **If it stops at "nothing changed in structure since the reference"**, Supabase may have updated its own schemas
  (auth, storage) since L7. That matters most here, since 008 works in storage. Stop and tell us. A passing
  inventory is also accepted as the reference for 008, but the model never ran that path after 007, so it would need
  its own look first.

### Step C: the dry run (read-only)

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase migrate-008 --reference live-validate-007_20261125T083745Z.json
```

- **What it checks:** step B's checks without the backup, then the pinned CLI. The CLI must list **exactly 008 as
  pending**: `20261123070000_008_upload_verification.sql`.
- **What it writes:** `live-migrate-008_<time>.json`, and again the plan and the state before 008.
- **Expected: 36 checks**, all passing, exit 0.
- **Stop if** a check fails, or anything other than exactly 008 is pending.

### Step D: the execution

**Only after** the encrypted copy's output is pasted and read (step A).

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase migrate-008 --reference live-validate-007_20261125T083745Z.json --backup-record "$BR" --execute-008
```

1. **First, every check of step C again,** plus the four backup checks.
2. **Then it asks for the phrase:** "Every check above passed. This run now WRITES to the live project zvgc…. Type
   the owner's instruction exactly (EXECUTE 008 ON LIVE) to continue, anything else to stop". Type exactly:
   `EXECUTE 008 ON LIVE`.
3. **Then it repeats the checks immediately before the push:**
   - no other session's writing transaction open for more than a second;
   - no other session holding or awaiting a lock on a table in public or on the storage tables. 008 creates a policy
     on `storage.objects` and sets the limits in `storage.buckets`, so the push needs locks there: nothing may use
     Storage;
   - no busy session of the same role (the dashboard's SQL editor counts).
4. **Then it files an intent record and pushes 008** through the pinned CLI, in one transaction. Its own session
   stays read-only. A statement that waits more than 30 s for a lock is cancelled: nothing is committed, and the
   tool stops.
5. **Then the post-checks:**
   - the history 001 to 006, 009, 007 and 008, with 008's statements equal to the pin (`26b4ad807e05f7f4…`);
   - nothing outside 008 changed: the inventory without 008's objects equals the one before, grants included; what
     008 added equals the rehearsed rows: one function, its three grant rows, one policy;
   - the function as reviewed: its search path, its body, EXECUTE for the browser role only. The policy as
     reviewed: DELETE, the browser role only; the owner's folder, two buckets, pending or failed documents only;
   - the three private buckets with the reviewed limits (10,485,760 bytes; PDF and DOCX; PNG and JPEG for
     receipts);
   - the grants on everything that existed exactly as before; the matrix exactly 009's, 007's and 008's; every
     default-privilege entry unchanged; only the reviewed exposure; the grant model still `009`;
   - the whole-database comparison: the only changes are one more function in public and one more policy, on
     `storage.objects`. Outside public, that policy is the only change; no existing object changed its owner; the
     storage triggers and the roles are unchanged;
   - the existing records, Auth users and stored-object records exactly as before the push;
   - the probes as each API role, against 009's, 007's and 008's matrix.

**Expected: 98 checks**, all passing, then "## summary: 98 passed, 0 failed". Exit 0. The 98 is derived (section 7).
If every check passes and the total differs, tell us before anything else: the tool's own checks decide the
outcome, so only the prediction would be wrong.

| Exit | What it means | What then |
|---|---|---|
| 0 | 008 is committed and every post-check passed | Step E |
| 1 | A check failed. Before the push nothing changed: for example a mistyped phrase, a backup that no longer holds the data there is now, a file stored after the backup, a restore test that did not check the stored file, a lock or a busy session. A lock wait cancelled during the push ends in "STOP: preserve this evidence" with nothing committed. After a commit, the record says which post-check failed | Keep the output; tell me. Nothing is retried |
| 2 | Refused: nothing was written. Before connecting: a variable, a missing option (for example `--backup-record`), the target. Or after connecting, before any write: another server, a staging marker, a fingerprint that differs | Read the message and tell me. Nothing changed on the live project |
| 3 | **STOP**: the push may or may not have committed | **Do not run it again.** Validate (section 4, item 1) |

**Do not press Ctrl-C** during the silent phases.

### Step E: the validation (read-only)

```bash
VR=
```

After `VR=`, type the name of step D's record, `live-migrate-008_<time>.json`, as printed after "evidence:". Then:

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase validate-008 --reference "$VR"
```

**Expected: 38 checks**, exit 0. It repeats the post-checks from step D's record and records the state, the
reference for whatever follows. After it, the worker and the web app may run again.

**No look at the web app:** plan 31's L8 has none. The new function is not called by the app in use, and the
buckets' limits are the app's own rules.

## 4. Acceptance and recovery

**008's gate closes** when all of these hold:
- step A: the encrypted copy's output pasted and read: option C's lines from the attach line to "ejected", with the
  P4.4 session's own checks of the two images; or option A's two lines;
- step D: every check passing (98 predicted), exit 0;
- step E: 38 of 38.

Then I write the gate's report from the P4.4 session's facts. L9, the close-out, is not prepared before that.

**Recovery, by case:**
1. **Exit 3, or any unknown outcome.**
   - Run step E with `VR` set to step D's record, or to its intent record, `live-intent-migrate-008_<time>.json`.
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
   PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase revert-008 --reference "$VR" --revert-version "$RV"
   ```

   Expected: 26 checks (the model's 18, plus seven, plus the CLI's second line), with exactly the revert pending.

   **The revert's execution needs a backup that holds exactly the data there is at that moment, taken that day.**
   008 changes no table row that the backup check reads; the bucket rows are not among them. So step A's backup
   still holds the data, as long as nothing wrote since and it is still that day. Otherwise step A comes first
   again, and `BR` names its new record.

   Then, on its own go-ahead, the same line with `--execute-revert-008 --backup-record "$BR"` added. Type
   `EXECUTE REVERT 008 ON LIVE` at its prompt.
   - It removes the function and the policy and takes the limits off the buckets. On the model, the picture after
     the revert equals the one before 008: "differs in: nothing".
   - Expected: 47 checks (derived, section 7: the model's 39, plus seven, plus the CLI's second line).
   - If the revert's outcome is unknown (exit 3), the same `revert-008` line without `--execute-revert-008`, a
     read-only dry run, finds out whether it was committed. The model rehearsed exactly that.
4. **The backup is the last resort,** for damage the revert cannot repair. A restore into the live project would
   overwrite everything written after the dump, and needs its own plan and approval (report 33, section 9).

## 5. Not covered, and not approved

- **Nothing here is approved to run.** Option C itself is approved (report 33, section 16); every hosted step still
  needs its own go-ahead.
- **Not covered:**
  - L9, the close-out: the release record's wording for 009, 007 and 008, changed at once together with the P4.4
    test that pins it, which the P4.4 session decides after L8; the operations notes; the completion report;
  - any GitHub push, deployment or automation, and any change to the project's settings, for example sign-ups.
- **The full live ref** never goes into a tracked file.
- **What I checked offline for this package:**
  - the expected counts, from the record of the model's run on `598de23` (113 of 113), two of them derived
    (section 7), and which steps add a line of the CLI's check, from the code;
  - what 008 adds and checks, from the code, the proposal and the release record: one function, its three grant
    rows, one policy, the three buckets' limits; the pin `26b4ad807e05f7f4…`;
  - that the app in use at `5e93a44` does not call the function, and that its upload rules equal the limits;
  - the command lines, taken from this report, in zsh with made-up values, from the export (section 6).

## 6. The offline check of these lines

From the export of `598de23`, in `zsh -f`, in a made-up repository with made-up values: the ref, the fingerprint,
the record names, a 007-day backup folder. Nothing hosted was contacted. The export stayed byte-identical, with no
cache written.

| Pass | What ran | Result |
|---|---|---|
| 1, every block as written, in order (28) | the variables, the fingerprint line, the backup lines, the file lines, option C's lines, the five `live_rollout` lines | the fingerprint `1a11b3c6f4a0e803`; the file count `1`; option C's names expand to absolute paths from the backup folder (for example `ip-backups-20261125-170823.dmg`, volume `IPB-20261125-170823`); "the copy is identical" twice; `ls` shows the folder's name; `shasum` ran. `dump`, `restore-test` and the five `live_rollout` lines refused without a terminal (exit 2), reading nothing. The `hdiutil` lines were not run |
| 2, the options of the six `live_rollout` lines | the tool's own parser and its own check before connecting, called directly | all six accepted: the preflight, the dry run, the execution, the validation, the revert's dry run and its execution |
| Controls | the execution without `--backup-record`; the revert's execution without it; the preflight with `--app-checkout`; the dry run with `--rollback-sha256` | each refused, with the tool's own message |
| Option C's lines | report 39 against report 33, section 16 | the same 10 blocks, byte for byte, in the same order |

**Not covered here:** anything after connecting, and the `hdiutil` lines. As for reports 35 and 37, the P4.4
session's review can run the `live_rollout` lines in a real pseudo-terminal under its offline guard.

## 7. The two derived counts

The model cut its 008 execution and its revert off on purpose, right after their commits, to rehearse an unknown
outcome. So it holds no count for either run completed. Both are derived from its other counts, by a method that
reproduces every count it can be tested on.

**The execution.** A completed run is the checks before the push, then the push, then the post-checks:
- **The checks before the push.** The runs where a lock cancels the push show them: their total, minus the failed
  push, minus the two checks that follow a failed push.
  - 009: 88 − 1 − 2 = 85. The model's run cut off as 009's push starts shows the same 85 passed.
  - 007: 54 − 1 − 2 = 51.
  - 008: 64 − 1 − 2 = 61. The model's run cut off right after 008's commit shows the same 61 passed.
- **The post-checks.** The validation's count without its own six checks, plus the data checks that only an
  execution makes, plus the second dry run. The data checks are 1 for 009 and 008, and 2 for 007 (its reference
  rows).
- **Tested where the model measured:**
  - 009: 85 + 1 + (23 − 6 + 1 + 1) = 105. Measured: 105;
  - 007: 51 + 1 + (56 − 6 + 2 + 1) = 105. Measured: 105.
- **For 008:** 61 + 1 + (31 − 6 + 1 + 1) = **89**.

**The revert.** The model's revert dry runs differ only by each gate's own check: 009's rollback checksum, 007's
reference rows, none for 008. So they count 19, 19 and 18. A completed revert adds 22 checks to its dry run's,
less "the dry run changed nothing", and 007 adds its export.
- Tested where the model measured: 009, 18 + 22 = 40; 007, 18 + 22 + 1 = 41. Measured: 40 and 41.
- **For 008:** 17 + 22 = **39**. The model's revert of 008, cut off right after its commit, shows the 31 checks
  before the push. The 8 that follow make 39: the push, the second dry run, the history, the structure, the data,
  and the three probes.

**What this leaves:** two counts derived, not measured. A run whose checks all pass is correct by the tool's own
checks, whatever its total. A different total would mean a wrong prediction, not a wrong push.

## 8. The P4.4 session's review (25 Nov 2026)

**The verdict** on this report and report 33's section 16 at `fa471af`, relayed: "correct as written, apart from one
small fix to make before the owner can use option C." The fix is made (below).

**What the reviewer checked**, by its own account, all offline:
- **The six `live_rollout` lines:** the preflight, the dry run, the execution, the validation, the revert's dry run,
  and the revert's execution built as section 4 says. Each ran in a real pseudo-terminal (`zsh -f`), in a made-up
  repository with made-up values, under its offline guard. Each passed the seven checks before connecting and was
  stopped by the guard at the connection.
- **The reference:** the tool's own `load_reference` accepts `live-validate-007_20261125T083745Z.json` for gate 008
  with the bound fingerprint. Both controls were refused: another fingerprint, and 009's validation.
- **The counts,** against its own model run on `598de23` (its kept evidence) and the code:
  - the preflight 26, the dry run 28, the revert's dry run 18;
  - the validation 31: six checks of its own, plus 25 from the post-checks;
  - the lock-cancel run of 008 has 64 checks with the push failed, which leaves 61 before the push; the cut-off run
    shows 61 passed;
  - the post-checks are shared. The execution adds only the strict data check, the push and the second dry run;
    008 has no reference-row check like 007's. So 61 + 1 + 1 + 26 = 89, and 98 on the live project;
  - the revert: the completed revert of 009 has 8 checks from the push on, and the cut-off revert of 008 shows 31
    before the push. That gives 39, and 47 on the live project.
  - All six live counts agree with section 1.
- **What 008 does:**
  - the proposal's SHA-256 equals the release pin (`6e65e2a4…`); the statements pin is `26b4ad80…`;
  - the function is executable by the browser role only;
  - the delete policy is for the browser role, on two buckets, for pending or failed documents only;
  - the limits are 10,485,760 bytes, PDF and DOCX, plus PNG and JPEG for receipts;
  - the app at `5e93a44` never calls the function, and its upload rules equal the limits;
  - the data record reads the rows in public, `auth.users` and `storage.objects`, not `storage.buckets`. So
    section 4's point about step A's backup holds.
- **Option C:** report 39's blocks are byte-identical to report 33's section 16. With `OUT` set, they expand to the
  right absolute paths (checked with the commands stubbed out).

**The fix.** Every line of option C depends on `OUT`. With `OUT` unset, as in a new window, which is how the owner
ran L7's copy, `hdiutil create` quietly makes `ip-backups-.dmg` with the volume `IPB-`, and the copy and compare
lines get empty paths.
- **Now option C's first step,** in both reports, is the check step A has: `echo "$OUT"`, with what to expect, and
  `OUT=` followed by the path if the line is empty.
- **Checked:** the 11 blocks of option C are byte-identical in both reports, the check first. With `OUT` unset the
  check prints an empty line, and the create line would expand to `ip-backups-.dmg`; with `OUT` set, to
  `ip-backups-<the folder>.dmg` with the volume `IPB-<the folder>`.

**A disclosure by the reviewer:** at 17:14, its script's own import wrote two `.pyc` files into the export. It
removed them at once and found the export byte-identical to `598de23` again, twice. I checked it once more for this
revision: byte-identical, 503 files, no cache.

**Nothing else changed.** Outside option C, every block of this report is the same as at `fa471af`.

## 9. Option C approved (25 Nov 2026)

- **The owner's words,** at about 17:25, relayed by the P4.4 session: "Approve option C". They answered its question
  "Do you approve the Google Drive encrypted copy (option C) for L8?", asked after it had checked the fix of section 8
  (`d5abcf5`: correct; the 11 blocks byte-identical in both reports; the export byte-identical).
- **What it means for step A:** the encrypted copy may be made by option C, report 33's section 16, whose lines this
  report carries. Option A stays available.
- **What it does not mean:** no step is approved to run. The L8 day is not chosen yet, and each hosted step needs its
  own go-ahead on that day.
- **No command block changed** with this record.

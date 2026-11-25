# 35 · P4.5 gate L6: migration 009 on the live project — the owner's command package (prepared; not run)

25 Nov 2026 · local branch `p44/gate-d-tooling` · code `598de23`.
- **Prepared** at the owner's approval, after the P4.4 session's verdict "READY FOR L6, for preparation" on the probe
  fix. The owner's words, relayed: "If no blocking findings remain, I approve preparing the L6 command package."
- **Preparation only. Nothing here has run.** Each hosted step below needs its own go-ahead: the fresh backup, the
  dry run, the execution with its phrase, the validation, the look at the web app.
- **The P4.4 session reviews this package** before it reaches the owner.
- **It reuses the validated tools:** no new functionality, and no new rehearsal.

## 1. In short

| | |
|---|---|
| What 009 does | Privileges only. Grants on the live project go from **597 to 86**: 511 revoked, 0 granted, 86 unchanged. The three default-privilege entries of `postgres` in `public` lose the API roles. Only the reviewed exposure stays (`anon` may run `is_owner()`). No row, Auth user or stored file changes |
| What changes for you | The browser role loses its direct writes, apart from nine column grants, and its reads of seven tables that only owner functions write (plan 31, section 8.1). The web app in use stays inside what 009 allows (section 3, step B) |
| The code | One export for every step: `build/p44-gate-d-tooling/build/p45-live-tools/598de23`, byte-identical (report 32, section 18) |
| The order, on one day | A, the fresh backup and its restore test; B, 009's read-only dry run; C, the rollback's checksum; D, the execution; E, the validation; F, your look at the web app |
| Undo | `revert-009`: the rollback generated from your project's own grants, SHA-256 `cad47371c6e9aee6…`, rehearsed on the model (report 34, section 6) |

**The day.** All six steps belong to the same calendar day. Between step A and step D:
- the worker does not run, and the web app is not used;
- nothing changes the data.

The execution checks that the backup holds exactly the data there is at the push. If anything wrote in between, it
refuses, and the answer is a new backup (step A again), never an override.

**Please paste each step's summary lines** into the conversation when it ends: tab c1 has shown only a prompt
whenever it was read. The files in the evidence folder remain the evidence.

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

## 3. The steps

### Step A: the fresh backup and its restore test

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

  Download the one file in the dashboard (Storage, bucket `candidate-originals`) and **move** it into that folder.
- **Then the restore test**, offline:

  ```bash
  PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_backup.py" restore-test --repo-root "$REPO" --backup "$OUT" --pg-bin "$PGBIN"
  ```

  Expected: "## summary: 12 passed, 0 failed — record: live-backup-restore_<time>.json", exit 0. Put that record's
  name into `BR`; the execution takes it as `--backup-record`:

  ```bash
  BR=
  ```

  After `BR=`, type the record's name exactly as printed, for example `live-backup-restore_20261126T013000Z.json`.
- **Then the encrypted copy:** report 33, step 7, with your external drive. **Please paste the output of its
  `diff -r` and `shasum` lines**, and the same for the practice backup's copy, which was never traced.
- **Stop** on anything else (report 33, section 8).

### Step B: 009's dry run (read-only)

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase migrate-009 --reference live-inventory_20261125T020546Z.json --app-checkout "$REPO"
```

- **What it is:** a session the server keeps read-only.
- **What it checks:**
  - the state L3 recorded (`--reference`), digest for digest;
  - the web app in use, read from git at your main checkout's commit, against the 009 matrix (11 checks; offline
    today, `p3/eligibility-scoring` at `5e93a44` passed 11 of 11);
  - the probes as each API role, against the picture before 009;
  - the pinned CLI, which must list **exactly 009 as pending**.
- **What it writes,** in `private/internpilot2/live_evidence/`:
  - `live-migrate-009_<time>.json`, the dry run's record;
  - `live-plan-009_<time>.json`, the plan;
  - `live-state_before-009_<time>.json`, the state it found;
  - `live-app-check_<time>.json`, the web app check;
  - `live-rollback-009_<first 16 of its SHA-256>.sql`, the rollback generated from your project's grants as they are
    now.
- **Expected: 47 checks**, all passing: the model's 40, plus the seven before connecting. Exit 0. The plan: 597
  grants to 86, 511 revoked, 0 granted. The rollback line names `live-rollback-009_cad47371c6e9aee6.sql`.
- **Stop if** a check fails, or the rollback's name is anything other than `…cad47371c6e9aee6.sql`. A different
  SHA-256 means your project's grants changed since L3. Then nothing goes further until that is explained.

### Step C: the rollback's checksum

Only if step B named `live-rollback-009_cad47371c6e9aee6.sql`:

```bash
RB=$(shasum -a 256 "$REPO/private/internpilot2/live_evidence/live-rollback-009_cad47371c6e9aee6.sql" | cut -d' ' -f1)
```

```bash
echo "$RB"
```

Expected exactly: `cad47371c6e9aee633f08e49436c4952ddae98352f5cc3089ac98d144ae39640`, the value L4 computed from
L3's records and found on the model (report 34, section 6). If the file is missing, or the value differs: stop. The
execution generates the rollback again and refuses unless it gives this same file.

### Step D: the execution

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase migrate-009 --reference live-inventory_20261125T020546Z.json --app-checkout "$REPO" --execute-009 --rollback-sha256 "$RB" --backup-record "$BR"
```

1. **First, every check of step B again,** plus the backup checks: taken today; its restore test passed; it holds
   exactly the data there is now.
2. **Then it asks for the phrase:** "Every check above passed. This run now WRITES to the live project zvgc…. Type
   the owner's instruction exactly (EXECUTE 009 ON LIVE) to continue, anything else to stop". Type exactly:
   `EXECUTE 009 ON LIVE`.
3. **Then it repeats the checks immediately before the push:**
   - no other session's writing transaction older than a second;
   - no lock on the tables;
   - no busy session of the same role (the dashboard's SQL editor counts).
4. **Then it files an intent record and pushes 009** through the pinned CLI, in one transaction. Its own session
   stays read-only. A statement that waits more than 30 s for a lock is cancelled.
5. **Then the post-checks:**
   - the history 001 to 006 and 009, with 009's statements equal to the pin;
   - the 009 matrix as each role;
   - only the reviewed exposure;
   - the defaults of `postgres` in `public` naming no API role;
   - nothing outside `public` changed, and the data unchanged.

**Expected: 112 checks**, all passing (the model's 105, plus the seven before connecting), then "## summary: 112
passed, 0 failed". Exit 0.

| Exit | What it means | What then |
|---|---|---|
| 0 | 009 is committed and every post-check passed | Step E |
| 1 | A check failed. Before the push nothing changed: for example a mistyped phrase, a backup that no longer holds the data there is now, or a busy session. After a commit, the record says which post-check failed | Keep the output; tell me. Nothing is retried |
| 2 | Refused before reading anything: a variable, a missing option (for example `--backup-record`), the target or the fingerprint | Read the message; nothing was read or written |
| 3 | **STOP**: the push may or may not have committed | **Do not run it again.** Validate (section 4, item 1) |

**Do not press Ctrl-C** during the silent phases: the probes take minutes over the pooler. They now print a line per
role and kind of object.

### Step E: the validation (read-only)

```bash
VR=
```

After `VR=`, type the name of step D's record, `live-migrate-009_<time>.json`, as printed after "evidence:". Then:

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase validate-009 --reference "$VR"
```

**Expected: 30 checks** (the model's 23, plus the seven before connecting), exit 0. It repeats the post-checks
from step D's record and records the state.

### Step F: your look at the web app (plan 31, section 8.1)

- **Start the app** as usual from your main checkout (`p3/eligibility-scoring`). First open it signed out, then sign
  in, and open each page:
  - sign-in, start, dashboard;
  - activity, history and one entry;
  - jobs and one job;
  - pipeline, profile and its review, review;
  - settings and its sources.
- **Edit nothing and create no row.** The probes as the signed-in role already cover the writes.
- **What counts:** each page shows your data as before, with no error.
- **The trace:** the dev server's request lines for the pages, and its record of the compiled pages
  (`apps/web/.next/dev/server/app-paths-manifest.json`). I read them only on your go-ahead for that step. If the
  record differs on this app's Next.js version, the request lines alone are the trace.
- **009 grants nothing new,** and PostgreSQL checks privileges at every query, so its revocations take effect at
  once. Report 18's note on reloading the Data API's schema concerns new grants.
- **If a page fails:** stop and keep the trace. You decide between a small forward fix and the revert (section 4).

## 4. Acceptance and recovery

**009's gate closes** when all of these hold:
- step D: 112 of 112, exit 0;
- step E: 30 of 30;
- step F: every page shows your data with no error, with its trace.

Then I read the records and write the gate's report. L7 (007) is not prepared before that.

**Recovery, by case:**
1. **Exit 3, or any unknown outcome.**
   - Run step E with `VR` set to step D's record, or to its intent record, `live-intent-migrate-009_<time>.json`.
   - It finds out from the history: committed or not.
   - While another session of the role is busy it says "not settled yet". Run it again once that session has
     ended.
2. **A failed check before the push** (exit 1, nothing pushed): nothing changed. The cause is fixed first, then a
   new dry run.
3. **Committed, but a post-check failed or a page fails:** the revert, rolling forward, first as a dry run:

   ```bash
   RV=$(date -u +%Y%m%d%H%M%S)
   ```

   ```bash
   PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_rollout.py" --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --phase revert-009 --reference "$VR" --revert-version "$RV" --rollback-sha256 "$RB"
   ```

   Expected: 26 checks (the model's 19, plus seven), with exactly the revert pending. Then, on its own go-ahead,
   the same line with `--execute-revert-009 --backup-record "$BR"` added. Type `EXECUTE REVERT 009 ON LIVE` at
   its prompt. Expected: 47 checks (the model's 40, plus seven). It restores exactly the grants and defaults
   recorded before 009. On the model the picture came back with "differs in: nothing".
4. **The backup is the last resort,** for damage the revert cannot repair. A restore into the live project would
   overwrite everything written after the dump, and needs its own plan and approval (report 33, section 9).

## 5. Not covered, and not approved

- **Nothing here is approved to run.** Each hosted step needs its own go-ahead.
- **Not covered:** 007 and 008 (L7, L8), any GitHub push, deployment or automation, and any change to the project's
  settings, for example sign-ups.
- **The full live ref** never goes into a tracked file.
- **What I checked offline for this package:**
  - the expected counts from the model on `598de23` (report 32, section 18.3);
  - the web app check on your main checkout's commit: 11 of 11;
  - the command lines, taken from this report, in zsh with made-up values, from the export: each parses and refuses
    without a terminal.

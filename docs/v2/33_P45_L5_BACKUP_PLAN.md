# 33 · P4.5 gate L5 (the owner's "L4"): the production backup and its restore test — plan for approval

25 Nov 2026 · local branch `p44/gate-d-tooling`.
- **Checked by the P4.4 session on 25 Nov: correct and complete** (section 13).
- **Approved by the owner with option A**, including the practice run (section 14).
- **The practice run ran on 25 Nov and passed**: the dump 19 of 19, the restore test 12 of 12. The encrypted copy was
  reported, not yet verified (section 15).
- **The real backup, on the day of the 009 push, has not run.** It needs its own go-ahead. This report approves no
  migration, deployment, GitHub push or automation.

**Naming.** The owner asked for "the L4 production backup and restore verification plan". In plan 31 the backup is
gate **L5**. **L4** there is the offline model and rehearsal built from the L3 inventory, which the owner has not
approved and which has not started. This report keeps plan 31's names and writes "L5 (your L4)" where it matters.

## 1. In short

- **What you get.** A complete copy of the four database schemas that hold the application, its Auth user, its
  migration history and its stored-file records, plus your own copy of the one stored file. It is proven by
  restoring it into a throwaway database on this Mac and comparing everything, and it is kept in two places you
  choose.
- **When the backup that counts is taken: on the day of the 009 push**, after the last data change and right
  before 009's dry run. The 009 execution refuses unless that day's backup holds exactly the data there is at the
  push (report 32, section 4, line 5).
- **Recommended first: one practice run** (dump and restore test), on its own go-ahead. Three things are unknown
  until a real dump is made:
  - whether the pooler lets `pg_dump` share the tool's snapshot;
  - whether Supabase's real `auth` and `storage` schemas restore on this Mac;
  - how long it all takes.

  The practice run finds out while nothing is at stake.
- **What you decide:**
  1. this plan;
  2. where the copies are kept (plan 31, item 7; section 6);
  3. the go-ahead for the practice run;
  4. later, the go-ahead for the real backup on the day of 009.
- **The code** is the export of `79aeb9d`, the same as for L2 and L3, byte-identical. Nothing needs changing.

## 2. Scope and completeness

| Part | In the backup? | How it is proven |
|---|---|---|
| The schemas `public`, `supabase_migrations`, `auth`, `storage` | Yes: `pg_dump` 17, custom format; data, structure, grants, default privileges, policies | The record taken at the dump's instant, and the restore test (section 5) |
| The application's tables (`jobs` 2619 rows, `audit_events` 65, and the rest as L3 counted them) | Yes | Every row count and a digest per table, compared after the restore |
| The migration history, 001 to 006, with its statement digests | Yes | Compared after the restore |
| The Auth user (1) | Yes | Compared after the restore |
| The stored-object record (1) and the bucket rows | Yes | Compared after the restore |
| **The stored file itself** (1 file, 4648 bytes, bucket `candidate-originals`) | **No database dump holds stored files.** You download it into the backup folder (step 5) | The restore test: the count per bucket, and the file's SHA-256 and size against its record |
| Supabase's other schemas (extensions, realtime, vault and the like) | No: the rollout touches none of them | — |
| The project's settings (new sign-ups ON, API keys, the Data API settings) | No: they are in no database backup | You note them yourself, without any key (plan 31, section 3) |

- **Nothing needs leaving out.** L3 found 37 tables in `auth` and `storage`, all readable by `postgres`, and none
  where row-level security would stop `pg_dump`.
- **One thing to watch:** `storage.buckets_vectors` and `storage.vector_indexes`, which Supabase's own dump leaves
  out (report 32, section 14.2). They are dumped here unless the practice run shows a reason not to (section 8).

## 3. Consistency

- **One instant.** The tool opens one REPEATABLE READ, READ ONLY transaction. In it, it:
  - proves where it is;
  - checks that every table can be read;
  - records what the database holds (counts and digests);
  - exports the transaction's snapshot.

  `pg_dump` is given that snapshot, so the dump and the record describe the same instant.
- **Through the Session pooler this was never tried.** If the server refuses to share the snapshot, `pg_dump`
  fails, and that folder is not a backup. The fallback is `--no-shared-snapshot`:
  - in a new folder, and only with the system quiet;
  - the record is then read moments before the dump;
  - any difference between them shows in the restore test, which then fails.
- **Quiet.** No worker runs, and you don't use the web app while the backup is taken. L3 found 0 queued work
  items, 0 worker sessions and 0 live sources.
- **After the backup.** If anything writes between the backup and the push, the 009 execution refuses ("holds
  exactly the data there is now"). The answer is a new backup, never an override.

## 4. Who does what

| Step | Who | Contacts |
|---|---|---|
| The dump | You, in your Terminal | The live database, read-only, through the Session pooler |
| Your copy of the stored file | You, in the dashboard | The dashboard, signed in as you |
| The restore test | You, in your Terminal | Nothing: offline, on this Mac |
| The independent copy | You | Your own disk image or drive |
| Reading the records afterwards | Me (the counts and digests in `private/internpilot2/live_evidence/`) | Nothing |

I never read the backup itself, copy it, or upload it. It holds your real data and never enters git.

## 5. The restore test: the data integrity check

Offline, on this Mac. It runs a throwaway PostgreSQL 17 database that listens on no network address, in a private
temporary folder that is removed at the end. It restores the dump into it and compares with the record of the
dump's instant:
- the table list, every row count and record digest, the Auth users, the stored-object records;
- the migration history;
- the structure: the schema inventory, every grant of every role, the default privileges, the bucket rows, the
  owners and the policies;
- your copy of the stored files: as many files per bucket as records, and the document's file with exactly its
  recorded SHA-256 and size.

It prints counts only. One refused statement is expected and accounted for: the dump's own `CREATE SCHEMA public`.

**The known risk** is that it has only ever restored the rehearsal's stand-ins for `auth` and `storage`, never
Supabase's real ones (report 32, section 8). A real object there may need an extension this Mac does not have, or
the two vector tables may not restore. The practice run shows it, and section 8 says what follows.

## 6. Where the copies are kept (plan 31, item 7: your decision)

The backup holds your real data: the job data, your profile and evidence records, the Auth user and the stored
document's record. It goes nowhere else: not into git, not to a cloud service, not by email.

- **The working copy.** `/Users/Shared/InternPilot-backups/<date and time>/`.
  - It is outside every git repository, on the same FileVault-encrypted data volume as your home folder.
  - The parent folder is yours, readable by you only (0700). The tool makes each run's folder 0700 and its files
    0600.
  - This report first named `~/InternPilot-backups`. Your home folder is itself a git work tree, so the tool refused
    that folder, correctly: it never writes a backup where git could pick it up (section 14).
- **The independent copy, on a separate drive.** Choose one:
  - **A (recommended):** an encrypted disk image (APFS, AES-256) on an external drive. Its password is typed at
    macOS's own prompt and kept in your password manager.
  - **B:** an external drive formatted as "APFS (Encrypted)" in Disk Utility.
  - Not recommended: an unencrypted drive, a cloud folder, email.
  - **C, approved on 25 Nov 2026:** an encrypted disk image in Google Drive (section 16). It is the one exception
    to "not to a cloud service" above.
- **Checked after copying:** the copy must be identical to the working copy (step 7). The dump's SHA-256 must equal
  the one in its record.
- **How long to keep them:** at least until 008 is applied and verified (plan 31, L9). Deleting them later is your
  decision; it cannot be undone.

## 7. The owner's steps, with exact commands

The same steps serve twice: for **the practice run** (now, after its go-ahead) and for **the real backup** (on the
day of 009, right before 009's dry run, after its go-ahead). Run them in one Terminal window (tab c1). Every live
command refuses anywhere else.

**Don't press Ctrl-C while a step is silent.** A long, silent run is normal over the pooler. A stopped run leaves a
folder that is not a backup, and its record can read as a database error, as L3's first run did (report 32, section
17.4).

Set these first (the block has no comments on purpose: zsh does not treat `#` as a comment at its prompt):

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-gate-d-tooling/build/p45-live-tools/79aeb9d
PY=$REPO/agents/.venv/bin/python
PGBIN=/opt/homebrew/opt/postgresql@17/bin
BACKUPS=/Users/Shared/InternPilot-backups
REF=
```

After `REF=`, type the live project's ref.

**Step 1, once: the folder for backups, and whether this Mac's disk is encrypted.**

**Done on 25 Nov** (section 14). `/Users/Shared/InternPilot-backups` exists, empty, yours, mode 700. The tool's own
folder check accepts a run folder under it. Running the line below again is harmless: on the existing folder it
changes nothing.

```bash
mkdir -p "$BACKUPS" && chmod 700 "$BACKUPS"
```

Writes that folder, readable by you only, if it is missing. Contacts nothing. Prints nothing.

```bash
fdesetup status
```

- Read-only; it changes nothing.
- Expected: "FileVault is On." The working copy then lies on an encrypted disk. It says so on this Mac today.
- If it says FileVault is Off, the working copy is protected by file permissions only. Then you decide, before
  step 4: turn FileVault on (System Settings, Privacy & Security), or keep only the encrypted copy of step 7.

**Step 2: the bound fingerprint, into `FP`** (as in L3). Reads the approval; contacts nothing.

```bash
FP=$("$PY" -c 'import json, sys; print(json.load(open(sys.argv[1]))["server_fingerprint"])' "$REPO/private/internpilot2/live/APPROVED_LIVE_TARGET.json")
```

```bash
echo "${FP:0:16}"
```

Expected: `1a11b3c6f4a0e803`. Anything else: stop.

**Step 3: a new folder name for this run.** The tool creates the folder; it must not exist yet.

```bash
OUT="$BACKUPS/$(date +%Y%m%d-%H%M%S)"
```

```bash
echo "$OUT"
```

**Step 4: the dump.** It only reads the live database.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_backup.py" dump --repo-root "$REPO" --live-env "$REPO/private/internpilot2/live/live.env" --expect-ref "$REF" --expect-server-fingerprint "$FP" --pg-bin "$PGBIN" --out "$OUT"
```

- **Reads:** `live.env`, the approval and the certificate copy, plus the production proof (report 32, section 11).
- **Contacts:** the live database only, through the Session pooler, TLS `verify-full`, as `postgres`. It makes one
  read-only session for the checks and the record, and `pg_dump` makes one more for the data. Nothing is written
  there.
- **Writes:**
  - `$OUT/database.dump` and `$OUT/backup-record.json`, mode 0600, in a folder of mode 0700;
  - in `private/internpilot2/live_evidence/`, `live-backup_<time>.json`: counts, digests, sizes and times; no row
    value, no stored file's name, no password.
- **Expected: 19 checks.** Seven come before connecting: the six of L2 and the bound fingerprint. Then the twelve of
  the rehearsal:
  - one read-only transaction; the endpoint, the database and the fingerprint;
  - `pg_dump` of the server's major version; the four schemas exist;
  - every table and sequence readable; row-level security will not stop the dump;
  - no transaction ID in the tool's session;
  - `pg_dump` exit 0;
  - the dump lists table data for exactly the tables recorded, and every policy and default-privilege entry.

  It ends with "## summary: 19 passed, 0 failed — record: live-backup_<time>.json", then "next: download the stored
  files into files/<bucket>/ inside this folder, then run restore-test". Exit 0.
- **Stop if it ends any other way** (section 8).

**Step 5: your copy of the stored file.** Only after step 4 printed "19 passed, 0 failed".
1. Create its folder:

   ```bash
   mkdir -p "$OUT/files/candidate-originals"
   ```

2. In the dashboard, open Storage, bucket `candidate-originals`, and download its one file.
3. **Move** it into that folder, in Finder or with `mv`. Don't copy it: no second copy of the document should stay
   in Downloads. Its name does not matter; its content and the count do. The `.DS_Store` file that Finder may leave
   there is ignored.

Contacts: the dashboard, signed in as you. Nothing in the project changes.

**Step 6: the restore test.** Offline; nothing is contacted.

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_backup.py" restore-test --repo-root "$REPO" --backup "$OUT" --pg-bin "$PGBIN"
```

- **Reads:** the folder: the dump, its record, your copy of the file.
- **Writes:**
  - in the folder, `restore-test-record.json`, and `restore-test.log` if `pg_restore` printed anything;
  - in `private/internpilot2/live_evidence/`, `live-backup-restore_<time>.json`;
  - a throwaway database in a private temporary folder, stopped and removed at the end.
- **Expected: 12 checks:**
  - the dump is the one recorded (size and SHA-256);
  - `pg_restore` restored every entry (the one expected refusal apart);
  - the same tables; every count and digest, the Auth users and the stored-object records;
  - the history; the structure;
  - the folder of files is there, and the four file checks pass;
  - the throwaway database is removed.

  It ends with "## summary: 12 passed, 0 failed — record: live-backup-restore_<time>.json". Exit 0.
- **The record's name** (`live-backup-restore_<time>.json`) is what 009's execution takes as `--backup-record`, on
  the same day (L6, its own go-ahead).

**Step 7: the independent copy.** Shown for option A. For B, copy straight onto the encrypted drive with the same
`ditto` and `diff` lines.

Once, create the encrypted disk image on the external drive. macOS asks for its new password twice.

```bash
DRIVE=
```

After `DRIVE=`, type the path of your external drive, for example `/Volumes/` followed by its name. Then:

```bash
hdiutil create -size 2g -fs APFS -encryption AES-256 -volname IPBackups "$DRIVE/IPBackups.dmg"
```

It prints "WARNING: 'hdiutil create -size -volname -encryption ...' is deprecated. Please use 'diskutil image create
…' instead." That warning is expected and is not a failure: the image is created.

After each backup:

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

```bash
hdiutil detach /Volumes/IPBackups
```

- **Expected:** "the copy is identical". The SHA-256 begins with the 16 characters the dump printed ("dump: … bytes,
  sha256 …").
- **Writes:** only on your drive. **Contacts:** nothing.
- The P4.4 session ran these lines on this Mac with a 20 MB image, typing the password from standard input instead
  of the prompt (the only two differences). Create, attach, `ditto`, `diff -r` ("the copy is identical"), `shasum` and
  detach all worked, and the test image was removed. The `hdiutil` lines could not run in my own sandbox.

**Afterwards** I read the two records in the evidence folder (counts, digests, pass or fail) and report. L5 counts
as done only with them.

**Checked offline, with made-up values** (taken from this report itself, in zsh, from the export of `79aeb9d`):
- `dump` and `restore-test` parse their options and refuse without a terminal; no folder was created;
- the fingerprint line read 64 characters from a made-up approval file;
- the folder lines gave mode 700; `ditto`, `diff -r` ("the copy is identical") and `shasum` worked on made-up
  folders;
- `hdiutil`: run by the P4.4 session, not by me (above).

## 8. When to stop, and what then

Keep the window's output whenever you stop. Nothing is retried by itself.

| What you see | What it means | What then |
|---|---|---|
| Exit 2, "REFUSED: …" before anything is read | A variable, the folder, the target or the fingerprint is not as required. Nothing was read | Read the message. A new `OUT` if the folder exists. Tell me if it is unclear |
| `dump` exit 1, "STOP: this folder is not a backup" | A check failed; the record names it | Tell me. Do not reuse the folder |
| `pg_dump` failed, its last line about a snapshot | The pooler refused the shared snapshot | Only with the system quiet, and after telling me: a new `OUT` and the same command with `--no-shared-snapshot` |
| A table unreadable, or row-level security in the way | The check names it | Stop. `--exclude-table` is possible only for a table of `auth` or `storage`, on your decision |
| Restore test: "pg_restore restored every entry" fails | The real `auth` or `storage` needs something this Mac lacks; `restore-test.log` in the folder says what | Stop and tell me. For the two vector tables only, the remedy is a new dump with `--exclude-table storage.buckets_vectors --exclude-table storage.vector_indexes`, recorded as not in the backup. For anything else, a decision first |
| Restore test: a compare check fails | The backup is not proven | Stop; tell me |
| Restore test: a file check fails | The download is missing, extra or different | Download it again into `files/candidate-originals/`; run step 6 again |
| "REFUSED: … run again with --clear-leftovers …" | An earlier restore test was cut off | Run step 6 again with `--clear-leftovers` added |
| A run stopped or interrupted | The folder is not a backup | A new `OUT`, from step 3 |
| `diff -r` prints differences | The copy is not identical | Copy again. Never delete the working copy before the copy is verified |
| The 009 execution later says the backup does not hold the data there is now | Something wrote after the backup | A new backup, steps 3 to 7, then the execution |

## 9. If a later migration fails: recovery

1. **A push that fails commits nothing.** Each migration is one transaction. The tool ends the push's own server
   session; "not committed" is concluded only when certain; an unknown outcome means STOP (exit 3), and
   `validate-NNN` or the revert's dry run settles it. Nothing is retried.
2. **A committed migration that must be undone is reverted by rolling forward.** Each revert is a new migration,
   with its own go-ahead and its own phrase, newest first:
   - `revert-008`;
   - `revert-007`, which is possible only while its tables hold just the reference rows;
   - `revert-009`, with the rollback generated from this project's own grants in 009's dry run. It restores exactly
     the grants recorded before 009.

   All three are rehearsed locally; L4, once approved, rehearses them on the model of this project.
3. **The backup is the last resort**, for damage the reverts cannot repair, such as lost or corrupted data.
   - Restoring it into the live project would overwrite everything written after the dump.
   - It does not hold Supabase's other schemas or the project's settings.
   - A restore into a Supabase project also takes on that project's default privileges (report 32, section 14.2).
   - So a restore needs its own plan and approval, written then. No tool here restores into the live project.
4. **Supabase's own backups**, if your plan has them, are separate: physical, and not downloadable. Nothing here
   relies on them.

## 10. Acceptance criteria

**For the real backup (L5, your L4):**
- `dump`: 19 of 19, exit 0, on the day of the 009 push, after the last data change;
- your copy of the stored file in `files/candidate-originals/`;
- the restore test: 12 of 12, exit 0, with the files checked;
- the independent copy identical to the working copy, and the dump's SHA-256 equal to its record's;
- the restore test's record name noted for `--backup-record`;
- at the push, 009's own checks find that backup taken today and holding exactly the data there is then.

**For the practice run:** the same, apart from the day. It also answers:
- whether the shared snapshot works through the pooler;
- whether the real `auth` and `storage` restore on this Mac;
- how long each step takes.

The practice backup is a real copy of your data. Keep it under the same rules, or delete it, as you decide.

## 11. What this plan does not cover

- **A restore into the live project**, or into any Supabase project (section 9).
- **Supabase's other schemas and the project's settings** (section 2).
- **The day.** "That day" is this Mac's calendar day, as the tool reads it.
- **A tool change.** The proposal of report 32, section 17.4 (the probe records a stop as a stop, and prints its
  progress) is a separate decision, and nothing here depends on it. It is needed before L6, not L5: 009's dry run
  and its post-checks rely on those probes. You will be asked for it when L6 comes up.

## 12. For your approval

- [ ] 1. This plan, as written.
- [ ] 2. Where the copies are kept: option A (recommended) or B (section 6).
- [ ] 3. The go-ahead for the practice run: steps 1 to 7, now.
- [ ] 4. Later, on the day of the 009 push: the go-ahead for the real backup, steps 2 to 7.

## 13. The P4.4 session's check (25 Nov 2026)

**Correct and complete against the owner's list; nothing blocks the practice run.**

| What it checked | Its result |
|---|---|
| The commands against `live_backup.py` at `79aeb9d` | Every option exists |
| The counts, by the code | `dump`: 7 + 12 = 19. `restore-test`: 12, the size check included, since the one object's record holds a size |
| Section 7's lines, taken from this report, on a fictional repository, in a real pseudo-terminal, `zsh -f`, under a guard that lets no database connection, web request or name lookup leave the machine | The variable block and step 1: `BACKUPS` mode 700. Step 2: `FP` 64 characters. Step 3: a new `OUT`. `dump`: all seven checks before connecting passed, then the guard stopped it at the connection ("the database could be read", exit 1); no folder was made. `restore-test` on a folder without a record: refused ("holds no readable backup-record.json"), exit 2 |
| Step 7, on this Mac, with a 20 MB image and the password from standard input | Create, attach, `ditto`, `diff -r`, `shasum` (the same first 16 characters as the source) and detach all worked. The create line printed the deprecation warning that step 7 now names. The image was removed |
| The Ctrl-C diagnosis of report 32, section 17.4 | Plausible: the experiment reproduces the exact text. The owner can confirm it |

**Added at its request:**
- step 1's read-only FileVault check;
- the note in step 7 that the deprecation warning is expected;
- in step 5, move the downloaded file instead of copying it, and only after step 4 printed "19 passed, 0 failed".

**Before L6, not L5:** the probe fix of report 32, section 17.4. Its clean-up replaces a stop, and `allowed()` counts
an error without a server code, a client-side one included, as past the privilege check. 009's dry run and its
post-checks rely on those probes. The owner is asked for it when L6 comes up.

## 14. After the approval (25 Nov 2026)

- **The approval.** The owner approved this plan with "Approve with A" (relayed by the P4.4 session). That covers:
  - this report as it stood at `230353f`;
  - plan 31, item 7: option A, an encrypted disk image on an external drive;
  - the go-ahead for the practice run, steps 1 to 7 of section 7.

  The real backup on the day of the 009 push needs its own go-ahead. L4, the model, is not approved.
- **The first two practice dumps were refused by the folder check, correctly.**
  - The owner's home folder is itself a git work tree: `git -C "$HOME" rev-parse --show-toplevel` prints the home
    folder. So `~/InternPilot-backups` lay inside a checkout, not ignored, and the tool refused to write there.
  - Both attempts contacted nothing. The folder check comes before the record, the checks before connecting and the
    connection. No `live-backup_` record exists, and `~/InternPilot-backups` is empty.
  - My error in drafting: I named a folder under the home folder without checking whether it lay in a repository.
- **The new folder.** The P4.4 session created `/Users/Shared/InternPilot-backups`, outside every repository. No
  code changed, no control was weakened, and nothing hosted was contacted.
  - It is empty, owned by the owner, mode 700, on the FileVault data volume.
  - `git` finds no repository there, nor in `/Users`.
  - The tool's folder check (`output_refusal`, from the export of `79aeb9d`) accepts a run folder under it, and
    refuses one under `~/InternPilot-backups`. I repeated that check the same day, read-only; neither call created a
    folder.
  - No Time Machine destination is configured.
- **For the owner, outside the rollout:** a home folder that is a git work tree is a general risk. Anything under it
  could be added to that repository by mistake. What to do about it is your decision.
- **The practice run itself** is recorded in section 15, from the P4.4 session's reading of its records.

## 15. The practice run (25 Nov 2026)

**Result: the dump and the restore test passed; the encrypted copy is reported, not yet verified.** The owner ran
steps 2 to 7 in their Terminal. The P4.4 session read the records in `live_evidence/`, and in the run folder only
names, modes and sizes; no backup content was read. This section records its facts; I read nothing a second time.
**This practice backup does not count for the 009 push**, which needs a new backup that day, with its own go-ahead.

### 15.1 What happened when (SGT, 25 Nov)

| Time | What | Trace |
|---|---|---|
| 10:50:34 to 10:52:15 | Step 4, the dump: 1 min 41 s | `live-backup_20261125T025215Z.json` |
| about 11:02 | The owner: "Practice run done" | Steps 5 to 7 were not done yet |
| 11:04 | Step 6, a first restore test, before the file was in `files/` | `live-backup-restore_20261125T030411Z.json`: 9 passed, 3 failed |
| 11:06:03 | Step 5: the downloaded file arrives in `files/candidate-originals/` | The file's time |
| 11:07 | Step 6 again | `live-backup-restore_20261125T030724Z.json`: 12 passed, 0 failed |
| about 11:07 | The owner: "Steps 5–7 done" | Step 7: no trace yet (section 15.4) |

### 15.2 The dump

| Item | Value |
|---|---|
| Checks | **19 passed, 0 failed**, not refused, not interrupted |
| Shared snapshot | **yes**: the pooler let `pg_dump` share the tool's snapshot, so the dump and its record are the same instant. This answers the plan's first unknown |
| Versions; server | `pg_dump` 17.12 (Homebrew) against server 17.11; fingerprint `1a11b3c6f4a0e803…` |
| What it holds | 59 tables in `public`, `supabase_migrations`, `auth` and `storage`, all with table data; 28 policies; 12 default-privilege entries; nothing left out, the two vector tables included |
| At its instant | 2875 rows in `public`, 1 Auth user, 1 stored-object record |
| The file | `database.dump`, 1,047,190 bytes, SHA-256 `521b0884c3557e62…`, in `/Users/Shared/InternPilot-backups/20261125-105025/` (folder 0700; the dump and its record 0600) |

### 15.3 The restore test

- **The first run (11:04)**: 9 passed, 3 failed.
  - Every database comparison passed.
  - The three file checks failed because the downloaded file was not in `files/` yet; step 6 ran before step 5 was
    complete.
  - The tool caught that, as it should.
- **The second run (11:07): 12 passed, 0 failed.**
  - `pg_restore` exited with 1, with 0 unexpected errors: the one expected refusal, the dump's own `CREATE SCHEMA
    public`.
  - Extension missing on this Mac: `supabase_vault`, noted only.
  - Every comparison passed: 59 of 59 tables, 2875 rows with their digests, the history, the structure.
  - Files: `candidate-originals` 1 of 1; the document 1 of 1, matched by SHA-256 and size.
  - The throwaway database was removed.
- **This answers the plan's second unknown:** Supabase's real `auth` and `storage` schemas restore on this Mac, the two
  vector tables included, so no table needs leaving out.
- **The run folder** holds `files/candidate-originals/`, with one 4648-byte file, and Finder's `.DS_Store` files,
  which the tool ignores. No copy of the stored file was left in Downloads (checked by name and time).

### 15.4 Step 7, the encrypted copy: reported, not verified

The owner reported steps 5 to 7 as done. There is no trace of step 7 yet: the external drive is not connected now,
and the output of its `diff -r` and `shasum` lines has not been shared. Until that output is on file, the
independent copy counts as reported by the owner, not verified. The P4.4 session has asked for it.

### 15.5 What the practice run settles

| Unknown of section 1 | Answer |
|---|---|
| Does the pooler let `pg_dump` share the tool's snapshot? | Yes; `--no-shared-snapshot` was not needed |
| Do Supabase's real `auth` and `storage` restore on this Mac? | Yes; only `supabase_vault` is missing, noted only, and nothing is left out |
| How long does it take? | The dump, 1 min 41 s. The restore test's own duration is not in the facts I have |

**Next.** The real backup, steps 2 to 7 on the day of the 009 push, after the last data change, needs its own
go-ahead. L4, the model, is not approved.

## 16. Addendum of 25 Nov 2026: option C, an encrypted disk image in Google Drive (approved)

**Approved by the owner on 25 Nov 2026** (the end of this section). It stands beside option A (section 6; step 7),
which stays available. It was a decision separate from "prepare L8".

- **Why.** The owner has no external drive. At L7 they made the independent copy this way on the day, outside this
  plan, which keeps the backup off every cloud service (report 38, section 2). This addendum would make it a
  standing option.
- **What it is:**
  - an AES-256 encrypted disk image made on this Mac, one new image per backup run;
  - uploaded through the browser to Google Drive, sharing Restricted. Never through the Drive app: the home folder
    is a git work tree;
  - its passphrase long and unique, kept only in the password manager. It is typed only at macOS's own prompt,
    never into a file, a command line or the conversation;
  - unencrypted data never leaves the FileVault-protected Mac.
- **What it changes in section 6:** "It goes nowhere else: not into git, not to a cloud service, not by email" gains
  one exception, the encrypted image of option C.
- **What it costs:**
  - Google holds the encrypted file, and its protection is the passphrase. Lost, the copy is gone; leaked together
    with access to the Drive account, the backup is exposed;
  - removing it later is your act in Drive, Drive's trash included.
- **What made L7's copy work,** kept here:
  - absolute paths, with nothing to name beforehand;
  - `diff -rq`, which never prints a file's content;
  - the downloaded copy opened read-only, so its checksum stays valid;
  - the two images' checksums compared by the P4.4 session itself, without opening either;
  - one paste only: from the attach line to "ejected".
- **An earlier image is never attached without `-readonly`:** a read-write mount changes its bytes, and its checksum
  is evidence. L7's image, `ip-backups-20261125.dmg` (`e02171b5…`), stays as it is.

**The steps,** after a backup's restore test (step 6), where `OUT` is that backup's folder.

1. Check `OUT` first. Every line below depends on it: with `OUT` empty, as in a new window, `hdiutil create` would
   quietly make `ip-backups-.dmg`, and the copy lines would get empty paths.

   ```bash
   echo "$OUT"
   ```

   Expected: `/Users/Shared/InternPilot-backups/` followed by the backup folder's name, the date and time it was
   started. If the line is empty, type `OUT=` followed by that path first.

2. Create the new image. macOS asks for its passphrase twice. The deprecation warning of step 7 is expected.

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
5. **The P4.4 session checks, without opening either image:** `hdiutil isencrypted` on the local image, and the
   SHA-256 of the local image and of the downloaded copy, which must be equal.
6. Open the downloaded copy read-only, and check it. **Paste everything from the attach line to "ejected"** into the
   message box:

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

   - **Expected:** `ls` shows the backup folder's name; "the copy is identical"; the dump's SHA-256, which the
     P4.4 session compares with its record; then "ejected".
   - If the browser saved the download under another name, for example with " (1)", use that name in the attach
     line.
7. Afterwards the downloaded copy can go to the Trash: it sits inside the home folder's git work tree.

**For your approval.** With "Approve option C", option C stands beside A. Without it, the independent copy stays
option A.

**Reviewed** by the P4.4 session together with report 39 (its section 8). Its one fix, the check of `OUT`, is step
1 above.

**Approved** by the owner on 25 Nov 2026, about 17:25, in their words: "Approve option C". It answered the P4.4
session's question "Do you approve the Google Drive encrypted copy (option C) for L8?", asked after the session
had checked the fix (`d5abcf5`). Option C now stands beside option A, which stays available.

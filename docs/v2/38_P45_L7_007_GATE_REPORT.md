# 38 · P4.5 gate L7: migration 007 applied on the live project — the gate's report

25 Nov 2026 · local branch `p44/gate-d-tooling` · code `598de23` · the steps: report 37 (`253ebbf`; reviewed,
`e319c7d`).
- **007 is applied on the live project, and its gate closed at 16:37 by the evidence.** The owner ran every step in
  their own Terminal on 25 Nov 2026, from the export of `598de23`.
- **Written from the P4.4 session's facts.** It gave the owner the steps one at a time and read each step's records
  before the next. I did not read the records a second time: every number below is its reading, relayed after
  step E.
- **One deviation:** the encrypted copy was made by option C, an encrypted disk image in Google Drive, instead of
  report 33's option A (section 2, step A).
- **Nothing else changed:** no GitHub push, deployment, automation or application. `SUBMISSION_MODE` stays
  `disabled`. 008 is not applied, and L8 is not prepared.

## 1. In short

| Step | Record | Result | Expected (report 37) |
|---|---|---|---|
| A, the dump | `live-backup_20261125T073236Z.json` | 19 of 19 | 19 |
| A, the restore test | `live-backup-restore_20261125T073255Z.json` | 12 of 12; the `--backup-record` of steps B and D | 12 |
| A, the encrypted copy | the owner's pasted output, 16:04 | option C: an encrypted image in Google Drive, round trip checked; both backups identical, both dump checksums equal to their records | option A's two lines |
| B, the preflight | `live-preflight-007_20261125T081100Z.json` | 28 of 28 | 28 |
| C, the dry run | `live-migrate-007_20261125T081629Z.json` | 32 of 32; exactly 007 pending | 32 |
| D, the execution | `live-migrate-007_20261125T083012Z.json` | 114 of 114, outcome committed | 114 |
| E, the validation | `live-validate-007_20261125T083745Z.json` | 63 of 63 | 63 |

**Acceptance** (report 37, section 4) holds:
- the encrypted copy: its output pasted and read before step D, by option C and with a round trip (section 2);
- step D: 114 of 114, outcome committed. With no failure and a known outcome, the tool's exit is 0 by its own rule;
- step E: 63 of 63.

All four counts are the ones report 37 predicted, by the rule L6 confirmed.

## 2. Step by step

All times are Singapore time (UTC+8) unless marked UTC. The records' names carry UTC.

### Step A: the backup and the encrypted copy (15:31 to 16:04)

- **The dump:** 19 of 19. Folder `/Users/Shared/InternPilot-backups/20261125-153145`; 1,042,183 bytes; SHA-256
  `a59ed913691b66c612fa3d1ffa4e88dec40dcc694aeca17c2f1996f06ce8e343`.
- **The restore test:** 12 of 12. That record is `BR`.
- **The encrypted copy, by option C: a deviation.**
  - **The plan:** report 33, approved with option A, keeps the backup off every cloud service. Its independent copy
    goes on an external drive.
  - **The owner's decision on the day:** they have no external drive, and asked to evaluate an encrypted disk image
    in Google Drive. In their words: "Keep all unencrypted data on the FileVault-protected Mac. Upload only the
    encrypted disk image. Verify the uploaded copy's integrity and recoverability. Store the encryption password
    separately."
  - **The P4.4 session's conditions:** a long, unique passphrase kept only in the password manager; the upload
    through the browser, not the Drive app, since the home folder is a git work tree; sharing Restricted; a
    checksum round trip, and opening the downloaded copy.
  - **What was done:** an AES-256 image, `/Users/Shared/InternPilot-backups/ip-backups-20261125.dmg` (64 MB, UDIF,
    APFS, volume `IPBackups`, one passphrase; `hdiutil isencrypted` says YES). It holds today's backup
    (`20261125-153145`) and the 009-day backup (`20261125-141204`). It was uploaded to Google Drive, sharing
    Restricted, by the owner's word: the P4.4 session cannot see Drive.
  - **The round trip:** the downloaded copy's SHA-256,
    `e02171b5cf6183c2bd9fd91a02de0a2cfd427bd51cfea1d9139949742a5b279e`, equals the local image's (the P4.4 session's
    check, 16:02).
  - **The owner's pasted output** (16:04): the downloaded copy attached read-only; `ls` shows both folders;
    `diff -rq` finds both identical; the dump checksums `cffdb4c2…ff98` and `a59ed913…e343`. Each equals in full its
    record: `live-backup_20261125T061255Z.json` and `live-backup_20261125T073236Z.json`.
  - **This closes report 36's open item 1:** the 009-day backup now has a traced encrypted copy.
  - **For honesty:** once, the copy was reported done before it existed.
    - A first attempt was pasted as it was: the image had never been created, so the attach and the copy failed. No
      success was claimed.
    - Then "Drive copy verified" came at about 15:43, while the image, created at 15:42:23, was still empty: the copy
      into it had never run. Whether that empty image ever reached Drive is not known.
    - The copy in Drive now is the full one: the download at 15:56 has the full image's SHA-256, `e02171b5…`.
    - It was caught by checking the evidence, and nothing was harmed.
- **Before step B (16:05),** the P4.4 session checked:
  - the export of `598de23`: byte-identical to a fresh archive (503 files);
  - no web app or worker process; nothing listening on ports 3000, 3001 or 8000.

### Step B: the preflight (read-only; 16:07:11 to 16:11:00)

- 28 of 28.
- **The plan,** `live-plan-007_20261125T080711Z.json`: 6 tables, 5 functions and 2 trigger functions, 6 triggers, 6
  policies, 29 grants, 51 reference rows. The proposal's SHA-256, `c98959387730fea3…`, equals the pin in
  `db/release/sequence.json`.
- **The state before 007,** `live-state_before-007_20261125T080711Z.json`: identical in all 10 sections to 009's
  validated state, `live-state_validated-009_20261125T064709Z.json` (the P4.4 session's check).

### Step C: the dry run (read-only; 16:12:24 to 16:16:29)

- 32 of 32.
- The CLI's only pending migration: `20261123050000_007_internpilot2_pipeline.sql`.
- Nothing changed: the plan and the state are identical to step B's.

### Step D: the execution (16:17:35 to 16:30:12)

- **114 of 114, executed, outcome committed.**
- The phrase "EXECUTE 007 ON LIVE" matched at 16:24:45 (08:24:45 UTC). The checks right before the push found no
  writer, no lock and no busy session. The push started at 16:25:20 (08:25:20 UTC).
- **The records:**
  - the intent record, `live-intent-migrate-007_20261125T081735Z.json`, filed before the push. Its outcome reads
    "unknown" by design;
  - the states `live-state_before-007_20261125T081735Z.json` and `live-state_after-007_20261125T081735Z.json`.
- **After the push:** the second dry run found nothing pending. The history: 001 to 006, 009, 007. 007's statements
  equal the pin, `a39a7839e13e66ef…`.
- **What changed, all of it 007's:**
  - functions in public: 44 to 51; 6 policies added, none removed;
  - tables 21 to 27, indexes 63 to 78, sequences 3 to 4;
  - 14 new objects, all owned by `postgres`; none changed or gone;
  - exactly 29 grants on 007's objects;
  - 51 transitions: 8 owner-only, 6 overrides.
- **What did not change:**
  - the existing grants, the default privileges, the buckets, everything outside public, the storage triggers and
    the roles;
  - the data: the 21 existing tables, the Auth users and the stored-object records, identical before and after (also
    by the P4.4 session's own comparison). 007's tables hold only the 51 reference rows.
- The CLI noted that v3.4.0 is available; the pinned 2.122.0 ran.

### Step E: the validation (read-only; 16:32:20 to 16:37:45)

- 63 of 63, validated from step D's record.
- **The state,** `live-state_validated-007_20261125T083220Z.json`: identical in all 10 sections to the state after
  007; the data identical to just after the push (the P4.4 session's checks).
- It is the reference state for 008 (L8).

### How the run went

- The owner reported B and C as ended while they were still running. The P4.4 session confirmed each by its process
  and waited for the records.
- One reply said "Done, pasted" with nothing pasted.
- The trace rule held throughout: nothing counted without its record or its pasted output.

## 3. The live project now

| | After 009 (L6, report 36) | After 007 (steps D and E) |
|---|---|---|
| Migration history | 001 to 006 and 009 | 001 to 006, 009 and 007, 007's statements equal to the pin |
| Tables in public | 21 | 27 |
| Functions in public | 44 | 51 |
| Indexes; sequences | 63; 3 | 78; 4 |
| Policies | as after 009 | the same, plus 6 |
| Grants | 86 for the API roles | the same, unchanged, plus 29 on 007's objects |
| Default privileges, buckets, everything outside public, storage triggers, roles | as after 009 | unchanged |
| Data | as in the 15:31 backup | unchanged by the push, plus 007's 51 reference rows |

**Undo,** should it be needed: `revert-007`, only while 007's tables hold just the 51 reference rows, and only after
a new backup (report 37, section 4, item 3).

## 4. Open items

1. **008 (L8) is not prepared.** It needs the owner's go-ahead, and a fresh backup taken after 007: with 007's 51
   rows, the 15:31 backup no longer holds exactly the data, so 008's execution would refuse it. That backup should go
   into the encrypted image too, with a new upload and round trip.
2. **Option C is not in the approved backup plan.** Report 33 keeps the backup off every cloud service. If the
   encrypted image in Google Drive is to stay the independent copy, for L8 as well, the plan needs the owner's
   approval of it, as an addendum to report 33 with option C's steps written as commands.
3. **Sign-ups remain ON:** the owner's decision.
4. **The downloaded copy of the image is in `~/Downloads`,** inside the home folder's git work tree. It is encrypted,
   and the owner was told it can go to the Trash.
5. **The release record is out of date for 009 and now 007.** `db/release/sequence.json` still says "not applied to
   the live project" for both. A P4.4 test pins that wording (report 36, section 4, item 5); it stays the P4.4
   session's decision.
6. **The web app and the worker may run again.** The code in use does not touch 007's tables, so the revert stays
   possible until a later version of the code writes there.

## 5. What this report rests on

- **The P4.4 session's reading of the records**, relayed after step E. I read no record, opened nothing under
  `private/` and wrote nothing there.
- **No connection** from my side to the live project or to any hosted service, Google Drive included.
- **Docs changed with this report:** report 37 (a pointer here), report 32 (section 12), plan 31 (addendum 15.25),
  `06_OPERATIONS.md` (the live project's state) and the index.
- **The full live ref** is not in this report.

# 40 · P4.5 gate L8: migration 008 applied on the live project — the gate's report

25 Nov 2026 · local branch `p44/gate-d-tooling` · code `598de23` · the steps: report 39 (`fa471af`; reviewed and
fixed, `d5abcf5`; option C approved, `40873e0`).
- **008 is applied on the live project, and its gate closed at 18:14:41 by the evidence.** The owner ran every step
  in their own Terminal on 25 Nov 2026, from the export of `598de23`. With it, all three migrations of P4.5 are on
  the live project: 009, 007 and 008.
- **Written from the P4.4 session's facts.** It gave the owner the steps one at a time and read each step's records
  itself. I did not read the records a second time: every number below is its reading, relayed after step E.
- **Two deviations,** both covered (section 2):
  - step B ran with an empty `BR`, so its four backup checks were skipped: 29 checks instead of 33;
  - the encrypted copy's pasted output has gaps.
- **The derived count is now measured:** step D counted 98, as report 39's section 7 derived.
- **Nothing else changed:** no GitHub push, deployment, automation or application. `SUBMISSION_MODE` stays
  `disabled`. L9, the close-out, is not prepared.

## 1. In short

| Step | Record | Result | Expected (report 39) |
|---|---|---|---|
| A, the dump | `live-backup_20261125T092823Z.json` | 19 of 19 | 19 |
| A, the restore test | `live-backup-restore_20261125T092914Z.json` | 12 of 12, the stored file checked; the `--backup-record` of step D | 12 |
| A, the encrypted copy | the owner's pasted output; the P4.4 session's checks of the two images | option C: a new AES-256 image, the downloaded copy equal to the local one, "the copy is identical", the dump's checksum equal to its record. Gaps in the paste (section 2) | option C's lines, attach to "ejected" |
| B, the preflight | `live-preflight-008_20261125T094226Z.json` | 29 of 29, run without the backup record | 33 |
| C, the dry run | `live-migrate-008_20261125T095048Z.json` | 36 of 36; exactly 008 pending | 36 |
| D, the execution | `live-migrate-008_20261125T100722Z.json` | 98 of 98, outcome committed | 98, derived |
| E, the validation | `live-validate-008_20261125T101441Z.json` | 38 of 38 | 38 |

**Acceptance** (report 39, section 4) holds:
- the encrypted copy: in substance, by the P4.4 session's checks of the two images and the owner's pastes, with the
  gaps of section 2;
- step D: 98 of 98, outcome committed. With no failure and a known outcome, the tool's exit is 0 by its own rule;
- step E: 38 of 38.

C, D and E counted exactly as predicted. B counted 29, not 33, only because its backup record was empty.

## 2. Step by step

All times are Singapore time (UTC+8) unless marked UTC. The records' names carry UTC.

### Step A: the backup and the encrypted copy (17:27 to 17:54)

- **The dump:** 19 of 19, started at 17:27:28.
  - Folder `/Users/Shared/InternPilot-backups/20261125-172721`; 1,096,476 bytes; SHA-256
    `3bbf17a6d888a241ca33c16688da256f9cc00e61fb46cf090ed20d9f042769e9`.
  - 65 of 65 tables; 34 policies; 12 default-privilege entries; a history of 8 migrations.
- **The stored file:** the P4.4 session told the owner to copy it from the 007-day backup (`cp -p`). Which source
  the owner actually used is not recorded. The restore test checked it either way.
- **The restore test:** 12 of 12. 2,926 rows in public; `candidate-originals` 1 of 1; the document 1 of 1 matched.
  That record is `BR`.
- **The encrypted copy, by option C** (approved at 17:25, recorded in `40873e0`):
  - **The image:** `/Users/Shared/InternPilot-backups/ip-backups-20261125-172721.dmg`, created at 17:30:58,
    AES-256, one passphrase (`hdiutil isencrypted`: YES), volume `IPB-20261125-172721`.
  - **The copy into it:** the owner pasted the create line and the attach at `/Volumes/IPB-20261125-172721`. The
    volume was empty before the copy (the P4.4 session's check of names only, 17:32). The local image last changed
    at 17:32:34, after the copy.
  - **The round trip:** the downloaded copy (Downloads, 17:33:49 to 17:33:54) has the SHA-256
    `4c307ffc6c63ca3492c7a2ac628d09a0a5b94c09d0b6ff9ba92f4e28e3614571`, equal to the local image's (the P4.4
    session's checks, 17:35 and 17:54).
  - **The owner's pastes:**
    1. the dump's SHA-256 inside the mounted volume, `3bbf17a6…69e9`, equal in full to its record, then "disk4
       ejected";
    2. a re-check whose `ls` and `diff` said "No such file or directory", because nothing was attached (the P4.4
       session's check at 17:52: no image attached);
    3. "the copy is identical", from `diff -rq` of the mounted volume's folder against the backup folder, then
       "disk4 ejected".
  - **The gaps, and what covers them.** The read-only attach line and the `ls` output were never pasted. Afterwards
    both image files were unchanged and still identical. So whichever image the third paste opened was opened
    read-only, and both copies hold what it showed.
  - **Not confirmed:** that this upload's sharing in Drive is Restricted. The owner was asked twice.
  - **L7's image is untouched:** its last change is still 15:51:59.

### Step B: the preflight (read-only; 17:37:32 to 17:42:26): a deviation

- **29 of 29, run with `BR` empty.** Report 39 expected 33.
  - The preflight treats an empty `--backup-record` as none (`if a.backup_record:`), so its four backup checks
    did not run. An execution refuses an empty one before connecting (line 1463).
  - **What covers it,** by the P4.4 session's comparison: the backup's data (17:27) equals the preflight's data
    (17:37) in all four parts, and the restore test had checked the stored file. Step D ran the four backup checks
    in full.
- **The state before 008,** `live-state_before-008_20261125T093732Z.json`: identical in all 10 sections to 007's
  validated state.
- **The plan,** `live-plan-008_20261125T093732Z.json`: the proposal's SHA-256 `6e65e2a4…`, the release pin.

### Step C: the dry run (read-only; 17:45:27 to 17:50:48)

- 36 of 36.
- The CLI's only pending migration: `20261123070000_008_upload_verification.sql`. Nothing changed.
- The plan and the state are identical to step B's. The backup's data still equals the live data.

### Step D: the execution (17:55:37 to 18:07:22)

- **98 of 98, executed, outcome committed.** The derived 98 is now measured.
- **The backup checks:** 4 of 4, with `BR` = `live-backup-restore_20261125T092914Z.json` (the dump `3bbf17a6…`, the
  stored files checked).
- The phrase "EXECUTE 008 ON LIVE" matched at 18:02:02 (10:02:02 UTC). The checks right before the push found no
  writer, no lock and no busy session. The push started at 18:02:46 (10:02:46 UTC).
- **The records:**
  - the intent record, `live-intent-migrate-008_20261125T095537Z.json`, filed before the push. Its outcome reads
    "unknown" by design;
  - the states `live-state_before-008_20261125T095537Z.json`, equal to 007's validated state, and
    `live-state_after-008_20261125T095537Z.json`.
- **After the push:** the second dry run found nothing pending. The history: 001 to 006, 009, 007, 008. 008's
  statements equal the pin, `26b4ad80…`.
- **What 008 added** equals the rehearsed rows: one function, its three grant rows, one policy.
  - **The function** `reject_candidate_document(uuid,text)`: SECURITY DEFINER, `search_path=public, pg_temp`, owned
    by `postgres`; its body digest `a2ac897fd12c1608…`, the rehearsal's. EXECUTE for `authenticated` only:
    `anon`, `service_role` and PUBLIC may not run it.
  - **The policy** `owner_delete_unverified_objects` on `storage.objects`: DELETE, `authenticated` only, defined
    as rehearsed. It is the only policy that allows a delete there.
  - **The buckets:** all three private ones carry 10,485,760 bytes and the reviewed types.
- **What did not change:**
  - the grants on everything that existed, the default privileges, the roles and the storage triggers. The matrix
    is 009's, 007's and 008's; the only exposure is `is_owner()`; the grant model is still `009`;
  - the whole-database comparison: functions in public 51 to 52, plus the one policy on `storage.objects`; nothing
    removed; 1 new object, owned by `postgres`. The state's sections that changed are the grants, the buckets, the
    catalogue, the history, outside public, the owners and the whole;
  - the data: the records, the rows, the Auth users and the stored-object records, identical before and after (also
    by the P4.4 session's own comparison).
- The CLI noted that v3.4.0 is available; the pinned 2.122.0 ran.

### Step E: the validation (read-only; 18:09:33 to 18:14:41)

- 38 of 38, validated from step D's record.
- **The state,** `live-state_validated-008_20261125T100933Z.json`: identical in all 10 sections to the state after
  008. The data equals the data just after the push, and the backup of 17:27 (the P4.4 session's checks).
- It is the reference state for whatever follows.

## 3. The live project now

| | After 007 (L7, report 38) | After 008 (steps D and E) |
|---|---|---|
| Migration history | 001 to 006, 009 and 007 | 001 to 006, 009, 007 and 008, 008's statements equal to the pin |
| Functions in public | 51 | 52: `reject_candidate_document` added |
| Policies | as after 007 | the same, plus `owner_delete_unverified_objects` on `storage.objects`, the only policy allowing a delete there |
| The three private buckets | no limits | 10,485,760 bytes; PDF and DOCX, and PNG and JPEG for receipts |
| Grants | as after 007 | the same, unchanged, plus EXECUTE on the new function for `authenticated` only |
| Default privileges, roles, storage triggers | as after 007 | unchanged |
| Grant model; exposure | `009`; `is_owner()` only | unchanged |
| Data | as in the backup of 17:27 | unchanged by the push |

**Undo,** should it be needed: `revert-008` drops the function and the policy and takes the limits off. Its
execution needs a backup taken that day that holds exactly the data at that moment (report 39, section 4, item 3).

## 4. Lessons, and open items

**Lessons for any later package** (no code change in this phase):
1. **Check `BR` before it is used:** an `echo "$BR"` block right before the preflight and the execution. Step B ran
   with it empty, and only the execution refuses that.
2. **The paste of the encrypted copy:** a re-check run with nothing attached gives "No such file or directory".
   The read-only attach line has to be in the paste for it to show what was opened.

**Open items:**
1. **L9, the close-out, is not prepared.** It needs the owner's go-ahead. It covers:
   - the release record's wording for 009, 007 and 008, changed at once together with the P4.4 test that pins it,
     the P4.4 session's decision when L9 is prepared (report 36, section 4, item 5);
   - the operations notes and the completion report.
2. **Drive sharing for the L8 upload** is not confirmed as Restricted.
3. **Sign-ups remain ON:** the owner's decision.
4. **The downloaded copy of the image is in `~/Downloads`,** inside the home folder's git work tree. It is
   encrypted, and it can go to the Trash.
5. **`revert-008` stays possible.** Its execution needs a backup taken that day that holds exactly the data at that
   moment. Its count, 47, is still derived.
6. **The web app and the worker may run again.**

## 5. What this report rests on

- **The P4.4 session's reading of the records**, relayed after step E. I read no record, opened nothing under
  `private/` and wrote nothing there.
- **No connection** from my side to the live project or to any hosted service, Google Drive included.
- **Docs changed with this report:** report 39 (a pointer here), report 32 (section 12), plan 31 (addendum 15.29),
  `06_OPERATIONS.md` (the live project's state) and the index.
- **The full live ref** is not in this report.

# 36 · P4.5 gate L6: migration 009 applied on the live project — the gate's report

25 Nov 2026 · local branch `p44/gate-d-tooling` · code `598de23` · the steps: report 35 revision 2 (`97b31ed`).
- **009 is applied on the live project, and its gate is closed by the evidence.** The owner ran every step in their
  own Terminal on 25 Nov 2026, from the export of `598de23`, between 14:12 and 15:09 Singapore time.
- **Written from the P4.4 session's facts.** It gave the owner the steps one at a time and read each step's records
  (counts and pass or fail) before the next. I did not read the records a second time: every number below is its
  reading, relayed after step F.
- **Nothing else changed:** no GitHub push, deployment, automation or application. `SUBMISSION_MODE` stays
  `disabled`. 007 and 008 are not applied, and L7 is not prepared.

## 1. In short

| Step | Record | Result | Expected (report 35) |
|---|---|---|---|
| A, the dump | `live-backup_20261125T061255Z.json` | 19 of 19 | 19 |
| A, the restore test | `live-backup-restore_20261125T061316Z.json` | 9 passed, 3 failed: the folder for the stored file was empty | 12 |
| A, the restore test again | `live-backup-restore_20261125T061459Z.json` | 12 of 12; the `--backup-record` of step D | 12 |
| A, the encrypted copy | none | not traced | the `diff` and `shasum` output |
| B, the dry run | `live-migrate-009_20261125T062056Z.json` | 48 of 48, read-only | 48 |
| C, the rollback's checksum | `live-rollback-009_cad47371c6e9aee6.sql` | `cad47371…ae39640`, hashed by the P4.4 session | the same |
| D, the execution | `live-migrate-009_20261125T063807Z.json` | 114 of 114, outcome committed | 114 |
| E, the validation | `live-validate-009_20261125T065049Z.json` | 30 of 30 | 30 |
| F, the look at the web app | the dev server's record of compiled pages | 14 of 14 pages opened; each showed its data without error, by the owner's report | 14 pages, no error, with a trace |

**Acceptance** (report 35, section 4) holds:
- step D: 114 of 114, outcome committed. With no failure and a known outcome, the tool's exit is 0 by its own rule;
- step E: 30 of 30;
- step F: every page, with its trace (section 2, step F).

## 2. Step by step

All times are Singapore time (UTC+8) unless marked UTC. The records' names carry UTC.

### Step A: the backup (14:12 to 14:15)

- **The dump:** 19 of 19, from 14:12:08 to 14:12:55, through the shared snapshot. SHA-256 `cffdb4c2ce9968ac…`.
  Folder `/Users/Shared/InternPilot-backups/20261125-141204`.
- **The first restore test** ended with 9 passed and 3 failed. The folder for the stored file was empty: it had been
  created 7 s before the test. Every database comparison passed. The test caught the missing file, as designed.
- **The stored file** was copied with `cp -p` from the morning's practice backup, not downloaded from the
  dashboard as report 35 says. That holds here: today's data record equals the morning's, so it is the same stored
  object.
- **The restore test again:** 12 of 12, document 1 of 1 matched. That record is step D's `--backup-record`.
- **The encrypted copy** on the external drive (report 33, step 7): not traced. The owner did not paste the
  `diff -r` and `shasum` output. The practice copy is untraced too.

### Step B: the dry run (read-only; record at 14:20:56)

- 48 of 48, revision 2's count. Nothing was executed.
- The plan: 597 grants to 86, 511 revoked, 0 granted, equal to L3 item for item.
- Exactly 009 pending: `20261121090000_009_least_privilege.sql`.
- The web app in use: 11 of 11, at `5e93a44`.
- Quiet: 3 of 3.
- "Nothing changed in structure since the reference" passed: no drift since L3, so no fresh inventory was needed.

### Step C: the rollback's checksum

The P4.4 session hashed `live-rollback-009_cad47371c6e9aee6.sql` itself:
`cad47371c6e9aee633f08e49436c4952ddae98352f5cc3089ac98d144ae39640`. That is L4's value, computed from L3's records
(report 34, section 6).

### Step D: the execution (14:24:59 to 14:38:07)

- **114 of 114, executed, outcome committed.**
- The phrase "EXECUTE 009 ON LIVE" matched at 14:33:46 (06:33:46 UTC). The push started at 14:34:27 (06:34:27 UTC).
  Intent record: `live-intent-migrate-009_20261125T062459Z.json`.
- No statement was cancelled for waiting on a lock. No session had to be ended.
- The backup checks: taken on 25 Nov, the stored files checked, the dump `cffdb4c2…`.
- **The post-checks**, all passing:
  - the history 001 to 006 and 009, with 009's statements equal to the pin (`133ded4707e41783…`);
  - the schema unchanged, apart from grants;
  - exact grants: 86, equal to the rehearsed result; the matrix audit empty;
  - the default privileges of `postgres` in public name no API role (24 entries);
  - the buckets unchanged; only the reviewed exposure; the grant model now `009`;
  - the whole-database comparison: nothing outside public changed; owners, storage triggers and roles unchanged;
  - existing records, Auth users and stored-object records unchanged;
  - the probes as the three API roles equal 009's matrix.
- The state after 009: `live-state_after-009_20261125T062459Z.json`.

### Step E: the validation (read-only; record at 14:50:49)

- 30 of 30, validated from step D's record. The structure is unchanged since 009.
- The reference state for 007: `live-state_validated-009_20261125T064709Z.json`.

### Step F: the owner's look at the web app (14:56 to 15:09)

- **The app:** the dev server from the main checkout, Next.js 16.4.3. `next dev` started at 14:56:54, in the
  owner's Terminal app, not in tab c1. `.next` is git-ignored there.
- **The trace:** with the owner's "Yes, read it", the P4.4 session read
  `apps/web/.next/dev/server/app-paths-manifest.json` and the page bundles' names and times. All 14 page routes were
  compiled in that dev session, between 14:57:18 and 15:08:41; the last six from 15:07:21.
- **The owner reports** every page showing its data without error.
- **Twice, the owner reported pages as opened before the record showed them.** The trace was completed after that,
  page by page.
- **What the trace shows:** each of the 14 pages was opened in that session. That each showed its data without
  error is the owner's own observation.

## 3. The live project now

| | Before 009 (L3, step B) | After 009 (steps D and E) |
|---|---|---|
| Migration history | 001 to 006 | 001 to 006 and 009, 009's statements equal to the pin |
| Grants of the API roles in public | 597 | 86, equal to the rehearsed result |
| Grant model | legacy | `009` |
| Default privileges of `postgres` in public | include the API roles | name no API role |
| Exposures | 64 | the reviewed one only: `anon` may run `is_owner()` |
| Everything outside public, owners, buckets, storage triggers, roles | as recorded at L3 | unchanged |
| Records, Auth users, stored-object records | as in today's backup | unchanged by the push |

**Undo**, should it ever be needed: `revert-009`, with the rollback `cad47371…` and a backup holding the data of
that moment (report 35, section 4, item 3).

## 4. Open items

1. **The encrypted copies are not traced,** the practice one and today's (report 33, step 7). Until the owner pastes
   the `diff -r` and `shasum` output, the only traced copy of today's backup is the folder on this Mac. Today's
   dump is the last backup before 009.
2. **Sign-ups are still ON:** the owner's decision. 009 does not touch it.
3. **The worker may run again.** 009 does not touch the owner role `postgres`. L7 needs the system quiet again.
4. **L7 (007) is not prepared.** It needs the owner's go-ahead. Its reference state is step E's.
5. **The release record is now out of date for 009.** `db/release/sequence.json` still says "not applied to the
   live project". A P4.4 test pins that wording (`agents/tests/test_p44_release.py`, lines 64 to 66), so correcting
   it changes a P4.4 record and its test. I left both for the P4.4 session's decision.
6. **For the next package,** two lessons from step A:
   - the restore test ran before the stored file was in its folder, and caught it. A listing of the folder before
     the test would show that first;
   - the stored file's source: report 35 names the dashboard; today it came from the practice backup, which held
     because the data had not changed since. The next package should name the sources it accepts.

## 5. What this report rests on

- **The P4.4 session's reading of the records**, relayed on 25 Nov after step F. I read no record, opened nothing
  under `private/` and wrote nothing there.
- **No connection** from my side to the live project or to any hosted service.
- **Docs changed with this report:** report 35 (a pointer here), report 32 (section 12), plan 31 (addendum 15.22),
  `06_OPERATIONS.md` (the live project's state) and the index.
- **The full live ref** is not in this report.

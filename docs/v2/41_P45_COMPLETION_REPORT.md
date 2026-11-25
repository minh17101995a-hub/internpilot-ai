# 41 · P4.5 completion report: 009, 007 and 008 on the live project (gate L9, the close-out)

25 Nov 2026 · local branch `p44/gate-d-tooling` (not pushed) · code `598de23` · the plan: report 31.
- **P4.5 is closed** (25 Nov 2026, 22:05): the owner retired the live password file, the last step of L9
  (section 5).
- **All three migrations of P4.5 are applied on the live project:** 009, 007 and 008, each through its own gate. The
  owner ran every hosted step in their own Terminal, from a byte-identical export, with a backup taken that day.
- **L9, the close-out, is prepared** at the owner's approval, relayed: "Yes, prepare L9". It updates the release
  record and the operations notes, and adds this report. Everything here is offline.
- **The owner's one decision is taken:** they retired the live password file (section 5). That was the only
  command in L9, run in their own Terminal.
- **Nothing was pushed, deployed or automated.** `SUBMISSION_MODE` stays `disabled`. I never contacted the live
  project or any hosted service.
- **Reviewed by the P4.4 session** (section 9): correct as written; nothing changed.

## 1. In short

| Gate | What | Who | Result | Report |
|---|---|---|---|---|
| L1 | The live tooling, offline: the target, the rollout, the backup, the app check, the rehearsal | me | built, independently reviewed, its findings fixed; the probe fix before L6 | 32 |
| L2 | The live target configured and approved; the first read-only `connect`; the fingerprint bound | the owner | done on 25 Nov | 32, section 15 |
| L3 | `inventory`, read-only | the owner | 23 of 23: history 001 to 006, the older grants (597), 64 exposures, sign-ups ON | 32, section 17 |
| L4 | The model of the live project; the expected results; 009's rollback generated | me, offline | 113 of 113; 009's plan 597 to 86; rollback `cad47371…` | 34 |
| L5 | The backup plan, the owner's copy of the stored files, the restore test | the owner | approved with option A; the practice run 19 of 19 and 12 of 12 | 33 |
| L6 | 009, least privilege | the owner | dry run 48, execution 114, committed; validation 30; the look at the web app, 14 pages | 35, 36 |
| L7 | 007, the pipeline tables | the owner | preflight 28, dry run 32, execution 114, committed; validation 63 | 37, 38 |
| L8 | 008, the upload check's support | the owner | preflight 29 (33 with its backup record), dry run 36, execution 98, committed; validation 38 | 39, 40 |
| L9 | The close-out | me; the owner for `retire` | this report | 41 |

**Every count was predicted before its run,** by one rule: the model's count, plus the seven checks before
connecting, plus one per check of the CLI's connection string. Each prediction held, including the 98 derived for
008's execution. The one exception is L8's preflight, which ran without its backup record (section 3).

## 2. The live project now

From the post-checks of L6, L7 and L8, and their validations (reports 36, 38 and 40):

| | Now |
|---|---|
| Migration history | 001 to 006, 009, 007, 008; every statement equal to its pin |
| Grants of the API roles | 009's least privilege: 86 in public instead of 597. Then 007's 29 grants on its own objects, and EXECUTE on 008's function for `authenticated` only. Grant model `009` |
| Exposure | only the reviewed one: `anon` may run `is_owner()` |
| Default privileges of `postgres` in public | name no API role |
| 007 | six tables with their indexes and sequences, seven functions, six triggers, six policies; 51 reference rows (the allowed state transitions) |
| 008 | `reject_candidate_document`; the policy `owner_delete_unverified_objects` on `storage.objects`; the three private buckets limited to 10,485,760 bytes and the reviewed types |
| Data | unchanged by every push, by each gate's strict data check, apart from 007's 51 reference rows |
| The reference for any later step | 008's validation, `live-validate-008_20261125T101441Z.json` (its state `live-state_validated-008_20261125T100933Z.json`) |

## 3. What went as planned, and what did not

**As planned:**
- every hosted step was the owner's own, run in their Terminal from a byte-identical export;
- each migration had its own backup that day, its restore test passing with the stored file checked, a read-only
  dry run, the owner's phrase, and post-checks;
- no push had an unknown outcome; no lock wait was cancelled; no session had to be ended; no revert was needed;
- each gate's report was written from the P4.4 session's reading of the records, without a second reading.

**What did not, each recorded where it happened:**
- **L3:** its first run stopped early, most likely by the owner's Ctrl-C, and its record misread that stop. The
  probe fix (`598de23`) made a stop read as a stop, before any write (report 32, sections 17 and 18).
- **L6:** the first restore test ran on an empty folder for the stored file (9 passed, 3 failed). The file was then
  copied from the practice backup rather than downloaded, and the restore test passed 12 of 12 (report 36).
- **L7:** the encrypted copy was made by option C, an encrypted image in Google Drive, outside the approved plan.
  Once, the copy was reported done before it existed; checking the evidence caught it (report 38). The owner
  approved option C later that day (report 33, section 16).
- **L8:** the preflight ran with an empty backup record, so its four backup checks were skipped: 29 instead of 33,
  covered by the P4.4 session's data comparison, with all four run in the execution. The encrypted copy's paste
  had gaps, covered by the two images being unchanged and identical. Drive sharing for that upload is not confirmed
  as Restricted (report 40).

## 4. The close-out

**The release record,** `db/release/sequence.json`, now states the facts, in one commit with the P4.4 test that
pins its wording:
- 009, 007 and 008: "applied to the live project on 25 Nov 2026 (gate L6, report 36)", "(gate L7, report 38)" and
  "(gate L8, report 40)", after the staging part, which stays true;
- 001 to 006: "on the live project, confirmed by the inventory of 25 Nov 2026 (gate L3, report 32)";
- `agents/tests/test_p44_release.py` now pins that each of 009, 007 and 008 says it was applied, with its own gate
  and report, and that "not applied" appears in none of the nine. Its other assertions stay. Run against the old
  record, the test fails; against the new one, it passes.

**Nothing reads the status text as a condition.**
- `release.load()` takes only `id`, `name`, `source`, `sha256` and `version` from each entry. `release.problems()`
  and the staged push folders work on those; the statement digests come from `cli_statements_sha256`.
- The live tool reads no status from the record. The only reader is the P4.4 test above.
- The frozen export of `598de23` keeps its own copy of the record, with the old wording. Every live run so far, and
  any revert, runs from that export, and is unaffected.

**The whole suite** on the release change: section 7.

**The operations notes,** `06_OPERATIONS.md`: the paragraph on the live project now describes the state after P4.5,
where the reference for a later step is, what a revert needs, and the password file's decision.

## 5. The owner's decision: retire the live password file?

**Decided on 25 Nov 2026: retired.**
- **The owner's words,** at about 22:04, relayed: "Retire it". They ran this section's lines in their own Terminal.
- **The record,** `live-retired_20261125T140535Z.json`, written at 22:05:35 (14:05:35 UTC), as the P4.4 session
  read it:
  - removed: `private/internpilot2/live/live.env`;
  - kept: `APPROVED_LIVE_TARGET.json` and `prod-ca-2021.crt`;
  - its note: "names only; no value was read or recorded".
- **The live folder** now holds only those two files (names and modes checked), and no pending record was left
  behind.
- **Every live command now refuses** until `live_target.py init` is run again.

What follows is the basis the owner decided on.

**A live password file was kept:** `private/internpilot2/live/live.env`, mode 600, last changed on 25 Nov at 09:45.
It holds the copy of the live database password typed at L2. Beside it are the approval
(`APPROVED_LIVE_TARGET.json`) and the CA certificate's copy (`prod-ca-2021.crt`). I listed names, modes and times
only, and read no content.

**The trade-off:**

| | Keep it | Retire it |
|---|---|---|
| The credential | a second copy of the live database password stays on disk: git-ignored, mode 600, on the FileVault-protected Mac | removed; a record `live-retired_<time>.json` is filed, holding names only |
| A later live change or revert | starts without setup | first `live_target.py init` again, the password typed at its hidden prompt, then `check`. The approval and the bound fingerprint stay valid while the endpoint is the same |
| Every live command until then | works | refuses: the live env file does not exist |

**The lines, as the owner ran them:** in their own Terminal, from the export.

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-gate-d-tooling/build/p45-live-tools/598de23
PY=$REPO/agents/.venv/bin/python
REF=
```

After `REF=`, type the live project's ref. Then a dry run, which removes nothing:

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" retire --repo-root "$REPO" --confirm-ref "$REF"
```

- Expected: "would remove: private/internpilot2/live/live.env (the extra copy of the live database password)";
  "would keep: APPROVED_LIVE_TARGET.json, prod-ca-2021.crt; all of private/internpilot2/live_evidence"; "(dry run;
  pass --execute-retire when the rollout is closed)".

Then the removal. It asks for the ref again at the tool's own prompt:

```bash
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/live_target.py" retire --repo-root "$REPO" --confirm-ref "$REF" --execute-retire
```

- Expected: "removed: private/internpilot2/live/live.env"; "kept: APPROVED_LIVE_TARGET.json, prod-ca-2021.crt";
  "recorded: live-retired_<time>.json; every live command now refuses (the live env file does not exist)".
- The record is the trace. The P4.4 session reads it.

**Keeping it** was the other choice: nothing would have run.

## 6. Open items, listed and not acted on

1. **Sign-ups remain ON:** the owner's decision. P4.5 did not touch the project's settings.
2. **Drive sharing for the L8 upload** is not confirmed as Restricted.
3. **The encrypted images,** in Google Drive and in `/Users/Shared/InternPilot-backups`:
   - `ip-backups-20261125.dmg` (L7: the 009-day and 007-day backups, SHA-256 `e02171b5…`);
   - `ip-backups-20261125-172721.dmg` (L8: the 008-day backup, SHA-256 `4c307ffc…`).

   Their downloaded copies are in `~/Downloads`, inside the home folder's git work tree; they can go to the Trash.
4. **The backups** in `/Users/Shared/InternPilot-backups`:
   - the practice backup `20261125-105025`, whose encrypted copy was never traced, and which counts for no gate;
   - the 009-day, 007-day and 008-day backups: `20261125-141204`, `20261125-153145`, `20261125-172721`.

   Report 33 keeps them at least until 008 is applied and verified, which it now is. Deleting any of them, or the
   images in Drive, is the owner's decision, and cannot be undone.
5. **The reverts stay possible only under their conditions:**
   - `revert-008` first, if both are ever needed: the model refuses `revert-007` while 008 is applied;
   - each needs a backup taken that day that holds exactly the data at that moment;
   - `revert-007` only while 007's tables hold just the 51 reference rows (reports 37 and 39, section 4).
6. **The local branch `p44/gate-d-tooling`** is not pushed. Any push or merge is a separate decision of the owner's.
7. **`supabase/migrations` still holds 001 to 006 only,** as the release record's own note says ("until the
   production decision"). The live history now also has 009, 007 and 008, under their deployment versions. Whether
   the folder should follow is a separate decision.
8. **For any later live package:** the lessons of L8 (report 40, section 4): an `echo "$BR"` check before the
   preflight and the execution, and the read-only attach line in the encrypted copy's paste.

## 7. Checks for this close-out

| What | Result |
|---|---|
| The release test, `test_p44_release.py` | 46 passed. The changed test fails on the old record and passes on the new one |
| The whole worker suite, PostgreSQL 17.12, with the pinned CLI, on the release change | 1170 passed, 35 skipped, 0 failed: the same totals as at `598de23`. Committed in `740bf72` with the record and its test |
| The `retire` lines, in `zsh -f` from the export, with made-up values | both refused without a terminal (exit 2), reading and removing nothing. The tool's own parser accepts both: the dry run without `--execute-retire`, the removal with it |
| The export of `598de23` | byte-identical to the commit (503 files), no cache |

## 8. What this report rests on

- **The gates' own reports** (32 to 40), and for L6 to L8 the P4.4 session's reading of the records. I read no
  record for this report, and wrote nothing under `private/`.
- **The live folder** `private/internpilot2/live/`: names, modes and times only.
- **No connection** from my side to the live project or to any hosted service.
- **The full live ref** is not in this report.

## 9. The P4.4 session's review (25 Nov 2026)

**The verdict** on `a65de8c` (report 40), `740bf72` (the release record and its test) and `df2a54f` (this report and
the notes), relayed: "correct as written, nothing to change."

**What the reviewer checked**, by its own account:
- **Report 40:** all 12 record names exist in the evidence folder; every checksum (`3bbf17a6…`, `4c307ffc…`,
  `a2ac897f…`) matches; the times, the counts and section 3's table agree with the records.
- **`740bf72`:**
  - the nine status texts are as decided;
  - from an archive of `df2a54f`, `test_p44_release.py` gives 46 passed. Against the old record (`40873e0`'s), the
    same file fails exactly the changed test;
  - nothing reads the status as a condition: `release.py` never reads it, and the tool's "status" references are
    document statuses and an HTTP status;
  - the whole-suite total (1170 passed, 35 skipped) is my run; the reviewer ran only the release tests.
- **This report:**
  - its two record names exist; `live.env` is mode 600, last changed at 09:45 (names, modes and times only);
  - the retire code matches section 5's expected lines word for word, and writes its record before it removes the
    file;
  - it ran section 5's three blocks exactly as written, each in a real pseudo-terminal (`zsh -f`), on a copy of its
    made-up repository, under its offline guard. The dry run printed "would remove … would keep … (dry run; …)" and
    removed nothing. The removal asked for the ref at the tool's prompt, removed only the made-up `live.env`, kept
    the rest, and filed `live-retired_<time>.json`;
  - the real live folder is untouched, and the export is still byte-identical to `598de23`.
- **The other documents:** the operations notes, plan 31's addendum 15.30, report 32 and the index are accurate.

**Nothing changed** after the review. The owner's one decision, to retire the live password file or keep it, is
with them.

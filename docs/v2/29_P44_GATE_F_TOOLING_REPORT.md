# 29 · P4.4 Gate F: tooling for closing the staging project — offline report

24 Nov 2026 · local branch `p44/gate-d-tooling`. Code commit `9f51708`; this report is in the following docs commit.
Offline only: no hosted connection was opened, nothing under `private/` was written, archived or removed, and the
staging project still exists. Nothing was pushed, merged or deployed.

**Decision: TOOLING READY.** The next steps are the owner's: the two optional page views and the final read-only
record (section 6). Each needs a go-ahead. The deletion itself stays the owner's own act, later.

## 1. What the owner approved (24 Nov 2026)

Plan 28, section 10, with the recommended choices:

1. G-F's scope and order.
2. Delete after the final record (option A).
3. The evidence set: a committed index, a private archive, a branch bundle.
4. The final read-only `ge-status`, with the activity and settings pages opened first.
5. The read-only check after the deletion.
6. Retiring the local staging secrets after that check.
7. The new manifest wording, after the deletion.
8. Removing the six exports at the end.
9. This tooling and its offline tests.
10. A backup of the live project is the owner's own decision and action.

**Still a separate go-ahead each:** the page views, the final record, the check after the deletion, the local
retirement. **Not approved:** anything on the live project, GitHub push, deployment.

## 2. What was built

One script, `scripts/staging_close.py`. Only `gone` contacts anything.

| Command | Run by | Contact | What it does |
|---|---|---|---|
| `index --out <file>` | me | none | Names, sizes and SHA-256 of the evidence and the two config files; run records with phase, start time and counts. No content and no clock: the same files always give the same index |
| `archive` | the owner | none | One `.tar.gz` under `private/internpilot2/archive/`, mode 600, with its SHA-256: the evidence folder, the approval record, the CA certificate, the index and a note. Never overwritten |
| `bundle` | the owner | none | `git bundle` of this branch next to the archive: every commit in one file |
| `verify` | me, or the owner for a copy | none | An archive against the committed index, file by file; a bundle through git |
| `gone` | the owner | the staging database endpoint and API host | After the deletion: one connection attempt and one GET of Auth's public settings with the publishable key. One evidence file |
| `retire` | the owner | none | A dry run by default. With `--execute-retire` it removes `staging.env`, the login files and the synthetic file folders, and records the names |

**The safeguards, each with a test:**

- **The archive never holds a secret.**
  - It refuses while any file contains the database password, a key or a synthetic password, by value.
  - It also refuses on anything with the shape of a key, a token or a connection string.
  - It never takes `staging.env`, a login file, or a file from outside the two staging folders.
- **`gone` passes on one answer only.** The pooler must say it knows no such project, and the API host must no longer
  serve it. These do not pass:
  - a project that still answers, or a refused password;
  - a paused project;
  - a missing network or a timeout;
  - any answer the check does not know, and any HTTP 200.
- **`retire` removes five things and nothing else.** It refuses without a passing `gone` record for this project, and
  without an archive that equals its SHA-256 and holds every earlier evidence file unchanged. It refuses links.
- **The last archive still gets a full scan.** `retire` records the hash of every file it scanned by value. Once the
  secrets are gone, `archive` takes only files with exactly those hashes.

**Two differences from plan 28, both in form only:**

- `bundle` is a command of its own, not part of `archive`, so the bundle can be refreshed after the last commit.
- The retirement record lists the scanned hashes. The tests showed that the final archive could otherwise not prove
  that the approval record and the certificate had been scanned.

## 3. The evidence index

`docs/v2/P44_EVIDENCE_INDEX.json`, generated from today's files and committed with the code.

| | |
|---|---|
| Evidence files | 38: 24 run records and 14 snapshot or plan files |
| Config files | 2: the approval record and the CA certificate |
| Total | 40 files, 2,072,541 bytes |
| What it holds | name, size and SHA-256; for run records also phase, start time, passed and failed |
| What it does not hold | any file content, an email address, a path, the full project ref, a key |

It is regenerated and committed whenever the evidence grows: after the final record, and after steps 6 and 7.

## 4. Offline results on this Mac

Python 3.14.6, `env -i`. "Before" is report 26, section 11.

| Check | Before | Now |
|---|---|---|
| Worker tests without a database | 694 passed, 16 skipped | 740 passed, 16 skipped |
| New tests for this gate | | 46, on a fictional repository |
| `ruff` on the new files | | clean |
| `mypy --strict` on the new script | | no finding; the same 3 older ones in `staging_validate.py` |

- **The database suites and the rehearsals were not rerun.** No database code changed: the new script imports the
  validators and changes none of them. In the new export the G-E scripts and their library are byte-identical to the
  export that ran G-E.
- **Eight safety rules were broken one at a time,** and each made at least one test fail. The broken rules were:
  - `retire` also removing the approval record, or skipping its `gone` check, or skipping its archive check;
  - `gone` passing without a network, on a wrong password, or on a paused project;
  - `archive` skipping the value scan, or taking unscanned files after the retirement.
- **On the real files, read-only:**
  - `index`: 40 files, as in section 3; `private/` unchanged.
  - `retire` without its flag: lists the five things it would remove, and refuses, because no `gone` record and no
    archive exist. Its scan of the 40 files found nothing. Nothing was removed or written.
  - `verify`: refuses, because no archive exists yet.
- **From the export, with every connection and web request blocked:**
  - `gone`: 9 of 9 checks before connecting, then stopped at the one blocked connection attempt;
  - `ge-status`: 9 of 9, then stopped the same way;
  - the web launcher's check for the page views: 11 of 11, nothing started.

## 5. Exports

| Export | For | State |
|---|---|---|
| `build/p44-staging-validator/9f51708` | every G-F command, and the final `ge-status` | 482 files, byte-identical to the commit |
| `build/p44-staging-validator/b7a6597` | the web launcher only: it has the web packages | byte-identical to its commit |

## 6. The next steps, in order (prepared; each on its go-ahead)

`REPO` is `~/code/internpilot-ai`, `PY` its `agents/.venv/bin/python`, `X` the export `9f51708`, and `REF`
`fhesnztfbkaadowriabk`.

**Step 2, optional: the two page views.** Start the launcher from the export `b7a6597` (report 26, section 14.1), sign
in as the owner of run `4bcdc49c`, open `/activity` and `/settings`, and say so with the app still running. I read the
app's page list. Both pages only read.

**Step 3: the final record.**

```bash
PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/9f51708/scripts/ge_validate.py --repo-root ~/code/internpilot-ai --staging-env ~/code/internpilot-ai/private/internpilot2/staging/staging.env --expect-ref fhesnztfbkaadowriabk --expect-server-fingerprint 7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f --phase ge-status
```

Expected: 78 checks, and the end state of report 27, section 3, unchanged.

**Step 4: the first archive and the bundle** (local; no contact).

```bash
PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/9f51708/scripts/staging_close.py --repo-root ~/code/internpilot-ai --expect-ref fhesnztfbkaadowriabk archive
```

```bash
PYTHONDONTWRITEBYTECODE=1 ~/code/internpilot-ai/agents/.venv/bin/python ~/code/internpilot-ai/build/p44-staging-validator/9f51708/scripts/staging_close.py --repo-root ~/code/internpilot-ai --expect-ref fhesnztfbkaadowriabk bundle
```

- `archive` prints 7 checks of its own result; `bundle` prints 2.
- Then I regenerate and commit the index, and run `verify`.
- The owner copies both files from `private/internpilot2/archive/` to a second place. If that place is reachable from
  the Mac, `verify --archive <path>` checks the copy.

**READY TO DELETE** is what I report when the final record passed and equals the recorded end state, the archive
verifies against the committed index, and the bundle verifies.

**Step 5: the deletion,** by the owner in the dashboard, with the four checks of plan 28, section 8.

**Step 6: `gone`.** The command of step 4 with `gone` in place of `archive`. Expected: 11 checks, 9 before connecting
and the two probes. If Supabase answers in a form the check does not know, the result is "not proven", and I read the
stored answers.

**Step 7: `retire`.** First without a flag, as a dry run; then with `--execute-retire`. Expected: 6 checks.

**Step 8: the final archive and bundle,** as in step 4, then the index and `verify`.

**Steps 9 and 10:** the manifest wording, the completion report, and the removal of the exports.

## 7. Risks

- **The real answers of a deleted project are not rehearsed.** Supabase documents the pooler's "not found" answer only
  as a routing failure. The classification is strict on purpose: an unknown answer never passes.
- **`gone` cannot tell deleted from paused.** That stays the owner's statement from the dashboard.
- **The wrong project** remains the gravest risk of the gate. No tool here touches the dashboard or the live project.
- **One machine** until the second copy exists.
- **A paused project** from about 1 Dec, if the final record waits that long.

## 8. Not authorised and not done

The page views, the final record, archiving, deleting the staging project, the check afterwards, removing any local
file, anything on the live project, real data, GitHub push or merge, deployment, email, scheduling, automation and
applications.

## 9. Addendum, 24 Nov 2026: steps 2 and 3 (owner-run)

The owner gave the go-ahead for both and reported both done. Read from the files afterwards:

| When (UTC) | Step | Result | Trace |
|---|---|---|---|
| 01:37:24 to 01:38:04 | 2. The two page views | **not confirmed**: the app ran for 40 seconds and no page was requested | the app's page list is empty; no page was compiled; its log holds start-up lines only |
| 01:38:28 | 3. The final record, `ge-status` | **78/78 PASS**, read-only | `ge-status_20261124T013853Z.json` |

- **The final record equals the last one.** The same 78 checks in the same order, and the same end state as report 27,
  section 3: 4 users, 14 documents (3 uploaded, 3 failed, 8 pending), 7 stored files, 25 audit events. Schema, grants
  and everything outside `public` are as 008 left them.
- **The page views stay open,** as in report 27, section 8. They are optional and change no data. They can still be
  done at any time before the deletion; the trace is the app's page list, and no new record is needed afterwards.
- **No secret** is in the new record, nor in the 40 files the app wrote in this run.
- **The launcher's export is clean again** (`b7a6597` matches its commit).
- **The index was regenerated:** 41 files, 2,092,734 bytes, 25 run records. The only difference is the new record.

**READY TO DELETE, state:**

| Condition | State |
|---|---|
| The final record passed and equals the recorded end state | done |
| The index is committed | done, with this addendum |
| The first archive verifies against the index | waits for the owner's `archive` |
| The bundle verifies | waits for the owner's `bundle` |

## 10. Addendum 2, 24 Nov 2026: step 4, the first archive and the bundle (owner-run)

| When (UTC) | File, under `private/internpilot2/archive/` | Size | Mode |
|---|---|---|---|
| 01:41:16 | `p44_staging_20261124T014116Z.tar.gz`, with its `.sha256` | 299,796 bytes | 600 |
| 01:41:25 | `p44_branch_20261124T014125Z.bundle`, with its `.sha256` | 3,754,784 bytes | 600 |

The folder has mode 700. Checked afterwards, read-only:

- **`verify`, against the index committed in `ee467af`: 9 of 9.**
  - The archive equals its recorded SHA-256 (`77a0f5673e51…`).
  - It holds only `evidence/`, `config/`, `INDEX.json` and `README.txt`, and no env or login file.
  - All 39 evidence files and both config files of the index are in it, byte for byte, and nothing else.
  - The index inside it equals the committed one.
  - Nothing in it has the shape of a secret.
  - The bundle equals its SHA-256 (`003893898941…`), and git accepts it as a complete bundle.
- **Independently of the tool:**
  - the 39 evidence files and the 2 config files in the archive equal the files on disk, name by name and byte by
    byte;
  - no entry holds a secret by value (6 values) or by shape;
  - the archive's headers carry no account name;
  - the bundle's only head is this branch at `ee467af`, the head at that moment.
- **Nothing else changed** under `private/`: the four files above are the only new ones since the final record.

**Decision: READY TO DELETE.**

| Condition | State |
|---|---|
| The final record passed and equals the recorded end state | done (section 9) |
| The index is committed | done (`ee467af`) |
| The first archive verifies against the index | done |
| The bundle verifies | done |

- **Still the owner's, before deleting:** a second copy of the two files and their `.sha256` files, in a place of the
  owner's choosing. If that place is reachable from the Mac, `verify --archive <path>` checks the copy.
- **The deletion** is the owner's own act in the dashboard, with the four checks of plan 28, section 8. No tool here
  performs it, and none can see the dashboard or the live project.
- **Afterwards,** on the owner's go-ahead: `gone` (11 checks expected), then `retire`.
- **Later commits are not in this bundle,** this addendum included. Step 8 writes the final one.

## 11. Addendum 3, 24 Nov 2026: the first `gone` check did not pass

At about 01:44 UTC the owner stated that the staging project was deleted, and gave the go-ahead for the check.

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 01:44:48 | `gone` | **9 passed, 2 failed: the project still answers** | `staging-gone_20261124T014450Z.json` |

- **The 9 checks before connecting passed.** The target was the approved staging project, not a production identifier.
- **The database accepted the connection,** through the pooler, with the staging password. The connection was closed
  at once; nothing was sent.
- **Auth returned the project's settings** (HTTP 200).
- **Conclusion:** at 01:44:48 UTC the staging project existed and served normally. Its deletion is **not confirmed**.
- **Nothing was lost and nothing was removed.** `retire` refuses without a passing `gone` record, and all five local
  staging files are still in place.

**What this can mean. Only the dashboard's project list can tell:**

1. The staging project was not deleted. Then nothing happened, and the deletion can be done when the owner is ready.
2. Its deletion was confirmed moments before, and Supabase had not finished it. Then a second `gone` a few minutes
   later passes.
3. Another project was deleted. The live project `internpilot-dev` must still be in the list. No tool here can check
   that: none ever contacts it.

**Next:** the owner reads the project list. Then either the deletion is done with the four checks of plan 28,
section 8, or `gone` is run again. The local clean-up waits for a passing `gone`.

## 12. Pointer, 24 Nov 2026: the deletion is confirmed

Three more `gone` runs followed. The fourth, at 01:56:44 UTC, passed 11 of 11: the pooler no longer knows the tenant,
and the API host answers HTTP 410, "Project removed." The evidence, the clean-up and what remains are in
`30_P44_GATE_F_CLOSURE_REPORT.md`.

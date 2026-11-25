# 20 · P4.4 Gate D: tooling for migration 007 — offline report

23 Nov 2026 · local branch `p44/gate-d-tooling`, created from `p44/staging-validation` at `2d10cd6`. Code commits
`d4c7e7f` and `734d6c6`; this report is in the following docs commit. The work was done in a separate working copy
(`build/p44-gate-d-tooling`, git-ignored): the Mac checkout is still on `p3/eligibility-scoring` with its untracked files.

Offline only. No hosted connection was opened, to staging or to the live project, and no env file or private data was
read by the tools: the working copy holds none. Nothing was pushed, merged or deployed. 007 and 008 are not applied
anywhere.

**Decision: TOOLING DONE AND TESTED OFFLINE ON POSTGRESQL 16.15. NOT YET READY FOR THE STAGING DRY RUN.**
*Superseded later the same day by the addendum in section 11: the PostgreSQL 17 rehearsal ran and passed, and the
decision is now READY FOR THE STAGING READ-ONLY DRY RUN, which is still not approved.*

- **What is missing for READY:** the staging-like rehearsal on PostgreSQL 17. This Mac has PostgreSQL 16.15 only, and
  the rehearsals compare with measurements taken on PostgreSQL 17 (section 6).
- **What was run instead:** every G-D command, through the pinned CLI, on a PostgreSQL 16.15 cluster built like staging
  (section 5). It passed, and its starting inventory is digest-identical to staging's. It is a smoke test of the
  tooling, not the staging-like proof.
- The read-only dry run on staging is prepared (section 9) but **not approved and not run**.

## 1. What the owner approved (23 Nov 2026)

Report 19, section 6, items 1 to 5, as the report proposes them:

1. 007 as revised in G-C3, with design option A for the worker role (column grants for `service_role`).
2. The deployment rule: 007 gets a version later than 009's; 008 later still.
3. On staging, no committed rollback path and no `migration repair`: a committed undo is a roll-forward.
4. The rollback rehearsal (R2) and the re-apply check stay offline. The tooling can run them on staging inside
   rolled-back transactions, but only with a flag that needs its own approval.
5. The section 4 tooling changes and their offline rehearsal.

**Not approved:** item 6 (one read-only G-D dry run on staging), item 7 ("EXECUTE 007 ON STAGING"), 008, anything on the
live project, GitHub push, deployment, email, scheduling and automation.

## 2. Deployment version and pins (`db/release/sequence.json`)

| Entry | Before | Now |
|---|---|---|
| 009 | status "next: G-C3 (…)" (stale since 21 Nov) | "applied on staging (G-C3, 21 Nov 2026)" |
| 007 | `planned`, no version | in `sequence` after 009: **`20261123050000_007_internpilot2_pipeline.sql`**; status "next: G-D (owner instruction EXECUTE 007 ON STAGING); not applied anywhere" |
| 007 file SHA-256 | `c98959387730…` | unchanged (the SQL was not edited) |
| 007 CLI statement digest | none | `a39a7839e13e66ef878c2edadc4fdb84eb7f5dbbfe9f7534c0a213e1c3d135b4` |
| 008 | `planned`, after 007 | unchanged |
| 007_rollback | not in the manifest | pinned in `reverts` (`c1a60c914002…`), no version: chosen when needed |

- **Version.** `20261123050000` is 23 Nov 2026 05:00 UTC, the hour of the approval, as 009's was chosen. It is later
  than every applied version (`20261121090000`). It is one field in the manifest: changing it before the dry run
  changes nothing else, because the statement digest does not depend on the version.
- **Statement digest.** Measured by pushing 001-006, then 009, then 007 with the pinned CLI 2.122.0 (macOS build) into
  a throwaway PostgreSQL 16.15. In the same run the seven digests already pinned (measured in G-C3 with the Linux
  build on PostgreSQL 17) came out identical, so the digest depends on neither the platform nor the server version.
- **Ordering.** Each CLI dry run listed exactly the next file: 001-006, then 009, then 007.

## 3. Tooling changes, row by row (report 19, section 4)

| Row | State | Where |
|---|---|---|
| 007 file name | From the manifest (`dbcheck.staged_007_name()`); the fixed G-A name is gone | `dbcheck.py`, `sequence.json` |
| Push folder | 001-006 + 009 + 007 through `release.stage`, byte-identical to the pinned sources | `gd_files_check` |
| Identity and CLI checks | Every 007 phase needs `--expect-server-fingerprint`; marker provenance from the G-C1 evidence; API-role isolation; CLI connection-string checks; pinned CLI. All repeated immediately before a push | `gd_entry_checks`, `gd_state_checks`, `main` |
| Dry-run session | Server-enforced read-only for `preflight-007`, `migrate-007` without the flag, `validate-007`, `rehearse-rollback-007` without the flag, and the `revert-007` dry run | `session_read_only` |
| Entry state | History exactly 001-006 + 009 with pinned digests; the G-C3 state checks; whole-database and S0b digests equal the G-C3 execute evidence; refuses when that evidence is missing and never records the current state instead; then saves `S0b_catalogue.json` | `gd_entry_checks`, `gd_record_before` |
| Post-checks | History 001-006 + 009 + 007 with 007's digest; 007's objects; exact grants (29 on 007's objects, 009's result on the rest); audit against `TARGET_007`; only the reviewed exposure; S1 minus 007 = S0b; whole-database comparison; nothing outside `public`; default privileges; transitions = state machine; records | `gd_state_checks`, `gd_post_checks` |
| Read-only authorization | The probe also tries SELECT column by column; expected = 009 matrix plus 007's (`privprobe.target_007`) | `privprobe.py`, `privileges.TARGET_007` |
| "No data" check | Exactly the 51 reference rows of `pipeline_transitions`; every other table empty; no users, no objects | `dbcheck.only_reference_rows` |
| Rollback rehearsal | R1 export always. R2 only with `--rolled-back-ddl`, inside a transaction that is always rolled back, compared with S0b while open. `--execute-rehearsal` and the committed path are removed. Committed undo: `revert-007`, a new migration. No `migration repair` | `phase_rehearse_rollback`, `phase_revert_007` |
| Re-apply check | Same flag, same rule: a second run of 007 inside a rolled-back transaction, inventory = S1 while open | `phase_rehearse_rollback` |
| Hosted-mode test rehearsal | Not part of any dry run. Hosted-mode pytest now also needs `INTERNPILOT_STAGING_ROLLED_BACK_DDL=approved-by-owner-for-this-run`; without it the session ends before any test | `agents/tests/conftest.py` |
| Rehearsals | New `scripts/gd_rehearsal.py`: every G-D command with the pinned CLI on a staging-like cluster, non-superuser `postgres`. `gc0_rehearsal.py` and `gc3_sequence_rehearsal.py` updated for the new sequence | `scripts/` |

Also corrected: `--execute-007` with another phase is now refused before connecting (it was accepted and ignored).

## 4. The G-D commands

Every command also takes `--expect-server-fingerprint`. Check counts are from the smoke rehearsal (section 5).

| Command | Session | What it does | Checks |
|---|---|---|---|
| `--phase preflight-007` | read-only | Entry state; puts S0b, record fingerprints, the whole-database snapshot and the plan on file; manifest and push folder. The CLI is not started | 30 |
| `--phase migrate-007` | read-only | The same, authorization as each API role, CLI checks, CLI dry run: exactly the 007 file pending; proves nothing changed | 37 |
| `--phase migrate-007 --execute-007` | read-write | Only on "EXECUTE 007 ON STAGING". Repeats the checks immediately before the push; one transaction; second dry run empty; all post-checks | 127 |
| `--phase validate-007` | read-only | The post-checks again, from the files written before the push | 64 |
| `--phase rehearse-rollback-007` | read-only | R1 export of the six tables | 55 |
| `… --rolled-back-ddl` | read-write, nothing committed | Also R2 and the re-apply check. On staging: separate approval | 58 |
| `--phase revert-007 --revert-version <UTC>` | read-only | Dry run of the roll-forward undo: exactly the revert file pending | 64 |
| `… --execute-revert-007` | read-write | Separate instruction. R1 export, push of `007_rollback` as a new migration, post-checks: back at S0b, history keeps both | 144 |

**An error before commit:** the file is one transaction, so nothing is applied. The validator confirms that history
still ends at 009, that no 007 object exists and that the grants are unchanged, prints STOP and keeps the evidence.
**An error after commit:** stop and keep the evidence; the owner chooses between `revert-007` and recreating the
disposable project. No automatic retry, reset or rollback.

## 5. Offline results on this Mac

Environment: Python 3.14.6, PostgreSQL 16.15 (Homebrew), Supabase CLI 2.122.0 (macOS build, from the local npx cache),
`env -i` with a scratch HOME. "Before" is the unchanged code at `2d10cd6`, run the same way on the same machine.

| Suite | Before | Now |
|---|---|---|
| Worker tests without a database | 474 passed, 1 failed, 8 not collected | 494 passed, 1 failed, 8 not collected |
| Database tests, 2026 defaults + 009 (staging's profile) | 271 passed, 7 skipped | 284 passed, 7 skipped |
| Database tests, legacy defaults | 268 passed, 10 skipped | 272 passed, 19 skipped |
| Database tests, legacy defaults + 009 | not run | 284 passed, 7 skipped |
| Database tests, 2026 defaults without 009 | 248 passed, 9 skipped, 21 failed | 252 passed, 18 skipped, 21 failed |

Every database run also has 2 modules not collected (section 6). The new skips are the G-D tests that need 009.

- **The remaining failures are not from this change.** The 21 failures on the pre-009 profile are the same 21 tests
  before and after (compared name by name): the reads and writes the 2026 defaults block, the reason for 009, plus one
  test that expects PostgreSQL 17's MAINTAIN. The one worker failure and the collection errors come from a missing
  library (section 6).
- **New tests.** 20 without a database: manifest order and status, a 007 version that sorts before 009, the G-D push
  folder, 12 refusals before connecting, the removed flag, the G-C3 evidence lookup, the plan, the privilege target
  and the grant split. 13 with a database on staging's profile: the 29 grants on every profile, the combined matrix,
  behaviour per role, the read-only probe, an unwanted grant is reported, the whole-database comparison, the
  inventory and the reference rows.
- **Lint and types.** `ruff` clean on every new and changed file, apart from four older findings in two files this
  change touched (two unused `noqa` comments in `agents/tests/conftest.py`, two import-order findings in
  `scripts/gc0_rehearsal.py`), all present before.
  `mypy --strict` on the changed modules and the validator: the same 3 older findings in `staging_validate.py`, none new;
  `gd_rehearsal.py` has none.

**Smoke rehearsal** (`scripts/gd_rehearsal.py --allow-older-server`, PostgreSQL 16.15): **31 of 31 steps, with `en_US.UTF-8` and with `C.UTF-8`**, on the
committed code `734d6c6`.

- Cluster: TLS `verify-full`, bootstrap superuser `supabase_admin`, a non-superuser `postgres` that owns the database and
  runs every command, the 24 measured default-privilege entries (without MAINTAIN, which PostgreSQL 16 lacks).
- Setup through the real commands: connect, marker (37 checks), baseline 001-006 (52 checks). 009 was pushed through
  the CLI directly, because the `privileges-009` command compares with files recorded on PostgreSQL 17.
- **The starting point equals staging's.** The inventory digest after 009 on this cluster is
  `8d9161a7d15a7a28585379691c781da0db467c73e02454ac14d64caf4bcaf37a`, identical to S0b in the G-C3 execute evidence
  from staging. The whole-database digest differs, as it must: a real project has Supabase's own schemas and roles.
- Covered, each with an independent before/after measurement by the script itself:
  - refusals: no fingerprint, another fingerprint, the G-C3 evidence missing, one extra table since G-C3;
  - dry run: read-only, exactly the 007 file pending, nothing changed anywhere;
  - a push made to fail (lock timeout): nothing committed, the validator stops;
  - execute: every post-check; history ends with 007 under its version, digest equal to the pin;
  - a repeat of `migrate-007` and `preflight-007` after 007: refused;
  - `validate-007`: same result from the files; fails visibly when one of them is missing;
  - behaviour as each API role, statement by statement: exactly the 009 + 007 matrix;
  - rollback rehearsal with and without the flag: nothing committed, history included;
  - `revert-007`: refusals, dry run, execute; afterwards inventory, grants, defaults, everything outside `public` and
    the whole-database digest equal the state before 007, and history shows 007 followed by its revert.
- **Observation:** the CLI's dry run also succeeds when its own session is read-only by default, so it writes nothing.

## 6. Not done, not verified

- **The staging-like rehearsal on PostgreSQL 17.** `gd_rehearsal.py` without `--allow-older-server` has never run. On
  PostgreSQL 17 it uses the unmodified measurements and runs the real `privileges-009 --execute-009` command as a
  non-superuser `postgres`, which no earlier rehearsal did locally.
- **The three older rehearsals after their edits.** `gc0_rehearsal.py` (one step changed: `preflight-007` must now be
  refused on the bare baseline) and `gc3_sequence_rehearsal.py` (007 under its real version; new digest step) compile
  but need PostgreSQL 17 to run. `gc3_rehearsal.py` is unchanged.
- **Eleven test modules were not collected here**, before or after, because this Mac's Python environment lacks
  `pdfplumber`: `tests/cli/test_v2_cli.py`, the two in `tests/cv`, `tests/pipeline/test_daily_run.py`,
  `tests/pipeline/test_discovery_bridge.py`, two in `tests/regression`, two in `tests/screening`,
  `tests/db/test_p44_target_guard.py` and `tests/db/test_v2_db_sync.py`. One more test fails for the same reason
  (`test_replay_refuses_unsafe_targets_and_real_data_for_staging`). Of these, only `test_p44_target_guard.py` uses a
  changed module, and only its unchanged `grant_model()`. The totals above are therefore not comparable with report 17's.
- **Hosted paths.** The staging branches of the commands (pooler identity, approved CA, pre-connection checks) are the
  existing G-B/G-C code and were not exercised again: no hosted connection was allowed.
- **No export.** `build/p44-staging-validator/<commit>` was not created for this code. It belongs to the step that makes
  the dry run READY.

## 7. Behaviour changes to know

- **Every 007 phase needs the fingerprint and the G-C3 evidence.** `private/internpilot2/staging_evidence` must still hold
  `privileges-009_20261121T095633Z.json` and the G-C1 bootstrap evidence. Without them the phases refuse.
- **`--execute-rehearsal` no longer exists.** `rehearse-rollback-007` never commits.
- **Hosted-mode pytest needs the extra approval variable** (section 3). This also applies to the later G-E tests.
- **The authorization probe reports column SELECT.** In evidence, `service_role` now shows SELECT on `owner_id` and
  `job_id` of `opportunity_pipeline` next to its 11 UPDATE columns. One older test expectation was updated for this.
- **New evidence files** next to the phase evidence: `S0b_catalogue.json`, `S1_catalogue.json`, `R0_records.json`,
  `R1_export_007_tables.json`, `G-D_plan_007.json`, `G-D_snapshot_before_007.json` and `G-D_outside_before_007.json`.
  The last one was about 0.5 MB on the local cluster and will be larger on a real project.

## 8. Risks and open items

- **Unrehearsed on PostgreSQL 17** (section 6). Until that run passes, a difference between 16 and 17 could still block
  the dry run. A blocked dry run changes nothing on staging; it costs a round.
- **G-D assumes staging holds no data.** Every 007 phase requires an empty pipeline apart from the 51 reference rows.
  With data (G-E) the phases refuse, including `revert-007`, and need a deliberate change first.
- **After a roll-forward revert G-D does not restart by itself.** History then shows 007 and its revert, and
  `preflight-007` refuses. Re-applying needs a decision: a new version for 007, or a recreated project.
- **The pinned CLI talks to its vendor on its own.** Found during this work, not changed by it:
  - It checks for updates on every run (its output says a newer version exists).
  - Its usage telemetry is on by default. It keeps `~/.supabase/telemetry.json` (a device id, a session id,
    `enabled: true`), and the same file exists in the owner's home since the hosted runs of 21 Nov. What it reports is
    the CLI's own behaviour and was not inspected here.
  - The tooling gives the CLI only the database URL and, through `PGPASSWORD`, the password. But
    `targets.supabase_cli_env()` removes every `SUPABASE_*` variable, so `SUPABASE_TELEMETRY_DISABLED` set in a shell
    never reaches the CLI. `DO_NOT_TRACK`, which the binary also recognises, would pass through.
  - The offline runs for this report ran with telemetry on, under a throwaway device id in a scratch home.
  - **Open decision before the next hosted run:** turn telemetry off, either with `supabase telemetry disable` in the
    owner's home or by setting `DO_NOT_TRACK=1` in `supabase_cli_env()`. Neither was done.
- **Carried over from report 19, unchanged:** the worker still connects as the table owner, so column grants do not
  bind it; `is_service_context()` reads the legacy claim; R4 needs data and stays with the offline tests; the plan's
  G-E matrix predates the G-C3 revision; 008 is separate.

## 9. Next steps (prepared; none approved)

1. **Run the staging-like rehearsal on PostgreSQL 17**, where it is installed:

   ```bash
   INTERNPILOT_SUPABASE_CLI=<pinned supabase 2.122.0 binary> \
     python3 scripts/gd_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> --out <summary.json>
   INTERNPILOT_SUPABASE_CLI=<same> python3 scripts/gc3_sequence_rehearsal.py --pg-bin <PostgreSQL 17 bin dir>
   INTERNPILOT_SUPABASE_CLI=<same> python3 scripts/gc0_rehearsal.py --pg-bin <PostgreSQL 17 bin dir>
   ```

   Also the database tests on 17 for the four profiles, and the full worker suite where `pdfplumber` is installed.
2. **Then, on the owner's approval of item 6,** export the code commit and run one read-only dry run on staging. It is
   the report 17 section 9.1 block with the new export path and this last line (`REF` and `FP` as there):

   ```bash
   PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/staging_validate.py" --repo-root "$REPO" --staging-env "$ENVF" --expect-ref "$REF" --phase migrate-007 --expect-server-fingerprint "$FP"
   ```

   It writes `migrate-007_<UTC>.json` and the files of section 7. READY for execution only if every check passes.
3. **Only after "EXECUTE 007 ON STAGING":** the same line with ` --execute-007`. Stop after G-D; 008 is its own decision.

## 10. Not authorised and not done

Any hosted connection, the dry run on staging, 007 or 008 on staging, anything on the live project, real data, GitHub
push or merge, deployment, email, scheduling, automation and applications. `agents/.env` was not read or changed.

## 11. Addendum, 23 Nov 2026, later the same day: the PostgreSQL 17 rehearsal

The owner approved installing PostgreSQL 17 and the PDF library on this Mac. Both were installed, and every offline
run was repeated. The code did not change: the code commit is still `734d6c6`. Sections 1 to 10 are kept as written.

**Decision: READY FOR THE STAGING READ-ONLY DRY RUN** (report 19, item 6). Everything that can be checked without the
staging configuration passes. That dry run is still not approved and was not run, and no hosted connection was
opened. Two preparatory steps wait for the owner's approval of item 6 (section 11.5).

### 11.1 Installed on this Mac

| What | Source | Detail |
|---|---|---|
| PostgreSQL 17.12 | Homebrew bottle `postgresql@17` | A separate keg (81 MB) at `/opt/homebrew/opt/postgresql@17`. No service started; `postgres` on the PATH is still 16.15 |
| Side effects of that install | Homebrew | Newer `krb5` 1.22.3, `lz4` 1.11.1 and `ca-certificates` 2026-11-05 next to the older versions; an unused default data directory `/opt/homebrew/var/postgresql@17` (39 MB). PostgreSQL 16.15 still runs (tests below) |
| `pdfplumber` 0.11.11 | PyPI wheels | With `pdfminer.six`, `Pillow`, `pypdfium2`, `cryptography`, `cffi`, `charset-normalizer` and `pycparser`, into the checkout's git-ignored `agents/.venv`. `pip check` reports no broken requirement |

To undo: `brew uninstall postgresql@17`, delete `/opt/homebrew/var/postgresql@17`, and `pip uninstall` the eight packages.

### 11.2 Rehearsals on PostgreSQL 17.12 (pinned CLI 2.122.0, macOS build)

| Rehearsal | Result |
|---|---|
| `gd_rehearsal.py`, staging-like, no flag | **31 of 31** with `en_US.UTF-8`; **31 of 31** with `C.UTF-8` |
| `gc3_sequence_rehearsal.py` | 21 of 21: the 20 of report 17 plus the new 007 digest step |
| `gc0_rehearsal.py` | 32 of 32, with the changed step: `preflight-007` is refused on the bare baseline |
| `gc3_rehearsal.py` (unchanged) | 32 of 32 with `en_US.UTF-8`; 32 of 32 with `C.UTF-8` |

- **The staging-like run uses nothing adapted.** The measurements from staging are used as recorded, and connect,
  marker, baseline and `privileges-009 --execute-009` run through the real commands as a non-superuser `postgres`.
- **It reproduces staging's own evidence.** Compared with the evidence files of G-C2 and G-C3 from staging:
  - the inventory digest after the baseline is the same (S0, `6193f7466a08…`);
  - the inventory digest after 009 is the same (S0b, `8d9161a7d15a…`);
  - the 009 plan summary and the whole-database change set are identical;
  - `privileges-009 --execute-009` ran 76 checks here and 83 on staging, and the 7 extra are exactly the hosted
    identity and TLS checks. No check ran here that did not run on staging.
- **Check counts per G-D command** are those of section 4. On staging every command adds the hosted identity checks,
  so the dry run should show 44 checks (37 + 7), as G-C3's showed 40 (33 + 7). Expected, not measured.
- **Sequence.** Incremental pushes listed exactly the next file each time (001-006, 009, 007, 008); a fresh database
  given all files at once ends identical; a 007 file versioned before 009 is refused by the CLI.

### 11.3 Tests after the installs

"Before" is the unchanged code at `2d10cd6`, run the same way on the same machine.

| Suite | Before | Now |
|---|---|---|
| Worker tests without a database | 607 passed, 16 skipped | 627 passed, 16 skipped |
| Database 17.12, 2026 defaults + 009 (staging's profile) | 290 passed, 2 skipped | 303 passed, 2 skipped |
| Database 17.12, legacy defaults | 287 passed, 5 skipped | 291 passed, 14 skipped |
| Database 17.12, legacy defaults + 009 | 290 passed, 2 skipped | 303 passed, 2 skipped |
| Database 17.12, 2026 defaults without 009 | 268 passed, 4 skipped, 20 failed | 272 passed, 13 skipped, 20 failed |
| Database 16.15 (pinned), 2026 defaults + 009 | not rerun | 298 passed, 7 skipped |
| Database 16.15 (pinned), legacy defaults | not rerun | 286 passed, 19 skipped |

- **Nothing fails that did not fail before.** The only failures are on the pre-009 profile: the same 20 tests before and after, compared name by
  name. They are the reads and writes the 2026 defaults block, the reason for 009. Staging has 009 since G-C3.
- **Skips.** 15 worker tests need node and LibreOffice to render a CV, which this Mac's working copy does not have.
  One needs the owner's private fixtures, which the working copy does not hold on purpose. The database skips are
  tests for another profile.
- The totals differ from report 17's 622 passed and 1 skipped only by those 15 rendering tests and the 20 new tests.

### 11.4 Still not done

- **No hosted connection**, so the hosted branches of the commands have not run since G-C3.
- **No export and no offline run against the staging configuration.** Report 17 exported its code commit and ran the
  dry-run command once with connections blocked, to prove the pre-connection checks. That reads the staging env file,
  so it was left for the step the owner approves next.
- **The CLI telemetry decision** of section 8 is still open, and the tooling is unchanged. Every rehearsal in 11.2 ran
  with `DO_NOT_TRACK=1` in the environment, which the tooling passes on to the CLI. The command block for the dry run
  will carry that variable as its own line, so the owner decides at the Terminal by keeping or deleting it.

### 11.5 Next gate

The owner's approval of report 19, item 6: one read-only G-D dry run on staging. On that approval: export `734d6c6` to
`build/p44-staging-validator/`, run the dry-run command once with connections blocked, then hand over the command
block for the owner's Terminal. "EXECUTE 007 ON STAGING" stays a separate, later instruction.

## 12. Addendum 2, 23 Nov 2026: the dry-run package

The owner approved report 19, item 6: one read-only G-D dry run on staging. Like every hosted step so far it is run by
the owner, in the owner's Terminal. This section is the package for it. **The dry run had not been run when this was
committed**, and no hosted connection was opened to prepare it.

### 12.1 Export

`build/p44-staging-validator/734d6c6` on the Mac (git-ignored): 458 files, byte-identical to the code commit `734d6c6`,
content and file modes. It holds no env file and no private data.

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
| G-C1 and G-C3 evidence the phase needs | found: `bootstrap-marker_20261120T145652Z.json`, `privileges-009_20261121T095633Z.json` (0 failed, both digests) |
| Manifest, pinned 007 and rollback, push folder | pass; the folder ends with the 009 and 007 deployment files |
| Pinned CLI as the command starts it | `npx supabase@2.122.0` resolves to 2.122.0 from the local cache |

The pre-connection checks read the staging env file and, for the denylist, the identifiers of the production env files,
as every hosted command does. Nothing was written to either.

### 12.3 Command (owner's Terminal on the Mac)

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-staging-validator/734d6c6
PY=$REPO/agents/.venv/bin/python
ENVF=$REPO/private/internpilot2/staging/staging.env
REF=fhesnztfbkaadowriabk
FP=7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f
export DO_NOT_TRACK=1    # turns the CLI's telemetry off for this shell; delete this line to leave it on
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/staging_validate.py" --repo-root "$REPO" --staging-env "$ENVF" --expect-ref "$REF" --phase migrate-007 --expect-server-fingerprint "$FP"
```

`REF` and `FP` are those of report 17, section 9.1. No `--execute-007`: without it the session is read-only on the
server and the CLI only runs `db push --dry-run`.

### 12.4 What to expect

- **44 checks, 0 failed:** the 37 of the rehearsal plus the 7 hosted identity and TLS checks.
- The line `(read-only dry run only; the owner's instruction 'EXECUTE 007 ON STAGING' is needed for --execute-007)`.
- New files in `private/internpilot2/staging_evidence`: `migrate-007_<UTC>.json`, `S0b_catalogue.json`,
  `R0_records.json`, `G-D_snapshot_before_007.json` and `G-D_plan_007.json`. `S0_catalogue.json` from G-C2 is not
  touched.
- **If a check fails** the command prints REFUSED or FAIL and exits non-zero. Nothing is changed on staging either
  way. The most likely cause would be a change on the project since G-C3 (for example Supabase maintenance), which
  blocks for review by design.
- **READY for execution only if every check passes.** Execution stays a separate instruction: "EXECUTE 007 ON STAGING".

## 13. Addendum 3, 23 Nov 2026: the read-only dry run on staging (owner-run)

| When (UTC) | Step | Code | Result | Evidence |
|---|---|---|---|---|
| 23 Nov 06:33:16 | `migrate-007`, read-only dry run | `734d6c6`, from the export | **44/44 PASS; nothing changed** | `migrate-007_20261123T063343Z.json`, `S0b_catalogue.json`, `R0_records.json`, `G-D_snapshot_before_007.json`, `G-D_plan_007.json` |

**Decision: G-D EXECUTION READY.** Every check of the dry run passed. Applying 007 to staging still needs the owner's
separate instruction **"EXECUTE 007 ON STAGING"**. 007 and 008 are not applied anywhere.

The owner ran the command of section 12.3 in the owner's Terminal. The points below were read from the evidence file
afterwards, not from the terminal output.

- **Target.** The Singapore session pooler, port 5432, `verify-full` with the approved CA, not a production
  identifier. The marker is the one G-C1 committed (bootstrap id `03aafecf…`), and the server fingerprint is the
  expected one.
- **Read-only.** The server reported `transaction_read_only=on` for the session before anything else ran.
- **The state is exactly what G-C3 left.**
  - History is 001-006 + 009, and the statements recorded for all 7 equal the pinned digests.
  - The whole-database digest (`ffa493b32dab…`) and the inventory digest S0b (`8d9161a7d15a…`) equal the G-C3 execute
    evidence.
  - Exact grants are 009's; only the reviewed exposure remains; all 24 default-privilege entries are as expected.
  - No 007 object exists; 008 is not applied; no data: 0 rows, 0 users, 0 objects.
  - This is also the first live read of staging since 21 Nov, and it confirms that 009 is applied there.
- **Authorization**, by EXPLAIN only, as `anon`, `authenticated` and `service_role`: equal to the 009 matrix.
- **CLI.** The pinned 2.122.0; a connection string without password and with `verify-full`; its dry run lists exactly
  `20261123050000_007_internpilot2_pipeline.sql`.
- **Nothing changed.** The whole-database snapshot, the inventory and the exact grants are identical before and after.
- **The check list is the predicted one:** the rehearsal's 37 checks plus the 7 hosted identity and TLS checks, in the
  same order.
- **The files on disk are consistent.** The digests recomputed from `S0b_catalogue.json` and
  `G-D_snapshot_before_007.json` equal those in the evidence. Staging's S0b file equals the S0b file of the PostgreSQL
  17 rehearsal row for row. The record fingerprints cover 21 tables with 0 rows.
- **No execution happened.** The evidence holds no push output, and the two files only an execute run writes
  (`S1_catalogue.json`, `G-D_outside_before_007.json`) do not exist.

Not recorded in the evidence, so not verified: whether the run kept `DO_NOT_TRACK=1`.

### 13.1 Execution (prepared; not run; only after "EXECUTE 007 ON STAGING")

The command of section 12.3 with ` --execute-007` appended to its last line.

1. Every check of the dry run again. Identity, state, CLI and push-folder checks are repeated immediately before the
   push.
2. `supabase db push --yes` applies the single 007 file in one transaction, with its privilege self-check and its
   post-check inside; the CLI writes the history row in the same transaction.
3. Second dry run: nothing pending.
4. The post-checks of section 4. Expected: 135 checks, the rehearsal's 127 plus 8 hosted ones. Expected, not measured.

New evidence: `migrate-007_<UTC>.json`, `G-D_outside_before_007.json` and `S1_catalogue.json`.

- **An error before commit:** nothing is applied. The validator confirms that, prints STOP and keeps the evidence.
- **An error after commit:** stop and keep the evidence. The owner decides between `--phase revert-007 --revert-version
  <UTC later than 20261123050000>` (dry run first, then `--execute-revert-007` on a separate instruction) and recreating
  the disposable project. No automatic retry, reset or rollback.
- **Afterwards:** `--phase validate-007` repeats the post-checks read-only at any time. Stop after G-D; 008 is its own
  decision.

### 13.2 Not authorised and not done

007 on staging until the owner's instruction, 008, anything on the live project, real data, GitHub push or merge,
deployment, email, scheduling, automation and applications.

## 14. Pointer, 23 Nov 2026: execution

The owner gave the instruction "EXECUTE 007 ON STAGING" and ran the command of section 13.1 at 06:40 UTC: 135 of 135
checks, as expected there. The run, what it added and what did not change are in `21_P44_GATE_D_COMPLETION_REPORT.md`.

# InternPilot AI 2.0 — Deployment and operation

Nothing in this document has been run on the owner's Mac or against the hosted database for this branch, unless a
line says so. No deployment exists. Live schedules and real email are off and stay off until the owner turns them on
after reviewing the tests.

## 1. Get the branch

The branch `p4/internpilot-2.0` is a local branch in the repository. It is not pushed and `main` is unchanged.

    git log --oneline p3/eligibility-scoring..p4/internpilot-2.0     # what changed
    git checkout p4/internpilot-2.0
    npm ci                                                            # the lock file gained the CV builder's library
    cd agents && .venv/bin/pip install -e ".[dev]"                    # adds pdfplumber (new dependency)

Requirements beyond P3: Node 20+ with the pinned `docx` 9.8.1 (installed by `npm ci`), `pdfplumber` (now in
`agents/pyproject.toml`), and LibreOffice for PDF conversion. On macOS set `SOFFICE_BIN="/Applications/LibreOffice.app/Contents/MacOS/soffice"`. Without these the
daily run still screens and routes postings; it creates no CV and says so in its report.

## 2. Check it

    cd agents && .venv/bin/python -m pytest                           # 672 tests; CV render tests skip without LibreOffice
    .venv/bin/ruff check src && .venv/bin/mypy src
    cd .. && npm run typecheck && npm run lint && npm test

The `next build` command may stop once with a notice that the pinned Next.js version has a security advisory; running it
again completes. Decide separately whether to upgrade Next.js.

## 3. Try the daily run with fictional data

    python3 scripts/v2_daily_run.py --demo --now 2026-11-19T09:00:00+08:00

Fictional candidate, synthetic postings, temporary folder. It prints counts and the folder with the run report, the
dry-run messages and the test CVs.

## 4. Private inputs

All private files live under `private/internpilot2/` (git-ignored). The tools refuse any other location.

| File | Content | Source |
|---|---|---|
| `evidence_registry.json` | CV building blocks; an entry is `approved` only if it appears in a CV the owner submitted or approved | Built from the delivered CVs |
| `screening_profile.json` | Availability, degree level, verified languages and tools, tools recorded as not held, remote and school-approval status, track weights, industries, excluded employers | Owner statements; the `provenance` map says which |
| `history_manifest.json` | Earlier applications and packages with file hashes | Groups A, B, C and the submitted baseline |
| `postings.json` | Postings for a manual run | A read-only source or owner-entered postings |

Track weights and adjacent industries in the profile are provisional values. Review them before relying on the ranking.

## 5. Check the history

    python3 scripts/v2_history_import.py --manifest private/internpilot2/history_manifest.json
    python3 scripts/v2_history_import.py --manifest private/internpilot2/history_manifest.json \
        --plan-out private/internpilot2/history_import_plan.json

Exit code 0 means every file is present with its recorded hash and the counts match the baseline. The plan never marks a
row as submitted.

## 6. Run for real postings (dry run)

    python3 scripts/v2_daily_run.py --postings private/internpilot2/postings.json \
        --profile private/internpilot2/screening_profile.json --registry private/internpilot2/evidence_registry.json \
        --history private/internpilot2/history_manifest.json --state-dir private/internpilot2/run

Outputs under `private/internpilot2/run/`: `state.json` (opportunities, append-only events, outbox),
`run_report_<date>.json`, `review_queue_<date>.md` (what waits for you, grouped by state, with the official link, job key,
CV versions, QA result, earlier record and open points), `cv/<employer_role>/<name>_vN.docx|pdf` with a private
`<name>_vN.record.json` beside them (QA report, statements used, template, registry and JD hashes; never overwritten),
and `outbox/*.eml` (not sent). Running it again with the same inputs changes nothing.

Optional profile field `experience_years` (a floor, with provenance) lets the screening compare stated experience
ranges. Outside an explicit range is EXPERIENCE RANGE MISMATCH: the role waits for you (NEEDS_CONFIRMATION) and no CV
is made automatically, whatever the score; preference wording or the employer's own flexibility statement makes it an
open point instead.

Greenhouse boards (US or EU viewer domain) can be read in the same run, GET only, when you allow live reads (both
switches are needed, the same rule as every other discovery entry point):

    WORKER_MODE=live_readonly ENABLE_REAL_JOB_FETCH=true python3 scripts/v2_daily_run.py --greenhouse https://job-boards.eu.greenhouse.io/<board>=<Company> \
        --profile ... --registry ... --history ... --state-dir private/internpilot2/run

A complete listing closes jobs it no longer shows; a failed or incomplete one closes nothing.

Local database replay (development only): `internpilot.pipeline.db_sync.sync_store(conn, store)` writes a dry-run
store into the proposal 007 tables through `pipeline_transition()`; it refuses any server that is not local.

Postings file: a list of objects with `employer`, `title`, `url` (https) and, where known, `location`,
`location_signal` (`singapore`, `remote_unspecified`, `regional`, `elsewhere`, `unknown`), `requisition_id`,
`description` (the official text; leave it out if it was not read) and `listed` (`false` when the source no longer
shows it).

## 7. What a run does and does not do

| Does | Does not |
|---|---|
| Reads the postings file | Fetch anything from the network |
| Screens, scores and routes each posting | Treat an unknown as eligible |
| Creates up to three CV packages a day and checks them; a CV held back by the cap or by missing tools is made on a later day while the posting is still listed | Overwrite a file or reuse a version number |
| Writes notification files | Send an email |
| Records every step with its evidence | Mark anything as submitted |

## 8. Settings

| Variable | Default | Meaning |
|---|---|---|
| `DAILY_RUN_LOCAL_TIME` | unset | Unset: the P2 schedule (first tick of the UTC day, 08:00 SGT). `09:00`: due from 09:00 in `APP_TIMEZONE`, once per local date |
| `AUTO_TAILOR_MIN_SCORE` | 80 | Lower bound for automatic CV preparation |
| `REVIEW_MIN_SCORE` | 65 | Lower bound of the review queue |
| `MAX_CV_PACKAGES_PER_RUN` | 3 | Cap per run |
| `EMAIL_DELIVERY_MODE` | `disabled` | `disabled` or `dry_run`. No live value exists |
| `SOFFICE_BIN`, `CV_BUILDER_JS` | `soffice`, repository builder | Document tools |

Unchanged and still required: `SUBMISSION_MODE=disabled`, `DAILY_APPLICATION_LIMIT=0`, `WORKER_MODE=dry_run`,
`ENABLE_REAL_JOB_FETCH=false`, `MODEL_CALLS_ENABLED=false`.

The worker's queue does not yet run the 2.0 steps: `scan_daily` still means the P2 listing scan. The daily run above is
started by hand or by a scheduler the owner sets up after review.

## 9. Before enabling anything live

| Step | Needs |
|---|---|
| Hosted storage | Proposal 007 reviewed; staging validation (section 11) passed on a disposable project; then applied to the live project on the owner's instruction, after a backup (see `03_DATA_MODEL_AND_MIGRATION_PLAN.md`). The plan for that last step is `31_P45_LIVE_ROLLOUT_REVIEW_PLAN.md`, approved on 24 Nov 2026. Its offline tooling is built (section 12, report `32_P45_L1_TOOLING_REPORT.md`); no hosted step is approved |
| Real discovery | `ENABLE_REAL_JOB_FETCH=true` on the owner's instruction; sources reviewed; a postings adapter from `jobs` rows to the daily run |
| A schedule at 09:00 SGT | A reviewed scheduler entry on a machine that is on at that time; one supervised run first |
| Real email | Provider, secret in a secret manager, allowlist entry, a live sender with tests, one supervised message |
| Web review pages | Proposal 007 applied; browser check of each owner decision |

## 10. Rollback

- Code: `git checkout p3/eligibility-scoring`; the 2.0 branch can be deleted without affecting other branches.
- Private outputs: delete `private/internpilot2/run/` to start a clean dry run. Earlier packages are not touched by 2.0.
- Database: nothing was applied. After 007, `db/proposals/007_rollback.proposed.sql` removes exactly its objects and
  refuses while an owner-confirmed submission is recorded.

## 11. Staging validation (P4.4)

Records: `11_P44_GATE_A_REPORT.md` (offline hardening), `12_P44_GATE_B_REPORT.md` (staging project setup),
`13_P44_GATE_C0_PREPARATION.md` (marker bootstrap, baseline plan, privilege review),
`14_P44_GATE_C1_BOOTSTRAP_REPORT.md` (marker created on staging), `15_P44_GATE_C2_BASELINE_REPORT.md` (001-006
applied to staging), `16_P44_GATE_C3_009_SECURITY_REVIEW.md` (proposal 009 reviewed offline),
`17_P44_GATE_C3_EXECUTION_PACKAGE.md` (deployment sequence and the 009 execution package),
`18_P44_GATE_C3_COMPLETION_REPORT.md` (009 applied to staging), `19_P44_GATE_D_007_REVIEW_PLAN.md` (the 007 gate
plan), `20_P44_GATE_D_TOOLING_REPORT.md` (the 007 gate tooling and its dry run),
`21_P44_GATE_D_COMPLETION_REPORT.md` (007 applied to staging), `22_P44_008_REVIEW_PLAN.md` (the 008 plan) and
`23_P44_008_TOOLING_REPORT.md` (the 008 gate tooling, offline), `24_P44_008_COMPLETION_REPORT.md` (008 applied to
staging), `25_P44_GATE_E_REVIEW_PLAN.md` (the G-E plan), `26_P44_GATE_E_TOOLING_REPORT.md` (the G-E tooling and each
hosted step), `27_P44_GATE_E_COMPLETION_REPORT.md` (G-E done), `28_P44_GATE_F_REVIEW_PLAN.md` (the G-F plan:
evidence, then deleting the staging project), `29_P44_GATE_F_TOOLING_REPORT.md` (its tooling) and
`30_P44_GATE_F_CLOSURE_REPORT.md` (the project deleted, 24 Nov 2026). Nothing here touches the live project.

- **Targets.** Every tool that can write to a database proves its target first (`agents/src/internpilot/targets.py`).
  Local means this machine, as the server reports it. Staging means the owner's disposable project:
  - configured only in `private/internpilot2/staging/staging.env` with `STAGING_*` names;
  - approved by the owner, with `scripts/staging_target.py approve`;
  - not on the production denylist (`private/internpilot2/targets/production_targets.json`);
  - carrying the `internpilot_env.marker` row, created once by the marker bootstrap (G-C1) on the untouched project,
    with the project ref, a bootstrap id and the server fingerprint (SHA-256 of the cluster's system identifier);
    every later command compares that fingerprint with the server it reached;
  - named on every command that connects (`--expect-ref <ref>`, or `INTERNPILOT_STAGING_REF` for pytest);
  - reached with an explicit host, port 5432, user and database and a filled-in password, over TLS with
    `sslmode=verify-full` against `STAGING_SSLROOTCERT` (the staging project's CA certificate from Database Settings →
    SSL Configuration, kept under `private/`); the approval binds the certificate's SHA-256, and the open connection
    must match the approved endpoint. A failed certificate check fails closed: no retry, no weaker mode.

  `agents/.env` and `apps/web/.env.local` are never staging credentials. The Supabase CLI receives no `SUPABASE_*`,
  `PG*` or `DATABASE_URL` variable from the shell.
- **Commands.** `scripts/staging_validate.py --staging-env <file> --expect-ref <ref> --phase connect |
  bootstrap-marker | rollback-marker | baseline | privileges-009 | revert-009 | preflight-007 | migrate-007 |
  validate-007 | rehearse-rollback-007 | revert-007 | preflight-008 | migrate-008 | validate-008 | revert-008`. Every
  phase except `connect` also needs
  `--expect-server-fingerprint <sha256>` (from the G-B evidence). Writes happen only with `--execute-bootstrap`,
  `--execute-rollback`, `--execute-baseline`, `--execute-009`, `--execute-007`, `--execute-008` or an
  `--execute-revert-…` flag, each on
  the owner's own instruction; without them every phase is a dry run in a session the server keeps read-only. The marker
  bootstrap and its rollback are one transaction each (a dry run is READ ONLY). The baseline needs the marker and an
  otherwise empty project; after a push that stopped part-way, `--resume-baseline` finishes exactly the remaining files
  once the catalogue matches the recorded state. The Supabase CLI is pinned (`supabase@2.122.0`) and receives the
  database password through `PGPASSWORD` only, never as a command-line argument. `--phase connect` writes nothing:
  one READ ONLY transaction, rolled back, with a before/after catalogue comparison.
- **Migration 007 (G-D, docs/v2/19 to 21).** Applied to staging on 23 Nov 2026; applied to the live project on 25 Nov
  2026 (gate L7, docs/v2/38). Since
  then `preflight-007` and `migrate-007` refuse on staging by design, and `validate-007` is the phase to run again.
  The 007 phases start from what G-C3 left and refuse anything else:
  history 001-006 + 009 with the pinned statement digests, and the whole-database and inventory digests recorded in
  the G-C3 execute evidence, which must be in the evidence folder. The push folder is 001-006 + 009 + 007, staged from
  `db/release/sequence.json` under the deployment names; 007's version there is later than 009's.
  - `preflight-007`: the entry state, read-only, without the CLI.
  - `migrate-007`: the same plus the CLI dry run; with `--execute-007` the push and every post-check.
  - `validate-007`: the post-checks again, read-only, from the files written immediately before the push.
  - `rehearse-rollback-007`: an export of the six tables. With `--rolled-back-ddl` it also runs the compensating script
    and a re-apply of 007, each inside a transaction that is always rolled back. On staging that flag needs the owner's
    separate approval, because DDL runs even though nothing is committed.
  - `revert-007 --revert-version <UTC>`: the only committed undo. It pushes `007_rollback` as a new migration, so the
    history keeps 007 and its revert. There is no committed rollback rehearsal and no `migration repair`.
  These phases require an empty pipeline (no data on staging). `scripts/gd_rehearsal.py` runs all of them offline.
- **Proposal 008 (docs/v2/22 to 24).** Applied on staging on 23 Nov 2026; applied to the live project on 25 Nov 2026
  (gate L8, docs/v2/40). Its four phases follow the 007 pattern and start from
  what G-D left: the whole-database and inventory digests recorded in the G-D execute evidence. 008 is the first
  migration since the baseline that writes where Supabase owns the tables, so `preflight-008` and the dry run first
  read the capabilities: creating a policy on `storage.objects`, updating the limit columns of `storage.buckets`, and
  row-level security on `storage.objects`. Outside `public` exactly one policy may differ afterwards; the three bucket
  rows are compared with the expected limits. Once 008 is applied the 007 phases refuse; an undo goes in order,
  `revert-008` first. `agents/src/internpilot/data/inventory_008_2026.json` holds the rows 008 adds;
  `scripts/g008_rehearsal.py --write-expected` regenerates it and a test fails if it is stale.
- **G-E, behaviour with synthetic users (docs/v2/25 to 27).** Done on staging on 23 and 24 Nov 2026; staging now
  holds synthetic data, so the 007 and 008 phases refuse there. `scripts/ge_validate.py` has three phases, each with
  `--expect-server-fingerprint` and a staging env file that also holds the API URL and both keys:
  - `ge-preflight`: read-only. The state 008 left (by the digests in the 008 execute evidence), the services answering,
    new sign-ups off, Storage reporting 008's limits, and the Data API knowing 007's tables and 008's function.
  - `ge-run --execute-ge`: only on the owner's instruction "EXECUTE G-E ON STAGING". Two synthetic users under
    `example.test`, created confirmed through the admin API so no email is sent; user A registered as the app owner;
    the checks of docs/v2/25, section 4, in order; a `--demo` pipeline replay; one worker heartbeat. It keeps what it
    creates, stops at the first failed check, never retries or cleans up, and writes A's login and five synthetic
    files under `private/internpilot2/staging/` with mode 600 for the browser part. A later run uses new users and
    replaces only an owner that an earlier recorded G-E run created.
  - `ge-status`: read-only record of the end state; only data may have changed.
  `scripts/staging_keys.py` puts the two API keys into the staging env file with hidden input (sb_ formats only; legacy
  keys and a swapped pair refused; mode 600; every other setting verified unchanged); `--check-only` writes nothing.
  Once G-E data exists the 007 and 008 phases refuse, by design. `scripts/staging_web.py` starts the web app from an
  export (after `npm ci` there) on 127.0.0.1 with only the browser-safe settings. `scripts/ge_rehearsal.py` runs
  every G-E phase offline against `scripts/ge_emulator.py`, which runs each request inside a local database as
  Supabase's API would; status codes, Auth, signed URLs and the bucket limits are modelled there.
- **G-F, closing the staging project (docs/v2/28 to 30).** The disposable staging project was deleted by the owner
  on 24 Nov 2026 and the deletion confirmed. No staging project exists now: a later one starts again at G-B with a
  new approval, and once `staging.env` is retired every staging command refuses. `scripts/staging_close.py`, with
  `--repo-root` and `--expect-ref`: only `gone` contacts anything, and only the staging endpoints.
  - `index --out <file>`: names, sizes and SHA-256 of the evidence, for `docs/v2/P44_EVIDENCE_INDEX.json`.
  - `archive` and `bundle` (owner-run): the private archive and a `git bundle` of the branch, under
    `private/internpilot2/archive/`. The archive refuses while any file holds a secret and never takes `staging.env`.
  - `verify`: an archive against the committed index, file by file.
  - `gone` (owner-run, after the owner deleted the project in the dashboard): passes only when the pooler knows no
    such project and the API host no longer serves it; it cannot tell deleted from paused.
  - `retire --execute-retire` (owner-run): removes `staging.env`, the login files and the synthetic file folders,
    only after a passing `gone` record and a covering archive. Afterwards every staging command refuses.
  No tool deletes the Supabase project: that is the owner's act in the dashboard (docs/v2/28, section 8).
- **After P4.4: the live project (docs/v2/31 to 41).** Plan 31 was approved on 24 Nov 2026. Every staging tool
  still refuses production identifiers, by design. The live project has its own target and tools
  (`scripts/live_target.py`, `live_rollout.py`, `live_backup.py`, `live_app_check.py`; report 32). Every command on
  it is the owner's own, in their Terminal. Each migration has its own gate: the owner's backup that day, with the
  owner's copy of the stored files and a restore test; a read-only dry run; then the instruction "EXECUTE 009 ON
  LIVE", "EXECUTE 007 ON LIVE" or "EXECUTE 008 ON LIVE", typed at the prompt.
  **009, 007 and 008 are applied on the live project since 25 Nov 2026** (gates L6, L7 and L8, reports 36, 38 and
  40). 009's gate closed with the owner's look at the web app in use. P4.5 is closed by report 41, and
  `db/release/sequence.json` says so.
  - **A later live step** starts from 008's validation, `live-validate-008_20261125T101441Z.json`, from the export
    of `598de23` or a newer reviewed one, with a backup taken that day (report 33: the independent copy by option A,
    an external drive, or option C, an encrypted image in Google Drive, sections 6 and 16).
  - **The reverts** stay possible under their conditions: `revert-008` before `revert-007`; a backup that day that
    holds exactly the data; for 007, its tables holding only the 51 reference rows (reports 37 and 39, section 4).
  - **The live password file was retired** on 25 Nov 2026, at the owner's decision (report 41, section 5; the record
    `live-retired_20261125T140535Z.json`). Every live command refuses until `scripts/live_target.py init` sets it up
    again, the password typed at its hidden prompt. The approval and the bound fingerprint stay valid while the
    endpoint is the same.
  - **`supabase/migrations` still holds 001 to 006 only;** the live history also has 009, 007 and 008, pushed from
    the release record's staged folders. Whether the folder follows is a separate decision.
- **Expected results.** `agents/src/internpilot/data/baseline_001_006_2026.json` is what the baseline must produce on
  the staging project (catalogue after each file, privilege matrix, exact grants); `scripts/gc0_rehearsal.py --pg-bin
  <PostgreSQL 17 bin> --write-expected` regenerates it and the 009 rollback, and a test fails if either is stale.
- **Running from an exported copy.** When the branch is not checked out, export it (`git archive <branch>`) and pass
  `--repo-root <checkout>` to `staging_target.py` and `staging_validate.py`: code comes from the export, the private
  files from the checkout's git-ignored `private/`. The owner tools run on Python 3.10 to 3.14.
- **Offline rehearsal.** `INTERNPILOT_SUPABASE_CLI=<pinned binary> python3 scripts/gc0_rehearsal.py --pg-bin <PostgreSQL
  17 bin>` runs G-C1 and G-C2 end to end on a throwaway TLS cluster with the 2026 default privileges, through the
  same commands, plus the failure, resume, TLS and pre-connection refusal cases. Single phases: `--local-dsn
  "postgresql://postgres@127.0.0.1:<port>/<db>?sslmode=disable"` against a throwaway PostgreSQL with the Supabase stub
  applied (`internpilot.rehearsal.apply_stub`, profile `legacy` or `2026`).
- **Privileges.** Proposal 009 (`db/proposals/009_least_privilege.proposed.sql`; applied to staging in G-C3, not to the
  live project) replaces the grants that the default privileges gave 001-006 with one explicit least-privilege matrix;
  `internpilot.privileges` measures and audits it (`TARGET_009`, and `TARGET_007` for 009 plus what proposal 007 grants
  on its own objects). Database tests take `INTERNPILOT_STUB_PROFILE=2026` and
  `INTERNPILOT_AFTER_MIGRATIONS=db/proposals/009_least_privilege.proposed.sql` to run against either picture.
- **Other staging tools.** `scripts/hosted_check.py --staging-env <file> --expect-ref <ref>` runs the RLS and storage
  checks (no environment-variable default). `scripts/v2_db_replay.py --state-dir <synthetic state folder> --staging-env
  <file> --expect-ref <ref>` replays a pipeline run. Real data is never replayed to staging.
- **Database tests against staging.** Set `INTERNPILOT_STAGING_ENV=<file>` and `INTERNPILOT_STAGING_REF=<ref>`. A bare
  `INTERNPILOT_HOSTED_DSN`, or a missing or different ref, is refused (exit code 4). These tests run DDL inside
  rolled-back transactions on the staging project, which is not part of any read-only dry run. Since G-D they also
  need `INTERNPILOT_STAGING_ROLLED_BACK_DDL=approved-by-owner-for-this-run`, set only with the owner's approval for that
  run; without it the session ends with exit code 4 before any test.
- **Uploads.** Before a document counts as uploaded, the server reads the stored file back and checks it: size, type,
  structure and hash. Proposal 008 (applied on staging only; a test keeps its reasons, size and types equal to the web
  check's) lets
  the app mark a rejected upload failed and remove it, and adds
  bucket limits.

## 12. Live rollout tooling (P4.5; built and rehearsed offline, nothing run on the live project)

Plan `31_P45_LIVE_ROLLOUT_REVIEW_PLAN.md`, report `32_P45_L1_TOOLING_REPORT.md`. Every hosted step is the owner's, in
the owner's Terminal, on its own go-ahead. None is approved yet.

- **A separate path.** The staging tools still refuse the live project. The live tools accept only what the
  production denylist names: `scripts/live_target.py` (`init`, `set-key`, `check`, `approve`, `bind-fingerprint`,
  `retire`; local, no connection) writes `private/internpilot2/live/live.env` with `LIVE_*` names and the approval
  beside it. Evidence goes to `private/internpilot2/live_evidence/`.
- **The commands.** `scripts/live_rollout.py --phase connect` (one READ ONLY transaction), `inventory` (read-only),
  then for each of 009, 007 and 008: `preflight-NNN`, `migrate-NNN` (a read-only dry run without `--execute-NNN`),
  `validate-NNN`, `revert-NNN`. Every gate phase names `--reference`, the evidence file whose recorded state it must
  find. Structure must equal that record; data is recorded and must not move during a push.
- **A terminal, as a guard against mistakes.** Every command of `live_target.py`, every `live_rollout.py` phase on the
  live project (the read-only ones included), `live_backup.py dump` on it and `restore-test` of a live backup refuse
  before they read anything when started from a pipe or a script that sets up no terminal. `approve`,
  `bind-fingerprint` and `retire --execute-retire` also ask for the ref at the tool's own prompt. It is not a
  barrier: any process can open a pseudo-terminal. That hosted steps are the owner's own remains a rule.
- **What a write needs, all together:** the approved target and its bound server fingerprint; `--repo-root` and
  `--expect-ref`; the execute flag; the reference record; `--backup-record`, the record of that day's backup, with a
  passing restore test and exactly the data there is now; a quiet system; no other session's writing transaction
  older than a second and no other session's lock on a table the migrations touch; the owner's phrase, typed at the
  tool's own prompt once the run's checks have passed ("EXECUTE 009 ON LIVE", and so on). For 009 also
  `--app-checkout` and `--rollback-sha256`. For 008 the backup's restore test must have checked the copy of the
  stored files.
- **During and after a push.** The tool's own session is read-only; the CLI writes in its own. A statement of the
  pushed file that waits more than 30 seconds for a lock is cancelled, and its one transaction rolls back. When the
  CLI is stopped (a timeout, Ctrl-C) or a push ends badly, the push's own server session is ended first: the CLI
  sends a migration in one go, so that session could otherwise finish it later. If the tool's own connection is gone
  at that moment, a new one, proven like the first (the approved endpoint, the application's own database, the bound
  fingerprint) and read-only, ends the session; if none can be opened, the outcome stays unknown. A push that writes
  cannot start without this step. Then the CLI is stopped with every process it started. "Not committed" is
  concluded only when no other session of the connecting role is busy; otherwise the outcome stays unknown. An
  intent record is filed before every push, and the run's record is written whatever ends it. A push of unknown outcome means STOP and exit code 3: `validate-NNN`, named
  with either record, finds out from the history; for a revert, the same revert run again as a dry run. While
  another session of the connecting role is busy, both say "not settled yet" instead of "not committed", and are run
  again once it has ended. Nothing retries, resets or rolls back by itself.
- **The backup.** `scripts/live_backup.py dump` (one read-only transaction, then `pg_dump` 17 with that transaction's
  snapshot; password in the environment, never an argument) and `restore-test` (offline, a throwaway cluster without
  a network address, removed at the end). The owner downloads the stored files into `files/<bucket>/` of the backup
  folder; the restore test compares them with the restored dump in counts and digests. Before it dumps, `dump` names
  every table the role may not read and every table where row-level security would stop `pg_dump`.
  `--exclude-table <auth or storage table>` leaves one out by name; both records then say it is not in the backup.
  The inventory (`--phase inventory`) already lists both kinds of table.
- **The web app in use.** `scripts/live_app_check.py --ref <branch> --matrix 009` reads every Data API statement of
  the app from git and compares it with what the signed-in role may do. `migrate-009` runs the same check on the
  checkout the owner names.
- **Offline rehearsal.** `INTERNPILOT_SUPABASE_CLI=<pinned binary> python3 scripts/live_rehearsal.py --pg-bin
  <PostgreSQL 17 bin> [--profile legacy|legacy-functions|mixed] [--model <a recorded inventory state>]` drives every
  command above on a throwaway cluster with synthetic rows and files. `mixed` is the picture the live project most
  likely has since Supabase's change of 30 Oct 2026: older grants on 001-006, new default privileges. `--model`
  builds the cluster from a recorded inventory, its grants copied in from the record (gate L4): its check shows that
  the model is the recorded picture, not that the defaults explain the grants.
- **The rollback of 009 on the live project** is generated from that project's own grants during the dry run and
  pinned by its SHA-256. The committed `009_rollback` is for a new 2026 project and is never staged by the live tool.

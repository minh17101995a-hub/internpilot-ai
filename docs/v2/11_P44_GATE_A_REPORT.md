# 11 · P4.4 Gate A: offline staging safety hardening

20 Nov 2026 · local branch `p44/staging-validation`, created from `9f35ce5` (local `main` and the remote branch
`internpilot-v2` both point to `9f35ce5`). Code commit `b55b90e`; this report is in the following docs commit.

**Decision: READY FOR G-B REVIEW.** Every Gate A item was done and tested offline. No safety blocker remains.

Gate B (creating the disposable Supabase project) is the owner's step and needs separate approval.

## 1. Baseline and boundaries

- **Baseline:** `9f35ce517e8be71fa7493f9ccb3e0d77588159d6` is the head of local `main`, of the integration branch and of `origin/internpilot-v2`.
- **GitHub (read in the browser):**
  - `internpilot-v2` was created at `9f35ce5`;
  - no tag or release exists;
  - no other branch moved.
- **Not done in Gate A:**
  - no push, merge or remote change;
  - no Supabase project created and no hosted database contacted;
  - no deployment and no live job-board read;
  - no scheduler and no email;
  - no application submitted and no application status changed.
- **Unchanged:** existing branches, untracked files, candidate data (327 private files) and application history.
- **Settings:** `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false` and `DAILY_APPLICATION_LIMIT=0`. `EMAIL_DELIVERY_MODE` is unset, so it stays `disabled`.
- **Where tests ran:** the worker and database tests used local throwaway PostgreSQL 16 clusters only. The rehearsal of the staging flow (section 7) also ran against one.

## 2. Changed files (commit `b55b90e`, 24 files)

| Area | Files |
|---|---|
| Target safety | new `agents/src/internpilot/targets.py`; `pipeline/db_sync.py`, `cli/history_import.py`; `agents/tests/conftest.py`, `agents/tests/db/conftest.py` |
| Staging tools | new `scripts/staging_target.py`, `scripts/staging_validate.py`, `scripts/v2_db_replay.py`; `scripts/hosted_check.py` (staging only); `scripts/p2_hosted_validate.py` (pinned CLI) |
| 007 validation | new `agents/src/internpilot/dbcheck.py` |
| Uploads | new `apps/web/src/lib/upload-check/inspect.ts`, `apps/web/src/lib/http/json-body.ts`; `lib/db/profile.ts`, `profile/actions.ts`, `api/profile/cv-upload/route.ts` |
| Proposal 008 (not applied) | new `db/proposals/008_upload_verification.proposed.sql`, `008_rollback.proposed.sql` |
| Tests | new `agents/tests/test_p44_targets.py`, `agents/tests/db/test_p44_target_guard.py`, `agents/tests/db/test_p44_migration_007.py`, `apps/web/tests/uploads.test.ts`; test stub (Supabase's `auth.uid()`, bucket limit columns); pinned CLI assertion |

Applied migrations (`supabase/migrations/001-006`) and proposal 007 are byte-identical to the baseline. `supabase/migrations` is unchanged, so no production tool can push 007.

## 3. Issues found and fixes

### P0: database target safety

| Issue at baseline | Fix |
|---|---|
| `scripts/hosted_check.py` read `agents/.env` and `apps/web/.env.local`, so it wrote to the live project: test users, a temporary app owner (replacing the live owner row), an upload, and an audit cleanup that disables the audit immutability trigger | Staging only: an approved staging target with its marker; it never reads the production env files; the worker step gets a minimal environment, nothing inherited |
| The database test harness accepted any `INTERNPILOT_HOSTED_DSN` and switched the network guard off | Hosted mode needs `INTERNPILOT_STAGING_ENV` (the approved staging file) and a verified marker. A bare DSN, a production identifier or an unapproved target ends the session with exit code 4 before any test runs. Only the staging hosts can be reached |
| `history_import --apply-local` checked the connection string as text: `host=localhost hostaddr=203.0.113.9` passed, and libpq then connects to 203.0.113.9 | The string is read the way libpq reads it (host, hostaddr, multiple hosts, service files, `PGHOST`), and the server confirms it is on this machine |
| There was no staging validator and no command to replay a pipeline run into a remote database | New `staging_validate.py` (section 7) and `v2_db_replay.py`. The replay accepts local or approved staging targets, and refuses any state folder under `private/` for staging (real data) |
| The Supabase CLI was not pinned. `npx supabase` now resolves to 3.2.0, a major version above the 2.122.0 that applied 003-006 | Pinned to 2.122.0 in both validators. npx installs exactly that version without a prompt; the staging validator checks the version before any push |

How `internpilot.targets` works:

- **Local target:** the connection string names only this machine, and the open connection confirms it (loopback address or Unix socket).
- **Staging target, configured only in an explicit env file** that uses `STAGING_*` names. The loader refuses:
  - production setting names in that file;
  - a production env file used as the staging file;
  - a staging file inside the repository but outside `private/`;
  - missing keys;
  - a project ref that differs between `STAGING_PROJECT_REF`, the database URL and the API URL;
  - a local or non-Supabase host.
- **Production denylist:** the explicit file `private/internpilot2/targets/production_targets.json` is required. The identifiers in the production env files are added to it automatically, so the live ref is refused even if the file forgets it. The connection identity of the production database URL is refused as well (inherited credentials).
- **Owner approval:** `private/internpilot2/staging/APPROVED_TARGET.json` records the project's identity (ref, host, port, user, database, API host). Any later change is refused until the owner approves again.
- **The database must prove what it is:** empty (no migration history, no app tables, no marker) before the baseline. After it, exactly one `internpilot_env.marker` row naming this project. The marker table cannot be read by `anon` or `authenticated`.
- **Secrets:** refusal messages and evidence never contain passwords, keys or connection strings, and command output is scrubbed.

### P0: document upload validation

| Issue at baseline | Fix |
|---|---|
| `POST /api/profile/cv-upload` compared `Content-Length` as text: a 75-byte request was refused as "Body too large", while a 100,000-byte body passed | The header is parsed as a number, and the bytes actually received decide, with a stream cap at 65,536 |
| The stored bytes were never checked. Type and size were checked only as declared at registration, and the browser's hash was recorded as given | Before recording a document as uploaded, the server reads the stored object back and checks it (section 6). It records the hash it computed itself |
| A failed or partial upload had no way to leave storage | A rejected upload is never recorded as uploaded, so the app never offers it for download, evidence linking or extraction. Proposal 008 lets the app mark it failed and remove the object, and makes storage enforce the limits itself |

Correction: the profile page uploads through server actions, not through this route. The text comparison therefore affected API clients of `/api/profile/cv-upload` only; the earlier note in the P4.4 plan said the page was affected.

### Findings recorded (no change to permissions)

| # | Finding | Status |
|---|---|---|
| F1 | `is_service_context()` (migration 004) reads only the legacy setting `request.jwt.claim.role`. Calls made with the secret key through PostgREST's JSON claims are therefore not treated as service calls: they fail closed (`UNAUTHENTICATED`). Reproduced locally with a PostgREST-like session (`authenticator` switching roles). Owner calls with JSON claims work | No current code path depends on it (the worker connects directly; the web app uses the owner's session). Decide after staging confirms it |
| F2 | Hosted-mode database tests insert into `auth.users` and switch roles. On Supabase, `postgres` is not a superuser | Triage at G-E: anything the platform refuses is written up, never skipped silently |
| F3 | The worker connects as the table owner, so 007's column grants (written for `service_role`) do not bind it | Known P4.1 residual risk; a dedicated worker role is a candidate hardening step |

## 4. Test results

| Suite | Result |
|---|---|
| Worker and database (local PostgreSQL 16, unprivileged user) | **801 passed, 1 skipped** (baseline 752/1; 49 new: 33 target, 7 database guard, 9 migration 007/008) |
| Lint, types | `ruff check src` clean; `mypy` strict clean (58 files); new scripts and tests lint clean |
| Web | **101 tests** (baseline 83; 18 new upload tests), typecheck, lint, production build pass |
| Production dependency audit | 0 vulnerabilities |
| Private regression (owner's records, local) | PASS |
| Private real-posting screening | 7 of 7; screening output identical to the baseline |
| End-to-end dry run (5 stores) | 27 of 27 checks. Main store identical to the baseline. In the CV scratch stores only the fingerprints of newly built CV files differ, and the CV text is identical (4 PDFs, 4 DOCX) |
| Database replay of the end-to-end store (simulated owner options, rolled back) | identical to the baseline |
| Privacy and credential scan of the new commit | No personal term and no real credential; real project ref absent. Flags were synthetic test values and non-secret settings. Neutral author and committer |
| Failures | none |

## 5. Database safety evidence

Each case below is a test (`agents/tests/test_p44_targets.py`, `agents/tests/db/test_p44_target_guard.py`). Refusal messages are checked never to contain a password, key or connection string.

| Requirement | Tested cases |
|---|---|
| Missing configuration | no staging file; file missing; each required key missing; invalid project ref; denylist missing, invalid JSON or invalid ref |
| Mismatched project ids | database URL names another project; API URL names another project; marker names another project; two marker rows |
| Inherited production credentials | production setting names in the staging file; the production env file used as the staging file; production ref or URL; production ref known only from `agents/.env`; `SUPABASE_DATABASE_URL` and `INTERNPILOT_HOSTED_DSN` in the process environment ignored, with no fallback |
| Unauthorized target changes | not approved; project switched after approval; port or user changed after approval; wrong `--confirm-ref`; replacing an approval without `--replace` |
| Ambiguous targets | multiple hosts; `service=`; `PGSERVICE`; `hostaddr` disguising a remote server; `PGHOST` without a host in the string; pooler user without a ref; conflicting refs |
| Database proves its identity | migrated database without marker refused (expect empty and expect marked); fresh database empty only; marker unreadable by API roles; replay refused before any write |
| Local test commands | `pytest` in hosted mode with a bare DSN, the production env file or a missing file: exit 4 before collection |
| Entry points refuse before connecting | `staging_validate.py` (no target, two targets, remote "local" target, production env file); `hosted_check.py` (no target, production file); `v2_db_replay.py` (no target, `hostaddr` bypass, production URL, real data to staging, unapproved); `staging_target.py` (unapproved, wrong ref) |

Write paths and what protects them:

| Entry point | Writes | Allowed target | Checked before the first write |
|---|---|---|---|
| `scripts/staging_validate.py` | migrations, marker, rollback rehearsal | approved staging, or local rehearsal | empty or marked state; pinned CLI; exact pending list; owner's EXECUTE flags |
| `scripts/hosted_check.py` | test users, temporary owner, upload | approved staging only | marker |
| `scripts/v2_db_replay.py`, `db_sync.sync_store` | pipeline rows | local, or approved staging with synthetic data | server address or marker |
| `history_import --apply-local` | prior opportunities | local only | libpq-style parse plus server address |
| Database tests (hosted mode) | rolled-back transactions | approved staging only | session start: approval; first connection: marker |
| `scripts/p2_hosted_validate.py` | live project, by design | the live project, owner-approved phases only | unchanged checks (owner identity, exact pending list per phase); 001-006 are applied, so every migrate phase stops at its history check; CLI now pinned |
| Worker | live project, by design | the configured project | unchanged; `WORKER_MODE=dry_run`, submissions disabled |

## 6. Upload validation results

Before `mark_candidate_document_uploaded`, the server action reads the stored object back. Checks, in order:

1. **Size:**
   - empty refused;
   - over 10,485,760 bytes refused (an oversized object is refused from its reported size, before its bytes are inspected);
   - a size that differs from the registered one refused.
2. **Type:** the registered type must be allowed. Images are allowed only as receipts.
3. **Structure:**
   - PDF: header `%PDF-1.x` or `%PDF-2.0`, `%%EOF` in the last 2 KB, no `/Encrypt`;
   - DOCX: intact ZIP central directory with `[Content_Types].xml` and `word/document.xml`; refused if it contains `word/vbaProject.bin` (macros), has an encrypted entry, uses an unsafe entry name, or is ZIP64 or multi-disk;
   - PNG: signature, IHDR first, IEND last;
   - JPEG: start and end markers.
4. **Hash:** the server computes SHA-256 and records it. The browser's hash must match it.

| Case | Result |
|---|---|
| 10,485,760 bytes / 10,485,761 bytes | accepted / `too_large` |
| registered size ±1 | `size_mismatch` |
| PNG renamed to PDF; PDF declared as DOCX; text declared as DOCX | `bad_signature` |
| truncated PDF; tiny PDF; missing `word/document.xml`; truncated central directory; end record cut off | `malformed` |
| macro-enabled DOCX | `macro_enabled` |
| encrypted PDF or DOCX entry | `encrypted` |
| `../escape.xml` entry | `malformed` |
| PNG as CV; `text/plain` | `type_not_allowed` |
| browser hash differs | `hash_mismatch` |
| request bodies: 75 bytes accepted (the old bug); 65,536 accepted; 65,537 refused (also with a lying header); header `100000` refused; `abc` or `-1` refused; empty, invalid JSON or invalid UTF-8 refused | as stated |
| after a rejection with 008 applied | marked failed, object removed |
| after a rejection before 008 | stays pending, not removed, never offered |
| object missing in storage | not recorded, nothing removed |

**Proposal 008** (local tests in `test_p44_migration_007.py`):

- `reject_candidate_document()`: owner only; pending rows only; reasons from a fixed list; writes an audit event.
- Storage delete policy: the owner may delete an object only while its row is pending or failed. An uploaded document's object can never be deleted this way.
- Bucket limits: 10 MB and the allowed MIME types.
- Re-runnable. The rollback restores the catalogue exactly, and candidate records stay unchanged.

## 7. Migration 007: commands and offline rehearsal

On the disposable project (G-B to G-D), from the repository root with the agents virtualenv:

```
agents/.venv/bin/python scripts/staging_target.py init-denylist
agents/.venv/bin/python scripts/staging_target.py check   --staging-env private/internpilot2/staging/staging.env --need-api
agents/.venv/bin/python scripts/staging_target.py approve --staging-env private/internpilot2/staging/staging.env --confirm-ref <ref>
agents/.venv/bin/python scripts/staging_validate.py --staging-env private/internpilot2/staging/staging.env --phase connect
  ... --phase baseline                      # dry run: exactly 001-006 pending
  ... --phase baseline --execute-baseline   # owner: "EXECUTE STAGING BASELINE"
  ... --phase preflight-007
  ... --phase migrate-007                   # dry run: exactly 007 pending
  ... --phase migrate-007 --execute-007     # owner: "EXECUTE 007 ON STAGING"; runs validate-007 afterwards
  ... --phase validate-007
  ... --phase rehearse-rollback-007         # rollback inside a transaction, rolled back
  ... --phase rehearse-rollback-007 --execute-rehearsal   # commit the rollback, re-apply 007, compare with S1
```

How the validator stages and checks 007:

- 007 is staged in a temporary project folder as `20261120000000_007_internpilot2_pipeline.sql` (byte-identical to the proposal). The baseline push uses a folder that holds only 001-006.
- Evidence (JSON, no secrets) goes to `private/internpilot2/staging_evidence/`:
  - S0 and S1 catalogue snapshots;
  - R0 record fingerprints;
  - R1 export.

**Offline rehearsal of the whole flow** (20 Nov 2026): throwaway PostgreSQL 16 with the Supabase stub, the pinned CLI 2.122.0 itself, and `--local-dsn` (a local rehearsal needs `?sslmode=disable` in the URL).

| Phase | Result |
|---|---|
| connect | 2/2 (state `empty`) |
| baseline, dry run | 3/3 (pending list exactly 001-006) |
| baseline, executed | 11/11 (CLI push; history 001-006; RLS on every table; three private buckets; no 007 object; S0; marker) |
| baseline again | refused: the database is not fresh |
| preflight-007 | 5/5 (history exact; no 007 object; additive; catalogue equals S0) |
| migrate-007, dry run | 8/8 (pinned CLI; staged copy identical; pending list exactly 007) |
| migrate-007, executed, with validate-007 | 45/45 (history 001-007; tables, functions and triggers; RLS; policies; privilege matrix for anon, authenticated and service_role; trigger functions; 51 transitions equal the state machine; nothing outside 007 changed; records unchanged) |
| rehearse-rollback-007, in a transaction | 4/4 (R1 export; R2 catalogue equals S0; records unchanged) |
| rehearse-rollback-007, executed | 6/6 (R2 committed; R3 re-applied 007, catalogue equals S1) |
| validate-007 after the rehearsal | 35/35 |
| synthetic replay (`--demo` store) | 9 jobs, 25 transitions; second replay 0 new; `hostaddr` bypass refused |
| rehearse-rollback-007 with an owner-confirmed submission | R4: `ROLLBACK_REFUSED` (3/3) |

The local tests cover items 1-8 of the brief against the same `dbcheck` code:

1. compatibility with 001-006;
2. preflight;
3. schema and RLS;
4. owner, stranger, anonymous, worker and service role in both claim forms;
5. transitions with mandatory evidence and owner-only targets;
6. append-only history and idempotency;
7. existing records protected through apply, re-apply, rollback and re-apply;
8. rollback refused while an owner statement exists.

Permissions were not weakened.

## 8. Outstanding risks

- **Platform differences only staging can show:**
  - `postgres` is not a superuser on Supabase;
  - privileges on the `auth` schema;
  - PostgREST claims (F1).
- **Proposal 008 is not applied anywhere.** Until it is, a rejected upload stays pending (never offered) and its object stays in the owner's private folder. Recommended at G-D after 007, with the same pattern; the validator has no 008 phases yet.
- **Before G-B, the owner must create on the machine that runs staging:** the denylist file (`init-denylist`), the staging env file and the approval.
- **GitHub:**
  - remote `main` shares no history with local `main`;
  - the default branch is `p2/job-scout`;
  - three apps have access to all repositories. Vercel has no project for this repository; Claude and the Codex connector act only on request.
- **The CLI pin (2.122.0) is deliberate.** Any upgrade needs a recorded rehearsal first.
- **Still open from earlier gates:** development-tool advisories (development dependencies only) and the live check of the EU Greenhouse boards.

## 9. Recommended G-B procedure (owner)

1. Review this branch locally: `git log 9f35ce5..p44/staging-validation` and `git diff 9f35ce5 p44/staging-validation`. It stays unpushed until you decide.
2. Create the disposable project in the Supabase dashboard:
   - name `internpilot-staging-<date>`, same region as the live project, PostgreSQL 17, a new database password;
   - no GitHub or Vercel integration, no custom SMTP;
   - new sign-ups off.
3. Run `staging_target.py init-denylist`. It writes the live identifiers, never credentials.
4. Write `private/internpilot2/staging/staging.env` with `STAGING_PROJECT_REF`, `STAGING_DATABASE_URL` (session pooler), `STAGING_SUPABASE_URL`, `STAGING_SECRET_KEY` and `STAGING_PUBLISHABLE_KEY`. Leave `STAGING_OWNER_USER_ID` empty for now.
5. Run `staging_target.py check --need-api`, then `approve --confirm-ref <ref>`.
6. G-B exit criterion: `staging_validate.py --phase connect` passes (state `empty`).
7. G-C, on your instruction "EXECUTE STAGING BASELINE": the baseline dry run, then `--execute-baseline`.
8. G-D, on "EXECUTE 007 ON STAGING": preflight, dry run, `--execute-007`, the rollback rehearsal (dry run, then executed), then validate-007. Proposal 008 if approved.
9. G-E: `hosted_check.py --staging-env …`, a replay of a `--demo` store, the web app run locally against staging (never deployed), then F1 and F2 triage.
10. G-F: save the evidence and delete the project.

Next approval requested: **G-B**, the owner's creation of the disposable project.

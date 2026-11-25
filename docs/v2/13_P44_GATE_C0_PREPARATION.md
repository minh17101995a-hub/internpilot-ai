# 13 · P4.4 Gate C0: offline bootstrap and baseline preparation

20 Nov 2026 · local branch `p44/staging-validation`, code commit
`73351ae4adc4202e47361542cd190a3f8786b5c7` (`73351ae`); this report is in the following docs commit. Nothing was
pushed, merged or deployed. No hosted database was contacted during G-C0. Follow-up for the owner's G-C1 review:
code commits `a9497e095e440d192a814852d3b25e4f4ea4553c` (`a9497e0`) and `b86da67e86a9d7eb2291561684559d340c05cf49`
(`b86da67`), section 10; the commands in section 7 use `b86da67`.

**Decision: READY FOR G-C1 APPROVAL.**

- The marker bootstrap, its rollback and the baseline 001–006 procedure are implemented and pass every local test.
- The full offline rehearsal passes 29 of 29 steps: TLS `verify-full` through the pinned Supabase CLI, the failure,
  resume and TLS cases, and the refusals that must happen before any connection.
- One finding needs a separate owner decision after G-C2, not before G-C1. On a 2026 project, migrations 001–006
  leave the web app unable to read its own tables, while the Data API roles keep TRUNCATE. Proposal 009 fixes this
  (sections 5 and 9).

G-C1 runs only on the owner's instruction **EXECUTE STAGING BOOTSTRAP**. G-C2 runs only on its own instruction
**EXECUTE STAGING BASELINE**.

Project refs are shortened in this file; the full staging identity is in the git-ignored
`private/internpilot2/staging/APPROVED_TARGET.json`. No credential and no candidate data appear here.

## 1. Scope and boundaries

- **Done (approved):** local development and tests, local PostgreSQL rehearsals, documentation, and one local
  commit on the G-C preparation branch.
- **Not done (each needs its own approval):**
  - any hosted write, the marker on Supabase, migrations 001–008 on Supabase;
  - security changes on staging or on the live Sydney project (proposal 009 is a file only);
  - any production access, GitHub push or merge, deployment, scheduler, email, application changes.
- **Unchanged:**
  - migrations 001–006 (byte-identical to `main` `9f35ce5`) and proposals 004–008;
  - the production denylist;
  - the Sydney project, which was never contacted.

## 2. Implementation changes (`73351ae`)

| Area | Change |
|---|---|
| `agents/src/internpilot/bootstrap.py` (new) | **Marker bootstrap and rollback.** One transaction each, with identity checks (endpoint, TLS, server fingerprint), emptiness checks, the marker, and post-checks. Also the read-only checks of what 001–006 need from the connecting role. |
| `agents/src/internpilot/targets.py` | **New marker format and checks.** <br>• The marker is created with strict DDL and holds project ref, bootstrap id and server fingerprint; RLS is on and there are no grants. <br>• `server_fingerprint()` computes SHA-256 of `pg_control_system().system_identifier`. <br>• `staging_state()` reads the new format. <br>• `verify_staging_connection(expect="marked")` now refuses if the marker's fingerprint is not the connected server's. |
| `scripts/staging_validate.py` | **New and changed phases.** <br>• New phases `bootstrap-marker` and `rollback-marker`. <br>• `--expect-server-fingerprint` is required for bootstrap, rollback and baseline. <br>• The baseline now needs the marker and an otherwise empty project, and checks its result against the rehearsed expectation. <br>• `--resume-baseline` added. <br>• The CLI receives the password only via `PGPASSWORD`, never on the command line. <br>• Misplaced execute flags are refused. <br>• Two runs in the same second keep separate evidence files. |
| `agents/src/internpilot/privileges.py` (new) | **Privilege tools.** <br>• Measured privilege matrix for PUBLIC/anon/authenticated/service_role (`has_*_privilege`). <br>• Audit against a target, and target-independent exposure flags. <br>• `TARGET_009`. <br>• Exact-grant snapshot and restore SQL, used to generate and verify the 009 rollback. |
| `agents/src/internpilot/rehearsal.py` (new) | **Rehearsal support.** <br>• The Supabase stub in two default-privilege profiles: `legacy` (the live project) and `2026` (the staging project, as measured in G-B, with pgcrypto in `extensions`). <br>• Migrations applied one file per transaction. <br>• `expected_baseline()`. |
| `agents/src/internpilot/data/baseline_001_006_2026.json` (new) | **What G-C2 must produce on staging.** It holds: <br>• the catalogue digest after each file; <br>• the final catalogue; <br>• the privilege matrix; <br>• the exact grants. <br>A test fails if it is stale. |
| `db/proposals/009_least_privilege.proposed.sql` (new) + `009_rollback.proposed.sql` | **Proposal 009, not applied anywhere.** It is the explicit least-privilege matrix for the 001–006 objects (section 5). The rollback is generated and verified. |
| `agents/src/internpilot/dbcheck.py` | The catalogue snapshot ignores extension member functions (pgcrypto in `public` on a bare server). |
| `scripts/gc0_rehearsal.py` (new) | End-to-end offline rehearsal (section 6.3). `--write-expected` regenerates the recorded expectation and the 009 rollback. |
| Tests | **New tests.** <br>• `test_p44_bootstrap.py` (27 tests). <br>• `test_p44_privileges.py` (15 tests). <br>• Marker tests updated. <br><br>**Adapted tests.** Denial tests now expect the denial of the grant model the database is in: legacy → RLS; 2026 or 009 → `permission denied`. Three owner-function tests read package and application state as the table owner, because the browser never reads those tables. A strict expected failure documents 007's service-role gap (section 5.4). |

## 3. G-C1 marker bootstrap

### 3.1 Why a separate bootstrap

The marker proves that a database is the approved disposable project. It cannot exist before the project's first
write, so it is created by this narrowly scoped procedure. The procedure writes nothing unless the database first
proves, inside the same transaction, every point below. Target verification is never disabled.

| Proof | How |
|---|---|
| Approved configuration | **Before any connection:** <br>• `--expect-ref` typed by the owner equals the staging env file and the approval; <br>• production names and denylist checked first; <br>• explicit host, port 5432, user `postgres.<ref>` and database; <br>• `sslmode=verify-full`; <br>• the CA file's SHA-256 equals the one bound into the approval; <br>• the password is filled in. <br>Six pre-connection checks, all printed. |
| Approved endpoint over TLS | `assert_connected_as`: host, port, user and database of the open connection, plus `ssl_in_use`. |
| Approved cluster | **Server fingerprint.** <br>• It is SHA-256 of the cluster's system identifier and must equal `--expect-server-fingerprint`, typed by the owner (G-B evidence, section 7). <br>• The identifier is fixed when the cluster is created and is unique to it. <br>• It does not depend on the pooler address, host name or version string. |
| Untouched project | **All of these, measured in G-B:** <br>• no `internpilot_env`; <br>• no migration history; <br>• `public` empty (relations, functions, types); <br>• no policy anywhere; <br>• no bucket, object or auth user; <br>• only Supabase's six event triggers; <br>• no all-tables publication; <br>• default privileges exactly as measured (TRUNCATE, REFERENCES, TRIGGER, MAINTAIN for the API roles on new tables; nothing on sequences or functions). <br>Not a read replica, PostgreSQL ≥ 17. |

### 3.2 Procedure

The dry run (the default) is one READ ONLY transaction that runs the identity and emptiness checks and writes
nothing.

`--execute-bootstrap` runs one transaction with `lock_timeout` 5 s and `statement_timeout` 120 s:

1. `pg_try_advisory_xact_lock`: two bootstraps or rollbacks never run at once.
2. All checks of section 3.1, re-run inside this transaction, immediately before the first write.
3. ```sql
   create schema internpilot_env;            -- strict: fails if anything by that name exists
   comment on schema internpilot_env is '…disposable staging project. Not application data.';
   create table internpilot_env.marker (kind text primary key check (kind = 'disposable-staging'),
     project_ref text not null check (project_ref ~ '^[a-z0-9]{20}$'), bootstrap_id uuid not null unique,
     server_fingerprint text not null check (server_fingerprint ~ '^[0-9a-f]{64}$'),
     created_at timestamptz not null default now());
   alter table internpilot_env.marker enable row level security;
   revoke all on schema internpilot_env from public, anon, authenticated, service_role;
   revoke all on table internpilot_env.marker from public, anon, authenticated, service_role;
   insert into internpilot_env.marker values ('disposable-staging', <ref>, <new uuid>, <fingerprint>, now());
   ```
4. **Post-checks in the same transaction:**
   - the database reads "marked with this ref, this bootstrap id and this fingerprint";
   - the schema holds exactly the table and its two indexes;
   - PUBLIC, anon, authenticated and service_role have no USAGE/CREATE on the schema and no privilege on the table
     or its columns;
   - RLS is on, and the table is in no publication;
   - everything else is still untouched.
5. COMMIT only if every check passed; otherwise ROLLBACK, so nothing remains. A new transaction then confirms the
   committed marker.

The marker is not exposed through the Data API in two ways. The API roles hold no privilege on it, and
`internpilot_env` is not one of the schemas the Data API serves.

**Evidence** (redacted JSON in `private/internpilot2/staging_evidence/bootstrap-marker_*.json`):

- every check;
- the bootstrap id, which is needed for a rollback;
- the server fingerprint;
- the SHA-256 of the marker DDL;
- a "baseline capabilities" note (section 4.1, item 3).

### 3.3 Rollback (before G-C2 only)

`--phase rollback-marker --bootstrap-id <id> [--execute-rollback]` runs one transaction. It removes the marker only
if all of these hold:

- it is exactly one marker of this project;
- its bootstrap id matches;
- its fingerprint is this server's;
- the schema holds nothing else;
- there is no migration history and `public` is empty.

It then runs `drop table internpilot_env.marker; drop schema internpilot_env;` (RESTRICT) and checks that the
database reads "empty" again.

After the baseline, the rollback is refused. Removing the marker would leave an application schema that no staging
tool accepts; the recovery is then a new disposable project (section 4.5).

## 4. G-C2 baseline 001–006

### 4.1 Ordered plan

1. **Preconditions (read-only, every check printed):**
   - the marker of this project and server;
   - the server fingerprint equals `--expect-server-fingerprint`;
   - an otherwise empty project (section 3.1 with the marker present);
   - **capabilities of the connecting role** (blocking here; only noted in G-C1):
     - may create policies on `storage.objects`, as owner or member of the owning role (002, 004);
     - may insert buckets (002);
     - may reference `auth.users` (001);
     - `auth.uid()` and `storage.foldername(text)` exist;
     - pgcrypto is installed outside `public`.
2. **CLI pinned:** `supabase --version` must report `2.122.0`.
3. **Staged project:** a temporary folder with byte-identical copies of the six files (hashes compared).
   `supabase/migrations` is never changed.
4. **Dry run:** `supabase db push --dry-run`. It must list exactly 001–006, in order. It writes nothing; this was
   checked in G-C0, and the CLI does not even create its history schema in a dry run.
5. **Execute** (only with `--execute-baseline`):
   - re-run the preconditions immediately before the push;
   - `supabase db push --yes`;
   - a second dry run must list nothing.
6. **Post-verification:** section 4.4.
7. **Evidence:** every check, the S0 catalogue (`S0_catalogue.json`, for the 007 phases), and the exposures
   recorded until 009.

Never used: `db reset`, `migration repair`, `--include-all`, `--include-roles`, `--include-seed`, any force option.

### 4.2 Pinned CLI and TLS: verdict

The pinned CLI keeps TLS `verify-full` without weakening it. **Verdict: the baseline stays on the CLI.**

| Measured with `supabase 2.122.0` against local TLS clusters (rehearsal steps 10–13, 18–25) | Result |
|---|---|
| `--db-url …?sslmode=verify-full&sslrootcert=<CA>&gssencmode=disable` against the right CA and host name | connects; dry run and push work |
| Server certificate from another CA | refused (exit 1), no fallback |
| Certificate for another host name (`127.0.0.1` vs `localhost`) | refused (exit 1) |
| Server without TLS | refused (exit 1), no plaintext fallback |
| Password | read from `PGPASSWORD` when the URL has none. The tools now pass it that way, so it never appears in process arguments. |
| Failure semantics | one transaction per file, together with its history row: a failure in file 004 left exactly 001–003 applied and 004 not at all |
| History written by a push | `supabase_migrations.schema_migrations` (version, name, statements) and its primary key; the API roles have no access |

The CLI suggests `sslmode=disable` on TLS errors; that advice is never followed. The fallback (not needed) would be
the same SQL applied file by file with psycopg under the identical verified connection. Such a runner would have to
write the history rows the CLI expects, and it is documented only.

### 4.3 Expected object inventory

The expected inventory is recorded in `agents/src/internpilot/data/baseline_001_006_2026.json`. It was measured on
PostgreSQL 17.12 with the staging project's default privileges.

| After | Catalogue digest (first 12) | Objects added (cumulative totals at the end) |
|---|---|---|
| stub (empty project) | `da07dc609cec` | none in `public` |
| 001 initial | `103f0474351e` | 12 tables, RLS and owner-select policies |
| 002 p0 review | `5b62dc7ab5eb` | `app_owner`, `work_items`, `execution_permissions`, `candidate_documents`; owner functions; 3 private buckets; 3 storage policies |
| 003 p2 scout | `242b53234039` | (small additive change) |
| 004 candidate history | `b66918576a17` | `import_batches`, `prior_opportunities`, `prior_opportunity_events`, view `confirmed_prior_applications` |
| 005 fact review audit | `35947a99f2f4` | `evidence_fact_reviews` |
| 006 origin trust | `6193f7466a08` | `evidence_fact_origin_exceptions` |

Totals at the end:

- 22 relations (21 tables, 1 view) and 314 columns;
- 179 constraints and 63 indexes;
- 18 triggers (14 trigger functions);
- 44 functions (26 SECURITY DEFINER, all with a pinned `search_path`);
- 28 policies (25 on `public`, 3 on `storage.objects`);
- 3 sequences and 3 buckets.

### 4.4 Post-verification (all must pass)

- **History:** exactly 001–006, with versions and names.
- **Catalogue:** equals the recorded one (tables, columns, constraints, indexes, triggers, functions with body hashes,
  policies including storage, table/column/function grants).
- **Privileges:** the matrix and the exact grants of PUBLIC/anon/authenticated/service_role equal the rehearsal. This
  also proves the hosted defaults behave as rehearsed.
- **Marker:** unchanged (same bootstrap id).
- **No other objects:**
  - no 007 objects;
  - no extension objects in `public`;
  - no API role can reach `internpilot_env` or `supabase_migrations`.
- **Recorded, not failed:** the known exposures of the 2026 defaults (55, section 5.1).

Per-migration validation follows from the recorded digests. After any stop, the digest of the hosted catalogue
identifies exactly how many files are in. For a full diff, the expected state at any step can be regenerated locally.

### 4.5 Failure and recovery

| Situation | What remains | Recovery |
|---|---|---|
| A precondition fails | nothing was pushed | Stop and review. Never weaken a check. |
| The push stops in file *k* (network, timeout, server error) | files 1…*k*−1 applied; file *k* rolled back as a whole (one transaction per file) | `--resume-baseline`, dry run first. It needs the marker and fingerprint, a history that is a strict prefix of 001–006, and a catalogue digest equal to the recorded state after *k*−1 files; then exactly the remaining files must be pending. |
| A file fails for a reason that would repeat (e.g. a missing Supabase capability) | as above | Do not resume. Applied migrations cannot be changed, so: recreate the disposable project, with a new G-B identity and approval, then G-C1 again. |
| Post-verification fails after a successful push | 001–006 applied | Stop and compare the differences. The project stays disposable, and nothing reaches production. |

**Limitations:**

- There is no rollback of 001–006 on staging; recreating the project is the clean undo.
- The marker rollback exists only before G-C2.
- Resume relies on the catalogue matching the local rehearsal byte for byte. Any environment difference means
  recreating the project instead.

## 5. Privilege review

### 5.1 What 001–006 produce on each kind of project

Measured on PostgreSQL 17; R W D = SELECT/INSERT·UPDATE/DELETE; T x t m = TRUNCATE, REFERENCES, TRIGGER, MAINTAIN.

| | Live project (legacy defaults; local approximation, Sydney never contacted) | Staging after G-C2 (2026 defaults, as measured in G-B) |
|---|---|---|
| anon on the 16 tables from 001/002 | everything (R W D T x t m; approvals and audit_events without UPDATE, DELETE, TRUNCATE) | T x t m (approvals and audit_events: x t m) |
| authenticated on the same tables | everything except explicit revokes (002: approvals/audit_events UPDATE/DELETE/TRUNCATE; table-level evidence_facts/job_sources UPDATE; candidate_profiles INSERT/UPDATE) | T x t m only: **no SELECT**. The web app cannot read `jobs`, `job_sources`, `evidence_facts`, `candidate_profiles`, `candidate_documents`, `audit_events`, `agent_runs`, `work_items` or `app_owner`. |
| service_role on the same tables | everything (BYPASSRLS) | T x t m (BYPASSRLS) |
| Tables from 004–006 | explicit SELECT for authenticated; legacy ALL for service_role on most | explicit SELECT for authenticated; service_role SELECT only where granted explicitly |
| Sequences (3) | anon/authenticated/service_role USAGE, SELECT, UPDATE on two of them | none |
| Column grants (both) | evidence_facts INSERT (5 columns) and UPDATE (3 columns); job_sources UPDATE (config) | same |
| Functions (both) | 28 authenticated, 30 service_role, `is_owner()` also anon; 14 trigger functions with PostgreSQL's default PUBLIC EXECUTE (11) | same |
| Schema `public` | USAGE for PUBLIC and the API roles, no CREATE | same |
| RLS | on for every table; every policy `TO authenticated`; TRUNCATE is never filtered by RLS (shown by a test on both profiles) | same |

The local legacy profile reproduces table and sequence defaults; whether Sydney also grants function EXECUTE through
its default privileges cannot be verified without reading production, which is out of scope.

**Compatibility differences (2026 defaults, no 009).** The DB suite has 20 failures, every one a browser-role read or
write on a table the web app uses:

| Table | Failures |
|---|---|
| `evidence_facts` | 18 |
| `work_items` | 6 |
| `candidate_documents` | 6 |
| `job_sources` | 4 |
| `candidate_profiles` | 4 |
| `audit_events` | 2 |

On the hosted project, `scripts/hosted_check.py` would fail the same way after G-C2.

**Exposures recorded after the 2026 baseline (55):**

- TRUNCATE/REFERENCES/TRIGGER/MAINTAIN for anon, authenticated and service_role on every table (54 entries);
- anon EXECUTE on SECURITY DEFINER `is_owner()`.

None of these is reachable through the Data API: PostgREST issues no TRUNCATE, TRIGGER or LOCK. They are
defence-in-depth gaps on a project that holds no real data.

### 5.2 Explicit least-privilege matrix (proposal 009)

Principle: only privileges that a migration grants explicitly, or that the web app's own statements need. Nothing
comes from default privileges.

| Role | Tables and views | Columns | Sequences | Functions |
|---|---|---|---|---|
| PUBLIC | none | none | none | none (trigger functions lose the PostgreSQL default) |
| anon | none | none | none | `is_owner()` (explicit in 002; reviewed exception, candidate for removal) |
| authenticated (RLS owner-only) | SELECT on the 9 tables the web reads (`agent_runs`, `app_owner`, `audit_events`, `candidate_documents`, `candidate_profiles`, `evidence_facts`, `job_sources`, `jobs`, `work_items`), plus 004–006's explicit SELECT (`confirmed_prior_applications`, `evidence_fact_origin_exceptions`, `evidence_fact_reviews`, `import_batches`, `prior_opportunities`, `prior_opportunity_events`) | evidence_facts INSERT (owner_id, profile_id, category, claim, source_ref), UPDATE (category, claim, source_ref); job_sources UPDATE (config) | none | the 28 explicit owner/helper functions (unchanged) |
| service_role | SELECT on `confirmed_prior_applications`, `evidence_fact_origin_exceptions`, `evidence_fact_reviews` (explicit in 004–006) | none | none | the 28 plus `log_audit`, `enqueue_system_work` |
| Everyone | no table-level INSERT/UPDATE/DELETE, no TRUNCATE, REFERENCES, TRIGGER or MAINTAIN | | | |

Default privileges for `postgres` in `public`: the API roles are removed for new tables, sequences and functions. New
objects then start with nothing, and later migrations grant explicitly. PostgreSQL's schema-wide default (EXECUTE for
PUBLIC on new functions) cannot be changed per schema, so every migration keeps revoking it.

Not touched by 009:

- `auth`, `storage`, `realtime`, `extensions`, `graphql`, `vault`;
- schema USAGE;
- Supabase-managed roles: `supabase_read_only_user` and `supabase_etl_admin` have BYPASSRLS; `authenticator` switches
  into the API roles; `postgres` owns the objects and is the worker's connection;
- the worker itself.

Least privileges that the web paths lose compared with the legacy defaults:

- direct INSERT of `job_sources` (the web uses `upsert_job_source()`);
- browser reads of `application_packages`, `applications`, `approvals`, `job_evaluations`, `resume_versions`,
  `notifications` and `execution_permissions` (never read by the web; owner-select policies remain, so a later
  migration can grant SELECT explicitly if a page needs it).

### 5.3 Validation on local PostgreSQL (no hosted change)

- 009 gives exactly the target on both profiles: audit empty, only the accepted exposure left.
- It converges both kinds of project to identical grants.
- It is re-runnable: a second run changes nothing.
- It changes privileges only (catalogue diff limited to grants).
- It contains only GRANT/REVOKE/ALTER DEFAULT PRIVILEGES statements, and none on Supabase schemas.
- It refuses a database without the 001–006 objects (precondition).
- It refuses one where an API role inherits privileges from another role, such as `pg_read_all_data` (self-check of
  effective privileges).
- After 009:
  - no API role can TRUNCATE any baseline table, or DELETE;
  - the web app's own statements work (reads, `insert … returning *`, `update … returning id`, embedded
    jobs + job_sources, all 14 web RPCs).
- The static rollback restores the staging grants exactly and is checked to be current. A generated restore returns a
  legacy project to its exact grants.
- The full DB suite passes with 009 on both profiles (section 6.2).

### 5.4 Migration 007: G-D GRANT plan input (documentation only; 007 unchanged)

- **The gap.** 007 still takes service_role's SELECT on `opportunity_pipeline` from the legacy default. Its
  column-UPDATE path (`UPDATE … WHERE job_id`) needs it.
- **Where it fails.** On a 2026 project, or after 009, that fails. The test
  `test_the_worker_role_writes_evaluation_fields_only` is a strict expected failure until 007 grants it explicitly.
- **Rows the G-D plan should make explicit:**
  - authenticated SELECT on the six 007 tables (already explicit);
  - service_role SELECT on `opportunity_pipeline`, plus its 11-column UPDATE (already explicit);
  - service_role on the append-only tables: nothing, unless a service-role writer is kept (the worker writes as the
    table owner);
  - EXECUTE on the five 007 functions for authenticated and service_role, as now;
  - trigger functions not executable by anyone.
- **Without 009 first,** 007 must also revoke TRUNCATE/REFERENCES/TRIGGER/MAINTAIN from all three API roles. Today it
  revokes only UPDATE/DELETE/TRUNCATE from service_role on the append-only tables.

## 6. Local test evidence (code commit `73351ae`)

### 6.1 Suites

| Suite | Result |
|---|---|
| Worker (non-DB), Python 3.13 | 608 passed, 1 skipped |
| DB, PostgreSQL 16.15, legacy profile (status quo) | 265 passed, 4 skipped (PostgreSQL-17-only expectations) |
| DB, PostgreSQL 17.12, legacy profile | 269 passed |
| DB, PostgreSQL 17.12, 2026 profile, no 009 (staging right after G-C2) | 248 passed, **20 failed** (the compatibility differences of section 5.1), 1 expected failure |
| DB, PostgreSQL 17.12, 2026 profile + 009 | 268 passed, 1 expected failure (007, section 5.4) |
| DB, PostgreSQL 17.12, legacy profile + 009 | 268 passed, 1 expected failure |
| DB, PostgreSQL 16.15, 2026 profile + 009 | 264 passed, 4 skipped, 1 expected failure |
| Web | 101 tests, typecheck, lint, production build: pass |
| Lint, types | `ruff` clean on `agents/src` and the changed scripts (other scripts' findings pre-date G-C0); `mypy --strict` clean (61 files) |
| Migrations | 001–006 byte-identical to `main` `9f35ce5`; proposals 004–008 unchanged since G-B |
| Privacy and credentials | Scan of every changed file: no personal term, no real credential, no real project ref; matches were synthetic test values |

### 6.2 Negative scenarios (tests and rehearsal)

| Scenario | Where |
|---|---|
| Production identifiers in the staging configuration | refused before connecting (`test_p44_targets.py`; rehearsal step 27) |
| Mismatched ref (`--expect-ref`, marker of another project) | rehearsal step 28; `test_the_marker_names_exactly_one_project` |
| Altered certificate (CA file changed after approval; server certificate from another CA; another host name; no TLS) | rehearsal steps 22–24, 29; `test_p44_tls_verify_full.py` |
| Wrong server fingerprint | bootstrap and baseline refused (steps 7, 9); a marker from another server is refused by every command |
| Unexpected existing objects | bootstrap refused for each of: table, function, type, history, earlier marker schema, bucket, auth user, policy, unknown event trigger, all-tables publication, legacy default privileges |
| Missing marker | baseline refused; 007 phases refused |
| Incorrect migration history | first-run baseline refused when history exists; resume refused on drift (`test_resume_accepts_only_a_recorded_prefix…`) |
| Accidental exposure of private tables or functions | marker and `supabase_migrations` unreachable for every API role; marker unreadable by anon, authenticated and service_role; 009 self-check; exposure flags |
| Concurrency, failed post-check | advisory lock refuses a second run; a failed post-check rolls everything back |

### 6.3 Offline rehearsal: `scripts/gc0_rehearsal.py`, 29 of 29

Setup: a PostgreSQL 17.12 cluster with TLS (throwaway CA, certificate for `localhost`), scram passwords and the 2026
profile. The real commands ran against it, with the pinned CLI over `verify-full`.

1. **Connect:** read-only, nothing written.
2. **Bootstrap dry run:** 11 checks, READ ONLY.
3. **Bootstrap execute.**
4. **Repeated bootstrap:** refused.
5. **Rollback with another id:** refused.
6. **Rollback:** the database is empty again.
7. **Wrong fingerprint:** refused.
8. **Bootstrap again,** with a new id.
9. **Baseline with a wrong fingerprint:** refused.
10. **Baseline dry run:** exactly 001–006.
11. **Baseline execute:** 44 checks pass, including the inventory, privileges and grants against the recorded
    expectation.
12. **Repeated baseline:** refused.
13. **CLI dry run:** nothing pending.
14. **`preflight-007`:** passes.
15. **Grant model:** "2026", with 55 exposures.
16. **009 preview:** the exact target.
17. **009 rollback:** exact.
18. **Push failing in 004:** exactly 001–003 remain.
19. **Normal rerun after that:** refused.
20. **Resume dry run:** exactly 004–006.
21. **Resume execute:** equals a clean baseline.

Steps 22–29 are the TLS cases, the `PGPASSWORD` observation, a control run (the approved configuration passes every
pre-connection check), and three refusals before connecting.

## 7. Exact hosted commands

Run in the owner's macOS Terminal only, each after its own approval. Prepare once:

```bash
cd /private/tmp/internpilot-p44-b86da67        # export of b86da67 (section 10)
REPO=~/code/internpilot-ai
ENVF=$REPO/private/internpilot2/staging/staging.env
REF=<the approved staging ref, fhes…>           # type it; it must equal the approval
FP=7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f   # G-B evidence, server_fingerprint_sha256
V="python3 scripts/staging_validate.py --repo-root $REPO --staging-env $ENVF --expect-ref $REF"
$V --phase connect                              # optional read-only re-check, as in G-B
```

### G-C1 (on "EXECUTE STAGING BOOTSTRAP")

```bash
$V --phase bootstrap-marker --expect-server-fingerprint $FP                       # 1. dry run (READ ONLY)
$V --phase bootstrap-marker --expect-server-fingerprint $FP --execute-bootstrap   # 2. only if 1 passed
```

- **Expected:**
  - pre-connection 6/6;
  - all identity and emptiness checks pass;
  - the five baseline-capability notes read "yes" (a "NO" does not stop G-C1 but blocks G-C2);
  - then "committed: marker created, bootstrap id …". Keep that id.
- **Writes (step 2 only, one transaction):**
  - schema `internpilot_env` with a comment;
  - table `internpilot_env.marker`, with its primary-key and unique indexes and RLS on;
  - REVOKEs on that schema and table;
  - one row.
  - Nothing in `public`, `auth`, `storage` or any other schema.
- **Undo before G-C2:**
  `$V --phase rollback-marker --expect-server-fingerprint $FP --bootstrap-id <id>`, dry run first, then
  `--execute-rollback`. It writes `drop table`/`drop schema` of exactly those two objects.

### G-C2 (on "EXECUTE STAGING BASELINE")

```bash
$V --phase baseline --expect-server-fingerprint $FP                      # 1. dry run: exactly 001-006 pending
$V --phase baseline --expect-server-fingerprint $FP --execute-baseline   # 2. only if 1 passed
# only if step 2 stopped part-way, after review:
$V --phase baseline --expect-server-fingerprint $FP --resume-baseline    # dry run: exactly the remaining files
```

- **Expected:**
  - preconditions pass, including the capabilities;
  - dry run lists exactly the six files;
  - push exit 0, then the second dry run lists nothing;
  - every post-verification check of section 4.4 passes.
- **Writes (step 2 only):**
  - six transactions, one per file, creating the inventory of section 4.3: 22 relations, 44 functions, 25 public
    and 3 storage policies, 3 buckets, grants;
  - schema `supabase_migrations` with `schema_migrations` and six history rows.
  - The marker is unchanged.
- **Not part of G-C2:** 007, 008 and 009, the hosted test suite (it would show the compatibility differences of
  section 5.1), and `hosted_check.py`.

## 8. Remaining risks

1. **Hosted catalogue vs rehearsal.** The post-verification compares byte for byte with a local rehearsal. Any
   environment difference stops G-C2 for review. It is safe, but needs a decision; the bootstrap cannot detect it
   in advance.
2. **Supabase capabilities of `postgres`.**
   - Creating policies on `storage.objects` worked on the live project in October. A 2026 project is checked
     read-only in G-C1 (note) and G-C2 (blocking).
   - If missing, 002 would fail atomically after 001. The recovery is a new project, so the check runs first.
3. **After G-C2, staging has the 2026 picture:** a browser role without reads, and TRUNCATE for the API roles.
   - Harmless with no real data and sign-ups off.
   - The web app and `hosted_check.py` will not work on staging until 009 (or an equivalent) is approved and applied.
4. **007 relies on legacy default grants** (section 5.4). The G-D GRANT plan is needed before any 007 work on staging.
5. **Platform drift.** If Supabase changes default privileges or event triggers before G-C1, the bootstrap refuses.
   The plan is then revised; checks are never relaxed.
6. **Free plan pause.** A paused and restored project must show the same fingerprint, or it is refused.
7. **Carried from G-B:**
   - F1 `is_service_context()` reads only the legacy claim;
   - F2 hosted tests insert into `auth.users`;
   - F3 the worker connects as the table owner (a dedicated least-privilege worker role is future work);
   - new sign-ups and SSL enforcement on staging are unconfirmed;
   - the owner's CLI login can manage the live project.

## 9. Next decisions (each separate)

1. **G-C1:** owner instruction **EXECUTE STAGING BOOTSTRAP** (section 7).
2. **G-C2:** owner instruction **EXECUTE STAGING BASELINE**, after G-C1's evidence is reviewed.
3. **Afterwards (not requested now):** whether to apply proposal 009 to staging as its own step with its own
   approval, before any 007 work. Production would need a separate plan with a rollback generated from its own
   grants.

## 10. Addendum: G-C1 review (code commits `a9497e0`, `b86da67`)

The owner accepted G-C0 and approved the G-C1 **dry run only**, asking for proof of the fingerprint's origin and of
"no writes". `a9497e0` makes the dry run prove both on its own, within its one approved, read-only connection:

- **Fingerprint provenance, checked before connecting.**
  - `--expect-server-fingerprint` must equal the `server_fingerprint_sha256` of the passing read-only connect check
    for the approved identity: every check passed, READ ONLY, no transaction id, over TLS.
  - In G-B that value was read from the database itself, as SHA-256 of `pg_control_system().system_identifier`.
    It came from `connect_20261120T082019Z.json`: 16/16 PASS, identity `25ffba58…`, the same identity as the
    approval.
  - With no such evidence, or a different value, the command is refused and no connection is opened.
  - Inside the transaction, the server's live answer must equal the same value again.
- **No-write proof** (bootstrap and rollback dry runs):
  - the connection is read-only from its first statement;
  - the evidence records `transaction_read_only=on`;
  - the snapshot digest is identical before and after (the G-B connect snapshot: catalogue, roles, extensions,
    policies, default privileges, event triggers, publications, bucket/object/user counts);
  - `txid_current_if_assigned()` is null;
  - a note says whether the snapshot still equals the one recorded in G-B (`812280e0e244…`), i.e. whether the
    project is unchanged since then.
- **Exact planned statements.** The dry run prints and records the statements the execute step would run, with this
  project's ref and fingerprint. They are built from the same constants and helper as the execute path.
- **New blocking checks** (dry run and execute), so the marker stays out of reach:
  - anon, authenticated and service_role inherit nothing from `postgres`, `pg_read_all_data` or
    `pg_write_all_data`;
  - no schema-wide default privileges of `postgres` give PUBLIC or the API roles new tables or sequences.
- **Evidence (`a9497e0`):**
  - worker 608 passed, 1 skipped;
  - DB on PostgreSQL 17: legacy 271 passed; 2026 + 009 270 passed and 1 expected failure; legacy + 009 the same;
    2026 without 009 250 passed with the 20 documented compatibility failures;
  - DB on PostgreSQL 16, legacy: 267 passed, 4 skipped;
  - lint and types clean;
  - rehearsal 32/32 (new steps: dry-run no-write proof; refusal without connect evidence; control with matching
    evidence).

**The owner's first dry run** (from the `73351ae` export, 20 Nov 09:59:16Z; evidence
`bootstrap-marker_20261120T095918Z.json`):

- 18 of 18 checks passed: pre-connection 6/6, endpoint over TLS, PostgreSQL 17.12, server fingerprint
  `7884723f5017…` equal to the expected value, primary, and every emptiness check.
- It ran with `execute: false` and `committed: false`. It could not write, because every statement ran inside a
  READ ONLY transaction that the server enforces. It predates the no-write proof fields, the planned-statement output
  and the provenance check above.
- One note for G-C2 (it does not decide G-C1): `postgres` is neither the owner of `storage.objects` nor a member of
  its owner role.
  - 002 and 004 create and drop policies on that table. On Supabase, that can still be allowed by the supautils
    extension's policy grants.
  - `b86da67` makes the capability check read this role's own entry in `supautils.policy_grants` (table names only)
    and list which supautils settings exist (names only).
  - G-C2 stays blocked unless one of the three routes (owner, member, policy grant) is confirmed.
  - Tests cover owner, member, grant listed and grant not listed.
- A re-run of the same read-only dry run from the `b86da67` export would add the no-write proof, the exact planned
  statements, the provenance check and the policy-grant reading. Its snapshot comparison with G-B (`812280e0e244…`)
  would also confirm that nothing changed since G-B, including during the first dry run. The re-run is a second
  read-only connection, so it needs the owner's approval.
- Evidence for `b86da67` is the same as listed above (bootstrap tests 29 passed).


# 16 · P4.4 Gate C3: proposal 009 offline security review

21 Nov 2026 · local branch `p44/staging-validation`, code commit `6aa7323`; this report is in the following docs
commit. Offline only: no hosted connection was made, and nothing was pushed, merged or deployed. Proposal 009 is
applied nowhere. Proposals 007 and 008 are not applied.

**Decision: offline review PASSED. Recommendation: approve applying 009 to the staging project, as a separate step
(section 11).**

- 009 removes 54 of the 55 exposures staging has today. The 55th, `anon` EXECUTE on `is_owner()`, is a reviewed,
  harmless exception.
- It also unblocks what the 2026 defaults break on staging: the web app's reads and storage uploads.
- It changes privileges only, and only on the objects of 001–006 and the `postgres` default privileges in `public`.
  Nothing Supabase manages is touched.
- **Proven on a staging-like PostgreSQL 17.12 cluster:**
  - it needs no superuser right;
  - its rollback restores staging's grants exactly;
  - it is re-runnable;
  - it rolls back completely when its own self-check fails.
- Every role's privileges were tried statement by statement, not only read from the catalogue.
- 007's remaining `service_role` gap has a separate, tested fix plan for G-D (section 9).

## 1. Scope and method

- **Baseline.** Staging after G-C2: 001–006 on the 2026 defaults. Report 15 proved that it equals the recorded
  rehearsal (schema inventory, privilege matrix, exact grants).
- **New read-only measurements** came from the saved G-B/G-C1/G-C2 evidence, without connecting:
  - the 24 default-privilege entries;
  - the attributes of `postgres`, `anon`, `authenticated`, `service_role` and `authenticator`;
  - the 55 exposures;
  - the schema `public` privileges.

  They are in `agents/src/internpilot/data/staging_2026_measured.json`, with no credential, ref or candidate data.
- **Staging-like cluster** (`scripts/gc3_rehearsal.py`):
  - PostgreSQL 17.12 (staging runs 17.12), en_US.UTF-8 collation (staging sorts text linguistically), and
    `search_path "$user", public, extensions`;
  - bootstrap superuser `supabase_admin`. `postgres` is not a superuser (CREATEROLE, CREATEDB, REPLICATION,
    BYPASSRLS), owns the database and runs the stub, 001–006, 009 and the rollback;
  - all 24 measured default-privilege entries, text for text;
  - the G-C1 marker and the CLI history table.
- **Behaviour** (`internpilot.privprobe`):
  - each statement is tried as each role inside a savepoint that is always rolled back;
  - SELECT, INSERT, UPDATE and DELETE go through EXPLAIN (checked, never executed);
  - TRUNCATE is run directly, REFERENCES through a foreign key, TRIGGER through CREATE TRIGGER, MAINTAIN through
    REINDEX, plus LOCK … ACCESS EXCLUSIVE;
  - sequences through `last_value` and `nextval`, functions through a call with NULL arguments, CREATE through a
    table in `public`;
  - PUBLIC is probed through a throwaway role with no grants.
- **Test profiles.** Legacy and 2026 defaults, each with and without 009, on PostgreSQL 17.12 and 16.

## 2. The exact statements of proposal 009

File `db/proposals/009_least_privilege.proposed.sql`, one transaction:

| # | Statement | Objects | Effect |
|---|---|---|---|
| 0 | `DO` precondition | 22 relations, 3 sequences, 44 functions | refuses (55000) unless every object exists as named |
| 1 | `REVOKE ALL ON TABLE …` | the 22 relations of 001–006 | from PUBLIC, anon, authenticated, service_role. Also removes column grants |
| 1 | `REVOKE ALL ON SEQUENCE …` | `audit_events_id_seq`, `evidence_fact_reviews_id_seq`, `prior_opportunity_events_id_seq` | same four grantees |
| 1 | `REVOKE ALL ON FUNCTION …` | all 44 functions (incl. 14 trigger functions) | same four grantees |
| 2 | `GRANT SELECT ON TABLE …` | 15 relations | to authenticated (section 4) |
| 2 | `GRANT INSERT (owner_id, profile_id, category, claim, source_ref)` | `evidence_facts` | to authenticated |
| 2 | `GRANT UPDATE (category, claim, source_ref)` | `evidence_facts` | to authenticated |
| 2 | `GRANT UPDATE (config)` | `job_sources` | to authenticated |
| 2 | `GRANT SELECT ON TABLE …` | `confirmed_prior_applications`, `evidence_fact_origin_exceptions`, `evidence_fact_reviews` | to service_role |
| 2 | `GRANT EXECUTE ON FUNCTION is_owner()` | 1 | to anon |
| 2 | `GRANT EXECUTE ON FUNCTION …` | 28 owner and helper functions | to authenticated, service_role |
| 2 | `GRANT EXECUTE ON FUNCTION enqueue_system_work(…), log_audit(…)` | 2 | to service_role |
| 3 | `ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES / SEQUENCES / FUNCTIONS FROM anon, authenticated, service_role` | future objects of `postgres` in `public` | they start with nothing |
| 4 | `DO` self-check | every role × relation × privilege, sequences, functions, column count | any difference raises 55000; the whole file rolls back |

**Static review** (the rehearsal parses both files):

- 009 has 2 DO blocks, 3 REVOKE, 8 GRANT and 3 ALTER DEFAULT PRIVILEGES statements.
- The rollback has 2 DO blocks, 63 REVOKE, 136 GRANT and 4 ALTER DEFAULT PRIVILEGES statements.
- Every object is in `public`.
- Every grantee is PUBLIC, `anon`, `authenticated` or `service_role`.
- Default privileges are changed only `FOR ROLE postgres IN SCHEMA public`.
- The DO blocks only read and raise.
- No statement names `auth`, `storage`, `realtime`, `extensions`, `graphql`, `vault`, `supabase_migrations` or
  `internpilot_env`.

**What 009 does not do:**

- It creates, alters or drops no table, column, row, policy, trigger or function body.
- It does not change schema USAGE, roles or memberships.
- It cannot remove PostgreSQL's built-in EXECUTE for PUBLIC on new functions, which applies everywhere; every
  migration keeps revoking it.

**Rollback** (`db/proposals/009_rollback.proposed.sql`): it is generated from the exact grants of the 2026
baseline, which G-C2 proved equal to staging's (check 49). A test fails if the file is stale.

## 3. The 55 exposures on staging and what 009 does with each

| Exposure (G-C2 evidence) | Entries | 009 |
|---|---|---|
| TRUNCATE, REFERENCES, TRIGGER, MAINTAIN for anon, authenticated and service_role on the 16 tables of 001/002 (approvals and audit_events without TRUNCATE) | 48 | removed (step 1; never granted again) |
| The same for service_role on the 6 relations of 004–006, including the view | 6 | removed |
| anon EXECUTE on SECURITY DEFINER `is_owner()` | 1 | **kept, reviewed exception** |

**Why the 54 matter**, although no Data API request can use them today (PostgREST issues none of these statements,
and the API roles cannot create objects anywhere):

- TRUNCATE empties a table for every owner; row-level security never filters it.
- REFERENCES lets a role that can create a table probe other owners' keys through a foreign key.
- TRIGGER lets a role attach code to other owners' writes.
- MAINTAIN allows LOCK ACCESS EXCLUSIVE, REINDEX, CLUSTER, VACUUM and ANALYZE (denial of service).

On the 2026 baseline all of these really work for `anon`, `authenticated` and `service_role`. The behavioural probe
shows them on 16 tables; after 009 none works for any role (section 5).

**The exception.** `is_owner()` answers `false` for a visitor and reveals nothing. A visitor calling
`require_owner()` gets an error (both tested). Nothing in the browser calls it signed out, so it stays a candidate
for later removal.

**Beyond the 55.** 009 also removes PUBLIC's default EXECUTE on 11 trigger functions. Every role holds it today
through PUBLIC; it is harmless, because trigger functions run with the caller's rights and cannot be called directly.
009 also removes the 2026 defaults for future objects, so 007 and later migrations must grant explicitly.

## 4. Least-privilege matrix: staging now → after 009

S I U D T x t m = SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN. "—" = nothing. A single
value means no change. Staging values are the catalogue matrix G-C2 proved equal to staging; the behavioural probe
confirms every cell it can try. On a view, TRUNCATE, REFERENCES and MAINTAIN cannot be exercised.

| Relation | PUBLIC | anon | authenticated | service_role |
|---|---|---|---|---|
| `agent_runs` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |
| `app_owner` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |
| `application_packages` | — | Txtm → **—** | Txtm → **—** | Txtm → **—** |
| `applications` | — | Txtm → **—** | Txtm → **—** | Txtm → **—** |
| `approvals` | — | xtm → **—** | xtm → **—** | xtm → **—** |
| `audit_events` | — | xtm → **—** | xtm → **S** | xtm → **—** |
| `candidate_documents` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |
| `candidate_profiles` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |
| `confirmed_prior_applications` (view) | — | — | S | STxtm → **S** |
| `evidence_fact_origin_exceptions` | — | — | S | STxtm → **S** |
| `evidence_fact_reviews` | — | — | S | STxtm → **S** |
| `evidence_facts` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |
| `execution_permissions` | — | Txtm → **—** | Txtm → **—** | Txtm → **—** |
| `import_batches` | — | — | S | Txtm → **—** |
| `job_evaluations` | — | Txtm → **—** | Txtm → **—** | Txtm → **—** |
| `job_sources` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |
| `jobs` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |
| `notifications` | — | Txtm → **—** | Txtm → **—** | Txtm → **—** |
| `prior_opportunities` | — | — | S | Txtm → **—** |
| `prior_opportunity_events` | — | — | S | Txtm → **—** |
| `resume_versions` | — | Txtm → **—** | Txtm → **—** | Txtm → **—** |
| `work_items` | — | Txtm → **—** | Txtm → **S** | Txtm → **—** |

| Object class | PUBLIC | anon | authenticated | service_role |
|---|---|---|---|---|
| Column grants | — | — | 9, unchanged: evidence_facts INSERT (5 columns), UPDATE (3); job_sources UPDATE (config) | — |
| Sequences (3) | — | — | — | — (unchanged: the 2026 defaults give none) |
| Functions, EXECUTE (44) | 11 → **0** | 12 → **1** (`is_owner()`) | 39 → **28** | 41 → **30** (the 28 + `log_audit`, `enqueue_system_work`) |
| Schema `public` | USAGE | USAGE | USAGE | USAGE (unchanged; no CREATE for anyone) |
| LOCK … ACCESS EXCLUSIVE | 0 → 0 | 16 → **0** relations | 16 → **0** | 22 → **0** |

Row-level security stays on for every table, and every policy is `TO authenticated` (owner rows only).

What the browser loses compared with the legacy defaults (by design):

- direct writes, other than through the RPCs and the two column grants;
- reads of `application_packages`, `applications`, `approvals`, `job_evaluations`, `resume_versions`,
  `notifications` and `execution_permissions`. Owner functions write these; a later migration can grant SELECT
  explicitly if a page needs one.

## 5. Behavioural permission tests

| Check | Staging-like rehearsal | Test profiles (17.12 and 16) |
|---|---|---|
| Observed privileges = catalogue, every role (PUBLIC, anon, authenticated, service_role) | 0 differences before and after 009 | 0 differences on legacy, 2026, legacy+009, 2026+009 |
| After 009, observed = TARGET_009 exactly | yes, 4 roles | yes, on both +009 profiles |
| On the 2026 baseline: TRUNCATE, REFERENCES (foreign key), TRIGGER, MAINTAIN (REINDEX) and LOCK ACCESS EXCLUSIVE succeed on `jobs` for anon, authenticated and service_role, and SELECT does not | yes | yes |
| After 009: for any role, no table-level INSERT/UPDATE/DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN or LOCK; no sequence use; no CREATE in `public` | yes | yes |
| EXECUTE: anon only `is_owner()`; PUBLIC nothing; service-only functions refused to authenticated | yes | yes |

**New finding: two grants exist but cannot be used.**

- `service_role` SELECT on `confirmed_prior_applications`. The view is `security_invoker`, and `service_role` has no
  SELECT on `prior_opportunities`.
- `service_role` EXECUTE on `fact_origin_trust()`. It is an invoker function that reads `evidence_facts`, which
  `service_role` cannot read.

Both are explicit 004–006 grants that 009 keeps. They give less access than they appear to, and no code path uses
`service_role`: the worker connects as the table owner, and the web holds no service-role key. They can stay, or be
dropped in a later cleanup.

On the 2026 baseline the browser cannot use `fact_origin_trust()` either; 009 fixes that.

## 6. Row-level security, SECURITY DEFINER behaviour and app functionality

**Row-level security.**

- On for all 21 tables; the view is `security_invoker`.
- TRUNCATE is denied to every role after 009; RLS would not filter it.
- A stranger sees none of the owner's rows and cannot upload into the owner's folder.

**SECURITY DEFINER (26 functions).**

- Every one has `search_path=public, pg_temp` and is owned by the table owner.
- 24 check their caller: `require_owner()`, `is_owner()`, `auth.uid()` or `is_service_context()`.
- `log_audit` and `enqueue_system_work` have no check in their body. They are executable only by `service_role`: 002
  revokes PUBLIC, `anon` and `authenticated` explicitly, and 009 keeps it that way.
- `is_service_context()` is true only when there is no user id and either the service-role claim or a superuser or
  BYPASSRLS session is present (the worker). It fails closed with new-style claims (plan, section 7.4).
- Tested: `test_security_definer_functions_pin_search_path_and_check_the_caller`.

**Invoker functions without a pinned search_path.** These are 13 trigger functions and `compute_package_sha256`.
They run with the caller's rights, so they cannot raise anyone's privileges. Supabase's linter would flag them
(`function_search_path_mutable`). Changing function bodies is outside 009; it is a candidate for later hardening.

**App functionality after 009.** The owner journey on the staging-like cluster passed 39 of 39 checks:

- **Owner paths:** create a profile version; insert and update `evidence_facts` through the column grants; read
  `fact_origin_trust()`; upsert a job source and update its config; register a document; upload it to
  `candidate-originals` (the storage policy reads `candidate_documents`); mark it uploaded; enqueue work; read all 15
  granted relations.
- **Refusals:**
  - a stranger sees nothing and is refused with `NOT_OWNER` and by row-level security;
  - a visitor has no table access, `is_owner()` returns false, and owner functions are not executable;
  - `service_role` runs `enqueue_system_work` and `log_audit` but cannot write tables directly.
- **Worker:** writes as the table owner, unchanged.

The full DB suite also passes on 2026+009 (289 tests).

**Storage uploads, staging today and after 009:**

| | 2026 baseline (staging today) | After 009 |
|---|---|---|
| Owner upload | refused: "permission denied for table candidate_documents" | accepted |
| Stranger upload into the owner's folder | refused | refused |
| Visitor upload | refused | refused |

Tested on every profile.

## 7. Apply and rollback on PostgreSQL 17.12 (staging-like): 31 of 31

| Group | Result |
|---|---|
| Cluster | 17.12, en_US.UTF-8, `search_path "$user", public, extensions`; `postgres` not a superuser |
| Baseline equals staging | schema inventory; exact grants; privilege matrix; schema privileges; the 55 exposures (same list); all 24 default-privilege entries, text for text; role attributes; grant model `2026` |
| Static review | both files pass (section 2) |
| Apply | by `postgres` in one transaction; self-check passed; 0.02 s |
| After 009 | audit against TARGET_009 empty; only the accepted exposure; observed behaviour = target; nothing outside `public` changed; catalogue unchanged apart from grants; marker, history and data unchanged |
| Default privileges after 009 | `postgres`'s `public` entries keep only the owner: `{postgres=arwdDxtm/postgres}`, `{postgres=X/postgres}`, `{postgres=rwU/postgres}`; the other 21 entries unchanged |
| Owner journey | 39/39 (section 6) |
| Rollback | exact grants, all 24 default-privilege entries (text for text) and everything outside `public` equal the baseline; the same 55 exposures and behaviour |
| Re-runnable | 009 twice: the second run changes nothing; rollback twice: the baseline both times |
| Atomic | with `anon` inheriting `pg_read_all_data`, the self-check refuses (25 differences) and the whole file rolls back |
| Precondition | 009 and the rollback refuse a database without 001–006 |
| End state | exactly the baseline as built |

The same run with C.UTF-8 collation also passes 31/31.

## 8. Supabase-managed services

- **Static.** Section 2: no Supabase schema is named; default privileges change only for `postgres` in `public`;
  grantees are only PUBLIC and the three API roles.
- **Dynamic.** An outside-`public` snapshot is identical before and after 009, and after the rollback. It covers:
  - every schema's privileges, including `public`'s own USAGE grants;
  - the objects, grants and function definitions of every other schema (`auth`, `storage`, `extensions`,
    `graphql`, `realtime`, `internpilot_env`, `supabase_migrations`);
  - the other 21 default-privilege entries, including `supabase_admin` and `supabase_auth_admin`;
  - roles and memberships;
  - database and language privileges;
  - policies outside `public`, including the three storage policies;
  - event triggers.
- **By construction.** `postgres` is not a superuser in the rehearsal, so 009 could not change an object it does not
  own. On staging, `postgres` owns every 001–006 object (the CLI created them as `postgres`).
- **Effect on Supabase features:**
  - the Data API and GraphQL expose only the 15 relations `authenticated` can read, and nothing to `anon`;
  - storage policies get exactly what they read (EXECUTE `is_owner()`, SELECT `candidate_documents`);
  - Realtime is unaffected (no table is published);
  - the dashboard and the worker connect as `postgres`, the owner, and are unaffected.

## 9. Proposal 007: the remaining service_role issue and a separate fix plan

**Issue.** 007 grants `service_role` UPDATE on the 11 evaluation columns of `opportunity_pipeline`. But
`UPDATE … WHERE job_id = …` also needs SELECT on the columns it reads, and 007 takes that from the legacy defaults.

- On staging (2026 defaults), and after 009, the worker-role path fails with "permission denied for table
  opportunity_pipeline". The strict expected failure `test_the_worker_role_writes_evaluation_fields_only` records it.
- In the other direction, 007 keeps whatever else the defaults give:
  - 2026 defaults: `service_role` keeps TRUNCATE on `pipeline_transitions`, and REFERENCES, TRIGGER and MAINTAIN on
    all six tables;
  - legacy defaults: INSERT on the append-only tables, an open identity sequence, and executable trigger functions.

**Fix plan** (`db/proposals/007_gd_grant_fix.plan.sql`: a plan, not a migration; 007 is unchanged):

1. Revoke everything from the four grantees on the six tables and their sequences.
2. Grant:
   - `authenticated`: SELECT on the six tables (row-level security as now);
   - `service_role`: SELECT `(owner_id, job_id)` (only the keys an evaluation update reads), plus the existing UPDATE
     on the 11 evaluation columns.
3. Functions:
   - the five pipeline functions: EXECUTE for `authenticated` and `service_role` only;
   - the two trigger functions: executable by nobody.
4. A self-check that raises on any difference.

The plan is order-independent with respect to 009 and re-runnable.

**Validated offline.** `test_p44_007_grant_fix_plan.py` applies 007 plus the plan inside rolled-back transactions,
4 tests on each of 4 profiles. It shows:

- the worker-role path works everywhere (and still cannot set `state`, re-point a row, insert, delete, read
  evaluation fields or truncate);
- privileges are identical whatever the defaults;
- `verify_007_privileges` passes;
- owner paths and row-level security are unchanged;
- the plan changes privileges only.

**Recommendation.** Fold the plan into 007 at G-D, replacing its grant block, under the owner's G-D approval.
Alternatively, the evaluation update could move behind a SECURITY DEFINER function, removing the column grants.
That is a design choice for G-D.

## 10. Regression (all offline, code `6aa7323`)

| Suite | Result |
|---|---|
| Worker (non-DB) | 612 passed, 1 skipped |
| DB, PostgreSQL 17.12, legacy | 287 passed, 5 skipped |
| DB, 17.12, 2026 (staging today, no 009) | 267 passed, 4 skipped, 1 xfailed, **20 failed: the known browser-role reads and writes the 2026 defaults block (report 13, section 5.1), the reason for 009** |
| DB, 17.12, 2026 + 009 | 289 passed, 2 skipped, 1 xfailed |
| DB, 17.12, legacy + 009 | 289 passed, 2 skipped, 1 xfailed |
| DB, PostgreSQL 16.15, legacy | 282 passed, 10 skipped |
| DB, 16.15, 2026 + 009 | 284 passed, 7 skipped, 1 xfailed |
| G-C0 rehearsal (real CLI 2.122.0) | 32/32 |
| G-C3 rehearsal | 31/31 (en_US.UTF-8), 31/31 (C.UTF-8) |
| ruff, mypy (strict) on the new code | clean |

- The xfail is 007's strict worker-role test (section 9).
- New tests: 14 behavioural and 4 for the 007 plan, run on every profile.
- Fixed: `test_p3_profile_history_inspector` left the `app_owner` singleton row committed for later tests.

## 11. Recommendation for G-C3 execution (staging only; separate approval)

**Recommend approving** the hosted step under an explicit instruction such as **"EXECUTE STAGING PRIVILEGE
HARDENING"**. It uses the G-C1/G-C2 pattern: tooling rehearsed offline first, commands run in the owner's Terminal, a
review between steps, and a stop after the gate.

1. **Prepare (offline, after approval).**
   - Validator phases for 009 (`privileges-009`, `rollback-009`).
   - The 009 file pinned by SHA-256.
   - Rehearsed against the staging-like cluster and the TLS/CLI rehearsal.
2. **Read-only preflight.**
   - Target identity: ref, `verify-full`, fingerprint, marker, denylist.
   - History exactly 001–006; schema inventory = S0.
   - Exact grants = the G-C2 measurement, so the committed rollback applies unchanged.
   - The 24 default-privilege entries as measured.
   - No 007 object; grant model `2026`; no API role inheriting `pg_read_all_data` or `pg_write_all_data`.
   - Record the pre-change grants and a rollback generated from them, and confirm it equals the committed rollback.
3. **Dry run.** The owner chooses:
   - a read-only plan of the exact statements and expected differences; or
   - 009 executed inside a transaction that is then rolled back, which proves it runs with Supabase's real
     permissions and commits nothing.
4. **Execute.** 009 in one transaction (its self-check inside), then:
   - audit against TARGET_009 empty;
   - only the accepted exposure;
   - exact grants = the rehearsed post-009 grants;
   - `postgres`'s `public` defaults owner-only;
   - a whole-database comparison in which only grants in `public` and those three entries change;
   - marker, history and data unchanged;
   - behavioural probes as each role, always rolled back.
5. **Undo, if needed.** The committed rollback restores staging's grants exactly. It has its own dry run and
   instruction.

**Remaining risks:**

- **Platform behaviour the rehearsal cannot model** (supautils, Supabase's event triggers, the Storage service). 009
  touches none of their objects.
- **Accepted leftovers:**
  - the reviewed `anon` exception;
  - the two unusable `service_role` grants;
  - mutable search paths on invoker functions.
- **Future migrations** start with no API privileges and must grant explicitly; every migration must revoke PUBLIC
  EXECUTE.
- **Production (Sydney, legacy defaults)** has different grants. Its rollback would be generated from its own grants,
  under a separate decision, out of scope here.

**Not authorised and not done:** 009 on staging, 007, 008, production, real candidate data, deployment, GitHub push and
automation.

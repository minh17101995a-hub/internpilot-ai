# 12 · P4.4 Gate B: disposable Supabase staging setup

20 Nov 2026 · local branch `p44/staging-validation` (code commits `eee2ccd`, `71a444b`; this report is in the
following docs commit). Nothing was pushed, merged or deployed.

**Decision: READY FOR G-C REVIEW.** The disposable staging project exists, is isolated from the live project, and
passed a strictly read-only connection check with server-verified TLS: PostgreSQL 17.12, the approved identity, an
empty database, and no write. No migration, marker or other hosted write was made.

G-C (marker bootstrap, then the 001–006 baseline) needs separate approval; section 9 lists its exact steps.

Project refs are shortened in this file; the full staging identity is in the git-ignored
`private/internpilot2/staging/APPROVED_TARGET.json`. No credential and no candidate data appear here.

## 1. Scope and boundaries

- **Approved:** staging preparation and controlled read-only verification only.
- **Not done (each needs its own approval):** migrations 001–008 anywhere hosted, the staging marker, any hosted
  write, access to or change of the live project, GitHub push, deployment, scheduler, email, automation.
- **Where things ran:**
  - code and tests: the cloud workspace;
  - local files (denylist, staging settings, certificate, checks): the Mac's sandbox, in the repository's
    git-ignored `private/` folder;
  - the one kind of hosted connection (read-only): the owner's macOS Terminal, because neither the cloud workspace
    nor the Mac's sandbox can open database connections (proxy-only network).

## 2. Existing Supabase setup (audit before G-B)

- Before G-B the account had exactly one project, `internpilot-dev`, in Sydney (owner's `supabase@2.122.0 projects
  list`). It was created in P1 as the kit's "disposable" project, but since P2/P3 it holds the owner's real data:
  sign-in account, candidate profile, CV facts, past applications, a CV document, real job postings.
  **Classification (owner): production / system of record.** Migration history 001–006 (last owner-run read-only
  confirmation: 31 Oct 2026).
- No Claude connector for Supabase; the repository was never `supabase link`ed; the only Supabase credentials on
  disk are the live project's (`agents/.env`, `apps/web/.env.local`, and an ignored copy `agents/.env.save`).
- The live project is protected: on the production denylist, never linked, never contacted during G-B.

## 3. Staging project identity (non-secret)

| Item | Value |
|---|---|
| Name | `internpilot-staging-db` |
| Ref | `fhes…` (20 characters; full value in the private approval file) |
| Region | Singapore, `ap-southeast-1` (the live project is in Sydney, `ap-southeast-2`) |
| Database endpoint | Session pooler `aws-0-ap-southeast-1.pooler.supabase.com:5432`, user `postgres.<ref>`, database `postgres` |
| Versions | PostgreSQL 17.12 (verified on the connection); PostgREST 14.18 and Auth 2.198.0 (dashboard) |
| TLS | `sslmode=verify-full` against Supabase Root 2021 CA |
| CA certificate | self-signed root, valid 28 Apr 2021 → 26 Apr 2031; SHA-256 `80:70:25:AD:50:D4:ED:21:9D:2C:9C:7D:29:9C:00:4F:82:4E:B0:0C:F7:F6:5A:FE:F6:07:D0:7B:72:E6:CA:FA`; file SHA-256 `7007235814…c2f3b7` bound into the approval |
| Data API | "Automatically expose new tables and functions": **off** (owner decision) |
| Integrations | none (owner-confirmed: no GitHub, no Vercel) |
| Server fingerprint | SHA-256 of the cluster's system identifier `7884723f5017…` (recorded for G-C) |

The live project uses `aws-0-ap-southeast-2.pooler.supabase.com`, so the two projects do not even share a pooler host.

## 4. Safety checks and results

### 4.1 Preflight (Step 1)

- Production identifiers: one live ref, present only in the two production env files and the ignored copy. No
  committed file on `main`, `internpilot-v2` or `p44/staging-validation` contains it.
- No production credential reaches staging: the staging tools never read `os.environ` for targets, refuse
  production setting names and files, and give the Supabase CLI no `SUPABASE_*`, `PG*` or `DATABASE_URL` variable.
- Target-safety tests passed before any change (40/40).

### 4.2 Hardening made in G-B

Commit `eee2ccd`, explicit identification and a read-only connection check:

- Every command that connects to staging names the project ref (`--expect-ref`, or `INTERNPILOT_STAGING_REF` for
  pytest); `hosted_check.py` no longer takes its target from an environment variable.
- Staging connection strings must name host, port 5432, user and database explicitly.
- A placeholder or missing password blocks every connecting command.
- On the open connection, `assert_connected_as()` proves libpq used exactly the approved host, port, user and
  database over TLS (no fallback).
- `--phase connect` runs in one `READ ONLY` transaction that is rolled back. It compares a catalogue snapshot
  before and after, and confirms that no transaction id was ever assigned.
- `--repo-root` lets the tools run from an exported copy of the branch while private files stay in the checkout.

Commit `71a444b`, TLS `verify-full` (owner decision):

- `sslmode=verify-full` is the only accepted mode. The connection string may not carry its own TLS settings.
- `STAGING_SSLROOTCERT` names the project's CA certificate under `private/`. The tools add its absolute path and
  `gssencmode=disable`, so TLS is the only possible encryption.
- The approval binds `sslmode` and the CA file's SHA-256: swapping the certificate is an unapproved change.
- A pre-connection verification is printed before anything is contacted.
- A failed certificate check fails closed: one attempt, no weaker mode.
- Local end-to-end TLS tests against a TLS PostgreSQL: the right CA and host name connect; another CA, a
  certificate for another host name, or a server without TLS are refused.

Results: worker and database suite 834 passed, 1 skipped (33 new across both commits). `ruff check src` and the
changed files clean; `mypy` strict clean (58 files). The owner tools were smoke-tested on Python 3.10, 3.12 and 3.14.

### 4.3 Local configuration (Step 3)

- `private/internpilot2/targets/production_targets.json` created by `init-denylist`: the live ref and its two
  project hosts, plus the live connection identity derived from the env files. No credential.
- `private/internpilot2/staging/staging.env` (mode 600): `STAGING_*` names only, Session pooler,
  `sslmode=verify-full`, `STAGING_SSLROOTCERT`; the password was filled in by the owner through a hidden prompt
  (URL-encoded, never displayed).
- `private/internpilot2/staging/prod-ca-2021.crt` (mode 600): copied byte-identical from the owner's download.
- All of these are git-ignored; no tracked file contains the staging ref.
- Seven unsafe cases were refused before any network contact, writing nothing:
  - connecting before approval;
  - connecting without `--expect-ref`, or with the live ref;
  - `agents/.env` given as the staging file;
  - a staging file naming the live project (denylist);
  - approval with a mistyped ref;
  - the baseline execute phase while unapproved.

### 4.4 Approval (Step 4)

The owner approved the exact target (name, ref, region, Session pooler host, `verify-full` with the CA above) and
recorded it with `staging_target.py approve --confirm-ref`. The approval file holds the ref, endpoint, user,
database, API host, `sslmode` and CA SHA-256, and no password.

## 5. Connection verification (Step 5)

### 5.1 Authentication history (all runs owner-run, read-only)

| Run (UTC) | Saved password | Result |
|---|---|---|
| 07:23:41 | value saved 07:23:21 | `password authentication failed` (before any SQL) |
| 07:35:14 | same value | same |
| 07:54:44, 08:02:16, 08:10:20 | value saved 07:52:03, after the owner reset the staging password | same, three times |
| 08:20:18 | value saved 08:14:35 | **passed, 16/16** |

Findings from the failures:

- Diagnosed read-only without displaying the password. libpq sent the user `postgres.<ref>` to the approved pooler
  host, over `verify-full` TLS, with exactly the typed value, encoded once. It was not the live project's password.
- The pooler found the project every time (a wrong project reports "Tenant or user not found"). TLS verification
  passed every time, since authentication starts only after the certificate and host-name checks.
- No circuit breaker was triggered: that error reads "Circuit breaker open".
- Supabase documents that the pooler caches passwords briefly and picks up a new one on the next connection attempt.
  Three failures across 16 minutes therefore point to the saved values, not the cache. The run after the 08:14
  update passed.
- The agreed plan was one check after the reset. The record shows four runs and a further password update; whether
  a second reset preceded the 08:14 update is not recorded.

### 5.2 Results of the passing run

Evidence: `private/internpilot2/staging_evidence/connect_20261120T082019Z.json` (13 KB). It contains no password,
encoded password or connection string.

| Check | Result |
|---|---|
| Pre-connection: ref matches `--expect-ref`, the staging file and the approval | PASS |
| Pre-connection: the pooler user names this project (`postgres.<ref>`) | PASS |
| Pre-connection: the approved Session pooler host (pooler `aws-0`, region `ap-southeast-1`) | PASS |
| Pre-connection: port 5432 (session mode) and database `postgres` | PASS |
| Pre-connection: `verify-full` against the approved CA (SHA-256 `7007235814…`) | PASS |
| Pre-connection: not a production identifier (denylist: 1 ref, 2 hosts, 1 identity) | PASS |
| The whole check ran inside one `READ ONLY` transaction, rolled back | PASS (`transaction_read_only=on`) |
| The open connection is exactly the approved host, port, user and database, over TLS | PASS (TLS in use) |
| PostgreSQL 17 or later | PASS: **17.12** (live: 17.11) |
| Server login role | PASS: `postgres` (pooler suffix removed) |
| Server database | PASS: `postgres` |
| Primary server, not a read replica | PASS |
| Supabase-managed schemas present | PASS: auth, extensions, graphql, graphql_public, realtime, storage, vault |
| Empty project | PASS: no migration history, no application tables, no marker |
| Catalogue, roles, storage and auth counts identical before and after | PASS (digest `812280e0e244…`) |
| No transaction id assigned: nothing written | PASS (`txid_current_if_assigned` = null) |

### 5.3 What the empty project looks like

- `public` schema: no relations, no policies.
- Storage: no buckets, no objects. Auth: no users.
- Extensions: `pg_stat_statements`, `pgcrypto`, `plpgsql`, `supabase_vault`, `uuid-ossp`.
- `pg_graphql`: not installed (the 2026 default for new projects).
- Event triggers: Supabase's standard six. Publication `supabase_realtime`. 30 roles.
- **Default privileges for new tables that `postgres` creates in `public`:**
  - `anon`, `authenticated` and `service_role` get **no** SELECT, INSERT, UPDATE or DELETE (the expose setting is off).
  - They still get **TRUNCATE, REFERENCES, TRIGGER and MAINTAIN** (`Dxtm`).
  - TRUNCATE is not subject to row-level security, and MAINTAIN (new in PostgreSQL 17) includes `LOCK TABLE`.
  - New sequences grant the API roles nothing.
  - Function defaults are only the per-schema owner entry. The PostgreSQL default (EXECUTE for PUBLIC) still applies
    unless a migration revokes it, as 002–006 do for their owner functions.

## 6. Environment isolation

- **Separate project and region:**
  - own database, storage and auth;
  - no data restored, copied or imported;
  - a different pooler host from the live project.
- **No link to the live project:**
  - the staging tools refuse its ref, hosts and connection identity (denylist);
  - the repository is not linked;
  - the live env files are never staging credentials.
- **Explicit, approved identity on every command:**
  - env file, `--expect-ref` and approval must agree;
  - any change of host, port, user, database, `sslmode` or certificate requires re-approval.
- **Server-authenticated encryption:** `verify-full` against the bound CA; the Session pooler's certificate verified
  in practice.
- **Writes impossible in G-B:** the connection check runs in a server-enforced read-only transaction.
- **Owner's machine:**
  - checkout on `p3/eligibility-scoring`, unchanged;
  - the same four untracked files; no lock files;
  - `p44/staging-validation` at `71a444b`, local only;
  - the remote-tracking `origin/internpilot-v2` still `9f35ce5` (nothing pushed).

## 7. Bootstrap steps

**None completed. The staging marker is deferred to G-C**, as a separate, narrowly scoped step with its own approval.

- It cannot exist before setup, and G-B stays read-only.
- Proposed procedure:
  1. Re-verify the same approved target: pre-connection checks, endpoint and TLS.
  2. Confirm the database is still empty and its server fingerprint equals G-B's `7884723f5017…`.
  3. In one transaction: create schema `internpilot_env` and table `marker` (one row of kind `disposable-staging`
     with this project's ref); revoke everything from PUBLIC, `anon` and `authenticated`; re-read the state as
     "marked with this ref"; commit.
- Undo: `drop schema internpilot_env cascade` (staging only).
- The baseline then requires "marked and otherwise empty".
- Needs a small offline code change before G-C: a `bootstrap-marker` phase, plus a new baseline precondition.

## 8. Remaining risks

1. **Data API difference from production (owner decision; documented, not hidden).**
   - Migration 001 grants nothing explicitly; the live project's tables got broad grants from the legacy defaults.
   - On staging, after the G-C baseline, the 001 tables will have no SELECT, INSERT, UPDATE or DELETE for the API
     roles, while TRUNCATE, REFERENCES, TRIGGER and MAINTAIN do come through the defaults.
   - API-level checks of 001–006 paths (G-E) will therefore differ from production.
2. **Migration 007 grants (before G-D).**
   - 007 relies on default grants (service-role reads, plan §7.2).
   - Supabase scheduled the same default change for existing projects from 30 Oct 2026, so a live 007 would get no
     automatic API grants either.
   - A least-privilege GRANT plan for 007, which should also revoke TRUNCATE, REFERENCES, TRIGGER and MAINTAIN from
     the API roles, is required before G-D (owner decision).
3. **Supabase CLI and `verify-full`.** Whether the pinned CLI (2.122.0) honours `sslrootcert` with `--db-url` is
   undocumented. The G-C baseline dry run will show it; the tools never downgrade TLS.
4. **Credential handling.**
   - The staging password lives only in the mode-600, git-ignored `staging.env`.
   - The owner's Supabase CLI login (used for the project list) can manage every project, including the live one.
     The staging tools do not need it; logging out or revoking the token is the owner's choice.
   - `agents/.env.save` is an extra copy of the live credentials.
5. **Unconfirmed staging settings.** New sign-ups off and SSL enforcement were recommended but not confirmed.
   Sign-ups should be off before G-E creates test users.
6. **Carried from G-A:**
   - F1: `is_service_context()` reads only the legacy claim, so service calls through the Data API fail closed;
   - F2: hosted-mode tests insert into `auth.users`;
   - F3: the worker connects as the table owner;
   - proposal 008 is not applied and is not part of G-C or G-D.
7. **Free plan.** Projects pause after a week of inactivity. If staging pauses before G-C, restore it in the
   dashboard; the marker check (G-C onwards) and the server fingerprint will show whether it is still the same
   database.

## 9. Exact next steps for G-C (each on the owner's approval)

1. **Offline (Claude):** implement the `bootstrap-marker` phase and the baseline precondition "marked and otherwise
   empty".
   - Include the server-fingerprint comparison with this report (`7884723f5017…`).
   - Test against the local throwaway cluster; deliver as a new local commit and export.
2. **Bootstrap (owner, on "EXECUTE STAGING BOOTSTRAP"):** one command in Terminal.
   - Expected: pre-connection 6/6; empty; same fingerprint; marker created in one transaction; state "marked with
     this ref".
3. **Baseline dry run (owner):** `staging_validate.py --phase baseline` with `--repo-root`, `--staging-env` and
   `--expect-ref`.
   - The pinned CLI must list exactly 001–006. This also shows whether the CLI verifies TLS with the bound CA.
   - If it cannot, stop; do not weaken TLS.
4. **Baseline (owner, on "EXECUTE STAGING BASELINE"):** `--execute-baseline`.
   - Post-checks: history 001–006, application tables, RLS on every table, three private buckets, no 007 objects.
   - Snapshot S0.
5. **Record the privilege picture after 001–006** (no change made) as input to the 007 GRANT plan.
6. Not in G-C: migration 007 (G-D), proposal 008 (separate decision), any change to the live project.

## 10. Files

- Code: `agents/src/internpilot/targets.py`, `scripts/staging_target.py`, `scripts/staging_validate.py`,
  `scripts/hosted_check.py`, `scripts/v2_db_replay.py`, test harness `agents/tests/conftest.py` and
  `agents/tests/db/conftest.py`.
- Tests: `agents/tests/test_p44_targets.py`, `agents/tests/db/test_p44_target_guard.py`,
  `agents/tests/db/test_p44_tls_verify_full.py` (new).
- Docs: `docs/v2/06_OPERATIONS.md` §11 (commands, `--expect-ref`, `--repo-root`, `verify-full`), this report.
- Private (git-ignored, never committed): `private/internpilot2/targets/production_targets.json`;
  `private/internpilot2/staging/` (`staging.env`, `prod-ca-2021.crt`, `APPROVED_TARGET.json`);
  `private/internpilot2/staging_evidence/` (six connection records, none with a secret).

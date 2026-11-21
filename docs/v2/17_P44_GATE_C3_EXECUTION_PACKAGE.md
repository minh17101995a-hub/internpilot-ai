# 17 · P4.4 Gate C3: staging privilege hardening — execution package and read-only dry run

21 Nov 2026 · local branch `p44/staging-validation`, code commit `85a472a`, exported to the git-ignored
`build/p44-staging-validator/85a472a` on the Mac (453 files, byte-identical to the commit). This report is in the
following docs commit. Offline only: no hosted connection was made, and nothing was pushed, merged or deployed.
Proposal 009 is not applied anywhere; 007 and 008 are not applied.

**Decision: READY FOR THE STAGING READ-ONLY DRY RUN** (owner-run, section 9.1).

- G-C3 execution becomes **READY** when that dry run passes every check, and **BLOCKED** otherwise.
- Everything that can be checked offline passes.
- The execute and revert commands are prepared but must not be run before the separate instruction **"EXECUTE
  STAGING PRIVILEGE HARDENING"**.

## 1. Migration ordering and versioning

**Strategy** (`db/release/sequence.json`, read by `internpilot.release`):

- **Proposal ids are names and say nothing about order.** `009_least_privilege`, `007_internpilot2_pipeline` and
  `008_upload_verification` keep their numbers.
- **The deployment version is the order.** It is a 14-digit UTC timestamp, assigned when a proposal is approved for
  deployment, and always later than every version already deployed.
- **File naming.** A deployment file is `<version>_<proposal id>_<slug>.sql`. The Supabase CLI records the history row
  (version, name).
- **Staging.** The validator stages each file byte-identical from its pinned source into a temporary push folder.
  `supabase/migrations` keeps 001–006 until the production decision, so no production tool can push a proposal by
  accident.
- **Never** `db push --include-all`, and never `migration repair` to reorder. A planned file that would sort before an
  applied version gets a new version; it is never forced.
- **Undo is a new migration** (roll forward), so the CLI history always tells the truth (section 6).

**Approved sequence:**

| Order | Proposal | Deployment file | Source (pinned SHA-256) | Status |
|---|---|---|---|---|
| 1–6 | 001–006 | `20261025000000_001_initial.sql` … `20261029000000_006_origin_trust.sql` | `supabase/migrations/` (unchanged; = `main`) | applied on staging (G-C2) |
| 7 | **009** | **`20261121090000_009_least_privilege.sql`** | `db/proposals/009_least_privilege.proposed.sql` (**`1e1749cdd63a762982d307ae6005066bf8c30d46a4346656491a70b18d66b14f`**) | G-C3 |
| 8 | 007 | `<version on approval, after 009's>_007_internpilot2_pipeline.sql` | `db/proposals/007_internpilot2_pipeline.proposed.sql` (`c98959387730…`) | G-D |
| 9 | 008 | `<version on approval, after 007's>_008_upload_verification.sql` | `db/proposals/008_upload_verification.proposed.sql` (`6e65e2a48706…`) | separate decision |
| (undo) | 009_rollback | `<version when needed, after the last applied>_009_rollback.sql` | `db/proposals/009_rollback.proposed.sql` (`7bed685c73b2…`) | only if 009 must be undone |

The manifest also pins, for every sequence file, the SHA-256 of the statements the pinned CLI records in its history.
The preflight compares staging's history with these values.

**Proof with the pinned CLI 2.122.0** (`scripts/gc3_sequence_rehearsal.py`, TLS `verify-full`, 20/20):

- **One at a time.** 001–006, then 009, then 007, then 008 (provisional versions `20261122000000` and
  `20261123000000`). Each CLI dry run listed exactly the next file.
- **All at once into a fresh database.** The same nine files in a single push, applied in version order.
- **Same end state.** Both databases end identical: catalogue, exact grants, default privileges, and history (versions,
  names, recorded statements). A fresh database can replay the complete future sequence.
- **Ordering rule.** A 007 file versioned before the applied 009 was refused by the CLI; the history was unchanged.
- **Production (Sydney)** already has 001–006 under the same versions. It would receive the same files in the same
  order, under its own decision.

## 2. Explicit least-privilege grants for 007 and 008 (offline revisions; neither applied)

- **007, section 8.** It now revokes everything the project's defaults gave PUBLIC and the API roles on its six tables
  and their sequences, then grants:
  - `authenticated`: SELECT on the six tables;
  - `service_role`: SELECT `(owner_id, job_id)` and UPDATE on the 11 evaluation columns of `opportunity_pipeline`;
  - EXECUTE on the five pipeline functions for `authenticated` and `service_role`;
  - the two trigger functions: executable by nobody.

  This is the G-C3 fix plan (report 16, section 9), folded in. The separate plan file is removed, and the former strict
  expected failure now passes on every profile.
- **008.** `reject_candidate_document()` is revoked from all four grantees before the `authenticated` grant, so a
  legacy project's function defaults cannot leave `service_role` or `anon` with EXECUTE.
- **After the full sequence**, only the reviewed exposure remains, for 001–006, 007 and 008 objects alike:
  - `verify_007_privileges` passes;
  - `reject_candidate_document()` is executable by `authenticated` only;
  - the bucket limits are in place;
  - observed behaviour equals the catalogue for every role.
- **009's default-privilege change** means 007 and 008 objects start with nothing; each grants what it needs.

## 3. Proposal 009: final review

| Requirement | Result |
|---|---|
| Changes only intended application-object privileges | Static review: 2 DO, 3 REVOKE, 8 GRANT, 3 ALTER DEFAULT PRIVILEGES. Objects only in `public`; grantees only PUBLIC and the three API roles; defaults only `FOR ROLE postgres IN SCHEMA public` |
| Removes the 54 identified exposures | Yes: after 009 only `anon` EXECUTE `is_owner()` remains (staging-like rehearsal and all profiles) |
| Preserves owner and application workflows | Owner journey 39/39; DB suite 290 tests on 2026+009; storage uploads work (refused today) |
| Does not modify Supabase-managed roles, schemas or services | The outside-`public` snapshot is identical. 009 runs as a non-superuser `postgres` and cannot touch what it does not own |
| Preserves the staging marker and migration history | The marker and the existing history rows are unchanged. The CLI adds one row: `20261121090000 / 009_least_privilege` |
| Retains the reviewed `is_owner()` exception | Explicit grant in 002. It answers `false` for a visitor and reveals nothing (tested); `require_owner()` refuses a visitor; nothing in the browser calls it signed out. Candidate for later removal |
| No unintended future default grants | 009 only revokes. Afterwards `postgres`'s `public` defaults hold only the owner: `{postgres=arwdDxtm/postgres}`, `{postgres=X/postgres}`, `{postgres=rwU/postgres}`. The other 21 entries are unchanged |

**Final privilege matrix after 009** (row-level security on every table; every policy `TO authenticated`). The
per-table detail is in report 16, section 4.

| Objects | PUBLIC | anon | authenticated | service_role |
|---|---|---|---|---|
| 9 tables the web reads (`agent_runs`, `app_owner`, `audit_events`, `candidate_documents`, `candidate_profiles`, `evidence_facts`, `job_sources`, `jobs`, `work_items`) | — | — | SELECT | — |
| `import_batches`, `prior_opportunities`, `prior_opportunity_events` | — | — | SELECT | — |
| `confirmed_prior_applications` (view), `evidence_fact_origin_exceptions`, `evidence_fact_reviews` | — | — | SELECT | SELECT* |
| `application_packages`, `applications`, `approvals`, `execution_permissions`, `job_evaluations`, `notifications`, `resume_versions` | — | — | — | — |
| Column grants | — | — | evidence_facts INSERT (owner_id, profile_id, category, claim, source_ref), UPDATE (category, claim, source_ref); job_sources UPDATE (config) | — |
| Table-level INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN; LOCK | — | — | — | — |
| 3 sequences | — | — | — | — |
| EXECUTE (44 functions) | none | `is_owner()` | 28 owner and helper functions | the 28 + `log_audit`, `enqueue_system_work` |
| Schema `public` | USAGE | USAGE | USAGE | USAGE |
| Future objects of `postgres` in `public` | PostgreSQL's built-in EXECUTE on new functions (every migration revokes it) | nothing | nothing | nothing |

\* Granted by 004–006 and kept, but unusable without SELECT on the underlying table (report 16, section 5). This is
less access than it appears; no code path uses `service_role`.

## 4. Staging read-only preflight (`--phase privileges-009`, no execute flag)

**How it stays read-only:**

- The session is set read-only before the first query, and the server confirms `transaction_read_only = on`.
- The validator runs no GRANT, REVOKE or other write, not even in a rolled-back transaction.
- The authorization probes are EXPLAIN statements in a READ ONLY transaction. The server checks each one as the role
  without executing it.
- The CLI runs only `db push --dry-run`, which writes nothing (G-C2).
- At the end, the whole-database snapshot and the exact grants are compared with the start.

| Your item | Checks |
|---|---|
| 1. Project | ref = `--expect-ref` = env file = approval; pooler user; approved host, port and database |
| 2. TLS and fingerprints | `verify-full` against the approved CA (certificate file SHA-256 bound in the approval); server fingerprint = `7884723f5017…` (live and in the marker) |
| 3. Production denylist | not a production identifier (1 ref, 2 hosts) |
| 4. 001–006 with matching checksums | history is exactly 001–006 (versions, names); the SQL the CLI recorded for each equals the pinned digest of the pinned file |
| 5. G-C1 marker | marker of this project and server; bootstrap id `03aafecf…` as in the G-C1 evidence |
| 6. Privilege baseline = G-C2 | schema inventory, exact grants, privilege matrix, schema privileges, all 24 default-privilege entries, the 55 exposures, grant model `2026`; whole-database snapshot and S0 equal to the G-C2 execute evidence (nothing changed since); no 007 or 008 object; no data; no API role inheriting broad read or write roles |
| 7. Exact SQL file hash | 009 and its rollback match their pinned SHA-256; the push folder holds exactly 001–006 + `20261121090000_009_least_privilege.sql`, byte-identical; the CLI dry run lists exactly that file |
| 8. Expected before/after ACL changes | computed from the live grants and the rehearsed result of 009 (section 5), saved as `G-C3_plan_009.json`; the committed rollback is regenerated from the live grants and must be identical |

In addition, as each API role (EXPLAIN only): SELECT, INSERT, UPDATE and DELETE on every relation, the column grants,
sequence SELECT and schema USAGE must equal the catalogue.

## 5. Expected privilege changes (not executed; plan from the G-C2 grants)

| | Count |
|---|---|
| Grants before → after | 310 → 86 |
| Revoked | 233 |
| Granted | 9 (SELECT for `authenticated` on the 9 web tables) |
| Unchanged | 77 |

**Revoked:**

- TRUNCATE, REFERENCES, TRIGGER and MAINTAIN on tables: 62 for `anon`, 62 for `authenticated`, 82 for `service_role`;
- the same four on the view, for `service_role`: 4;
- PUBLIC's EXECUTE on 11 trigger functions: 11;
- `postgres`'s default table privileges in `public` for the three API roles (TRUNCATE, REFERENCES, TRIGGER,
  MAINTAIN): 12.

**Default privileges:** the `postgres` / `public` / tables entry changes from
`{postgres=arwdDxtm/postgres,anon=Dxtm/postgres,authenticated=Dxtm/postgres,service_role=Dxtm/postgres}` to
`{postgres=arwdDxtm/postgres}`. Nothing else changes.

**Exposures:** 55 → 1 (the reviewed exception).

## 6. Execution and recovery (prepared; not run)

**Execute** (`--execute-009`, only after "EXECUTE STAGING PRIVILEGE HARDENING"):

1. Every section 4 check runs again, including the CLI dry run. The state checks are repeated immediately before the
   push.
2. `supabase db push --yes` applies the single 009 file in one transaction. 009's own precondition and self-check are
   inside it, and the CLI writes the history row in the same transaction.
3. Second dry run: nothing pending.
4. **Post-checks:**
   - history = 001–006 + 009, with 009's recorded statements equal to the pin;
   - exact grants = the rehearsed result; audit against TARGET_009 empty; only the reviewed exposure;
   - grant model `009`;
   - default privileges as in section 3;
   - whole-database comparison: the only change outside object grants is that one default-privilege entry;
   - nothing outside `public` changed;
   - marker, history rows, schema inventory and data unchanged;
   - EXPLAIN-only authorization as each API role equals the 009 matrix.

**An error before commit** (precondition, self-check, any SQL error, or the connection lost before COMMIT): the
transaction rolls back and no history row is written. The validator confirms that the history still ends at 006 and
the grants are unchanged, prints STOP and keeps the evidence. There is no automatic retry, reset or rollback.

**An error after commit** (a post-check fails): 009 is committed and recorded. Stop, keep the evidence, and the owner
decides:

- **Undo by roll-forward:** `--phase revert-009 --revert-version <UTC version later than every applied one>`, as a
  read-only dry run first and then `--execute-revert-009` on a separate instruction. It pushes the committed rollback
  as a new migration in one transaction. It restores the G-C2 grants and all 24 default-privilege entries text for
  text, and checks this afterwards. History then reads 009 followed by `009_rollback`; no migration repair is used.
- **Or** recreate the disposable project and replay the sequence.

Rehearsed: execute 76/76 checks, revert 48/48, and running privileges-009 again after 009 is refused.

**Logging.** The password reaches the CLI only through PGPASSWORD. It is never an argument or in the evidence; all
output is scrubbed of connection secrets.

## 7. Offline results (code `85a472a`)

| Suite | Result |
|---|---|
| G-C3 sequence rehearsal (real CLI 2.122.0, TLS): dry run read-only (33/33, grants and history unchanged), execute (76/76), revert (48/48), full sequence incremental = fresh, ordering rule | 20/20 |
| G-C3 staging-like rehearsal (PostgreSQL 17.12, non-superuser `postgres`, measured defaults; + recorded post-009 grants check) | 32/32 (en_US.UTF-8), 32/32 (C.UTF-8) |
| G-C0 rehearsal | 32/32 |
| Worker (non-DB, incl. the manifest tests and the phases' refusals before connecting) | 622 passed, 1 skipped |
| DB 17.12: legacy / 2026+009 / legacy+009 | 287 + 5 skipped / 290 + 2 skipped / 290 + 2 skipped |
| DB 17.12: 2026 (staging today) | 268 passed, 4 skipped, 20 failed: the known reads and writes the 2026 defaults block (report 13, section 5.1), the reason for 009 |
| DB 16.15: legacy / 2026+009 | 282 + 10 skipped / 285 + 7 skipped |
| Offline run of the dry-run command on the Mac, from the export, connections blocked | all pre-connection checks pass; manifest sound; G-C1 and G-C2 evidence found; push folder exact; no evidence file written |
| ruff and mypy (strict) on new and changed code | clean (3 old mypy findings in `staging_validate.py` unchanged) |

The 007 expected failure is gone (section 2).

## 8. Remaining risks

- **Staging may have changed since G-C2.** The dry run requires the whole-database snapshot to equal the G-C2
  evidence, and all 24 default-privilege entries to match. Supabase maintenance (for example, changes in its own
  schemas) would fail these checks and block, pending review, even though 009 does not depend on those objects.
- **CLI history digests.** The pinned statement digests were measured with the Linux build of CLI 2.122.0. Staging's
  history was written by the macOS build of the same version, with the same parser. A mismatch would block for
  review.
- **SET ROLE.** The authorization probe needs `postgres` to be allowed to switch into each API role, as Supabase
  grants. If it is not, the probe fails visibly.
- **Accepted leftovers** (report 16):
  - the reviewed `anon` exception;
  - two unusable `service_role` grants;
  - mutable search paths on invoker functions.
- **After 009**, every future migration must grant explicitly and keep revoking PUBLIC EXECUTE (done for 007 and 008).
- **The G-D tooling for 007** (`migrate-007` and related phases) still stages 001–006 + 007. Before G-D it must stage
  the deployed sequence (001–006 + 009) plus 007 under its approved version. Until then those phases would refuse,
  because the CLI reports the unknown remote version 009.

## 9. Commands (owner's Terminal on the Mac)

### 9.1 Now: read-only dry run (approved)

```bash
REPO=~/code/internpilot-ai
TOOLS=$REPO/build/p44-staging-validator/85a472a
PY=$REPO/agents/.venv/bin/python
ENVF=$REPO/private/internpilot2/staging/staging.env
REF=fhesnztfbkaadowriabk
FP=7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f
test -f "$TOOLS/scripts/staging_validate.py" && echo "validator present" &&
"$PY" -c "import sys; sys.path.insert(0, '$TOOLS/agents/src'); import internpilot, internpilot.release, internpilot.privprobe, psycopg; print('internpilot loads from:', internpilot.__file__); print('psycopg', psycopg.__version__)" &&
npx --yes supabase@2.122.0 --version &&
PYTHONDONTWRITEBYTECODE=1 "$PY" "$TOOLS/scripts/staging_validate.py" --repo-root "$REPO" --staging-env "$ENVF" --expect-ref "$REF" --phase privileges-009 --expect-server-fingerprint "$FP"
```

Evidence: `private/internpilot2/staging_evidence/privileges-009_<UTC>.json` and `G-C3_plan_009.json`.

### 9.2 Only after "EXECUTE STAGING PRIVILEGE HARDENING"

The same block, with ` --execute-009` appended to the last line.

### 9.3 Only if 009 must be undone (separate instruction)

`--phase revert-009 --revert-version <YYYYMMDDHHMMSS, later than 20261121090000>`: dry run first, then
`--execute-revert-009`.

## 10. Not authorised and not done

Hosted GRANT/REVOKE, migrations 007 and 008, production, GitHub push or merge, candidate data, deployment, email,
scheduling and applications.

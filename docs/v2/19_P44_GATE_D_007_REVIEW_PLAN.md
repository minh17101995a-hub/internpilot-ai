# 19 · P4.4 Gate D: migration 007 — review plan

21 Nov 2026 · local branch `p44/staging-validation` (proposal as of code commit `85a472a`). This is a plan only:
nothing here has been applied. 007 and 008 are not applied anywhere, and applying 007 to staging needs the owner's
separate instruction (**"EXECUTE 007 ON STAGING"**).

## 1. What 007 is (as revised in G-C3)

`db/proposals/007_internpilot2_pipeline.proposed.sql`, SHA-256
`c98959387730fea352886f36fdd135630356a98c5a55bbdbc17f404f8e239ab8` (pinned in `db/release/sequence.json` as
planned).

**It is additive.** It adds:

- six tables:
  - `pipeline_transitions` (reference rows generated from `internpilot.pipeline.state`; a test keeps them equal);
  - `opportunity_pipeline`, `opportunity_events`, `job_snapshots`, `notification_attempts`,
    `candidate_screening_profiles`;
- five functions: `pipeline_actor`, `pipeline_register`, `pipeline_transition`, `pipeline_event` and
  `save_screening_profile` (SECURITY DEFINER, `search_path=public, pg_temp`);
- two trigger functions;
- immutability and guard triggers;
- RLS policies (owner rows, `TO authenticated`).

It drops, truncates and deletes nothing, and no existing table, column, policy, function or row changes. A post-check
refuses a database where an object has another shape. Its rollback is `007_rollback.proposed.sql`, which refuses
while an owner-confirmed submission exists.

**Privileges (section 8, explicit since G-C3).** The section first revokes everything from PUBLIC, `anon`,
`authenticated` and `service_role` on the six tables and their sequences, then grants:

| Object | authenticated | service_role | anon, PUBLIC |
|---|---|---|---|
| the six tables | SELECT (RLS: owner rows; transitions readable by any signed-in user) | — | — |
| `opportunity_pipeline` columns | — | SELECT `(owner_id, job_id)`; UPDATE on the 11 evaluation columns | — |
| sequences (`opportunity_events.seq` identity) | — | — | — |
| five pipeline functions | EXECUTE | EXECUTE | — |
| two trigger functions | — | — | — |

A self-check at the end of section 8 raises if the effective privileges differ.

## 2. The service_role grant fix and compatibility with 009

**The issue** (report 16, section 9):

- The worker-role update (`UPDATE opportunity_pipeline SET <evaluation columns> … WHERE owner_id = … AND
  job_id = …`) needs SELECT on the columns it reads. 007 used to get that from the legacy default privileges. On
  staging (2026 defaults, now 009) those defaults do not exist, so the update failed.
- In the other direction, 007 used to keep whatever else the defaults gave:
  - 2026 defaults: `service_role` kept TRUNCATE on `pipeline_transitions`, and REFERENCES, TRIGGER and MAINTAIN on all
    six tables;
  - legacy defaults: INSERT on the append-only tables, an open identity sequence and executable trigger functions.

**The fix** (folded into 007 in G-C3): revoke everything, then grant exactly the matrix above. `service_role` gets only
SELECT on the two key columns plus the existing UPDATE on the evaluation columns. It still cannot:

- set `state` (that changes only through `pipeline_transition()`);
- re-point a row;
- insert or delete rows;
- read the evaluation values;
- truncate anything.

**Compatibility with 009** (staging now has it):

- 009 left `postgres`'s defaults in `public` owner-only, so 007's new objects start with nothing for the API roles.
  007's explicit block then gives exactly its matrix; nothing depends on defaults in either direction.
- 007 does not touch any 001–006 object or grant, so the 009 matrix stays as it is. The validation must show this.
- **Shared trigger function.** 007's four immutability triggers call the existing `immutable_row()`, which 009 made
  non-callable for the API roles.
  - `postgres` owns it and keeps EXECUTE, so CREATE TRIGGER works.
  - PostgreSQL checks EXECUTE on a trigger function when the trigger is created, not when it fires, so the triggers
    still protect the rows. The same holds for 007's own guard trigger, whose function 007 makes callable by nobody.
- **Evidence:**
  - `scripts/gc3_sequence_rehearsal.py` (pinned CLI): 001–006, then 009, then 007, then 008.
    - Each dry run listed only the next file, and incremental equals fresh.
    - After 007, `verify_007_privileges` passes and only the reviewed exposure remains.
    - The CLI refuses a 007 file versioned before 009 (the current tooling's name, section 4).
  - `test_p44_007_explicit_grants.py` (4 tests) and `test_v2_pipeline_proposal.py` (15 tests) pass on the legacy,
    2026, 2026+009 and legacy+009 profiles (19/19 each, rerun for this plan). This includes the worker-role update,
    previously a strict expected failure, which fires the guard trigger.
  - **Spot check for this plan** (scratch script, not committed): on the staging-like cluster of
    `gc3_rehearsal.py`, a non-superuser `postgres` owns the objects, as on staging, with the measured 2026 defaults.
    - 009, then 007, then 008 each apply in one transaction.
    - After 007, the grants on 001–006 objects still equal the rehearsed result of 009.
    - 007 adds exactly 29 grant rows: `authenticated` SELECT on the six tables; `service_role` SELECT on the two key
      columns and UPDATE on the 11 columns; EXECUTE on the five functions for both roles.
    - `verify_007_privileges` passes (25/25). `postgres`'s table defaults in `public` stay owner-only, and only the
      reviewed exposure remains.
    - `pipeline_transitions` holds 51 reference rows.
    - Result: 13/13. The sequence rehearsal applies 007 as a superuser, so this closes that gap. Section 4 makes it
      part of the G-D rehearsal.

**Design options for G-D review** (the owner chooses; A is ready):

- **A (current).** Column grants for `service_role`, as above. The smallest change, kept consistent with 007's design.
- **B.** No `service_role` table grants at all. Move the evaluation update behind a SECURITY DEFINER function, as
  state changes already are. Stronger, but a new function and tests.
- **C.** No `service_role` path. Today the worker connects as the table owner (`postgres`), which no grant binds; the
  web holds no service-role key. A dedicated worker role is the residual-risk fix noted in P4.1 and the plan, as a
  separate step.

## 3. Deployment version and naming

- **007 deploys as `<version>_007_internpilot2_pipeline.sql`.** The version is a 14-digit UTC timestamp assigned when
  G-D is approved, later than `20261121090000` (009).
- At approval:
  - the manifest entry moves from `planned` to `sequence` with that version;
  - the file SHA-256 stays pinned;
  - the CLI statement digest is measured in the rehearsal and pinned.
- `supabase/migrations` keeps 001–006 until the production decision.
- **008 follows the same rule:** a version later than 007's, under its own decision.

## 4. Tooling changes required before G-D (offline work after this plan is approved)

| Where | Today | Change |
|---|---|---|
| 007 file name (`dbcheck.STAGED_007_NAME`) | fixed `20261120000000_007_internpilot2_pipeline.sql`, earlier than 009's version; the sequence rehearsal shows the CLI refuses exactly this file | take the name from the manifest: the version approved for G-D, later than `20261121090000` |
| Push folder (`staged_project(with_007=True)`) | 001–006 + 007 | the deployed sequence (001–006 + 009) + 007, through `release.stage`; otherwise the CLI finds the applied 009 missing locally |
| Identity and CLI checks (all 007 phases) | the marker only; no server fingerprint, no checks on the CLI's connection string | as in privileges-009: `--expect-server-fingerprint` required; marker provenance from the G-C1 evidence; API-role isolation; `cli_url_checks` (no password in the URL; `verify-full` with the approved CA, host, port, user and database); pinned CLI; all repeated immediately before the push |
| Dry-run session | `migrate-007` without `--execute-007` writes nothing, but the server does not enforce it | server-enforced read-only, as in `baseline` and `privileges-009` |
| Entry state (`_preflight_checks`) | history exactly 001–006; catalogue = `S0_catalogue.json` (pre-009, grants included); when S0 is missing, it records the current catalogue as S0 | history exactly 001–006 + 009 with the pinned statement digests; nothing changed since G-C3 (whole-database digest `ffa493b32dab…` and catalogue digest S0b `8d9161a7d15a…`, both from the G-C3 execute evidence); exact grants = the rehearsed result of 009 (TARGET_009 audit empty); only the reviewed exposure; refuse when the evidence is missing. Then save the full catalogue as `S0b_catalogue.json` for the later comparisons |
| Post-checks (`phase_validate_007`) | history 001–007; S1 minus 007 = S0 | history 001–006 + 009 + 007, with 007's digest pinned; S1 minus 007 objects = S0b; grants on 001–006 objects = the rehearsed result of 009; `verify_007_privileges`; only the reviewed exposure; whole-database comparison: only 007's objects added, default privileges unchanged; nothing outside `public` changed; `pipeline_transitions` = state machine; existing records unchanged |
| Read-only authorization | the probes compare with the 009 matrix only | extend `readonly_probe_checks` to the 007 tables, expecting the 009 matrix plus 007's: `authenticated` SELECT on the six tables; `service_role` UPDATE on the 11 columns and SELECT `(owner_id, job_id)`; `anon` nothing. Function rights come from the catalogue (calls are not probed on staging) |
| "No data" check (G-C3 state checks, reused) | every public table must hold 0 rows | allow exactly the reference rows of `pipeline_transitions` (51 today, generated from the state machine); every other table still empty |
| Rollback rehearsal (`phase_rehearse_rollback`, plan section 6.7) | R2 runs in a rolled-back transaction, compared with S0. `--execute-rehearsal` commits R2, then R3 re-applies 007 by direct SQL outside the CLI history. The plan's optional owner-run R5 uses `supabase migration repair --status reverted` | R2 only in a rolled-back transaction, compared with S0b while open, and on staging only on its own approval (section 5). Drop the committed path (R2 + R3) and R5 on staging. A committed undo is a roll-forward only: `007_rollback` pushed as a new migration with a later version, and history keeps both. No migration repair |
| Re-apply check (plan section 6.6) | planned as a committed second run of 007 over a direct connection; no phase implements it | dropped on staging (007's re-runnability is covered offline), or only in a rolled-back transaction on its own approval (catalogue = S1 while open) |
| Hosted-mode test rehearsal (plan section 6.2) | the 15 pipeline tests apply 007 inside rolled-back transactions on staging before the push | not part of the read-only dry run: it would run 007's DDL, GRANT and REVOKE on staging, even if rolled back (the rule set for the G-C3 dry run). Covered offline on four profiles and by the spot check |
| Rehearsals | `gc0_rehearsal.py` checks only that preflight-007 passes on the pre-009 baseline; the sequence rehearsal applies 007 as a superuser | rerun every G-D command with the pinned CLI on the staging-like cluster after baseline + 009, with a non-superuser `postgres` owning the objects, as on staging |

## 5. G-D gate procedure (after approval of this plan, the tooling and a dry run)

1. **Read-only preflight and dry run** (owner-run): the section 4 checks, in a server-enforced read-only session.
   - The push folder holds 001–006 + 009 (applied) + the 007 file only.
   - The CLI dry run lists exactly the 007 file.
   - The evidence lists the objects and grants 007 will add.
   - Nothing changes: the whole-database digest is the same afterwards.
2. **Execute** (only on "EXECUTE 007 ON STAGING"):
   - the identity, state and CLI checks are repeated immediately before the push;
   - the CLI push runs 007 as one transaction, including its own section 8 self-check and section 9 post-check;
   - a second dry run finds nothing pending.
3. **Post-checks** (`validate-007`):
   - history 001–006 + 009 + 007, with recorded statements equal to the pins;
   - the six tables, five functions, triggers and policies; RLS on all six tables;
   - the 007 privilege matrix and `verify_007_privileges`;
   - the 009 matrix intact on 001–006 objects; only the reviewed exposure;
   - S1 minus 007 = S0b; only 007's objects added; nothing outside `public` changed;
   - marker unchanged; no data apart from the 51 transition rows;
   - read-only authorization probes as each API role.
4. **Rollback rehearsal:** R1 export (read-only).
   - R2 in a rolled-back transaction (catalogue = S0b while open) runs the compensating script's DROP statements on
     staging, so it needs its own approval even though nothing is committed. Otherwise it stays offline, where it is
     already covered.
   - R4 (refusal while an owner-confirmed submission exists) needs data. It stays covered offline, or in G-E with
     synthetic users under its own approval.
5. **Stop after G-D.** 008 needs its own decision afterwards (version later than 007's).

**Errors.** Before commit: nothing applied; stop and keep the evidence. After commit: stop and keep the evidence; the
owner decides between a roll-forward revert and recreating the disposable project. No automatic retry, reset or
rollback.

## 6. Review checklist for the owner

- [ ] Accept 007 as revised in G-C3: explicit grants, design option A for the worker role.
- [ ] Accept the deployment rule: 007 gets a version later than 009's at approval; 008 later still.
- [ ] Accept dropping, on staging, the committed rollback path and the plan's R5 (`migration repair`) in favour of a
  roll-forward undo.
- [ ] Decide whether R2 (and the re-apply check) may run on staging inside rolled-back transactions after the apply,
  or stay offline. The hosted-mode test rehearsal before the push is dropped either way.
- [ ] Approve the section 4 tooling changes and their offline rehearsal (no hosted contact).
- [ ] Then approve one read-only G-D dry run on staging.
- [ ] Later and separately: "EXECUTE 007 ON STAGING".

## 7. Risks and open items

- **Worker identity.** The worker still connects as the table owner, so column grants do not bind it (P4.1 residual
  risk). A dedicated least-privilege worker role is the proper fix, as its own step.
- **`is_service_context()`** reads the legacy claim setting. A service-role call through the current Data API is
  expected to count as no service context and be refused (fail-closed; plan, section 7.4). Nothing calls the pipeline
  functions that way today: the worker connects directly, and the web app uses the owner's session.
- **The R4 rollback guard** cannot be exercised on staging without data.
- **The plan's G-E matrix (section 7.2) predates the G-C3 revision.** Through the Data API, the service role now reads
  none of the 007 tables (only `opportunity_pipeline`'s two key columns) and not `pipeline_transitions`. It can still
  write only the 11 evaluation columns. The matrix must be corrected before G-E.
- **Reference rows.** `pipeline_transitions` is generated from the state machine; a change in `state.py` needs a new
  migration.
- **Proposal 008** (bucket limits, rejected-upload deletion) remains separate. It needs 009, which staging now has,
  and is versioned after 007.
- **Not authorised now:** 007 or 008 on staging, production, real data, GitHub push, deployment, email, scheduling and
  automation.

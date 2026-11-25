# 21 · P4.4 Gate D: migration 007 applied to staging — completion report

23 Nov 2026 · local branch `p44/gate-d-tooling`. Code commit `734d6c6`, run from the git-ignored export
`build/p44-staging-validator/734d6c6` (byte-identical to the commit, re-verified before the execute run). The manifest
status is updated in `2686405`; this report is in the following docs commit. Nothing was pushed, merged or deployed.
The live project was not contacted.

**Decision: G-D DONE.** Migration 007 is applied to the Singapore staging project, and only there. 008 is not applied
anywhere, and 007 is not applied to the live project.

## 1. Runs

Both runs were made by the owner, in the owner's Terminal. Everything below was read from the evidence files
afterwards; the terminal output was not seen.

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 23 Nov 06:33:16 | `migrate-007`, read-only dry run | 44/44 PASS; nothing changed | `migrate-007_20261123T063343Z.json` |
| 23 Nov, before 06:39 | Owner: **"EXECUTE 007 ON STAGING"** | | |
| 23 Nov 06:40:02 | `migrate-007 --execute-007` | **135/135 PASS; committed** | `migrate-007_20261123T064051Z.json`, `S1_catalogue.json`, `G-D_outside_before_007.json`, `S0b_catalogue.json`, `R0_records.json`, `G-D_snapshot_before_007.json`, `G-D_plan_007.json` |

There were exactly these two `migrate-007` runs. No other 007 phase was run on staging.

## 2. What was applied

- **File.** `20261123050000_007_internpilot2_pipeline.sql`, staged byte-identical from
  `db/proposals/007_internpilot2_pipeline.proposed.sql` (SHA-256
  `c98959387730fea352886f36fdd135630356a98c5a55bbdbc17f404f8e239ab8`).
- **How.** `supabase db push --yes` with the pinned CLI 2.122.0 over `verify-full`, as one transaction that includes
  007's privilege self-check and post-check. The CLI reported `Applying migration
  20261123050000_007_internpilot2_pipeline.sql...` and exit 0. A second dry run found nothing pending.
- **History on staging.** 001-006, 009, 007: eight rows. The statements recorded for each equal the pinned digests,
  007's included (`a39a7839e13e…`).
- **Objects added.** Six tables with row-level security on, five pipeline functions, two trigger functions, six
  triggers, six policies, 15 indexes, one identity sequence, and the 51 reference rows of `pipeline_transitions`.
- **Grants added: exactly 29.**

| Grantee | Grant |
|---|---|
| `authenticated` | SELECT on the six tables |
| `service_role` | SELECT on `owner_id` and `job_id`, UPDATE on the 11 evaluation columns of `opportunity_pipeline` |
| `authenticated`, `service_role` | EXECUTE on the five pipeline functions |
| `anon`, PUBLIC | nothing; the two trigger functions and the sequence are for nobody |

## 3. What did not change

- **Everything 001-006 and 009 left.** The inventory after 007, minus 007's own objects, equals S0b with its grants.
  Grants on 001-006 objects are still exactly 009's result. All 24 default-privilege entries are unchanged.
- **Exposure.** Only the reviewed one remains (`anon` EXECUTE on `is_owner()`). The grant model is still `009`.
- **The whole database.** The only differences are 007's objects in `public`: functions 44 to 51, tables 21 to 27,
  indexes 63 to 78, sequences 3 to 4, and six policies. Roles, extensions, event triggers, publications, other
  schemas, buckets, storage objects and auth users are unchanged.
- **Outside `public`.** Nothing changed: schema privileges, Supabase's own schemas, roles, memberships and the other
  default privileges.
- **Marker and data.** The marker is the one G-C1 committed. No data: only the 51 reference rows, 0 auth users,
  0 storage objects. The record fingerprints of the 21 existing tables are unchanged.
- **008.** Not applied: no `reject_candidate_document()`, buckets without limits.

**Authorization after 007**, by EXPLAIN only, as each API role: equal to the 009 matrix plus 007's.

| Role | Can read | Table-level writes | Column grants |
|---|---|---|---|
| `anon` | nothing | none | none |
| `authenticated` | 21 relations (15 before, plus the six) | none | the 9 from 009 |
| `service_role` | 3 relations, as before | none | 13, all on `opportunity_pipeline` |

## 4. Agreement with the rehearsal

- **Checks.** The 135 checks are the rehearsal's 127 plus 8 hosted ones: six identity checks and the CLI's TLS check,
  which runs twice. No rehearsal check was missing on staging.
- **Change set.** The whole-database change set is identical to the rehearsal's.
- **Inventory.** The digest of the inventory after 007 (S1) equals the rehearsal's, and staging's `S1_catalogue.json`
  equals the PostgreSQL 17.12 rehearsal's file row for row.
- **Recomputed offline.** The digests of the S0b and S1 files equal those in the evidence, and S1 minus 007's objects
  equals S0b.

## 5. Digests for later gates

| What | Digest |
|---|---|
| Whole database before 007 (equal to G-C3's "after") | `ffa493b32dab…` |
| Whole database after 007 | `5385283fd5e2…` |
| Inventory before 007, S0b | `8d9161a7d15a…` |
| Inventory after 007, S1 | `ab0f925785a3…` |

The full values are in `migrate-007_20261123T064051Z.json`.

## 6. State now

- **Staging (Singapore).** 001-006, 009, 007. No data.
- **Live project (Sydney).** Not contacted. 001-006 by its last recorded read on 31 Oct 2026.
- **Manifest.** `db/release/sequence.json` marks 007 "applied on staging (G-D, 23 Nov 2026); not applied to the live
  project". 008 stays `planned`.
- **Git.** Everything is local. `p44/gate-d-tooling` holds the Gate D work on top of `p44/staging-validation`, which is
  unchanged at `2d10cd6`. The Mac checkout is still on `p3/eligibility-scoring` with its untracked files.
- **This Mac.** PostgreSQL 17.12 and `pdfplumber` were installed for the rehearsal (report 20, section 11.1).

## 7. Recovery (prepared; not run)

- **Check again:** `--phase validate-007` repeats the post-checks in a read-only session at any time.
- **Undo by roll-forward:** `--phase revert-007 --revert-version <UTC later than 20261123050000>`, as a read-only dry
  run first, then `--execute-revert-007` on a separate instruction. It pushes `007_rollback` as a new migration.
  Rehearsed on PostgreSQL 17.12: 64 checks for the dry run, 144 for the execute. History then keeps 007 and its revert,
  and G-D does not restart by itself.
- **Or** recreate the disposable project and replay the sequence.

## 8. Open items and risks

- **008** needs its own decision and its own plan. The validator has no 008 phase yet, and 008's version must be
  later than 007's.
- **The G-D commands assume no data.** With data on staging (G-E) they refuse, `revert-007` included. The plan's G-E
  matrix also predates the G-C3 revision (report 19, section 7).
- **Worker identity.** The worker still connects as the table owner, so the new column grants do not bind it.
- **CLI telemetry.** Still the owner's decision (report 20, section 8). The evidence does not record whether these two
  runs kept `DO_NOT_TRACK=1`.
- **Nothing is on GitHub.** The P4.4 work, gates A to D, exists only in this Mac's repository and its git-ignored
  `private/` evidence.
- **Two local P4.4 branches.** `p44/staging-validation` does not contain the Gate D commits. `p44/gate-d-tooling` is its
  direct descendant, so a fast-forward would join them; that was not done.

## 9. Not authorised and not done

008, anything on the live project, real data, GitHub push or merge, deployment, email, scheduling, automation and
applications.

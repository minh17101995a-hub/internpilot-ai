# 24 · P4.4: proposal 008 applied to staging — completion report

23 Nov 2026 · local branch `p44/gate-d-tooling`. Code commit `023c4a2`, run from the git-ignored export
`build/p44-staging-validator/023c4a2` (byte-identical to the commit, re-verified before the execute run). The manifest
status is updated in `5177c54`; this report is in the following docs commit. Nothing was pushed, merged or deployed.
The live project was not contacted.

**Decision: 008 GATE DONE.** Proposal 008 is applied to the Singapore staging project, and only there. Neither 007
nor 008 is applied to the live project.

## 1. Runs

Both runs were made by the owner, in the owner's Terminal. Everything below was read from the evidence files
afterwards; the terminal output was not seen.

| When (UTC) | Step | Result | Evidence |
|---|---|---|---|
| 23 Nov 07:30:14 | `migrate-008`, read-only dry run | 82/82 PASS; nothing changed | `migrate-008_20261123T073046Z.json` |
| 23 Nov, before 07:41 | Owner: **"EXECUTE 008 ON STAGING"** | | |
| 23 Nov 07:49:04 | `migrate-008 --execute-008` | **218/218 PASS; committed** | `migrate-008_20261123T075011Z.json`, `S2_catalogue.json`, `G-008_outside_before.json`, `G-008_snapshot_before.json`, `S1_catalogue.json`, `R0b_records.json`, `G-008_plan.json` |

There were exactly these two `migrate-008` runs. No other 008 phase was run on staging. The owner chose to execute
rather than first add the optional trigger check of report 23, section 13.1.

## 2. What was applied

- **File.** `20261123070000_008_upload_verification.sql`, staged byte-identical from
  `db/proposals/008_upload_verification.proposed.sql` (SHA-256
  `6e65e2a48706205dfb51b51948880f89168b1cdf7bdfe2806c6a3e683fe56df3`).
- **How.** `supabase db push --yes` with the pinned CLI 2.122.0 over `verify-full`, as one transaction that includes
  008's own post-check. The CLI reported `Applying migration 20261123070000_008_upload_verification.sql...` and exit 0.
  A second dry run found nothing pending.
- **History on staging.** 001-006, 009, 007, 008: nine rows. The statements recorded for each equal the pinned
  digests, 008's included (`26b4ad807e05…`).
- **The function** `reject_candidate_document(uuid, text)`: SECURITY DEFINER with `search_path=public, pg_temp`, owned
  by `postgres` like the tables, its body as reviewed (source digest `a2ac897f…`).
- **The policy** `owner_delete_unverified_objects` on `storage.objects`: DELETE, `authenticated` only, its definition
  equal to the rehearsed one. It is the only policy that lets anyone delete from `storage.objects`.
- **Grants added: exactly one.** EXECUTE on the function for `authenticated`. Not `anon`, not `service_role`, not
  PUBLIC.
- **Bucket limits.** The three buckets stay private and now carry the reviewed limits:

| Bucket | Size limit | Types |
|---|---|---|
| `candidate-originals` | 10,485,760 bytes | PDF, DOCX |
| `tailored-resumes` | 10,485,760 bytes | PDF, DOCX |
| `application-receipts` | 10,485,760 bytes | PDF, DOCX, PNG, JPEG |

## 3. What did not change

- **Everything 001-006, 009 and 007 left.** The inventory after 008 (S2), minus 008's own rows, equals S1 with its
  grants, as the G-D execute evidence recorded it. Grants on 001-006 objects are still exactly 009's result, and 007's
  are still its 29. All 24 default-privilege entries are unchanged.
- **Exposure.** Only the reviewed one remains (`anon` EXECUTE on `is_owner()`). The grant model is still `009`.
- **The whole database.** The only differences are one more function in `public` (51 to 52) and one more policy, on
  `storage.objects`. Roles, extensions, event triggers, publications, other schemas, the buckets' names and privacy,
  storage objects and auth users are unchanged.
- **Outside `public`.** Exactly one change, the new policy. Schema privileges, Supabase's own schemas and functions,
  roles, memberships and the other default privileges are unchanged.
- **Marker and data.** The marker is the one G-C1 committed. No data: only the 51 reference rows, 0 auth users,
  0 storage objects. The record fingerprints taken before 008 equal those taken before 007.

**Authorization after 008**, by EXPLAIN only, as each API role: equal to the 009 matrix plus 007's, as before. 008
adds no table or column grant. A read-only probe cannot call a function, so the new EXECUTE grant is checked in the
catalogue instead: `authenticated` may execute it; `anon`, `service_role` and PUBLIC may not.

## 4. Agreement with the rehearsal

- **Checks.** The 218 checks are the rehearsal's 210 plus 8 hosted ones: six identity checks and the CLI's TLS check,
  which runs twice. No rehearsal check was missing on staging, and the order is the same.
- **Change set.** The whole-database change set is identical to the rehearsal's.
- **Inventory.** The digest of the inventory after 008 (S2) equals the rehearsal's, and staging's `S2_catalogue.json`
  equals the PostgreSQL 17.12 rehearsal's file row for row.
- **Recomputed offline.** The digests of the S2, S1 and before-snapshot files equal those in the evidence. S2 minus
  008's rows equals S1, and 008's rows equal `data/inventory_008_2026.json`. The snapshot of everything outside
  `public` taken before 008 equals the one taken before 007.
- **The open point of report 23, section 13.1** is settled for this run: the bucket update went through and the
  limits are in place. The bodies of Supabase's storage triggers were still not read.

## 5. Digests for later gates

| What | Digest |
|---|---|
| Whole database before 008 (equal to G-D's "after") | `5385283fd5e2…` |
| Whole database after 008 | `df5add7c3678…` |
| Inventory before 008, S1 | `ab0f925785a3…` |
| Inventory after 008, S2 | `85180c7f982a…` |

The full values are in `migrate-008_20261123T075011Z.json`.

## 6. State now

- **Staging (Singapore).** 001-006, 009, 007, 008. No data.
- **Live project (Sydney).** Not contacted. 001-006 by its last recorded read on 31 Oct 2026.
- **Manifest.** `db/release/sequence.json` marks 008 "applied on staging (008 gate, 23 Nov 2026); not applied to the
  live project". Nothing is left in `planned`.
- **Git.** Everything is local. `p44/gate-d-tooling` holds the Gate D and 008 work on top of `p44/staging-validation`,
  which is unchanged at `2d10cd6`. The Mac checkout is still on `p3/eligibility-scoring` with its untracked files.
- **Exports.** `build/p44-staging-validator/023c4a2` ran 008. The older export `734d6c6` must not be used for the 007
  commands any more (report 23, section 5).

## 7. Recovery (prepared; not run)

- **Check again:** `--phase validate-008` from the export `023c4a2` repeats the post-checks in a read-only session at
  any time.
- **Undo by roll-forward:** `--phase revert-008 --revert-version <UTC later than 20261123070000>`, as a read-only dry
  run first, then `--execute-revert-008` on a separate instruction. It pushes `008_rollback` as a new migration, which
  drops the function and the policy and clears the limits. Rehearsed on PostgreSQL 17.12: 71 checks for the dry run,
  191 for the execute. History then keeps 008 and its revert, and the gate does not restart by itself. Undoing 007
  needs 008 undone first.
- **Or** recreate the disposable project and replay the sequence.

## 8. Open items and risks

- **No behaviour on staging yet.** No real upload or signed-in user has exercised the function, the policy or the
  limits, and Supabase Storage's enforcement of the limits is only provable with a real upload. That is G-E, with
  synthetic users and files, and it needs its own plan and approval.
- **The small web change** of plan 22, item 6 (count removed files), is not approved and not made.
- **The validator assumes no data.** With data on staging (G-E) the 007 and 008 phases refuse, `revert-008` included.
- **Worker identity.** The worker still connects as the table owner, so 007's column grants do not bind it.
- **CLI telemetry.** Still the owner's decision (report 20, section 8). The evidence does not record whether these two
  runs kept `DO_NOT_TRACK=1`.
- **Nothing is on GitHub.** The P4.4 work, gates A to D and 008, exists only in this Mac's repository and its
  git-ignored `private/` evidence.
- **Two local P4.4 branches.** `p44/staging-validation` contains neither the Gate D nor the 008 commits.
  `p44/gate-d-tooling` is its direct descendant, so a fast-forward would join them; that was not done.

## 9. Not authorised and not done

G-E, the web change, anything on the live project, real data, GitHub push or merge, deployment, email, scheduling,
automation and applications.

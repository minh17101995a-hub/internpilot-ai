# 22 · P4.4: proposal 008, upload verification — review plan

23 Nov 2026 · local branch `p44/gate-d-tooling` (proposal as of code commit `754dd00`). This is a plan only: nothing
here has been applied. 008 is not applied anywhere, and applying it to staging would need the owner's separate
instruction (proposed: **"EXECUTE 008 ON STAGING"**). No hosted connection was opened to write this plan.

## 1. What 008 is

`db/proposals/008_upload_verification.proposed.sql`, SHA-256
`6e65e2a48706205dfb51b51948880f89168b1cdf7bdfe2806c6a3e683fe56df3` (pinned in `db/release/sequence.json` as planned).
Seven statements: one function, one REVOKE, one GRANT, two bucket updates and two DO blocks (the policy, the
post-check).

It is the database half of the server-side upload check that the web app already has (report 11, section 6).

| Part | What it does | Where |
|---|---|---|
| `reject_candidate_document(uuid, text)` | The signed-in owner marks a **pending** upload that failed the check as `failed`, with one of nine fixed reasons, and an audit event is written. SECURITY DEFINER, `search_path=public, pg_temp`, calls `require_owner()` | `public` |
| Policy `owner_delete_unverified_objects` | The owner may delete an object in `candidate-originals` or `application-receipts`, in the owner's own folder, only while its document row is `pending` or `failed`. An uploaded document's object can never be deleted this way | `storage.objects` |
| Bucket limits | 10,485,760 bytes on the three private buckets; PDF and DOCX only, plus PNG and JPEG for `application-receipts` | three rows of `storage.buckets` |

**What changes for the owner.** Today a rejected upload is never recorded as uploaded and never offered, but its row
stays `pending` and its file stays in the private folder. With 008 the app marks it `failed` and removes the file.

**Unlike 007, it reaches outside `public`:** one policy on `storage.objects` and limits on three `storage.buckets`
rows. Both are Supabase-managed tables. It drops and alters nothing, and touches no candidate or application row.

**Privileges.** The function is revoked from PUBLIC, `anon`, `authenticated` and `service_role`, then granted to
`authenticated` only (G-C3 revision). No table or column grant changes.

**Rollback.** `008_rollback.proposed.sql` (SHA-256 `f1dfd94c92ff…`) drops the policy and the function and clears the
bucket limits. Rows already marked `failed` stay `failed`, with their audit events.

## 2. Review findings

**It matches the web check** (read side by side; no test ties the two together yet):

| Rule | Web (`apps/web/src/lib/upload-check/inspect.ts`) | 008 |
|---|---|---|
| Size limit | 10,485,760 bytes | `file_size_limit = 10485760` |
| Rejection reasons | nine, plus `not_found`, which is never sent to the database | the same nine |
| Types | PDF, DOCX; PNG and JPEG only for receipts | PDF, DOCX; PNG and JPEG on `application-receipts` only |

**It needs 009 and is independent of 007.** The delete policy reads `candidate_documents` as the signed-in user, who
has SELECT there only since 009. On the 2026 defaults without 009 the 008 test fails for exactly that reason. Staging
has 009 and 007.

**Measured** with `scripts/g008_preview.py` on PostgreSQL 17.12: the staging-like cluster of the Gate D rehearsal,
a non-superuser `postgres`, 001-006, 009 and 007 through the pinned CLI, then 008 as the next migration under a
provisional version. 17 of 17. The starting inventory there has the same digest as staging's after Gate D
(`ab0f925785a3…`).

| What the validator compares | Change by 008 |
|---|---|
| Whole-database snapshot | functions in `public` 51 to 52; one more policy, `storage / objects / owner_delete_unverified_objects`; nothing else |
| Everything outside `public` | exactly one difference: that policy |
| Schema inventory | one function, one policy, the function's three grant rows |
| Exact grants | one row added: EXECUTE for `authenticated`; none removed |
| Default privileges (24 entries), row counts | unchanged |
| Buckets | from no limits to the limits above |
| Matrix against 009 + 007 | one difference: `authenticated` can execute the new function |
| Exposures | unchanged: only the reviewed one |
| Statements the CLI records | `26b4ad807e05f7f4a34308165f2ea8b937d882b2a236fcd9267f83b4cd2796c8` |
| Rollback, pushed as a later migration | every item above back to the state before 008; history keeps 008 and its revert |

- **Behaviour** with synthetic rows in a rolled-back transaction, 17 checks:
  - a visitor and the service role cannot call the function; a stranger gets `NOT_OWNER`;
  - neither a visitor nor a stranger can remove the owner's objects;
  - the owner cannot reject with a reason outside the list, cannot reject an uploaded document, and cannot reject twice;
  - the owner can remove the rejected object, and the uploaded document's object stays;
  - one audit event carries the reason.
- **Re-runnable:** a second run changes nothing.
- **Also covered already:** the sequence rehearsal pushes 008 after 007 and ends identical on a fresh database (21 of
  21 today); the database test for 008 passes on the three profiles that have what it needs.

**Staging can take it, by its recorded evidence** (nothing was queried for this plan):

- `postgres` holds every privilege on `storage.buckets`, UPDATE included (ACL in the snapshot of 23 Nov 06:40 UTC).
- `postgres` may create policies on `storage.objects` through Supabase's policy grants (G-C1 evidence).
- `storage.objects` has three policies today, all from 002 and 004: one SELECT and two INSERT. Nothing can delete.
- Not recorded anywhere: whether row-level security is on for `storage.objects` and `storage.buckets`. It is
  Supabase's default, and 002's policies rely on it. The preflight should read it (section 5).

**Points to know before deciding:**

- **The policy also covers pending uploads.** The owner can remove the file of an upload that has not been checked
  yet, not only a rejected one (measured). That is the proposal's stated intent; option B narrows it.
- **Why a policy and not SQL.** Deleting a `storage.objects` row by SQL would not remove the file itself. The policy
  lets the Storage API do it, as the owner.
- **A web detail outside 008.** After a rejection the app reports the file as removed whenever the Storage API returns
  no error, even if it removed nothing (an empty list). It should count the removed entries. One small web change.
- **`tailored-resumes` gets limits although nothing writes there yet.** Precautionary.
- **The file's own post-check does not compare the policy's definition** if a policy of that name already exists. The
  validator must compare it with the rehearsed one.
- **What cannot be rehearsed offline:** that Supabase's Storage service enforces the bucket limits on upload. The
  migration only sets them. Proving the enforcement needs a real upload, which belongs to G-E.

## 3. Design options (the owner chooses; A is ready)

- **A (current).** One migration with all three parts; the delete policy covers `pending` and `failed`.
- **B.** The delete policy covers `failed` only. Stricter: an abandoned upload stays until the app rejects it. One
  changed line in 008, so a new file hash and statement digest, and the tests and the preview again.
- **C.** Split: the bucket limits first as their own migration, the function and the policy later. The limits are the
  lowest-risk part, but this means two gates.

## 4. Deployment version and naming

- **008 deploys as `<version>_008_upload_verification.sql`.** The version is a 14-digit UTC timestamp assigned when
  this plan is approved, later than `20261123050000` (007).
- At approval the manifest entry moves from `planned` to `sequence` with that version and the statement digest, and
  `008_rollback` is pinned under `reverts` without a version. The digest above is re-measured in the rehearsal.
- `supabase/migrations` keeps 001-006 until the production decision.

## 5. Tooling changes required before the gate (offline work after this plan is approved)

| Where | Today | Change |
|---|---|---|
| Validator phases | none for 008 | `preflight-008`, `migrate-008` (read-only dry run; `--execute-008`), `validate-008`, `revert-008`, on the Gate D pattern: fingerprint required, G-C1 marker provenance, API-role isolation, CLI checks, read-only sessions, everything repeated immediately before a push |
| Entry state | none | exactly what Gate D left: history 001-006, 009, 007 with the pinned digests; whole-database digest `5385283fd5e2…` and inventory S1 `ab0f925785a3…` from the Gate D execute evidence, refusing when it is missing; grants exactly 009 + 007; only the 51 reference rows; 008 not applied |
| Capability, read-only (new) | the baseline checks cover creating storage policies and inserting buckets | add: UPDATE on the two limit columns of `storage.buckets`; row-level security on for `storage.objects` (required) and `storage.buckets` (reported); the three buckets exist and are private |
| Push folder | 001-006 + 009 + 007 | plus 008, through `release.stage`; a revert adds `008_rollback` under its own later version |
| Post-checks | none | history with 008 and its digest; the function with its definer, search path and owner; exact grants = 009 + 007 + one row; audit against a new `TARGET_008`; only the reviewed exposure; the policy's command, role and definition equal the rehearsed ones; bucket rows equal the expected limits; inventory minus 008 = S1; whole-database comparison = one function and one policy; default privileges unchanged; still no data |
| "Nothing outside `public` changed" | must be empty (009, 007) | must be **exactly the one policy**: 008 is the first migration since the baseline that is allowed to differ there, and only by that row. The bucket limits are checked row by row, because no snapshot holds them |
| "008 not applied" in the 009 and 007 state checks | required by `validate-007` and `revert-007` | unchanged on purpose: after 008 those two phases refuse. `validate-008` then covers everything `validate-007` did, and an undo goes in order: `revert-008` first |
| Behaviour on staging | none | none in this gate: it needs document rows and stored objects, and staging holds no data. It stays offline (database test, preview) until G-E |
| Rollback rehearsal | the preview pushes the rollback as a later migration | `revert-008` as a rehearsed, read-only dry run plus execute on its own instruction. No committed rehearsal and no `migration repair`, as in Gate D |
| Tests | one database test for 008's behaviour; web tests with a fake client | add: `TARGET_008` audit and exact grants on the profiles with 009; the snapshot differences; manifest and refusal tests; one test that keeps the web's reasons, size and types equal to 008's |
| Rehearsal | `g008_preview.py` measures the migration itself | a rehearsal of every 008 command through the validator on the staging-like cluster after Gate D, with the refusal cases; the preview is then folded into it |

## 6. Gate procedure (after approval of this plan, the tooling and a dry run)

1. **Read-only preflight and dry run** (owner-run): the section 5 checks in a server-enforced read-only session.
   - The push folder holds 001-006, 009, 007 (applied) and the 008 file only.
   - The CLI dry run lists exactly the 008 file.
   - Nothing changes: the whole-database digest and the bucket rows are the same afterwards.
2. **Execute** (only on "EXECUTE 008 ON STAGING"): the checks repeated immediately before the push; one transaction,
   including 008's own post-check; a second dry run finds nothing pending.
3. **Post-checks** (`validate-008`), as in section 5.
4. **Recovery.** An error before commit applies nothing. After commit: stop and keep the evidence; the owner decides
   between `revert-008` (roll forward) and recreating the disposable project. No automatic retry, reset or rollback.
5. **Stop after the gate.** What follows are separate decisions: G-E with synthetic users, and the live project.

## 7. Review checklist for the owner

- [ ] Accept 008 as written (option A), or choose B or C.
- [ ] Accept the deployment rule: 008 gets a version later than 007's at approval.
- [ ] Accept "EXECUTE 008 ON STAGING" as the instruction for the execution.
- [ ] Accept that behaviour on staging waits for G-E, because it needs rows and files.
- [ ] Approve the section 5 tooling changes and their offline rehearsal (no hosted contact).
- [ ] Decide whether the small web change (count the removed files) is done alongside.
- [ ] Then approve one read-only dry run on staging.
- [ ] Later and separately: "EXECUTE 008 ON STAGING".

## 8. Risks and open items

- **Supabase-managed tables.** 008 writes a policy and three rows where Supabase owns the tables. The recorded
  evidence says `postgres` may; the first proof is the dry run's capability checks, and then the execution itself.
- **No data on staging.** As in Gate D, every phase assumes an empty pipeline. With data they refuse.
- **Local differences.** In the local stub `postgres` owns the storage tables and `storage.buckets` has no row-level
  security, so ownership and Supabase's own policies cannot be rehearsed offline.
- **The live project later.** Bucket limits apply to new uploads; stored files are not re-checked. Counting stored
  files over the limits belongs to the production plan, with the backup.
- **CLI telemetry** is still the owner's decision (report 20, section 8).
- **Not authorised now:** 008 on staging, the tooling of section 5, anything on the live project, real data, GitHub
  push, deployment, email, scheduling and automation.

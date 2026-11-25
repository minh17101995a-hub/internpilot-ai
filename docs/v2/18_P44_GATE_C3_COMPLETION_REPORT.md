# 18 · P4.4 Gate C3: staging privilege hardening (migration 009) — completion

21 Nov 2026 · local branch `p44/staging-validation`. The commands ran from code commit `85a472a`, exported to the
git-ignored `build/p44-staging-validator/85a472a`. This report is in the following docs commit. Nothing was pushed,
merged or deployed.

**Decision: G-C3 DONE.**

- Migration 009 was applied to the approved Singapore staging project in one transaction, through the pinned Supabase
  CLI 2.122.0 over `verify-full`. 83 of 83 checks passed.
- The grants changed exactly as planned and rehearsed.
- 54 of the 55 exposures are gone. The one left is the reviewed `anon` EXECUTE on `is_owner()`.
- Nothing outside `public`'s grants changed, apart from `postgres`'s default table privileges in `public`.
- The live project was not contacted.
- G-D (migration 007) needs its own approval. Its review plan is report 19.

The project ref is shortened here (`fhes…`). No credential and no candidate data appear in this file.

## 1. Approvals and runs

| When (UTC) | Run (owner's Terminal) | Code | Result | Evidence (`private/internpilot2/staging_evidence/`) |
|---|---|---|---|---|
| 21 Nov | Owner approves the execution package and one read-only dry run | | | |
| 09:50:14 | Read-only dry run | `85a472a` | 40/40 PASS. Server-enforced read-only session; no GRANT/REVOKE run; exactly 009 pending; nothing changed | `privileges-009_20261121T095108Z.json`, `G-C3_plan_009.json` |
| 21 Nov | Owner: **"EXECUTE STAGING PRIVILEGE HARDENING"** (009, Singapore staging only) | | | |
| 09:55:28 | **Execute** (`--execute-009`) | `85a472a` | **83/83 PASS; committed** | `privileges-009_20261121T095633Z.json` |

## 2. What was applied

| | Value |
|---|---|
| Deployment file | `20261121090000_009_least_privilege.sql` (version `20261121090000`, name `009_least_privilege`) |
| Source | `db/proposals/009_least_privilege.proposed.sql`, SHA-256 `1e1749cdd63a762982d307ae6005066bf8c30d46a4346656491a70b18d66b14f` (pinned in `db/release/sequence.json`) |
| Push | the push folder held 001–006 (already applied) and the 009 file. The CLI applied only 009 ("Applying migration 20261121090000_009_least_privilege.sql"), exit 0; a second dry run found nothing pending |
| Atomicity | one transaction: 009's precondition, all GRANT/REVOKE statements, its self-check and the CLI's history row |
| History | exactly 001–006 + 009. For all 7 entries, the SQL the CLI recorded equals the pinned digest |

## 3. Verification of the seven items

| # | Item | Evidence (execute run) |
|---|---|---|
| 1 | 009 committed; nothing pending | push exit 0; second dry run empty; history ends with `20261121090000 / 009_least_privilege`, with its statements digest equal to the pin |
| 2 | Exactly the expected GRANT/REVOKE changes | Before the push, the exact grants equalled the G-C2 baseline. After it, they equal the rehearsed result of 009, and the audit against TARGET_009 is empty. The difference between the two is the reviewed plan: 310 → 86 grants (233 revoked, 9 granted, 77 unchanged). Default privileges: only `postgres` / `public` / tables changed, to `{postgres=arwdDxtm/postgres}`; the other 23 entries are unchanged, text for text |
| 3 | Exposure count 1 | only `anon can execute SECURITY DEFINER is_owner()` remains (was 55) |
| 4 | Authenticated reads and owner paths | see below |
| 5 | No unauthorised operations for API roles | see below |
| 6 | Marker, data and unrelated objects unchanged | see below |
| 7 | Sydney not contacted | see below |

**Item 4: authenticated reads and owner paths.**

- As `authenticated` (EXPLAIN only, in a read-only transaction), the server now allows SELECT on 15 relations (it was
  6) and exactly the 9 column grants (unchanged).
- EXECUTE on the 28 owner and helper functions is unchanged, per the audit.
- The 11 trigger functions of 001–006 (`immutable_row()`, `set_updated_at()`, the `*_check`, `*_guard` and similar)
  are no longer callable directly by any API role; they were callable only through PUBLIC. Their triggers still fire,
  because PostgreSQL checks EXECUTE on a trigger function when the trigger is created, not when it fires.
- The full owner journey (39/39) and the DB suite (290 tests) passed offline on the staging-like baseline with 009. They
  cannot run on staging, which holds no users or data, and importing any is not authorised.

**Item 5: no unauthorised operations for API roles.**

- No API role holds table-level INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER or MAINTAIN on any 001–006
  relation (audit empty). So LOCK … ACCESS EXCLUSIVE and REINDEX are impossible too. The only direct write rights left
  are the 9 reviewed column grants of `authenticated` on `evidence_facts` and `job_sources`, unchanged by 009.
- No API role holds a sequence privilege or CREATE in `public`.
- EXPLAIN as each role (`anon`, `authenticated`, `service_role`) equals the 009 matrix.
- TRUNCATE, TRIGGER, REFERENCES and MAINTAIN were deliberately not attempted on staging (read-only policy). Offline, on
  the same PostgreSQL 17.12, every catalogue right was shown to match actual behaviour statement by statement.

**Item 6: marker, data and unrelated objects unchanged.**

- The marker still names this project and server, with bootstrap id `03aafecf-e216-4f2e-bd14-d402a571eb50`.
- 0 rows in the 21 application tables, 0 auth users, 0 storage objects.
- The schema inventory equals S0 apart from grants.
- The outside-`public` snapshot is identical: every schema's privileges, Supabase's schemas, roles, memberships and
  the other default privileges.
- In the whole-database snapshot, the only change is that one default-privilege entry.
- No 007 or 008 object exists.

**Item 7: Sydney not contacted.**

- The tools read only `STAGING_*` settings.
- Before connecting, the target matched the approval and was not on the denylist.
- The open connection was verified as the approved Singapore endpoint, and the CLI's connection string was verified
  (host, port, user, database, `verify-full`, CA).
- No production identifier appears in either evidence file.

**Snapshots.**

- Whole database: before `81c7351c6c6f…` (equal to the G-C2 after-state, so nothing changed in between), after
  `ffa493b32dab…`.
- Schema inventory including grants after 009 (S0b): `8d9161a7d15a…`. S0b is the reference for G-D.

**Evidence hygiene.** The validator writes evidence through its scrubber, which removes the password (raw and
percent-encoded) and the connection string. A scan of both files and `G-C3_plan_009.json` finds no connection string,
key, token, password field, e-mail address, full project ref or production identifier.

## 4. Privilege state of staging after G-C3

The matrix of report 17, section 3, is now live:

- `authenticated`: SELECT on the 15 relations the web reads or 004–006 granted; the evidence_facts and job_sources
  column grants; EXECUTE on 28 functions.
- `service_role`: SELECT on 3 relations; EXECUTE on 30 functions.
- `anon`: EXECUTE on `is_owner()` only.
- PUBLIC: nothing.
- Schema USAGE: unchanged.
- New tables, sequences and functions that `postgres` creates in `public` start with no API-role privileges, so 007
  and 008 grant explicitly (both revised in G-C3).
- **What this unblocks** (report 15, section 6): the web app's reads, and the storage upload policies' check on
  `candidate_documents`. Both can be exercised in G-E, with test users, under a separate approval.

## 5. Not modified

- **Live project (Sydney):** not contacted.
- **Data:** no candidate data imported; 007 and 008 not applied.
- **Repository:**
  - migrations 001–006 are byte-identical to `main`;
  - `supabase/migrations` holds only 001–006 (009 is staged from `db/proposals` by the manifest);
  - the Mac checkout is still on `p3/eligibility-scoring` with its untracked files.
- **Elsewhere:** GitHub, Vercel, email and scheduling untouched.

## 6. Recovery (available, not needed)

- **Undo 009 by roll-forward:** `--phase revert-009 --revert-version <UTC version later than 20261121090000>`. Run it
  as a read-only dry run first, then `--execute-revert-009` on a separate instruction.
- It restores the G-C2 grants and all 24 default-privilege entries, text for text. History then reads 009 followed by
  `009_rollback`; no migration repair is used.
- Rehearsed with the pinned CLI (48/48).

## 7. Remaining risks

- **Accepted leftovers** (report 16):
  - `anon` EXECUTE on `is_owner()`;
  - two unusable `service_role` grants (a view and an invoker function);
  - mutable search paths on invoker functions.
- **Data API caches.** PostgREST and GraphQL may need a schema reload before the new grants show in their
  introspection. This matters only when the web app is connected (G-E).
- **Future migrations** must grant explicitly and revoke PUBLIC EXECUTE on new functions. 007 and 008 do.
- **G-D tooling still assumes "001–006 then 007"** (report 19, section 4):
  - its fixed 007 version (`20261120000000`) sorts before 009 and would be refused by the CLI;
  - it compares against the pre-009 S0.

  It must be updated before G-D.

## 8. Next

G-D: the review plan for migration 007 is report 19. Applying 007 (and later 008) needs separate approvals.

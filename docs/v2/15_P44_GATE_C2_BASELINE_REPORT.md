# 15 · P4.4 Gate C2: baseline migrations 001–006 on staging

21 Nov 2026 · local branch `p44/staging-validation`. The execute run used code commit `9a58401`, exported to the
git-ignored `build/p44-staging-validator/9a58401`. The step 1 dry run used `e07e4b7`. Between the two, `9a58401`
changed only the checks that run after the push (section 4). This report is in the following docs commit. Nothing was
pushed, merged or deployed.

**Decision: G-C2 DONE.**

- Migrations 001–006 were applied to the approved Singapore staging project, in order, one transaction per file. They
  went through the pinned Supabase CLI 2.122.0 over `verify-full`.
- 59 of 59 checks passed.
- The project now matches the offline rehearsal exactly: schema inventory, privilege matrix and exact grants.
- The live project was not contacted.
- Two things remain until proposal 009:
  - 55 defence-in-depth privilege exposures (section 5);
  - two functional gaps of the 2026 defaults: the web app cannot read its tables, and storage uploads are refused
    (section 6).
- Next is G-C3, the offline security review of proposal 009 (report 16). Applying 009 to staging needs its own
  approval.

The project ref is shortened here (`fhes…`); the full identity is in the git-ignored approval file. No credential and
no candidate data appear in this file.

## 1. Approvals and runs

| When (UTC) | Run (owner's Terminal) | Code | Result | Evidence (`private/internpilot2/staging_evidence/`) |
|---|---|---|---|---|
| 20 Nov | Owner: "EXECUTE STAGING BASELINE" (gated: read-only preflight first) | | | |
| 21 Nov 07:05:18 | Step 1, read-only dry run | `e07e4b7` | 30/30 PASS. Server-enforced read-only session; exactly 001–006 pending; snapshot unchanged (`ecb8771c011e…`) | `baseline_20261121T070523Z.json` |
| 21 Nov | Owner approves step 2: 001–006 on the Singapore staging project only | | | |
| 21 Nov 08:18:46 | **Step 2, execute** | `9a58401` | **59/59 PASS; pushed** | `baseline_20261121T081856Z.json`, `S0_catalogue.json` |

## 2. Applied migrations

The six files the CLI pushed, as recorded in the evidence before the push. Each SHA-256 equals the pinned value in
`internpilot.dbcheck` and the file on `main` (`9f35ce5`).

| Version | Name | SHA-256 |
|---|---|---|
| 20261025000000 | 001_initial | `aff772c12d0c76406bcf440a9ac67040cdbbbea067fa392faa5b3f202700381e` |
| 20261025000100 | 002_p0_review | `d2fd33912ca4d9d874926c49b9497ddf21bc2105748cb9179ccf330828511c1a` |
| 20261025000200 | 003_p2_scout | `b2f36738ce0f1a4a86a4d6aef7d4f48502ccbda3ef771834129b6c020df5d73e` |
| 20261027000000 | 004_p3_candidate_history | `46359acd9ea70a28a91591dd8ac83ee5adecd2d9bf63fc6d2437594f522611c6` |
| 20261028000000 | 005_fact_review_audit | `d10039040336ce91ca0e6cb613fc629fd4fd41f2ee32acd3f05775c99c1fcd41` |
| 20261029000000 | 006_origin_trust | `0860023a4fe359915b13ef830039abcae69a2046ed67dc0dad97e63df66dee15` |

- The CLI printed one "Applying migration" line per file and exited 0.
- A second dry run found nothing pending.
- `supabase_migrations.schema_migrations` holds exactly these six versions and names.
- No other file was in the push folder: no 007, 008, 009, seed or config.

## 3. Database after G-C2

**Snapshot.** The whole-database snapshot before the push was `ecb8771c011e…`, the state G-C1 left (also measured
in step 1). After the push it is `81c7351c6c6f…`. The comparison found only additions:

| Where | Added |
|---|---|
| `public` | 21 tables, 1 view (`confirmed_prior_applications`, `security_invoker`), 63 indexes, 3 sequences, 44 functions, 25 policies |
| `storage` | 3 policies on `storage.objects`; 3 buckets (`application-receipts`, `candidate-originals`, `tailored-resumes`), all private |
| `supabase_migrations` (new schema, no grants) | the CLI's history table and its primary key |

Nothing was removed or changed anywhere else. These are all unchanged:

- roles, extensions, default privileges, event triggers and publications;
- every other schema and every schema's privileges;
- storage objects and auth users.

**Schema inventory (S0).**

- Digest `6193f7466a08…`. Recomputed from `S0_catalogue.json`, it matches the recorded value.
- It is identical, row for row, to the rehearsed expectation: 22 relations, 314 columns, 179 constraints, 63 indexes,
  18 triggers, 44 functions, 28 policies, 165 table grants, 9 column grants and 132 function grants.

**Privileges.**

- The privilege matrix (every API role on every table, column, sequence and function, plus RLS, policies and role
  attributes) equals the rehearsed 2026 baseline.
- The exact grants equal it too.
- Schema `public`: USAGE for PUBLIC, `anon`, `authenticated` and `service_role`; no API role can create objects in it.

**Marker.**

- Unchanged: state `marked`, bootstrap id `03aafecf-e216-4f2e-bd14-d402a571eb50`, fingerprint `7884723f5017…`.
- No API role can reach `internpilot_env` or `supabase_migrations`.

**Data.**

- The 21 application tables have 0 rows.
- 0 auth users, 0 storage objects.
- No 007 object exists, and there are no extension objects in `public` (pgcrypto stays in `extensions`).

## 4. Checks (59, all PASS)

1. **Before connecting (6):**
   - ref equals `--expect-ref`, the env file and the approval;
   - pooler user;
   - approved host;
   - port and database;
   - `verify-full` with the approved CA;
   - not on the production denylist.
2. **In the session, before the dry run (15):**
   - marker and server fingerprint;
   - the capabilities 001–006 need: create policies on `storage.objects` (supautils), insert buckets, reference
     `auth.users`, `auth.uid()` / `storage.foldername()`, pgcrypto outside `public`;
   - `internpilot_env` holds only the marker;
   - no history;
   - `public` empty;
   - no policies, buckets, objects or users;
   - only Supabase's event triggers;
   - default privileges as measured in G-B;
   - no all-tables publication.
3. **Before the push (6):**
   - marker provenance (the G-C1 evidence);
   - the CLI connection string has no password and keeps the approved target and TLS settings;
   - CLI 2.122.0;
   - the push folder holds exactly the six files, each with its pinned hash.
4. **CLI dry run (1):** exactly 001–006 pending, in order.
5. **Immediately before the push (15):** the section 2 preconditions, repeated.
6. **Push (2):** exit 0; second dry run empty.
7. **After the push (12):**
   - history;
   - inventory;
   - matrix;
   - exact grants;
   - marker unchanged;
   - no 007 object;
   - three private buckets with no limits;
   - no data;
   - no extension objects in `public`;
   - each API role kept away from `internpilot_env` and `supabase_migrations` (3).
8. **Whole database (2):**
   - only the expected additions;
   - schema privileges unchanged everywhere; the only new schema is `supabase_migrations`, with no grants.

`9a58401` corrected two post-checks before the run. Neither change touched the write path:

- the grant comparison now covers only `postgres`'s default privileges (Supabase's own `supabase_admin` defaults in
  `public` are not ours);
- the Supabase-managed privileges of schema `public` are recorded, not compared. A before/after check of every
  schema's privileges was added instead.

## 5. Remaining privilege exposures (55; input to G-C3)

| Exposure | Relations | Entries |
|---|---|---|
| TRUNCATE, REFERENCES, TRIGGER, MAINTAIN for `anon`, `authenticated` and `service_role` (approvals and audit_events without TRUNCATE, which 002 revoked) | the 16 tables of 001/002 | 48 |
| The same for `service_role` | the 6 relations of 004–006, including the view | 6 |
| `anon` EXECUTE on SECURITY DEFINER `is_owner()` (explicit grant in 002) | | 1 |

Where these come from: the 2026 default privileges give new tables TRUNCATE, REFERENCES, TRIGGER and MAINTAIN, and
001–006 never revoke them.

None of them can be used through the Data API:

- PostgREST issues no TRUNCATE, LOCK, REINDEX or trigger DDL;
- the API roles cannot create objects in any schema, so they cannot define a foreign key or a trigger.

They are defence-in-depth gaps on a project that holds no data. Proposal 009 removes the 54 table entries. `is_owner()`
for `anon` is a reviewed exception that G-C3 re-examines.

## 6. Functional limitations of the 2026 defaults (until 009)

- **Web reads.** `authenticated` has no SELECT on the 9 tables the web app reads, so the web app cannot read its own
  data on staging (predicted in report 13, section 5.1).
- **Storage uploads refused.**
  - The upload policies on `storage.objects` (`owner_upload_originals`, `owner_upload_receipts`) require a pending
    `candidate_documents` row.
  - That subquery runs as `authenticated`, which has no SELECT on `candidate_documents`, so an owner's upload fails
    with "permission denied for table candidate_documents".
  - Reproduced offline on PostgreSQL 17.12 with the 2026 profile. After 009 the same upload is accepted.
- **Bucket limits.** No `file_size_limit` or `allowed_mime_types` (proposal 008 is not applied). Size and type are
  checked only by the app's upload validation (P4.4 Phase 3).
- **Storage policy design (intended):**
  - reads only in the owner's own folder, and only for the configured owner (`is_owner()`);
  - no UPDATE or DELETE policies (new bytes mean a new key);
  - no browser uploads to `tailored-resumes` (server-side only);
  - `service_role` bypasses storage RLS, which is why the web tier holds no service-role key (ADR-006).

## 7. Not modified

- **Live project (Sydney):** not contacted.
  - The tools read only `STAGING_*` settings.
  - The open connection was verified as the approved Singapore pooler endpoint before any statement.
  - The CLI's connection string was verified before use.
  - No production identifier appears in either evidence file.
- **Data:** no candidate profile, auth user, application or document imported.
- **Proposals:** 007, 008 and 009 not applied.
- **Repository:**
  - migrations 001–006 are byte-identical to `main`;
  - the Mac checkout is still on `p3/eligibility-scoring` with its untracked files;
  - no lock files.
- **Elsewhere:** GitHub, Vercel, email and scheduling untouched.
- **Evidence files:** neither contains the password (plain or URL-encoded), a connection string, a key, a token or the
  owner's email.

## 8. Remaining risks

- Staging cannot exercise the web or storage flows until 009 is applied (G-C3 decision).
- The 55 exposures in section 5.
- **Recovery.** After G-C2 the marker rollback no longer applies; recovery is a new disposable project (report 13,
  section 4.5).
- **CLI version.** The CLI printed that version 3.2.0 is available. The project stays pinned at 2.122.0, and upgrading
  would need a new offline rehearsal.
- **Proposal 007.** Its `service_role` gap (report 13, section 5.4) remains; G-C3 prepares the fix plan.

## 9. Next

G-C3 is the offline security review of proposal 009; the owner approved offline preparation and validation only.
Applying 009 to staging needs a separate approval. Proposals 007 and 008, production, real data, deployment, GitHub and
automation stay out of scope.

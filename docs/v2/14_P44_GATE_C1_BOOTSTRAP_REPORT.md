# 14 · P4.4 Gate C1: staging marker bootstrap

20 Nov 2026 · local branch `p44/staging-validation`. The command ran from code commit `3197b03`, exported to
`/private/tmp/internpilot-p44-3197b03`. The write transaction is the one reviewed in the `b86da67` dry run; `3197b03`
only adds a read-only comparison after the commit. This report is in the following docs commit. Nothing was pushed,
merged or deployed.

**Decision: G-C1 DONE.**

- The staging marker was created on the approved Singapore staging project in one committed transaction.
- 44 of 44 checks passed. The after-commit comparison shows that the marker table and its two indexes are the only
  change anywhere in the database.
- The live project was not contacted.
- G-C2 (baseline 001–006) needs its own owner instruction, **EXECUTE STAGING BASELINE**.

The project ref is shortened here (`fhes…`); the full identity is in the git-ignored approval file. No credential and no
candidate data appear in this file.

## 1. Approvals and runs

| When (UTC) | Run (owner's Terminal) | Code | Result | Evidence (`private/internpilot2/staging_evidence/`) |
|---|---|---|---|---|
| 08:20:18 | G-B read-only connect check | `71a444b` | 16/16 PASS. The server fingerprint `7884723f5017…` is read from the database itself, and the snapshot digest is `812280e0e244…`. | `connect_20261120T082019Z.json` |
| 09:59:16 | G-C1 dry run 1 (approved) | `73351ae` | 18/18 PASS; `execute: false`, `committed: false`. It ran in a server-enforced READ ONLY transaction, and found a storage-policy question for G-C2. | `bootstrap-marker_20261120T095918Z.json` |
| 14:44:23 | G-C1 dry run 2 (approved) | `b86da67` | 26/26 PASS. Checks included: <br>• fingerprint backed by the G-B evidence; <br>• `transaction_read_only=on`; <br>• no transaction id; <br>• snapshot before = after = G-B (`812280e0e244…`); <br>• the supautils policy grant lists `storage.objects` for `postgres`. | `bootstrap-marker_20261120T144424Z.json` |
| 14:56:50 | **G-C1 execute (owner: "EXECUTE STAGING BOOTSTRAP")** | `3197b03` | **44/44 PASS; committed** | `bootstrap-marker_20261120T145652Z.json` |

## 2. Execution result

| Item | Value |
|---|---|
| Committed | yes (`execute: true`, `committed: true`, 0 failed) |
| **Bootstrap id** | **`03aafecf-e216-4f2e-bd14-d402a571eb50`** |
| Project ref in the marker | `fhes…`. It equals the approved ref, verified inside the transaction and again after commit. |
| Server fingerprint in the marker | `7884723f5017ae0fd7e76de094a4e768c0960378d8ce7d7ced65264f32cfde3f`. It equals the expected value, the G-B evidence, and the server's live answer. |
| Marker DDL | SHA-256 `e71d857bc0aa…`, identical to the DDL shown in the approved dry run |
| Snapshot before the write | `812280e0e244…`, equal to G-B: nothing had changed since the G-B check |
| Snapshot after commit | `ecb8771c011e…` |
| Change, before → after (and G-B → after, recomputed independently from the saved snapshots) | **only** `internpilot_env`: one table (`r`) and two indexes (`i`) added; nothing removed |

**Committed objects** (`postgres` owns them):

- schema `internpilot_env`, with its comment;
- table `internpilot_env.marker`, with indexes `marker_pkey` (kind) and `marker_bootstrap_id_key`, and row-level
  security on with no policies;
- one row: `('disposable-staging', fhes…, 03aafecf-e216-4f2e-bd14-d402a571eb50, 7884723f5017…, created_at)`;
- REVOKE ALL on the schema and the table from PUBLIC, anon, authenticated and service_role.

No other object, grant or row was created or changed. There were no errors.

## 3. Checks (all PASS)

1. **Before connecting (7):**
   - ref equals `--expect-ref`, the staging env file and the approval;
   - pooler user `postgres.<ref>`;
   - approved Session pooler host in `ap-southeast-1`;
   - port 5432 and database `postgres`;
   - `sslmode=verify-full` against the approved CA (file SHA-256 `700723581420dd1a…`);
   - not a production identifier (denylist: 1 ref, 2 hosts, 1 identity);
   - the expected fingerprint equals the one the server reported in the passing G-B check.
2. **In the transaction, before writing (16):**
   - exact approved endpoint over TLS;
   - PostgreSQL 17.12;
   - live server fingerprint equal to the expected value;
   - not a replica;
   - anon, authenticated and service_role inherit nothing from `postgres`, `pg_read_all_data` or
     `pg_write_all_data`;
   - no schema-wide default privileges for them;
   - no `internpilot_env`;
   - no migration history;
   - `public` empty;
   - no policies;
   - no buckets, objects or auth users;
   - only Supabase's six event triggers;
   - default privileges as measured in G-B;
   - no all-tables publication.
3. **After writing, same transaction, before COMMIT (19):**
   - the database identifies itself as this project (ref, bootstrap id, fingerprint);
   - PUBLIC, anon, authenticated and service_role hold no USAGE/CREATE on the schema and no table or column
     privilege;
   - RLS is on, and the table is in no publication;
   - the inheritance checks hold again;
   - the schema holds exactly the table and its two indexes;
   - everything else is still untouched.
4. **After COMMIT, new transaction (2):**
   - every staging command now recognises this project and server (marker ref and live fingerprint);
   - the full snapshot comparison shows the marker as the only change.

## 4. Not modified

- **Live project (Sydney, `zvgc…`):** not contacted. The tools read only `STAGING_*` settings. The single connection
  went to the Singapore pooler as `postgres.fhes…` and was verified as that endpoint. The production ref and hosts are
  on the denylist.
- **Other staging state:** unchanged, as shown by the comparison in section 2:
  - no migration history;
  - `public` empty;
  - no policies, buckets, objects or users;
  - roles, extensions, default privileges, event triggers, publications and the relation and function counts of
    every other schema are identical.
- **Repository:**
  - migrations 001–006 are byte-identical to `main` (`9f35ce5`);
  - the Mac checkout is still on `p3/eligibility-scoring` with its untracked files, plus the app-created
    `Claude outputs/` copy of report 13;
  - no lock files.
- **Evidence files:** none of the three G-C1 evidence files contains the password (plain or URL-encoded), a
  connection string, a secret key or a token.

## 5. Undo (before G-C2 only)

```bash
$V --phase rollback-marker --expect-server-fingerprint $FP --bootstrap-id 03aafecf-e216-4f2e-bd14-d402a571eb50
```

Run it as a dry run first, then with `--execute-rollback`. It drops exactly `internpilot_env.marker` and
`internpilot_env` (RESTRICT), and only while nothing else exists. After G-C2 the recovery is a new disposable
project.

## 6. G-C2 readiness (not authorized; needs "EXECUTE STAGING BASELINE")

- **Capabilities 001–006 need**, all yes in the execute run:
  - create policies on `storage.objects`: owner `supabase_storage_admin`, `postgres` not a member, but listed in
    supautils policy grants;
  - insert storage buckets;
  - reference `auth.users`;
  - `auth.uid()` and `storage.foldername(text)` exist;
  - pgcrypto installed outside `public`.
- **Precondition:** the baseline now finds "marked and otherwise empty", the state this run produced.
- **Commands:** report 13, section 7, run from `/private/tmp/internpilot-p44-3197b03`. First the read-only dry run
  (exactly 001–006 pending through the pinned CLI over `verify-full`), then `--execute-baseline` only if the dry run
  passes.
- **Expected writes:** report 13, sections 4.3 and 7.
- **Proposals 007, 008 and 009** remain separate and unapproved.

# 31 · P4.5: migrations 009, 007 and 008 on the live project — review plan

24 Nov 2026 · local branch `p44/gate-d-tooling` (head `5b109ad` when written). Plan only: no hosted connection was
opened, neither Supabase nor GitHub was contacted, and no code, test, tool or private file was changed, pushed or
installed. The live project has still never been contacted, by any tool of P4.4 or for this plan.

**Decision requested:** the owner checklist in section 11. Nothing in this plan is approved yet.

**Revised on 24 Nov 2026, before any approval.** A review in the P4.4 session added two things, on the owner's
instruction. Each is marked "added in review":

- how the stored files get into the backup (sections 3, 7, 8.3, 9, 10 and 11);
- the owner's look at the web app as the required close of the 009 gate (sections 7, 8.1, 9, 10 and 11).

The checklist has 14 items instead of 13. Nothing else was changed, and the revision is a document change only.

**In short.**

- **Read before anything is written.** Two read-only steps on the live project come first. Then the owner's backup.
  Then 009, 007 and 008, one at a time, each on its own phrase.
- **Recommended path:** go to the live project directly. A second staging round stays the fallback, and the choice
  is made again once the live project has been read (section 5).
- **Nothing in the staging tools is loosened.** The live project gets a separate tool, which accepts only the
  project that the staging tools refuse (section 6).
- **Three safeguards, in this order:** each migration is one transaction that rolls back by itself; each has a
  roll-forward revert; the backup is the last resort.
- **Nothing is built yet.** Section 11 asks for 14 decisions.

## 1. What this plan is, and why it needs care

- **Defined in report 30, section 9, part A:** a backup of the live project; a plan for 009, 007 and 008 there; an
  optional further rehearsal; then, per migration, a read-only dry run, the owner's instruction, the execution and
  the post-checks. This plan fills in each of these.
- **The three migrations are validated, but somewhere else.** 009 passed 83 of 83 checks, 007 135 of 135 and 008
  218 of 218 on the disposable staging project (report 30, section 8). That project was new, empty and disposable,
  and it is deleted.
- **The live project is none of those three.** It is about a month old, it holds the owner's real data, and it
  cannot be recreated. On staging the answer to any failure was "recreate the project". Here there are three
  answers, in this order: the open transaction rolls back by itself; a roll-forward revert; and, last, the backup.
- **Almost nothing about it was ever measured.** Its privileges are described in the reports, never read. The first
  hosted step of this plan is therefore a measurement, not a migration.
- **Its name misleads.** The project is called `internpilot-dev`. The owner classified it as production, the system
  of record (report 12, section 2). Every step below names it by its ref as well.

## 2. What is known about the live project

**2.1 On record.** Each fact is as old as its date. Nothing in the repository records a read of the project after
31 Oct 2026.

| Fact | Source | As of |
|---|---|---|
| Name `internpilot-dev`; region Sydney (`ap-southeast-2`); ref starts `zvgc` | reports 12 (sections 2 and 3) and 14 (section 4); plan 28, section 8 | 20 Nov, the owner's project list |
| Created in P1 as the kit's "disposable" project; since P2 and P3 the owner's system of record | report 12, section 2 | 20 Nov |
| Holds real data: the sign-in account, the candidate profile, CV facts, past applications, a CV document, real job postings | report 12, section 2 | 20 Nov |
| Endpoint the worker uses: Session pooler `aws-0-ap-southeast-2.pooler.supabase.com`, port 5432, user `postgres.<ref>` | report 12, section 3; `checklists/evidence/p2_hosted_20261031.md` | 31 Oct |
| PostgreSQL 17.11; login role `postgres` | the same evidence file | 31 Oct, 11:53 SGT |
| Migration history exactly 001-006, under the versions of `db/release/sequence.json` | the same | 31 Oct |
| How they got there: 001 and 002 by `supabase db push` in P1; 003 to 006 through `scripts/p2_hosted_validate.py`, 006 on 27 Oct. CLI 2.122.0 for 003-006 | `checklists/P1_PHASE_GATE.md`, `P2_PHASE_GATE.md`, `P3_MIGRATION_006_PLAN.md`; `targets.py` | 25 to 27 Oct |
| Exactly one `app_owner` row; row-level security on every public table; every SECURITY DEFINER function pins its search path | the evidence of 31 Oct | 31 Oct |
| Rows: jobs 2,619; job sources 6; evidence facts 45; fact reviews 23; profile versions 4; candidate documents 1; prior opportunities 46 with 46 events; import batches 1; work items 8; agent runs 9; audit events 63. Applications, packages, approvals, evaluations and CV versions: 0 | the same | 31 Oct |
| No queued or leased work item, no open worker session, no live source enabled | the same | 31 Oct, at that moment |
| Auth held one user, the owner's account | `checklists/P1_PHASE_GATE.md` | 25 Oct |
| Three private buckets; storage policies for SELECT and INSERT only | the same | 25 Oct |
| `postgres` could create policies on `storage.objects`: 002 and 004 did | report 13, section 8 | October |
| Credentials on this Mac: `agents/.env`, `apps/web/.env.local` and a copy, `agents/.env.save`; unchanged since 25 and 26 Oct by modification time | reports 12 (section 2) and 30 (section 3) | 24 Nov |
| On the production denylist: 1 ref, 2 hosts, 1 connection identity | report 12, section 5.2 | 20 Nov |
| The repository was never linked to it (`supabase link`) | report 12, section 2 | 20 Nov |
| 009, 007 and 008 are not applied there | the manifest; reports 18, 21, 24 and 30. The last migration on record there is 006 | 24 Nov |

**2.2 Stated in the reports, never measured.**

- **Its grants are "legacy".** Report 12 (section 8) says its tables got broad grants from the older default
  privileges, because migration 001 grants nothing itself. Report 13 (section 5.1) describes that picture from a
  local approximation and adds "Sydney never contacted". Whether its defaults also cover functions "cannot be
  verified without reading production".
- **Its defaults may have changed since.** Report 12 notes that Supabase scheduled the 2026 default change for
  existing projects from 30 Oct 2026. All six migrations were applied before that date. Which defaults the project
  has today is not recorded.

**2.3 Never read.** The gates L2 and L3 are defined in section 7.

| Never read | Why it matters here | Read at |
|---|---|---|
| The exact grants of the API roles, and every default-privilege entry | 009 replaces them, and its rollback must be generated from them | L3 |
| Who owns each object in `public`; role attributes and memberships | the migrations run as `postgres`, which can change only what it owns | L3 |
| The schema inventory against the recorded 001-006 one; anything else in `public` | the post-checks compare with it | L3 |
| The statements recorded in the migration history | the pinned digests were measured with CLI 2.122.0; which CLI wrote the rows of 001 and 002 is not recorded | L3 |
| The server fingerprint | every later command is bound to it | L2 |
| Storage: its version, the triggers on `storage.buckets` and `storage.objects`, row-level security there, the bucket rows, stored files over 008's limits | 008 writes there (report 23, section 13.1; plan 22, section 8) | L3 |
| Documents per status | 008's policy lets the owner delete the files of pending and failed uploads | L3 |
| New sign-ups on or off | staging had them on until G-E found it (report 27, section 6) | L3 |
| API keys: which formats exist | nothing in this plan needs a key, except one optional public read (section 6) | not needed |
| Whether the project is running or paused; its plan; its own backups | report 12 notes that free projects pause after a week idle; the live project's plan is not recorded | the owner, in the dashboard |
| Today's row counts, users and stored files | the counts above are of 31 Oct | L3 |
| A backup | no report records one | section 3 |

## 3. The backup before any change (the owner's own step)

The operations notes require it (section 9: "after a backup"). Report 30 lists it first. The kit's runbook names the
two recovery tools together: "compensating migration and backup" (`docs/07_DEPLOY_RUNBOOK.md`).

**What it is for.** None of the three migrations changes or removes an existing row (section 8). The backup is for
what no check foresaw. It is the last of the three safeguards, not the first.

| Question | Answer |
|---|---|
| Who | The owner, in the owner's Terminal. I prepare the commands and never see the files |
| When | On each day a migration is executed, before that day's first write. The first one is gate L5, after the read-only gates |
| What it must hold | The `public` schema with its data, grants and policies; the migration history; the default privileges; the three bucket rows and the storage policies |
| What it should also hold | The Auth users, because the owner's account is the key of every row; the storage object records; the stored files themselves, which no database dump contains |
| How the stored files are copied (added in review) | By the owner, in the dashboard: every file of the three private buckets is downloaded into the backup folder. No tool of this plan reads Storage, and none holds a key that could (section 6, rule 11). The proof is described below |
| What it cannot hold | Project settings: sign-ups, API keys, the Data API settings. The owner notes these separately, without secrets |
| Tool | PostgreSQL's own `pg_dump` 17, already on this Mac (report 20, section 11.1). A dump only reads. The exact commands are prepared and rehearsed offline on synthetic data first |
| Where | A private folder of the owner's choosing, never in git. It holds the owner's real data and the account record: it is the most sensitive file of the project |
| Proof | A record file with names, sizes, SHA-256 values, the tool version, the times and the exit status. And a restore test |

- **The restore test (recommended).** The dump is restored into a throwaway PostgreSQL 17 cluster on this Mac. The
  table list and the row counts are compared with the inventory of L3. The cluster is then removed. It is owner-run
  and offline, because it handles real data, and it prints counts only. A backup that was never restored is not
  known to work.
- **The stored files (added in review).**
  - **Why.** 008 is the first change that lets a stored file be removed: its policy lets the owner delete the files
    of pending and failed uploads (section 8.3). Such a file comes back only from this copy.
  - **What.** Every file in `candidate-originals`, `tailored-resumes` and `application-receipts`. L3 gives the
    number per bucket. On 31 Oct the database recorded one candidate document and no CV version.
  - **How.** The owner downloads them in the dashboard into `files/<bucket>/` inside the backup folder.
  - **Proof, in counts only.** The backup tool hashes the downloaded files and compares them with that day's
    restored dump. Per bucket there must be as many files as stored-object records. For every document that still
    has a stored file, and whose row records a SHA-256 and a size, there must be a downloaded file with exactly
    those. The tool prints how many match, never a name or a value.
  - **The record file** shows each file's size and SHA-256. A storage key begins with the owner's account id, so
    the record shows a digest of the key, not the key.
  - **When.** At the first backup. On a later backup day the copy is repeated only if the stored-object records
    differ from those of the last copy. Before 008, a current copy is a condition (section 8.3).
  - **If there are too many to copy by hand,** a scripted copy would need a key or the owner's sign-in. It is not
    planned here and would get its own approval.
  - **Not verified for this plan:** how the dashboard offers the download; whether a downloaded file keeps its
    stored name (matching is by content, so the name does not matter); and whether the stored-object records can
    be dumped. If they cannot, the number per bucket comes from that day's read-only count, and the content check
    covers the documents marked as uploaded.
- **A second copy** on another medium is the owner's, as in G-F.
- **Supabase's own backups.** Whether the live project's plan includes them is not recorded. If it does, they are an
  addition, not a replacement: the owner cannot hash or test them.
- **What a restore would mean.** Restoring a dump into the live project is itself a destructive change. It is not
  planned here and would get its own plan.
- **Not verified for this plan:** Supabase's current guidance on backups, and whether `postgres` may dump every
  table of `auth` and `storage`. In the local rehearsal it may. The first real dump shows it; a refused table is
  reported, never skipped.
- **My limits.** I never read, copy or upload a backup. I read its record file.

## 4. What in the current tooling cannot be used as it is

Every row below is by design. The staging tools were built for a new, empty, disposable project of the 2026 kind.

| Piece | What it requires | On the live project |
|---|---|---|
| Target resolution (`targets.py`, every tool that takes `--staging-env`) | Refuses the live ref, its two hosts and its connection identity before any connection | Must stay exactly so. The live path is a separate one (section 6) |
| The marker (`internpilot_env.marker`) | Every phase after `connect` needs the marker and the G-C1 bootstrap evidence | No marker, and it must never get one: the marker means "disposable staging" |
| `connect` | Accepts a database that is empty or marked | Neither |
| `privileges-009` | Exact grants and matrix equal to the 2026 baseline; "the 55 exposures"; grant model `2026`; the 24 default-privilege entries measured on staging; no data; nothing changed since the G-C2 evidence | Other grants, never measured; other defaults; real data; no such evidence |
| The plan and expected result of 009 | `acl_after_009_2026.json` against the staging grants; the only other change is one default-privilege entry | The "before" side is unmeasured. Up to three entries may change: 009 revokes the defaults for tables, sequences and functions |
| The rollback of 009 | The committed file, generated from the 2026 baseline. The preflight requires that regenerating it gives the same file. Its closing check requires the 2026 picture | It would refuse. A rollback is generated from the live project's own grants (reports 13 and 16) |
| The 007 phases | The state G-C3 left, by the digests in `privileges-009_20261121T095633Z.json`; no rows, no users, no stored files | None of it holds |
| The 008 phases | The state G-D left, by the digests in `migrate-007_20261123T064051Z.json`; three buckets without limits; no data | None of it holds; the bucket rows were never read |
| `validate-…` and `revert-…` | "No data apart from the 51 reference rows"; no users; no stored files | Real rows, a user and a CV document |
| Recorded expectations | `baseline_001_006_2026.json`, `acl_after_009_2026.json`, `staging_2026_measured.json`, `inventory_008_2026.json`: the 2026 profile only | A set for the live profile, taken from the read-only inventory |
| "Nothing changed since the last gate" | One digest over structure and over the counts of users and stored files | On a system in use the counts may move between gates. Structure and data are compared separately |
| History digests | The statements each migration recorded equal the pins | Unknown for 001 and 002 (section 2.3). A difference is a point for review, not an automatic stop |
| G-E (`ge_validate.py`) | Creates users through the admin API with the secret key, registers an app owner, writes rows and files | Never: no synthetic user, no secret key, and the app owner is the real owner |
| `hosted_check.py`, `v2_db_replay.py`, hosted-mode tests, `staging_close.py` | A staging target | They stay staging-only. No tool deletes or pauses the live project |
| `p2_hosted_validate.py`, the P2 and P3 tool that did reach the live project | `agents/.env` as its target; migration phases for 003 to 006 only; it enforces no `verify-full`, no fingerprint and no approval record | Not extended. A new tool on the P4.4 pattern (section 6) |

**Usable as they are:**

- **The three migration files,** byte for byte, under the pinned SHA-256 values and the deployment versions of the
  manifest. Those versions are later than every version on the live project, so it would receive "the same files in
  the same order" (report 17, section 1).
- **Each file's own checks,** which run inside its transaction: 009's precondition and self-check, 007's privilege
  self-check and post-check, 008's post-check.
- **The pinned CLI and the push mechanics:** one file, one transaction, the history row inside it; the password
  through `PGPASSWORD` only; `sslmode=verify-full`.
- **The read-only helpers:** the schema inventory, the record fingerprints, the privilege matrix and the exact
  grants, the generator for a rollback of grants, the EXPLAIN-only probes, the snapshot of everything outside
  `public`, and the targets `TARGET_009`, `TARGET_007` and `TARGET_008`.

## 5. Options, with a recommendation

Both options begin with the same two read-only steps (L2 and L3), because a look-alike can only copy what has been
read.

| | A. Rehearse first on a new disposable project built to resemble the live one | B. Go to the live project directly, with read-only preflights first |
|---|---|---|
| What happens | A new project from gate B; the older defaults set as the inventory measured them; 001-006; synthetic rows; then 009, 007 and 008 with the live tooling; only then the live project | The inventory; a local model built from it; the rehearsal on that model; then per migration a read-only dry run on the live project, the instruction and the execution |
| What it adds | A hosted run of the "with data" checks, and of 009 starting from the older grants, before the live one | Nothing hosted before the live project. Every first hosted run there is read-only |
| What it cannot show | The real data, the live project's own history, its storage version and its settings. Its older defaults are an imitation written from the inventory | Supabase's ownership of the storage tables and its policy grants, before the first dry run (section 10) |
| Cost | A second staging round: gates B, C1 and C2, a data step, three migration gates and G-F. The first round took 30 run records over five days | About nine to eleven hosted runs, of which three write |
| Meanwhile | The live project's grants stay as they are for that much longer | |

**Recommendation: B, with A as the named fallback.**

1. **The unknowns are about the live project itself.** Only reading it resolves them. A look-alike adds a copy of
   the answers, not the answers.
2. **None of the three migrations can touch an existing row.** 009 changes privileges only. 007 only adds. 008 adds
   a function and a policy and sets limits on three bucket rows. Each is one transaction with its own self-check.
3. **The bytes are the validated ones.** The tooling observes; it does not decide what the pinned file does. A
   wrong refusal costs a round. A wrong pass is what the offline rehearsal is for, with cases made to fail on
   purpose, as in the rehearsals of gates D and 008. The CLI is the pinned 2.122.0, which wrote the live history
   of 003-006.
4. **Every first contact is read-only,** in a session the server keeps read-only, and the backup comes before any
   write.

**The decision is taken again after L4, with facts.** B continues only if all of these hold:

- the local model, built from the inventory, reproduces the live schema inventory and exact grants digest for
  digest;
- every 001-006 object belongs to `postgres`, and no API role inherits broad rights;
- the history is exactly 001-006, and any digest difference is explained;
- what 008 needs is there, and no storage trigger is found that fires on the two limit columns;
- nothing unexpected is in `public`.

If one fails, the rollout stops. The choice is then to explain the difference and read again, or to build the
look-alike (A) from the measured picture.

## 6. The live target: a separate, approved path

The staging tools refuse production identifiers. That refusal is what kept the live project untouched through
P4.4, and it is not relaxed. The live project gets its own target, its own tool and its own approval.

| # | Rule | How |
|---|---|---|
| 1 | A separate path, not a switch | No flag, variable or file can make a staging tool accept the live project. The refusal rules of `targets.py` are not edited, and their tests must pass unchanged |
| 2 | The inverse proof | The live tool accepts a target only if its ref and connection identity are on the production denylist. The staging tools accept only what is not on it. Nothing can be accepted by both |
| 3 | Its own names and files | `private/internpilot2/live/live.env` with `LIVE_*` names only. `STAGING_*` names, the production setting names (`SUPABASE_…`), the staging env file and the production env files are refused as its configuration |
| 4 | Its own approval | `private/internpilot2/live/APPROVED_LIVE_TARGET.json`: ref, host, port, user, database, TLS mode, the CA certificate's SHA-256 and, after L2, the server fingerprint. Written by the owner's own command with the ref typed. No secret |
| 5 | The same connection discipline as staging | Explicit host, port 5432, user and database; `sslmode=verify-full` against the live project's CA certificate; a failed check fails closed; the open connection must be the approved endpoint; `--expect-ref` on every command, and `--expect-server-fingerprint` after L2 |
| 6 | The database proves what it is, differently | No `internpilot_env` schema: a database with the staging marker is refused. Exactly one `app_owner` row. The history the gate expects. The approved fingerprint |
| 7 | Not a write target for anything else | `WriteTarget` stays "local or staging". The replay, the hosted check, the G-E tool, the history import and the hosted-mode tests cannot be handed a live target |
| 8 | A narrow command set | `connect`, `inventory`, and per migration `preflight`, `migrate`, `validate`, `revert`. No bootstrap, baseline, marker, replay, user creation, hosted tests, rolled-back DDL or clean-up |
| 9 | Three things for any write | The execute flag; the ref typed for that command; and the owner's phrase typed into the tool's own prompt, which refuses a pipe. The evidence records the phrase and the time |
| 10 | Read-only unless executing | Every command without an execute flag runs in a session the server keeps read-only |
| 11 | No secret key | At most the publishable key, for one read of Auth's public settings (new sign-ups on or off) |
| 12 | The full live ref stays out of git | Report 12 found no committed file that contains it. Command blocks carry a placeholder that the owner fills in |
| 13 | Its own evidence folder | `private/internpilot2/live_evidence/`: counts, digests, catalogue names and grants. No row content and no secret. I read it only with the owner's permission (section 11, item 6) |

- **The tests that keep rule 1 honest** (offline):
  - every staging entry point still refuses the live ref, hosts and identity;
  - the live tool refuses a target that is not on the denylist, a staging file, and a marked database;
  - a live target is not accepted where a write target is expected;
  - the CLI receives nothing but the database URL and, through `PGPASSWORD`, the password.
- **The database password.** Two ways, the owner's choice:
  - typed once by the owner into `live.env` through a hidden prompt, mode 600, and removed by a recorded `retire`
    step when the rollout closes (recommended: one entry, proven by the read-only `connect`);
  - or typed at each run and kept nowhere. G-B showed that a typed password can fail several times before it
    works (report 12, section 5.1).
- **Not recommended: taking the target from `agents/.env`,** as the P2 and P3 tool did. It would need no new copy
  of the password. But every P4.4 tool reads the production env files for identifiers only, never for credentials,
  and that rule is worth more than the convenience.
- **The CA certificate** is the live project's own, downloaded by the owner as at G-B. If it is the same file as
  the staging one, the tool says so; it is not assumed.
- **No stored CLI login is used.** The CLI gets the database URL only (report 12, section 8, item 4).

## 7. The gates in order

| # | Gate | Who | Contact with the live project | Writes there | Can it be undone |
|---|---|---|---|---|---|
| L1 | Tooling, tests, the rehearsal on a staging-like cluster with synthetic rows, an export | me, offline | none | no | yes |
| L2 | The live target configured and approved; `connect` | the owner | the first ever by these tools; read-only | no | nothing to undo |
| L3 | `inventory` | the owner | read-only | no | nothing to undo |
| L4 | The local model from the inventory; the expected results; the rollback of 009 generated; the rehearsal; A or B decided again | me, offline | none | no | yes |
| L5 | The backup, with the owner's copy of the stored files, and its restore test (section 3) | the owner | a dump, which only reads; the owner's downloads in the dashboard | no | nothing to undo |
| L6 | 009: dry run, **"EXECUTE 009 ON LIVE"**, post-checks, then the owner's look at the web app (section 8.1) | the owner | read-only, then one transaction; then the owner's own app, reading | privileges only | `revert-009` |
| L7 | 007: dry run, **"EXECUTE 007 ON LIVE"**, post-checks | the owner | read-only, then one transaction | new objects only | `revert-007`, while its tables are empty |
| L8 | 008: dry run, **"EXECUTE 008 ON LIVE"**, post-checks | the owner | read-only, then one transaction | a function, a policy, three bucket rows | `revert-008` |
| L9 | Close-out: the manifest's status texts, the operations notes, a completion report; the live password file retired, if one was kept | me, offline; the owner for `retire` | none | no | yes |

- **Who runs what.** Every hosted step is run by the owner, in the owner's Terminal, from a byte-identical export
  of the code commit. I prepare the command and read the evidence file afterwards. I never contact the live project.
- **Each hosted step is a separate go-ahead.** L2, L3, L5 and each dry run need a go-ahead that names the step. Each
  execution needs its exact phrase, given after I report READY for it.
- **A manual result counts only with a trace in a file,** as since G-E.
- **What L3 records,** in one read-only session with the same snapshot before and after:
  - identity: version, primary, role, database, TLS, fingerprint; no marker; one owner row;
  - the history with its recorded statements, against the pins;
  - the schema inventory against the recorded 001-006 one, and the owner of every object;
  - exact grants, the privilege matrix, the exposures, the grant model; every default-privilege entry, text for
    text; role attributes and memberships;
  - everything outside `public` that the staging snapshots covered;
  - storage: bucket rows, policies, row-level security, triggers on the two tables, the version if readable, what
    008 needs, and stored files over 008's limits by count;
  - data: rows and a digest per table, documents per status, users, stored files per bucket, queued work, open
    sessions. Values never leave the database: only counts and digests do;
  - new sign-ups, if rule 11 is approved.
- **What stops the rollout at any gate:** a failed check; a fingerprint that differs; a history that is not the
  expected one; a marker; a difference in structure since the last gate that is not explained; data that moves
  during a push; a missing backup of that day; a copy of the stored files that does not match; a page of the web
  app that fails after 009; or the owner's doubt. There is no automatic retry, reset, repair or rollback.
- **If the project turns out to be paused,** `connect` records the answer and stops. Restoring it is the owner's
  act in the dashboard.

## 8. Per migration: preflight, instruction, execution, post-checks, revert

**Common to all three.**

- **The read-only preflight is the dry run.** The entry state must equal what the previous gate recorded: L3 and
  L4 for 009, then each execution's own evidence. Structure must be identical. Data is recorded. The pinned CLI's
  dry run must list exactly one pending file. The same snapshot before and after proves that nothing changed.
- **A quiet moment.** No queued or leased work item, no worker session, the web app closed, no live source
  enabled: the conditions of the P3 preflights.
- **The execution.** Every check is repeated immediately before the push. `supabase db push --yes` applies the one
  file as one transaction, with the file's own checks and the history row inside it. A second dry run finds
  nothing pending.
- **An error before commit** applies nothing. The tool confirms that, prints STOP and keeps the evidence.
- **A failed post-check after commit:** stop and keep the evidence. The owner decides between leaving it, a small
  forward fix, and the revert.
- **A revert is a new migration** with a later version, as a read-only dry run first and then on its own phrase.
  The history keeps both. Reverts go in reverse order: 008, then 007, then 009. A gate does not restart by itself
  after a revert.
- **`validate-…`** repeats the post-checks read-only at any time.

**8.1 Migration 009, least privilege** (`20261121090000_009_least_privilege.sql`)

| | |
|---|---|
| What it does | For PUBLIC and the three API roles on the 22 relations, 3 sequences and 44 functions of 001-006: revokes everything, then grants one fixed matrix. It also stops the defaults of `postgres` in `public` from granting anything to the API roles. Privileges only: no object and no row changes |
| Preflight adds | The exact grants before, and the plan computed from them: revoked, granted, unchanged. The generated rollback, regenerated and identical to the one on file. The probes as each API role equal the catalogue. Ownership and the API roles' isolation as at L3 |
| Instruction | **"EXECUTE 009 ON LIVE"** |
| Post-checks | History 001-006 and 009, with 009's statements equal to the pin. The audit against `TARGET_009` is empty. Only the reviewed exposure remains (`anon` may execute `is_owner()`). The defaults of `postgres` in `public` name only the owner. Nothing outside `public` changed. The schema inventory is unchanged apart from grants. The record fingerprints of all 21 tables are unchanged. The probes equal the 009 matrix |
| Expected | On staging the grants went from 310 to 86. Here the "before" side is unmeasured. The "after" side should be the same 86, because 009 "converges both kinds of project" (report 13, section 5.3). L4 confirms or corrects this |
| What changes for the owner | Compared with the older grants, the browser role loses direct writes, other than the nine column grants, and the reads of seven tables that only owner functions write (report 16, section 4). The worker connects as the table owner and is unaffected |
| Revert | **"EXECUTE REVERT 009 ON LIVE"**: the rollback generated from the live project's own grants, pinned by its SHA-256 before 009 runs. It restores the recorded grants and defaults, text for text. It also restores what 009 closed, so a small forward fix may be the better answer |

- **The web app in use today.** By a comparison of names on 24 Nov, not a test: the app on `p3/eligibility-scoring`
  reads 13 relations and calls 14 functions, all inside the 009 matrix, and its two direct writes are the column
  grants.
- **The owner's look at that app closes the gate (added in review; it was optional before).**
  - **Why.** 009 is the only one of the three that removes rights the app in use has today. That app was never
    run against 009: G-E ran the newer web code, and on staging.
  - **Before L6, offline (part of L1).** The comparison of names becomes a repeatable check: every read, write and
    function call of the app in use, taken from git statement by statement, against the 009 matrix, columns
    included. A difference stops L6 before it starts.
  - **After the post-checks of 009.** The owner starts the app as usual, signs in and opens each page. By git on
    24 Nov the app has 14 page files: sign-in, start, dashboard, activity, history and one entry, jobs and one job,
    pipeline, profile and its review, review, settings and its sources.
  - **Nothing is edited for the test,** and no test row is made. The two direct writes and the actions behind
    buttons are not exercised: the probes as the signed-in role cover their privileges without writing.
  - **What counts.** Each page shows the owner's data as before, with no error. The trace is the dev server's
    request lines for the pages and its record of the pages it compiled, read by me only on the owner's go-ahead
    for that step. The method was proven in G-E on the newer web code (Next.js 16.4.6). The app in use has 16.4.3:
    if its record differs, the request lines alone are the trace.
  - **If a page fails:** stop and keep the trace. The owner decides between a small forward fix and the revert of
    009. Gate L7 is not prepared until the look has passed.
- **The Data API** may need a schema reload before new grants show in its introspection (report 18, section 7).

**8.2 Migration 007, the 2.0 pipeline tables** (`20261123050000_007_internpilot2_pipeline.sql`)

| | |
|---|---|
| What it does | Adds six tables with row-level security, five pipeline functions, two trigger functions, six triggers, six policies, 15 indexes, one identity sequence and 51 reference rows. Exactly 29 grants. It changes nothing that exists |
| Preflight adds | The state 009 left on the live project, by its own execute evidence. No 007 object. The file is additive. Its version is later than every applied one |
| Instruction | **"EXECUTE 007 ON LIVE"** |
| Post-checks | History ending with 007, digest equal to the pin. 007's objects as on staging. Exactly the 29 grants on them, and 009's result on the rest. The audit against `TARGET_007` is empty. The inventory minus 007's objects equals the one before. Nothing outside `public` changed. All default-privilege entries unchanged. The record fingerprints unchanged. The six tables hold the 51 reference rows and nothing else |
| What changes for the owner | Nothing yet. Nothing writes to these tables: the queue does not run the 2.0 steps, and the database replay refuses any server that is not local (operations notes, sections 6 and 8) |
| Revert | **"EXECUTE REVERT 007 ON LIVE"**: `007_rollback` drops the six tables and the functions. The six tables are exported first. It is clean only while they hold nothing but the reference rows, and the script itself refuses while an owner-confirmed submission is recorded. If 008 is applied, 008 is reverted first |

**8.3 Migration 008, upload verification** (`20261123070000_008_upload_verification.sql`)

| | |
|---|---|
| What it does | Adds `reject_candidate_document()` for the signed-in owner; one DELETE policy on `storage.objects`; limits on the three private buckets: 10,485,760 bytes, PDF and DOCX, plus PNG and JPEG for receipts. It is the only one of the three that writes where Supabase owns the tables |
| Preflight adds | The state 007 left. What 008 needs, read on the live project: the route by which `postgres` may create the policy; UPDATE on the two limit columns; row-level security on `storage.objects`; the signed-in role's read of `candidate_documents`; the helper functions. Exactly three private buckets without limits. New: the triggers on the two storage tables (the open point of report 23, section 13.1); stored files over the limits, by count; documents per status. Added in review: that day's backup holds a current, checked copy of the stored files (section 3) |
| Instruction | **"EXECUTE 008 ON LIVE"** |
| Post-checks | History ending with 008, digest equal to the pin. The function's definer, search path, owner and body. Exactly one new grant: EXECUTE for `authenticated`. The policy's definition equal to the rehearsed one, and the only policy that lets anyone delete from `storage.objects`. The three bucket rows equal the expected limits. Outside `public` exactly one policy differs. The record fingerprints, the users and the stored files unchanged |
| What changes for the owner | The limits apply to every new upload at once. Stored files are not re-checked. With the newer web code, a rejected upload is marked failed and its file removed |
| Revert | **"EXECUTE REVERT 008 ON LIVE"**: `008_rollback` drops the function and the policy and clears the limits. Rows already marked failed stay failed. A file removed through the policy stays removed |

- **The policy also covers pending uploads** (plan 22, section 2). If L3 finds a pending document with a stored
  file, the owner hears of it before 008.
- **The web code that uses 008** is on this branch only. The app in use today does not call the new function.

## 9. Tooling changes (offline, to approve)

Names are proposals. Nothing below is built.

| Piece | What | Where |
|---|---|---|
| The live target | Section 6: resolution, the inverse proof, the approval, the checks before connecting | new `agents/src/internpilot/live_target.py`, `scripts/live_target.py` |
| The live commands | `connect`, `inventory`; for each of 009, 007 and 008: `preflight`, `migrate`, `validate`, `revert` | new `scripts/live_rollout.py` |
| Structure and data apart | Structure must equal the last gate's record; data is recorded, and must not move during a push | the same |
| New read-only checks | Object owners; triggers on the two storage tables; stored files against 008's limits; documents per status; open sessions and queued work | the same |
| Expected results for the live profile | From the L3 record: the inventory, the grants before, the plan of 009, the default-privilege entries after it. The rollback of 009, generated by the existing generator | the private evidence folder; digests in the reports |
| Rehearsal | A local cluster built from the measured picture, a non-superuser `postgres`, synthetic rows. Every live command through the pinned CLI; the refusals; a push made to fail; each revert | new `scripts/live_rehearsal.py` |
| Backup helpers | The dump commands, the record file, the restore test; the check of the owner's copy of the stored files against the restored dump (added in review); rehearsed on synthetic data | new `scripts/live_backup.py` |
| The app in use against the 009 matrix (added in review) | A repeatable offline check: its reads, writes and calls, taken from git statement by statement, never from the working files of the main checkout | new `scripts/live_app_check.py` |
| Tests | The staging refusal tests unchanged; the new ones of section 6 | `agents/tests/` |
| Not changed | The three migration files and their pins; the refusal rules of `targets.py`; `staging_validate.py`, `ge_validate.py`, `staging_close.py`; `supabase/migrations` | |

Command lines come with the tooling report, as in reports 20, 23, 26 and 29.

## 10. Risks, and what cannot be rehearsed offline

**Risks**

- **The first contact is the first measurement.** L2 and L3 may show a project that is paused, or one that differs
  from every assumption in section 2. That is their purpose, and both only read.
- **Something may rely on a privilege that 009 removes.** The browser paths were compared by name only (section
  8.1). No other client of the Data API is recorded. The owner's look after 009 is therefore required (added in
  review).
- **The revert of 009 restores a looser state.** It is exact, and it reopens what 009 closed.
- **The revert of 007 destroys pipeline history** once the six tables hold data. It is clean only while they are
  empty.
- **008's removals are permanent.** A file removed through the new policy is restored by nothing but the backup,
  which therefore holds a checked copy of the stored files (section 3; added in review).
- **Maintenance by Supabase between gates** can change its own schemas. A difference blocks for review; a new
  reference is recorded only by a new, approved read.
- **The backup is the most sensitive file** this project has produced. Where it lives is the owner's decision.
- **One more copy of the live database password,** if it is kept in `live.env` until the rollout closes.
  `agents/.env.save` is already an extra copy (report 12).
- **F1 and F3 are unchanged.** Owner functions refuse service calls made through the Data API. The worker connects
  as the table owner, so no grant of 009 or 007 binds it.
- **The CLI's telemetry** is still undecided (report 20, section 8). Section 11 asks for a decision for the live
  runs.
- **Everything is on one Mac.** The tooling, the evidence and this plan are not on GitHub (report 30, section 9).

**What cannot be rehearsed offline**

- The live project's real grants and defaults, until L3 has read them.
- Supabase's ownership of the storage tables and its policy grants: in the local stub `postgres` owns those tables.
- The triggers of the live project's storage version.
- The pooler and the pinned CLI against the Sydney endpoint, with `verify-full` and the live CA certificate.
- The Data API's schema reload.
- Storage enforcing the limits on the live project. G-E proved it on staging; here only a real upload would.
- Behaviour with a signed-in user. No synthetic user is ever created on the live project. The owner's look after
  009 is the only signed-in check (section 8.1).
- A restore into the live project. Only the local restore test is planned.

## 11. Owner checklist

Recommended choices are marked.

- [ ] 1. Approve the scope: 009, then 007, then 008 on the live project, one gate each, stopping after each
  (recommended). Or 009 alone now, and 007 and 008 when the code that uses them is ready.
- [ ] 2. Choose the path of section 5: B, directly with read-only preflights and A as the fallback (recommended), or
  A first.
- [ ] 3. Approve the live target of section 6: a separate tool, the inverse proof, its own approval file.
- [ ] 4. Choose where the live database password is kept: typed once into `live.env` and retired at the end
  (recommended), or typed at each run.
- [ ] 5. Decide on the publishable key for one read of the sign-up setting (recommended: yes). No secret key either
  way.
- [ ] 6. Allow me to read `private/internpilot2/live_evidence/`, and nothing else under `private/`.
- [ ] 7. Accept the backup as your own step, with the content of section 3, the restore test and your own copy of
  the stored files from the dashboard (recommended), and decide where its copies are kept. The copy of the files
  was added in review.
- [ ] 8. Accept the instruction phrases: "EXECUTE 009 ON LIVE", "EXECUTE 007 ON LIVE", "EXECUTE 008 ON LIVE", and
  "EXECUTE REVERT … ON LIVE" for each.
- [ ] 9. Accept that the rollback of 009 is generated from the live project's own grants, and decide where it is
  kept: in the private evidence folder with its SHA-256 in the report (recommended), or committed.
- [ ] 10. Decide the CLI's telemetry for the live runs: off, with `DO_NOT_TRACK=1` (recommended), or as it is.
- [ ] 11. Approve the tooling of section 9, its tests and its offline rehearsal (no hosted contact).
- [ ] 12. Decide whether I may read Supabase's public documentation on backups and default privileges before L5.
  None was read for this plan.
- [ ] 13. Look at the dashboard yourself: `internpilot-dev` is listed and running; note its plan and whether it has
  backups of its own.
- [ ] 14. Accept your look at the web app as the required close of the 009 gate: you sign in and open each page,
  nothing is edited, and I read the dev server's trace on your go-ahead (recommended; added in review).

Each hosted step remains a separate go-ahead later: L2, L3, L5, each dry run and each execution. A revert is never
part of an approval given in advance.

## 12. Out of scope

- **Deployment.** No hosting configuration exists (report 07).
- **Real email, and the 09:00 Singapore schedule.** Both stay off.
- **GitHub.** No push, merge or pull request. Nothing of P4.4 or of this plan is there.
- **The code that uses the new tables and the new function:** the link from discovery to the daily run, storing
  CVs in the database, the review pages against real tables, and the newer web code with its fix for removed files.
- **The history import, real discovery, and the owner decisions about real data** (report 30, section 9, parts C
  and E).
- **F1, F2 and F3:** the service-context fix, the hosted database tests, a least-privilege worker role.
- **The live project's settings.** Turning sign-ups off, rotating keys and removing `agents/.env.save` are the
  owner's own acts.
- **Any synthetic user, test row or test file on the live project,** and any restore into it.
- **A new staging project,** unless option A is chosen.

`SUBMISSION_MODE` stays `disabled`. The system prepares; the owner reviews and applies.

## 13. Sources read for this plan

- `CLAUDE.md`. In `docs/v2/`, in full: 03, 06, 11 to 13, 16 to 28 and 30; in part: 07, 14, 15 and 29. One line of
  `docs/07_DEPLOY_RUNBOOK.md`.
- `db/release/sequence.json`. The proposals 008 and 009 and the rollbacks of 007 and 008 in full; the head and the
  outline of 007; the rollback of 009 by its generator in `privileges.py`.
- In full: `scripts/staging_validate.py`; `agents/src/internpilot/targets.py`, `release.py`, `privileges.py` and
  `rehearsal.py`. In part: `dbcheck.py`, `bootstrap.py` and `scripts/p2_hosted_validate.py`.
- For section 2: `checklists/evidence/p2_hosted_20261031.md` in full, and parts of `checklists/P1_PHASE_GATE.md`,
  `P2_PHASE_GATE.md` and `P3_MIGRATION_006_PLAN.md`.
- For section 8.1: the names of the tables and functions the web app uses on two branches, read from git.
- For the review additions: the definition of `candidate_documents` and of the three buckets in migrations 002 and
  004; the page files and the Next.js version of the app in use, read from git; this branch's Next.js version.

No documentation of Supabase was read. What this plan says about Supabase's behaviour is what the reports recorded.

## 14. Not authorised and not done

Any hosted connection; any contact with Supabase or GitHub; the live target file and its approval; the backup; any
tooling, code or test; any install; anything on the live project; real data; GitHub push or merge; deployment;
email; scheduling; automation and applications. `agents/.env`, `agents/.env.save` and `apps/web/.env.local` were
not read. Under `private/` only file names were listed; no file there was opened or changed.

The revision of 24 Nov changed this document, its README row and the operations note. It read the sources named at
the end of section 13 and nothing under `private/`.

## 15. Addendum after approval, 24 Nov 2026

Sections 1 to 14 are the plan as the owner approved it. They are not edited. This section records the approval and
what gate L1 found. The details are in `32_P45_L1_TOOLING_REPORT.md`.

**Approved on 24 Nov 2026:** this plan as revised (14 checklist items), with its recommended choices. That starts
**gate L1 only**, the offline tooling of section 9. Under the plan itself, L2, L3, L5, every dry run and every
execution remain separate go-aheads.

| Item of section 11 | State |
|---|---|
| 1 to 6, 8 to 11, 14 | approved as recommended |
| 7 | the backup as the owner's step, with the restore test and the owner's copy of the stored files: approved. **Where its copies are kept: not decided** |
| 12 | **not decided.** No documentation of Supabase was read for the tooling |
| 13 | the owner's own look at the dashboard: open |

### 15.1 One correction to section 4

Section 4 says of the committed rollback of 009, on the live project: "It would refuse." **That is wrong.**

- A test on a database with the older grants shows that the committed file runs to its end there.
- Its closing check looks only at the result. The result is the picture of a new 2026 project: the browser role
  can read nothing and can truncate. That is neither the state before 009 nor the state after it.
- The plan's conclusion stands, and matters more than it said. The live tool never stages the committed file.
  `revert-009` uses only the rollback generated from the live project's own grants, pinned by its SHA-256 before
  009 runs.
- Two tests hold this: `test_the_committed_rollback_of_009_would_leave_the_wrong_grants_on_an_older_project` and
  `test_a_revert_stages_every_applied_file_and_then_its_own`.

### 15.2 Three conditions of the plan are now checked by the tool itself

The plan states them as rules for the owner and for me. The tooling makes each one a refusal in code.

| Condition in the plan | Applies to | How the tool holds it |
|---|---|---|
| "A missing backup of that day" stops the rollout (section 7) | every execution, reverts included | `--backup-record`: the record of a passing restore test of a dump of this server, taken that day. Without it the run is refused before connecting. It is checked again immediately before the push |
| Before 008, a current, checked copy of the stored files (sections 3 and 8.3) | `migrate-008` | That record must hold a passing check of the files, and the stored-object records must still be those of the backup |
| The app in use is inside the 009 matrix; "a difference stops L6 before it starts" (section 8.1) | `migrate-009`, dry run and execution | `--app-checkout`: the tool reads the app from git, at the commit of the named checkout. It refuses on any statement outside the matrix, and if that checkout has a change under `apps/web` |

### 15.3 What the rehearsal showed about the backup

- **The restore test proves more than section 3 asks.** Besides the table list and the row counts it compares a
  digest of every table's records, the migration history, the schema inventory, every grant of every role in the
  dumped schemas, the default privileges, the bucket rows, the owners and the policies.
- **The dump and its record are the same instant.** The record is read in the transaction whose snapshot `pg_dump`
  is given. Whether the pooler of the live project allows that is not known. If it does not, the dump refuses, and
  `--no-shared-snapshot` is the owner's explicit fallback: the record is then read moments before the dump.
- **One statement of a restore must fail.** `pg_dump` 17 writes `CREATE SCHEMA public` when that schema is not the
  untouched default one. A new database already has it. The restore test expects exactly that one refusal and
  counts any other error.
- **Digests of records depend on the session's time zone.** The dump records the settings that shape them, and the
  restore test applies those. The rehearsal restores in another time zone on purpose.

### 15.4 After the early review of the first commit (24 Nov 2026)

- **Rules 9 and 10 of section 6 are tighter than written.** The plan asks for a terminal only where a write needs
  the owner's phrase. The tools now refuse without a terminal for every command on the live project, the
  read-only ones included, and for every command of the live target tool. `approve`, `bind-fingerprint` and
  `retire --execute-retire` also ask for the ref at the tool's own prompt. This came from the P4.4 session's early
  review; the owner can ask to have it taken out. Report 32, section 5, rows 10 to 15, has all six points.
- **Item 12 of section 11.** The P4.4 session relays that the owner answered its own box with "Approve as
  recommended", defined there as including yes on item 12. In the session that built L1 the item was not decided,
  and no documentation of Supabase was read.
- **An independent review comes before L2.** The P4.4 session relays the owner's "Yes, review it". No hosted step
  is prepared or handed over until that review is back and its findings are settled.

### 15.5 The owner's eight decisions after the interim review and the documentation reading (24 Nov 2026)

The P4.4 session's interim review raised five points. The reading of Supabase's public documentation raised three
more. The owner answered "Yes, read it" in the session that builds L1, so item 12 of section 11 is decided there
too. To the eight recommendations the owner answered "Yes, all eight". All eight are built; report 32, section 14,
has the details and the results.

| # | What changes against the text above |
|---|---|
| 1 | **A record whatever happens.** Every run writes its record, even after Ctrl-C, a closed terminal, a timeout or an error, and every push is preceded by an intent record. A push of unknown outcome stops everything: exit code 3, nothing retried. `validate-NNN` finds out from the history whether it was committed |
| 2 | **A bounded lock wait.** A push is refused right before it while another session has had a writing transaction open for more than a second, or holds a lock on a table in `public` or on the two storage tables. During the push, a statement of the file that waits more than 30 seconds for a lock is cancelled, and its one transaction rolls back. The migration files are unchanged |
| 3 | **Correction to 15.4.** The terminal check guards against mistakes; it is not a barrier, since any process can open a pseudo-terminal. That every hosted step is the owner's own stays a rule, not something the code enforces |
| 4 | **Section 3, "When", is stricter.** The backup must hold exactly the data there is at the push. So after 007, which adds its reference rows, 008 needs a new backup, even on the same day |
| 5 | **The order at an execution.** The owner's phrase is asked once the run's own checks have passed; the checks are repeated right after it. The tool's own session is read-only during executions too. `--repo-root` is required with `--live-env` |
| 6 | **The likely picture on the live project changed.** Supabase applied its new default privileges to every existing project on 30 Oct 2026, while objects keep the grants they were made with. The live project is therefore probably a mixed picture, not the "older defaults" of section 2. Only L3 can say. The L4 model now reproduces the grants a project has, and the mixed picture is a rehearsal profile |
| 7 | **The dump says first what would stop it.** It names any table where row-level security would stop `pg_dump`. The owner can leave out named tables of `auth` and `storage`, recorded as not in the backup. The application's tables, the history, the Auth users and the stored-object and bucket records are never left out |
| 8 | **L3 shows what L5 will meet.** The inventory lists which tables of `auth` and `storage` the role may read, and where row-level security would stop a dump |

Also from the documentation:
- **Supabase's own backups exist only on paid plans.** Item 13, the owner's dashboard look, can settle the plan.
- **A reset of the database password is not part of L2.** Supabase's guides list one as a step, but here it would cut
  off the worker.

### 15.6 After the final independent review (24 Nov 2026)

The P4.4 session reviewed L1 in full. It found nothing that blocks L2 to L5. One finding blocked L6. The owner
answered "Yes, fix both" to the two that needed a change. Report 32, section 14.5, has the details.

| # | Finding | Now |
|---|---|---|
| 1 | **A push the tool stopped could still commit afterwards.** The CLI sends a migration in one go, so its server session could finish it alone, after the tool had recorded "not committed". Reproduced with the pinned CLI | **Fixed.** When the tool stops the CLI, or a push ends badly, the push's own server session is ended first. "Not committed" is concluded only when no other session of the connecting role is busy; otherwise the outcome stays unknown, and `validate-NNN` is run again later |
| 2 | **Correction to 15.5, item 6.** With `--model` the recorded grants are copied in, so the L4 check is true for them by construction | It shows that the model is the recorded picture, not that the defaults explain the grants |
| 3 | **For the owner's look after 009** (no change). Opening pages writes nothing; downloading a document logs an event | If a document is downloaded during the look, a new backup is needed before 007 |
| 4 | The documentation facts were not verified by the reviewer (no change) | No tool depends on them; L3 measures |

### 15.7 The case the reviewer added to finding 1, and its fix (24 Nov 2026)

The owner decided that the review's findings are fixed before L2 ("Yes, fix them first", relayed by the P4.4
session). The reviewer added one case to finding 1: the tool's own connection may be what is gone when the push's
session must be ended.
- **Now** a new connection ends that session. It is proven like the first one: the approved endpoint, the
  application's own database, the bound fingerprint. It is read-only.
- **If none can be opened,** the outcome stays unknown, and `validate-NNN` settles it.
- **A push that writes cannot start** without the step that ends its session.

Report 32, section 14.6, has the details. **L2 waits for the reviewer's check of this fix, then for the owner's
go-ahead.**

### 15.8 The reviewer's check of the fix (24 Nov 2026)

The P4.4 session checked the fix from its own clone. **Findings 1 and 2 are fixed, and nothing it found blocks L2.**
L2 still needs the owner's go-ahead, and nothing is prepared for it until then.
- **One point to fix before L6.** A revert of unknown outcome is settled by the same revert's dry run, which does
  not yet check for busy sessions as `validate-NNN` does. It can list the revert as pending while its session still
  waits. Nothing goes out twice; only the reading is wrong. The fix waits for the owner's decision.
- **A note.** The pinned CLI looks up its latest version on GitHub whenever it runs, even with `DO_NOT_TRACK=1`.

Report 32, section 14.7, has the details.

### 15.9 The point before L6, fixed (25 Nov 2026)

The owner said "Yes, fix it now" to the point of 15.8. In `79aeb9d` a revert's dry run, which is how a revert of
unknown outcome is settled, says "not settled yet" while another session of the connecting role is busy, as
`validate-NNN` does. It is run again once that session has ended. Report 32, section 14.8, has the details. The
reviewer has not checked that commit yet.

### 15.10 L2 prepared and checked (25 Nov 2026)

At the owner's "Yes, prepare L2", report 32, section 11, holds the six L2 steps for the export of `79aeb9d`. The P4.4
session checked them and `79aeb9d`: both are right, and the owner can run L2 when they choose. One cosmetic point
stays open: the wording of "not settled yet" in a revert's first dry run (report 32, section 14.9).

### 15.11 Gate L2 done (25 Nov 2026)

The owner ran L2 on 25 Nov, from 09:19 to 09:23 SGT. The P4.4 session read the connect record:
- 18 of 18 checks passed in one READ ONLY transaction, with no transaction ID;
- PostgreSQL 17.11, a primary; the history is exactly 001 to 006;
- the fingerprint was recorded, and the approval was last written after the record, which fits `bind-fingerprint`.

An earlier relayed "L2 steps done" had no file behind it and does not count. Report 32, section 15, has the details.
L3 needs the owner's own go-ahead.

### 15.12 Gate L3 prepared (25 Nov 2026)

At the owner's "Yes, prepare L3", report 32, section 16, holds the L3 commands for the export of `79aeb9d`:
- the publishable key, as the owner's choice, for the one sign-up read;
- the fingerprint, read from the approval and shown by its first 16 characters;
- `inventory`, one read-only run, 23 checks expected.

Nothing was run. L3 itself is the owner's, when they choose.

### 15.13 The L3 commands checked (25 Nov 2026)

The P4.4 session checked report 32, section 16: correct as written, with the count of 23 confirmed by the code. The
owner can run L3 when they choose. A refused run also leaves a record in the live evidence folder, without a
reference state.

### 15.14 Gate L3 done; the backup plan drafted (25 Nov 2026)

- **L3 is done by its evidence.** The second run passed 23 of 23 and wrote the reference state for 009, which belongs
  to the bound fingerprint. The findings:
  - the grant model is legacy, not the mixed picture of 15.5;
  - sign-ups are ON;
  - the system is quiet, and the data was counted;
  - all 37 tables of `auth` and `storage` are readable for a dump.
- **The first run's failure** was most likely the owner's Ctrl-C, recorded as a database error. Report 32, section
  17, has the details and an offline experiment.
- **The backup (this plan's L5, which the owner calls L4)** is drafted as report 33, for the P4.4 session's check
  and then the owner's approval. It recommends a practice run first. Nothing of it has run.
- **L4**, the model on the reference state, waits for the owner's approval.

### 15.15 The backup plan checked (25 Nov 2026)

- **The P4.4 session checked report 33:** correct and complete against the owner's list, and nothing in it blocks
  the practice run.
- **Three additions, at its request:** a read-only FileVault check; the expected deprecation warning of `hdiutil
  create`; and moving the downloaded file, only after the dump passed.
- **Before L6:** the owner is asked for the probe fix of report 32, section 17.4, since 009's dry run and its
  post-checks rely on those probes.

### 15.16 The practice backup (25 Nov 2026)

- **The owner approved report 33 with option A** and ran its practice run.
- **The dump passed 19 of 19**, and the pooler allowed the shared snapshot.
- **The restore test passed 12 of 12**: Supabase's real `auth` and `storage` restore on this Mac, and nothing is left
  out.
- **The encrypted copy** is reported by the owner, not yet verified.
- **The practice backup does not count for the 009 push.** Report 33, section 15, has the details.

### 15.17 Gate L4 done; the A/B decision taken again (25 Nov 2026)

At the owner's "Yes, start L4". Report 34 has the details.
- **The model:** built from L3's reference state, it is the live picture digest for digest, and the rehearsal on it
  passes 113 of 113.
- **009's plan** equals L3's: 597 grants to 86, the same 511 revoked, none granted.
- **The rollback of 009 for this project** is identical from the records and from the model (`cad47371c6e9aee6…`). On the
  model it restores the recorded picture exactly.
- **The profile `legacy-functions`** gives the same grants without copying them.
- **All five conditions of section 5 hold.** The recommendation is **B**.
- **Before L6:** the owner's decision on the probe fix.

### 15.18 L4 checked (25 Nov 2026)

The P4.4 session confirmed L4 from its own copy:
- both rehearsal runs, 113 of 113;
- 009's plan equal to L3's;
- the rollback of 009 byte-identical (`cad47371c6e9aee6…`), generated by that session itself;
- agreement with B.

The probe fix is the owner's decision before L6. Report 34, section 12, has the details.

### 15.19 The probe fix (25 Nov 2026)

At the owner's "Yes, fix it", in the code commit `598de23` (report 32, section 18):
- the probe's clean-up no longer replaces a stop;
- an error that is not the server's answer is never counted as "allowed";
- the probes print their progress;
- the revert's dry run is worded for both cases.

It changes `privprobe.py`, a P4.4 module. `targets.py`, the migrations, the release records and every P4.4 test are
untouched. It goes to the P4.4 session for its check; no L6 command is prepared.

### 15.20 The probe fix checked; the L6 package prepared (25 Nov 2026)

- **The P4.4 session checked the probe fix** (`598de23`): no blocking finding; its verdict READY FOR L6, for
  preparation.
- **At the owner's approval, report 35 holds the L6 command package**, all from that one export:
  - the fresh backup and its restore test, on the push day after the last data change;
  - 009's dry run (47 checks, exactly 009 pending, the plan 597 to 86);
  - the rollback's checksum (`cad47371c6e9aee6…`, and a stop if it differs);
  - the execution with "EXECUTE 009 ON LIVE" (112 checks);
  - the validation (30);
  - the owner's look at the web app (section 8.1);
  - acceptance and recovery.
- **Nothing in it has run.** Each hosted step needs its own go-ahead.

### 15.21 The L6 package reviewed; revision 2 (25 Nov 2026)

- **The P4.4 session reviewed report 35** (`28b0d84`). The commands are right. Four points are corrected in
  revision 2 (report 35, section 6); the commands are unchanged.
- **This corrects the counts in 15.20.** On the live project, the check of the CLI's connection string has a second
  line, which the model's counts do not hold:
  - 009's dry run: 48 checks, not 47;
  - the execution: 114, not 112;
  - the validation: 30, unchanged;
  - the revert: 27 for its dry run, 48 for its execution.
- **Also added:**
  - a change by Supabase in auth or storage since L3 stops the dry run; the remedy is a fresh L3 inventory, with its
    own go-ahead, as the new reference;
  - the revert's execution needs a backup that holds the data there is at that moment;
  - exit 2 means "refused: nothing was written", before or after connecting.
- **Nothing has run.**

### 15.22 Gate L6 done: 009 applied on the live project (25 Nov 2026)

- **The owner ran L6 in their own Terminal on 25 Nov,** from report 35 revision 2 and the export of `598de23`. The
  P4.4 session read each step's records before the next.
- **009 is applied, and its gate is closed by the evidence** (report 36):
  - the backup 19 of 19, and its restore test 12 of 12 after a first run with the stored file missing;
  - the dry run 48 of 48;
  - the rollback's checksum `cad47371…`;
  - the execution 114 of 114, committed;
  - the validation 30 of 30;
  - the owner's look at the 14 pages, with its trace.
- **The live project now:** 86 grants of the API roles in public, down from 597; the grant model `009`; only the
  reviewed exposure; nothing outside public changed; the data unchanged by the push.
- **Open:** the encrypted copies untraced; sign-ups ON (the owner's decision); the system quiet again before L7;
  the release record's wording for 009 (the P4.4 session's decision). L7 is not prepared.

### 15.23 The L7 package prepared (25 Nov 2026)

- **At the owner's approval** ("Yes, prepare L7", relayed), report 37 holds the L7 command package, all from the
  export of `598de23`:
  - the fresh backup and its restore test on 007's own day, with the encrypted copy and its pasted lines as a
    condition before the execution;
  - the reference `live-validate-009_20261125T065049Z.json`, 009's validation, and why;
  - the preflight (28 checks), the dry run (32, exactly 007 pending), the execution with "EXECUTE 007 ON LIVE" (114),
    the validation (63): the model's counts plus the seven before connecting and the CLI's second line;
  - acceptance and recovery: the revert only while 007's tables hold just the 51 reference rows, and only after a
    new backup.
- **After 007, 008 needs a new backup:** 007 adds its reference rows.
- **Nothing in it has run.** Each hosted step needs its own go-ahead.

### 15.24 The L7 package reviewed (25 Nov 2026)

- **The P4.4 session reviewed report 37** (`253ebbf`): correct as written, nothing to change (report 37, section 7).
  It checked the export, the reference with the tool's own `load_reference`, 007's entry in the release manifest,
  the counts, and the five `live_rollout` lines in a pseudo-terminal under its offline guard, up to the connection.
- **Nothing has run.** Each hosted step needs the owner's own go-ahead on 007's day.

### 15.25 Gate L7 done: 007 applied on the live project (25 Nov 2026)

- **The owner ran L7 in their own Terminal on 25 Nov,** from report 37 and the export of `598de23`. The P4.4 session
  read each step's records before the next.
- **007 is applied, and its gate closed at 16:37 by the evidence** (report 38):
  - the backup 19 of 19, and its restore test 12 of 12;
  - the preflight 28 of 28; the dry run 32 of 32, exactly 007 pending;
  - the execution 114 of 114, committed; the validation 63 of 63. All four as report 37 predicted.
- **The live project now:** 007's six tables, seven functions, six policies and 29 grants added; nothing existing
  changed; the data unchanged, apart from the 51 reference rows.
- **A deviation from report 33:** the encrypted copy is an AES-256 disk image in Google Drive (option C), the owner's
  choice on the day, checked by a round trip. It holds the 009-day backup too, which closes report 36's open item 1.
- **Open:** L8 not prepared (it needs a new backup after 007); option C needs the owner's approval in the backup
  plan; sign-ups ON; the release record's wording for 009 and 007; the downloaded image in `~/Downloads`.

### 15.26 The L8 package prepared; option C proposed (25 Nov 2026)

- **At the owner's approval** ("Yes, prepare L8", relayed), report 39 holds the L8 command package, all from the
  export of `598de23`:
  - a fresh backup on the L8 day, after 007, its restore test with the stored file checked, and the encrypted copy
    as a condition before the execution;
  - the reference `live-validate-007_20261125T083745Z.json`, 007's validation, and why;
  - the preflight (33 checks), the dry run (36, exactly 008 pending), the execution with "EXECUTE 008 ON LIVE" (98),
    the validation (38);
  - acceptance and recovery: the revert of 008 can use step A's backup the same day if nothing wrote since.
- **Two counts are derived, not measured:** the model cut its 008 execution and revert off on purpose after their
  commits. The method reproduces the model's measured 105, 105, 40 and 41 (report 39, section 7).
- **Option C proposed** as report 33's section 16: the encrypted image in Google Drive, for the owner's approval,
  separate from "prepare L8". Option A stays available.
- **Nothing in it has run.** Each hosted step needs its own go-ahead.

### 15.27 The L8 package reviewed (25 Nov 2026)

- **The P4.4 session reviewed report 39 and report 33's section 16** (`fa471af`): correct as written, apart from one
  fix (report 39, section 8). It checked the six `live_rollout` lines in a pseudo-terminal under its offline guard,
  the reference with the tool's own `load_reference`, the six counts against its own model evidence (the two
  derived ones included), what 008 does, and option C's lines.
- **The fix:** option C's lines all depend on `OUT`, which a new window lacks. Its first step now checks it, in both
  reports, the blocks kept byte-identical.
- **Option C is still not approved;** nothing has run.

### 15.28 Option C approved (25 Nov 2026)

- **The owner approved option C** at about 17:25, in their words: "Approve option C". It answered the P4.4 session's
  question "Do you approve the Google Drive encrypted copy (option C) for L8?", asked after its check of the fix in
  `d5abcf5`.
- **Option C now stands beside option A** in the backup plan (report 33, sections 6 and 16); option A stays available.
  This closes report 38's open item 2.
- **The L8 day is not chosen yet.** Nothing has run; each hosted step needs its own go-ahead.

### 15.29 Gate L8 done: 008 applied on the live project (25 Nov 2026)

- **The owner ran L8 in their own Terminal on 25 Nov,** from report 39 and the export of `598de23`. The P4.4 session
  read each step's records itself.
- **008 is applied, and its gate closed at 18:14:41 by the evidence** (report 40):
  - the backup 19 of 19, and its restore test 12 of 12 with the stored file checked;
  - the preflight 29 of 29, run with an empty backup record, so its four backup checks were skipped. The P4.4
    session covered it by comparing the backup's data with the preflight's; the execution ran them in full;
  - the dry run 36 of 36; the execution 98 of 98, committed; the validation 38 of 38. The derived 98 is measured.
- **The encrypted copy by option C:** a new image, the downloaded copy equal to the local one. The paste has gaps,
  covered by the two images being unchanged and identical. Drive sharing for this upload is not confirmed as
  Restricted.
- **With 008, all three migrations of P4.5 are on the live project:** 009, 007 and 008.
- **Open:** L9, the close-out, is not prepared and needs the owner's go-ahead; the Drive confirmation; sign-ups ON;
  the downloaded image in `~/Downloads`.

### 15.30 Gate L9, the close-out, prepared (25 Nov 2026)

- **At the owner's approval** ("Yes, prepare L9", relayed), offline:
  - the release record states that 009, 007 and 008 are applied to the live project (gates L6, L7, L8), and that L3
    confirmed 001 to 006; the P4.4 test pins it, in the same commit (`740bf72`). Nothing reads the status as a
    condition, and the frozen export keeps its own copy. The whole worker suite: 1170 passed, 35 skipped;
  - the operations notes describe the live project after P4.5;
  - report 41 is the completion report.
- **The owner's one decision:** whether to retire the live password file, which was kept (report 41, section 5).
- **Nothing hosted ran,** and nothing was pushed.

### 15.31 L9 reviewed (25 Nov 2026)

- **The P4.4 session reviewed report 40, the release record's commit (`740bf72`) and report 41** (`df2a54f`): correct
  as written, nothing to change (report 41, section 9). Among its checks: the release tests from an archive, the old
  record failing exactly the changed test, and report 41's `retire` lines run in a pseudo-terminal on a made-up
  repository under its offline guard.
- **The owner's one decision,** to retire the live password file or keep it, is with them. Nothing hosted ran.

### 15.32 L9 done: the live password file retired; P4.5 closed (25 Nov 2026)

- **The owner retired the live password file** at about 22:04, in their words: "Retire it". They ran report 41's
  section 5 lines in their own Terminal.
- **The record,** `live-retired_20261125T140535Z.json` (22:05:35), read by the P4.4 session: `live.env` removed; the
  approval and the CA certificate's copy kept; "names only; no value was read or recorded". No pending record was
  left behind.
- **Every live command now refuses** until `scripts/live_target.py init` is run again; the approval and the bound
  fingerprint stay valid while the endpoint is the same.
- **With that, P4.5 is closed:** 009, 007 and 008 are on the live project, the release record says so, and report 41
  lists what stays open. The branch `p44/gate-d-tooling` is not pushed.

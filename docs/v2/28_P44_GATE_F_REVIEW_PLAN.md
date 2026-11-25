# 28 · P4.4 Gate F: save the evidence, delete the staging project — review plan

24 Nov 2026 · local branch `p44/gate-d-tooling` (head `dd9dfb3` when written). Plan only: nothing was run against
staging, nothing was archived, deleted or installed, and no hosted connection was opened. The live project is not part
of G-F.

**Decision requested:** the owner checklist in section 10. Nothing in this plan is approved yet.

## 1. What G-F is, and why it needs care

- **Defined in report 11, section 9, step 10:** "save the evidence and delete the project". Nothing else was written
  about it, so this plan defines the rest.
- **It closes the staging validation.** Gates A to E are done (reports 11 to 27). The disposable project has served its
  purpose: it now holds synthetic data, so the migration commands refuse to run on it again by design.
- **It contains the only step of P4.4 that cannot be undone.** Supabase's guide calls deleting a project permanent and
  irreversible. Two things follow:
  - whatever is not on file before the deletion can never be measured again;
  - the delete control sits in the same dashboard as the live project, which holds real data.
- **The evidence is on one machine.** 38 files in a git-ignored folder, and 55 commits that are not on GitHub. Once the
  project is gone, these are the only proof of what was validated.

## 2. Starting point

| Item | State | Source |
|---|---|---|
| Staging project | `internpilot-staging-db`, ref `fhes…`, Singapore; history 001-006, 009, 007, 008 | reports 12, 24 |
| Data on staging | synthetic only: 4 `example.test` users, 14 documents, 7 stored files | `ge-status_20261124T005806Z.json` |
| Last use | 24 Nov 2026, 00:57 UTC | the same file |
| Plan | free: an idle project pauses after a week | report 12, section 8, item 7 |
| Evidence folder | 38 JSON files, 2.0 MB: 24 run records and 14 snapshot or plan files | measured 24 Nov |
| Local staging files | `staging.env` (database password, two API keys), the approval record, the CA certificate, two login files with synthetic passwords, two folders of synthetic files | file names and modes only |
| Repository | 55 commits on this branch are not on GitHub; `.git` is 18 MB | `git rev-list` |
| Exports | six folders under `build/p44-staging-validator`, 613 MB, of which 574 MB are one export's web packages | `du` |
| Live project | never contacted by these tools | every report |

## 3. Findings from reviewing what exists

1. **The evidence is clean** (all 38 files read, 24 Nov).
   - None contains the database password, an API key, a synthetic password, a connection string or a token.
   - The only email-shaped values are the four `example.test` users.
   - Two files name a folder under `/Users/`, the path of the login files.
   - Every file is valid JSON.
2. **The reports and the folder agree.** The reports name 19 run records; all 19 exist. Five more records are the
   failed connection attempts of G-B (a wrong password), which report 12 lists by time in its section 5.1.
3. **No tracked file holds a staging secret.** All 478 tracked files of this branch were scanned for the database
   password, both keys and both synthetic passwords.
4. **Nothing binds the reports to the files.** The reports quote counts and digests, but no committed record says
   which bytes those files had. An index of names, sizes and SHA-256 values would.
5. **A failed connection proves nothing by itself.** The five early `connect` records failed with "password
   authentication failed": the project existed and the password was wrong. A check that the project is gone must tell
   apart "no such project", "wrong password" and "no network".
6. **What a deleted project answers is not documented in detail.**
   - Supabase describes the pooler's "Tenant or user not found" as a routing failure: the pooler could not match the
     host and user name to a project.
   - Report 12 relied on the same reading at G-B: a wrong project reports that text, a wrong password does not.
   - Supabase does not say that a deleted project always answers this way, or what its API host then returns.
   - The check in section 5.3 therefore records what it sees and passes only on answers that mean "no such project".
7. **The manifest would become misleading.** `db/release/sequence.json` says "applied on staging" for nine
   migrations. After the deletion no such project exists. No tool reads these texts; one test does.
8. **The tools already refuse a retired configuration:** without `staging.env` every command stops with "the staging
   env file does not exist", before any connection.

## 4. What "saving the evidence" will mean

| Piece | Content | Where | In git |
|---|---|---|---|
| Index | For each evidence file: name, size, SHA-256; for run records also phase, start time, passed and failed. No file content | `docs/v2/P44_EVIDENCE_INDEX.json` | yes |
| Archive | The 38 evidence files and those G-F adds; the approval record; the CA certificate; the index | `private/internpilot2/archive/p44_staging_<UTC>.tar.gz` with its SHA-256 | no |
| Branch bundle | One file holding every commit of this branch (`git bundle`), restorable with `git clone` | next to the archive | no |
| Second copy | The archive and the bundle, on a medium the owner chooses | the owner's choice | no |

- **Never in the archive:** `staging.env`, the login files, the production env files, the production denylist, and the
  other private folders, which belong to earlier phases and are not touched.
- **A scan before every archive.** The archive is refused if any file holds a secret of finding 1.
- **The archive is private, not secret.** It names the project ref and host, synthetic users, and the Mac's user folder.
- **I upload nothing.** Where the second copy goes is the owner's decision and the owner's action.

## 5. Design decisions

**5.1 Delete, or pause first**

| Option | What happens | Cost |
|---|---|---|
| **A. Delete after the final record (recommended)** | The project, its keys, its users and its data cease to exist | Irreversible. A later staging gate needs a new project and gates B to C again |
| B. Pause now, delete later | Staging stays restorable for a while | The keys and the synthetic users stay valid whenever it is restored. The local secrets must be kept. The project is of no use for migration gates either way |

**5.2 Before the deletion: a final record.** One more read-only `ge-status`, immediately before deleting, so that the
last record equals the state that was deleted. Expected: 78 checks and the end state of report 27, section 3.
Optional before it: the two page views report 27 left open (activity, settings), which change no data.

**5.3 After the deletion: a check that the project is gone.** Owner-run. It contacts only the two staging endpoints
and writes nothing but one evidence file.

| Probe | Still exists | Consistent with deletion | Not proven |
|---|---|---|---|
| Database, same connection as every gate | it connects, or the password is refused | the pooler answers that no such project or user exists | no network, a timeout, a TLS error, any other text |
| API host, publishable key only | Auth returns its settings | the host no longer serves this project | the request could not be made |

- **It passes only if both probes are consistent with deletion,** and it stores the exact answers, with the secrets
  removed.
- **It cannot tell deleted from paused.** That difference is the owner's statement from the dashboard, and the plan
  records it as such.
- **The secret key is not used.**

**5.4 Afterwards: retire the local staging secrets.** Once the check has passed and an archive has been verified, the
owner removes `staging.env`, the two login files and the two folders of synthetic files with one command.

- **Kept, unmodified:** the evidence folder, the approval record, the CA certificate and the production denylist.
- **Recorded:** the names of what was removed, never a value.

**5.5 The records.**

- The manifest's status texts change from "applied on staging" to "validated on the disposable staging project (gate,
  date), deleted at G-F; not applied to the live project". Its test follows.
- The operations notes say that a later staging project starts again at G-B.

**5.6 Local clean-up (optional).** The six exports can be removed afterwards; each is reproducible from its commit.
PostgreSQL 17 and the PDF library stay installed unless the owner decides otherwise.

## 6. Tooling changes (offline, to approve)

One new script, `scripts/staging_close.py`, with five commands.

| Command | Run by | Contact | Writes |
|---|---|---|---|
| `index` | me | none | the index file in the repository; reads the evidence folder only |
| `archive` | the owner | none | the archive, its SHA-256 and, if approved, the branch bundle, under `private/internpilot2/archive/` |
| `verify [--archive <path>]` | me, or the owner for a copy elsewhere | none | nothing; compares an archive with the committed index, file by file |
| `gone` | the owner | the staging database endpoint and API host only | one evidence file, `staging-gone_<UTC>.json` |
| `retire --execute-retire` | the owner | none | removes the local staging secrets; one record, `staging-retired_<UTC>.json` |

- **Refusals.**
  - `archive` refuses when the scan finds a secret, or when a file would come from outside the two staging folders.
  - `retire` refuses without a passing `staging-gone` record, and without an archive that verifies against the index.
  - Every command names the project ref twice, as the gates do.
- **Also changed:** the manifest's status texts and their test (after the deletion only); the operations notes.
- **Tests, offline, on a fictional repository:**
  - the index and the scan;
  - what the archive may and may not contain;
  - `verify` noticing a changed or missing file;
  - `retire` removing exactly the listed files, and nothing when a condition fails.
- **Tests of `gone`, with simulated answers:** connected, password refused, no such project, no network, API still
  serving. No test contacts anything.
- **What cannot be rehearsed:** Supabase's real answers for a deleted project (finding 6). If they do not match, the
  result is "not proven" and I read the stored answers; nothing passes automatically.

## 7. Gate procedure

| # | Step | Who | Contact | Can it be undone |
|---|---|---|---|---|
| 1 | Tooling, tests, a new export; the index of today's evidence | me, offline | none | yes |
| 2 | Optional: open the activity and settings pages with the launcher | the owner | staging, reads only | nothing to undo |
| 3 | Final record: `ge-status` | the owner | staging, read-only | nothing to undo |
| 4 | First archive; `verify`; the index committed; the owner's second copy | the owner, then me | none | yes |
| 5 | **Delete the staging project in the dashboard** (section 8) | the owner | Supabase dashboard | **no** |
| 6 | `gone` | the owner | staging endpoints only | nothing to undo |
| 7 | `retire --execute-retire` | the owner | none | no; the secrets are dead by then |
| 8 | Final archive with the records of steps 6 and 7; `verify`; index; second copy refreshed | the owner, then me | none | yes |
| 9 | Manifest texts, operations notes, completion report | me, offline | none | yes |
| 10 | Optional: remove the exports | me, on approval | none | reproducible |

- **Step 5 happens only after I report READY TO DELETE:** the final record passed and equals the recorded end state,
  the first archive verifies, and the index is committed.
- **Each of steps 2, 3, 6 and 7 is a separate go-ahead.** Step 5 is the owner's own act; no tool of mine performs it.
- **Timing.** If the project has paused by then (a week idle, so from about 1 Dec), either restore it in the dashboard
  for step 3, or skip step 3 and let the record of 24 Nov stand.

## 8. The deletion itself (owner, in the dashboard)

Supabase's guide: the delete option is in the project's General settings, and the project name is typed to confirm.

Before confirming, all four must hold:

1. The browser address contains `/project/fhesnztfbkaadowriabk`. The live project's ref starts with `zvgc`.
2. The name shown is `internpilot-staging-db`. The live project is `internpilot-dev`.
3. The region shown is Singapore (`ap-southeast-1`). The live project is in Sydney.
4. The name typed into the confirmation is `internpilot-staging-db`.

Afterwards the project list still shows `internpilot-dev`. Only the owner can see that: my tools never contact the live
project, and step 6 looks at the staging endpoints alone.

## 9. Risks

- **The wrong project.** The one mistake that could destroy real data. The four checks of section 8 and Supabase's
  type-the-name confirmation stand against it. The owner may also take a backup of the live project first; that is the
  owner's own action, outside these tools, and the operations notes require one before any live change anyway.
- **Evidence lost.** Until the second copy exists, the evidence and the branch are on one Mac. Step 4 comes before
  step 5 for that reason.
- **Irreversible.** After step 5 nothing about staging can be measured again. Section 5.2 is the last look.
- **"Gone" is partly the owner's word.** The check shows the project no longer answers; deleted or paused is the
  dashboard's statement (5.3).
- **Dead secrets on disk** between steps 5 and 7: the database password and the keys of a project that no longer
  exists.
- **A paused project before G-F** (timing, section 7).
- **No push.** G-F puts nothing on GitHub. The branch bundle is a local file; pushing remains a separate decision.

## 10. Owner checklist

- [ ] 1. Approve G-F's scope and the order of section 7.
- [ ] 2. Choose 5.1: A, delete after the final record (recommended), or B, pause first.
- [ ] 3. Approve the evidence set of section 4: the committed index, the private archive, the branch bundle.
- [ ] 4. Approve the final read-only `ge-status` before the deletion (5.2), and decide on the two optional page views.
- [ ] 5. Approve the read-only check after the deletion (5.3).
- [ ] 6. Approve retiring the local staging secrets after that check (5.4).
- [ ] 7. Approve the new wording of the manifest after the deletion (5.5).
- [ ] 8. Decide on the optional removal of the exports (5.6).
- [ ] 9. Approve the tooling of section 6 and its offline tests (no hosted contact).
- [ ] 10. Decide whether to back up the live project yourself before using the delete control (section 9).

Each hosted or irreversible step remains a separate go-ahead later: steps 2, 3, 6 and 7 of section 7. The deletion is
yours alone.

## 11. Sources read for this plan

- Supabase, "Deleting Your Project": `https://supabase.com/docs/guides/platform/delete-project`
- Supabase, "Tenant or user not found when connecting through the shared pooler":
  `https://supabase.com/docs/guides/troubleshooting/tenant-or-user-not-found`

Both were read on 24 Nov 2026 as search summaries, not page by page; nothing was tried in the dashboard.

## 12. Not authorised and not done

Any hosted connection, the final record, archiving, deleting the staging project, the check afterwards, removing any
local file, anything on the live project, real data, GitHub push or merge, deployment, email, scheduling, automation
and applications.

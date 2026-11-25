# 42 · InternPilot: the consolidated project status (after P4.5)

25 Nov 2026 · local branch `p44/gate-d-tooling` at `152c063` (not pushed).
- **Asked for by the owner,** relayed: "Once verified, formally close P4.5 and produce a consolidated project status
  report." P4.5 is closed (report 41).
- **Planning only.** Written offline from the reports and the repository; nothing hosted was contacted, nothing was
  pushed or deployed. The P4.4 session reviews it before it reaches the owner.
- **The go-live plan** for the owner's six items is report 43.
- **Reviewed by the P4.4 session** (report 43, section 11): accurate; its three fixes are folded in.

## 1. In short

- **The database is live; the application is not.** The live project's database has migrations 001 to 006, 009, 007
  and 008. The web app has never been deployed: it runs only from the owner's checkout with the development server.
  No automation runs, live discovery has run once (26 Oct), and no email has ever been sent.
- **Built and tested offline:** discovery from public job boards, screening and relevance scoring, tailored CVs,
  email templates with a dry-run sender, the daily run, the state machine with owner-only decisions, and the review
  pages.
- **The code is mostly unpushed.** GitHub holds the original P1 and P2 branches and the sanitized line
  (`internpilot-v2`). All of P4.4 and P4.5, 123 commits, is on the local branch `p44/gate-d-tooling`.
- **Tests:** the worker suite, 1170 passed and 35 skipped on PostgreSQL 17 (25 Nov, section 5).
- **Security:** `SUBMISSION_MODE` is `disabled`, and the worker refuses to start otherwise. Sign-ups on the live
  project are ON. Two local env files are readable by other users of the Mac (mode 644).

## 2. Phases to date

| Phase | When | What it delivered | Outcome | Where |
|---|---|---|---|---|
| P0 | 25 Oct | the build kit; the design (ADRs, API, data, sources, submission policy) frozen | the owner's decision still marked "pending" in its gate | `checklists/P0_PHASE_GATE.md` |
| P1 | 25 Oct | the web app, owner sign-in, profile and CV upload, the worker's skeleton; migrations 001 and 002 | GO | `checklists/P1_PHASE_GATE.md` |
| P2 | 25 to 26 Oct | the read-only job scout (Greenhouse, Lever), the queue, the jobs and sources pages; 003 | FINAL GO; one real listing scan, 26 Oct | `checklists/P2_PHASE_GATE.md` |
| P3-A | to 28 Oct | profile verification and application history; 004 to 006 | CONDITIONAL GO | `checklists/P3A_PHASE_GATE.md` |
| P3-B | to 31 Oct | the deterministic eligibility engine | FINAL PASS | `checklists/P3B_FINAL_EXPLANATION_REVIEW_20261030.md` |
| P3-C, fast track | to 1 Nov | candidate evidence C1 to C4 validated; C5 not authorised; F1 built, its run not authorised; F2 and F3 not started | partial | `checklists/P3C_…`, `checklists/FASTTRACK_MVP_PLAN.md` |
| P4, "2.0" | 18 Nov | screening, the state machine, the CV engine, dry-run email, history, proposal 007, the review pages | built and tested offline | reports 01 to 07 |
| P4.1 | 18 Nov | validation on real postings, pre-merge checks | done | reports 08, 09 |
| P4.2 | 19 Nov | the sanitized branch, with one rule for live reads | on GitHub as `internpilot-v2` | report 10 |
| P4.4 | 20 to 24 Nov | staging validation on a disposable project, gates A to F (009 83 of 83, 007 135 of 135, 008 218 of 218); the project deleted | closed | reports 11 to 30 |
| P4.5 | 24 to 25 Nov | the live rollout: 009, 007 and 008 on the live project; the rollout's credential retired | closed | reports 31 to 41 |
| P5 to P7 | — | the kit's roadmap, deployment and go-live among them | not started | `docs/08_ROADMAP.md`, `docs/PHASE_ACCEPTANCE.md` |

No P4.3 is recorded anywhere.

## 3. What is built, validated and live

From report 07 (the component status of 18 Nov), with what P4.4 and P4.5 changed since. "Tested": automated tests
pass offline. "Validated": rehearsed on a disposable staging project (P4.4). "Live": in use on the live project.

| Component | Built | Tested | Validated | Live |
|---|---|---|---|---|
| The database: migrations 001 to 006 | yes | yes | yes (P4.4) | yes, since October; L3 confirmed them on 25 Nov |
| 009, least privilege; 007, the pipeline tables and state machine; 008, the upload check's support | yes | yes | yes (P4.4 gates C3, D and 008) | **yes, since 25 Nov** (P4.5 gates L6 to L8) |
| Discovery: Greenhouse and Lever, read-only, both switches | yes | yes | — | one real scan, on 26 Oct; not repeated |
| The connection from the discovery tables to the daily run | no | — | — | — |
| Screening: the language gate, the requirement checks, the five-dimension relevance score, the composed decision | yes | yes, on synthetic postings | — | no; weights provisional |
| The state machine with evidence, owner-only decisions, overrides and idempotency | yes | yes | yes (007 on staging) | its tables are live; no run uses them yet |
| The CV engine: registry, tailoring, DOCX and PDF, checks, versions | yes | yes | — | no; files only in the private run folder |
| CV storage in `resume_versions` and the private buckets, with signed links | no | — | — | — |
| Email: templates, idempotency, attempt tracking, a dry-run sender | yes | yes | — | no email has ever been sent |
| A live email sender | no | — | — | — |
| The daily run, end to end | yes | yes, as a dry run | — | never run on a schedule |
| The 09:00 Singapore schedule gate | yes | yes | — | not enabled |
| The web app (Next.js 16.4.6): dashboard, activity, jobs, history, profile, review, pipeline, settings and sources | yes | 102 web tests (23 Nov) | — | runs on the owner's Mac only; the review pages never opened against live data |
| The long-running worker | yes: heartbeat and the P2 scan only | yes | — | run by hand on the Mac; the 2.0 steps are not in its queue |
| Deployment | no | — | — | no hosting configuration exists |
| The live rollout tools (P4.5) | yes | yes | rehearsed on a model | used for L2 to L9; the credential retired |

## 4. Branches and push state

From the local references on 25 Nov 2026; nothing was fetched, so the remote may have moved since.

| Branch | Head | On GitHub | Holds |
|---|---|---|---|
| `p1/foundation-profile` | `93a81ca` | yes, same head | P1, with the original history, which holds personal data (report 10, section 6) |
| `p2/job-scout` | `2e2cfbf` | yes, same head; **GitHub's default branch** | P2, original history |
| `p3/eligibility-scoring` | `5e93a44` | no | P3, original history. The main checkout's branch, from which the web app in use runs |
| `p4/internpilot-2.0` | `3d45ad1` | no | P4, InternPilot 2.0, original history |
| local `main` and `integration/internpilot-v2-sanitized` | `9f35ce5` | as `internpilot-v2`, same head | the sanitized P1 to P4 snapshot (report 10) |
| `p44/staging-validation` | `2d10cd6` | no | P4.4 gates A and B; contained in the next branch |
| `p44/gate-d-tooling` | `152c063` | no | `internpilot-v2` plus 123 commits: all of P4.4 and P4.5 |
| GitHub's `main` | `2386047` | yes | two web uploads of 25 Oct; it shares no history with local `main` (report 11) |

- **Report 10's rule stands:** only sanitized history goes to GitHub. `p1` to `p4` keep the original history, and
  `p1` and `p2` are already on GitHub; whether to delete them there is the owner's decision.
- **The 123 unpushed commits carry two identities,** each in both the author and the committer fields: the first 23
  (gates A and B) a neutral one, the other 100 the owner's personal GitHub identity, which is this Mac's git identity
  and not a GitHub noreply address. Each later commit adds one (124 at this report's commit). The same identity is
  already on every branch on GitHub. Report 43 makes this an owner decision before any push.
- **The P0 base commits,** inherited by every branch, carry the school, the programme and the personal identity
  (report 10, section 6, item 1). Cleaning them means rewriting history: the owner's decision.

## 5. Tests

| Suite | Result | When, where |
|---|---|---|
| The worker suite (`agents`), PostgreSQL 17.12, with the pinned Supabase CLI | 1170 passed, 35 skipped, 0 failed | 25 Nov, at `740bf72` (the code is unchanged since): my run, report 41 |
| The same, without the database tests | 853 passed, 16 skipped | 25 Nov, at `598de23` (report 32, section 18) |
| The database tests across grant pictures and PostgreSQL 16 | 333/3, 333/3, 311/25 | 25 Nov, at `598de23` (report 32, section 18) |
| The rehearsal of the live rollout, five modes and the model | 113 of 113 each | 25 Nov, at `598de23` |
| The web app (`apps/web`): vitest, 12 files; the type check | 102 passed; clean | 23 Nov, at the export of `b7a6597` (report 26); no later run recorded |

The web tests cannot run in this worktree: its `apps/web` has no installed dependencies, and nothing is installed
without the owner's approval. The commands: `npm test`, `npm run typecheck`, `npm run lint` and `npm run worker:test`
(README, step 6).

## 6. The security posture

| Area | State |
|---|---|
| External submission | `SUBMISSION_MODE` defaults to `disabled` (`agents/src/internpilot/config.py`, line 30), and the worker refuses to start with any other value "until a P6 go-live decision is recorded" (lines 88 to 90). `DAILY_APPLICATION_LIMIT=0` |
| Exact-package approval | in the database since 002: a trigger checks the owner's package, job, version, checks and hashes; `approve_package()` needs explicit consent, the expected hashes and version; approvals are immutable; executing an application is refused. The web app never calls it |
| Email | `EMAIL_DELIVERY_MODE` accepts only `disabled` and `dry_run` (line 47): no live sender exists in code; the daily run always uses the dry-run sender |
| Sign-in | email and password; the verified user must be `OWNER_USER_ID`, and the database checks the owner again (`require_owner()`). The web tier refuses the worker's secrets and any `SUBMISSION_MODE` but `disabled` |
| The worker's database role | it connects as the table owner, so column grants do not bind it (P4.4 finding F3); a dedicated least-privilege role is the fix, not built. The database tests never ran in hosted mode (F2) |
| The live database | 009's least privilege: 86 API-role grants instead of 597; only the reviewed exposure (`anon` may run `is_owner()`); 007's and 008's objects under the same model |
| Sign-ups on the live project | **ON**, the owner's decision so far. With a public deployment, anyone could create an Auth user; the owner checks in the database still keep them out of the data |
| Credentials on this Mac | `agents/.env` mode **644** (25 Oct), `apps/web/.env.local` mode **644** (26 Oct), `agents/.env.save` 600 (names, modes and times only). 644 lets any other user account on the Mac read them. `agents/.env.save` is an extra copy of the live credentials (report 12). Relevant to the secrets plan; nothing changed now |
| The live rollout's credential | retired on 25 Nov (`live-retired_20261125T140535Z.json`); every live command refuses until `live_target.py init` |
| Backups | four on the FileVault-protected Mac; two AES-256 images in Google Drive (report 41, section 6) |
| The repository | `.env`, `.env.*` (but the example), `private/`, `build/` and `fixtures/private/` are ignored; every secret in `.env.example` is empty. No CI, no commit hook and no secret scanner exist. `agents/.dockerignore` does not list `.env`, though the Dockerfile copies only the project file and `src` |
| Migration files | the headers of 004, 006, 007 and 008 still say "PROPOSED, NOT APPLIED". The files stay byte-identical to what was applied (their digests are pinned), so the release record is the record of truth |
| A pre-push check of the 123 commits (offline, mine) | no `private/` path, env file, dump or image ever added; key-shaped values are synthetic (low entropy, in tests); connection strings with a password are templates or test values; one PEM block in a test. One test host of 21 characters starting `zvgc` (`agents/tests/test_p44_gate_e.py`, line 72), the only such string at the head: compared by the P4.4 session by identity fingerprint, it is not the live ref |

## 7. Open owner decisions

**For go-live** (report 43 orders them):
1. The identity on the unpushed commits (100 of 123 at `152c063`): keep it, or rewrite both fields to the neutral
   identity before any push.
2. The push of `p44/gate-d-tooling` and its pull request into `internpilot-v2`; the merge.
3. New sign-ups on the live project (ON today), before any public address.
4. The hosting project for the web app, and its settings in the platform's secret store.
5. The first discovery board, and one supervised read-only run.
6. The screening profile: track weights and thresholds (provisional, report 07).
7. An email provider, and approval of the one development item, the live sender.
8. A scheduler entry for the daily run, after supervised runs.

**Not needed for go-live, still open:**
- GitHub: the default branch (`p2/job-scout`); deleting `p1` and `p2` there; what `main` should be; cleaning the P0
  base commits (report 10).
- The env files' mode 644 on this Mac, and `agents/.env.save`, an extra copy of the live credentials.
- A least-privilege role for the worker (F3), before it runs anywhere but the owner's Mac.
- The Supabase CLI's telemetry setting (report 20).
- P0's own gate, whose owner decision is still marked "pending".
- From report 41: Drive sharing of the L8 upload not confirmed as Restricted; the encrypted images and their
  downloaded copies; the backups' retention, the practice backup included; `supabase/migrations` holding only 001
  to 006.
- From report 07: whether prepared-CV wording may be used automatically; posting links for three submitted roles;
  the history import into the hosted database (the owner's step, with their confirmation of dates).

## 8. What this report rests on

- Reports 01 to 41, the checklists, the kit's design documents (`docs/`), the code and the local git references. The
  evidence under `private/` was not read for this report; the env files were listed by name, mode and time only.
- A read-only sweep of the documents by a helper, whose citations I spot-checked: the deployment design (ADR-001,
  ADR-002, ADR-004), the README's setup, the web test total (report 26) and report 30's list of what remained.
- No connection to any hosted service; nothing fetched from GitHub.

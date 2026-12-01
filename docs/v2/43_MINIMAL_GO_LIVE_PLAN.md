# 43 · InternPilot: a minimal go-live plan (for the owner's approval; nothing approved, nothing run)

25 Nov 2026 · local branch `p44/gate-d-tooling` at `152c063` (not pushed).
- **Asked for by the owner,** relayed: "prepare a minimal go-live plan focused on: 1. Secure GitHub synchronization.
  2. Application deployment. 3. Controlled live internship discovery. 4. Relevance scoring and tailored CV
  generation. 5. Owner review and email notifications. 6. Daily automation. No new feature development, hosted
  operations, GitHub push or deployment without separate approval."
- **Planning only.** Each gate below needs the owner's own approval when it comes; every hosted step is a separate
  approval, run by the owner or with their explicit go-ahead. The P4.4 session reviews this plan first.
- **Minimal:** it uses what is built and tested (report 42). Where an item cannot go live without new code, the
  plan says so and names the smallest change, which then needs its own approval as development.
- **Reviewed by the P4.4 session** (section 11): accurate; its three fixes are folded in.

## 1. The rules every item keeps (CLAUDE.md)

| Non-negotiable | How it holds in this plan |
|---|---|
| No external submission | `SUBMISSION_MODE` stays `disabled` in every environment; the worker refuses to start otherwise. `DAILY_APPLICATION_LIMIT=0`. Nothing in this plan submits, contacts an employer or creates an ATS account. A later submission would need exact-package approval (owner, job, package, package hash, answers hash, version), already enforced in the database since 002 (`approve_package()`, immutable approvals, execution refused); it is out of scope here |
| `applied` only with a confirmation | not reachable: nothing is submitted |
| No invented facts | CVs use only approved candidate facts; unknowns stay `needs_review`; nothing is written by a model (`MODEL_CALLS_ENABLED=false`) unless the owner approves otherwise |
| Content is data, not instructions | job descriptions and fetched pages are parsed as data; no tool acts on text found in them |
| No real PII in git, logs, bundles or screenshots | the pre-push scan (gate S1); the service-role key never in the web bundle; logs redacted; CVs and notifications stay in private storage |
| Public job data within the providers' terms | only the documented public job-board APIs already built (Greenhouse, Lever), GET only, within their rate limits; **no LinkedIn scraping**; discovery never grants permission to apply |
| Human approval and verified outcomes in code | state transitions, owner-only decisions, idempotency and access checks stay in code and the database (proposal 007's state machine) |
| Uncertain outcomes | a run that may or may not have finished is checked, never repeated blindly |
| Append-only records | runs and events are appended; nothing historical is edited |
| Secrets | only in the hosting platform's secret manager, or the owner's own env file on the Mac; never in git, chat or a command line. Two local findings for the owner's secrets decision: `agents/.env` and `apps/web/.env.local` are mode 644, and `agents/.env.save` is an extra copy of the live credentials (report 42, section 6) |

## 2. The order, and what can go live without new code

| # | Item | Without new code? | Smallest change if not |
|---|---|---|---|
| 1 | Secure GitHub synchronization | yes | — |
| 2 | Application deployment (the web app) | yes: a hosting project and its settings | — |
| 3 | Controlled live discovery | yes, through the daily run's own read of Greenhouse boards (both switches) | the adapter from the P2 discovery tables to the daily run, only if those tables are to feed it |
| 4 | Relevance scoring and tailored CVs | yes, in the daily run, with files in private storage on the Mac | storing CVs in `resume_versions` and the private buckets, only if the web app is to show them |
| 5 | Owner review and email notifications | review: yes; email: **no** | a live email sender with tests (`EMAIL_DELIVERY_MODE` has only `disabled` and `dry_run`) |
| 6 | Daily automation | yes: a scheduler entry for the daily run | — |

## 3. Item 1: secure GitHub synchronization

**Where things stand** (local references, 25 Nov; nothing fetched; report 42, section 4):
- the remote is the owner's private repository; its default branch is `p2/job-scout`, which holds original history;
- the sanitized line is on GitHub as `internpilot-v2` (`9f35ce5`);
- all of P4.4 and P4.5 is on the local branch `p44/gate-d-tooling`: `internpilot-v2` plus 123 commits, never pushed;
- GitHub's `main` shares no history with local `main`;
- three GitHub apps have access to all repositories; Vercel has no project for this one (report 11, section 8).

| Gate | What | Who | Approval |
|---|---|---|---|
| S1 | **The pre-push scan** of exactly what would be pushed, `9f35ce5..p44/gate-d-tooling`: every commit's tree, message, and author and committer fields, for secrets (keys, tokens, connection strings with a password, private keys), `private/` paths, env files, evidence, dumps and images, the full live ref, and report 10's personal terms. Each match is shown masked and judged; the identity counts are recomputed at scan time, since every commit adds one. Known already: the identity (S2). Settled already: the one test host starting `zvgc` (`agents/tests/test_p44_gate_e.py`, line 72), compared by the P4.4 session by identity fingerprint, is not the live ref | me, offline | none: nothing hosted |
| S2 | **The identity:** this Mac's git identity, the owner's personal GitHub identity and not a noreply address, is in both the author and the committer fields of 100 of the 123 commits at `152c063` (101 of 124 at `ec88e5d`); the other 23 carry a neutral one in both. Keep it, or rewrite both fields to the neutral identity before the push (see below) | the owner | **decided: keep** (25 Nov 2026) |
| S3 | **The push:** `p44/gate-d-tooling` as a new branch on GitHub, then a pull request with base `internpilot-v2`, its parent there, so that it shows exactly the 123 commits. First, the repository's integrations are checked, so that no app deploys on push | the owner | **done** on 25 Nov 2026: 130 commits, draft pull request #1 (report 45, section 8) |
| S4 | **The review and the merge** of that pull request into `internpilot-v2`, keeping the commits' SHAs, which the reports cite: a merge commit or a fast-forward, never a squash or a rebase | the owner | **done** on 25 Nov 2026: merge commit `8cf8985`, every SHA kept (report 46, section 9) |
| S5 | **Separate decisions,** not needed for go-live: GitHub's default branch (now `p2/job-scout`; `internpilot-v2` would be the sanitized choice); deleting `p1` and `p2` on GitHub (report 10); what `main` should be, locally and on GitHub; cleaning the P0 base commits (a history rewrite) | the owner | each its own |

- **S2 is decided: keep.** The owner's words, at about 22:35 on 25 Nov 2026: "Keep it". They answered the P4.4
  session's question "Keep your git identity on the 101 unpushed commits, or rewrite it?". Nothing was chosen about
  a noreply address for future commits, so this repository's git identity stays as it is.
- **What S2 weighed:**
  - **keeping it adds no new exposure:** the same identity is already on GitHub in every branch, as last fetched:
    `internpilot-v2` 2 of 5 commits, `p2/job-scout` 31 of 31, `p1/foundation-profile` 7 of 7, `main` 2 of 2;
  - **a rewrite breaks references:** it changes every SHA from `d4c7e7f` on, which reports 32 to 43 cite, and the
    export's name `598de23` (its content would not change). It would still not remove the identity from GitHub
    without S5's larger cleanup;
  - **for future commits only,** this repository's own git identity could be set to a GitHub noreply address: the
    owner's decision; nothing is changed now.
- **Never pushed:** `p3/eligibility-scoring`, `p4/internpilot-2.0` and any other branch with the original history.
  `p44/staging-validation` is already inside `p44/gate-d-tooling`.
- **Risks:** a secret or personal datum in history (S1 finds it before anything leaves the Mac); an app that deploys
  on push (S3 checks first); a push to the wrong base (S3 names it).

## 4. Item 2: application deployment

**What exists:** the web app (`apps/web`, Next.js 16.4.6) runs only on the owner's Mac. No hosting configuration
exists (report 07).
- **The design** (`docs/ADR_DECISIONS.md`): the web app on Vercel (ADR-001); the worker as one always-on Docker
  container on Railway (ADR-002, its cost never verified). The service-role key stays on the worker: "worker only,
  never on Vercel" (`.env.example`).
- **The web tier already guards itself:** it refuses the worker's secrets and any `SUBMISSION_MODE` but `disabled`
  (`apps/web/src/lib/env.ts`); the signed-in user must be `OWNER_USER_ID`, and the database checks the owner again.
- **The worker stays on the owner's Mac in this minimal plan.** The 2.0 daily run is a command, not a step of the
  worker's queue, so hosting the worker would not run it. Hosting it later needs its own decision: a least-privilege
  database role first (P4.4 finding F3), its settings in the platform's store, `.env` in `agents/.dockerignore`, and
  the queue taught the 2.0 steps, which is development.

| Gate | What | Who | Approval |
|---|---|---|---|
| D1 | **The deployment checklist,** offline: which settings the web tier gets (the public Supabase URL and publishable key, `OWNER_USER_ID`, `APP_BASE_URL`, `SUBMISSION_MODE=disabled`) and which it never gets (the service-role key, the database URL, model keys); a production build from a clean install | me; the install needs the owner's approval | the install |
| D2 | **Before any public URL:** new sign-ups off (today ON; the README's own setup turns them off); the deployed address added to Auth's allowed redirect URLs | the owner, in the dashboard | its own approval |
| D3 | **The hosting project,** with no Git connection (approach B, the owner's decision of 26 Nov 2026, report 47 section 3): settings only in the platform's encrypted environment variables; previews protected; deploys only by the owner's command, from a scanned export of the reviewed tree | the owner | its own approval |
| D4 | **A first deployment as a preview,** the owner's look at each page (as L6's step F), then promotion to production. The kit's release gate applies: the web app behind sign-in, no personal data exposed, `SUBMISSION_MODE=disabled` (`docs/07_DEPLOY_RUNBOOK.md`) | the owner | its own approval |

- **Rollback:** the platform's previous deployment; the database is unaffected.
- **Risks:** an open sign-up surface (D2 closes it); a server-only setting exposed to the browser (D1); deploys from an
  unreviewed branch (D3).
- **D1, 26 Nov 2026:** prepared as report 47, for the P4.4 session's review; its install awaits the owner's approval.
  Report 47 recommends a hosting project with no Git connection, deployed by command (approach B). That would replace
  D3's "automatic production deploys only from the reviewed branch"; the owner decides before D3.
- **D1 done, 26 Nov 2026** (report 47, section 11): reviewed, approved ("Yes, run D1") and run by the owner. The clean
  install, the checks and the production build passed. Both bundle scans find nothing in the served output.
- **D2, step 1, 26 Nov 2026:** prepared as report 48 (sign-ups off, with a read before and after), for the P4.4
  session's review, at the owner's "Yes, prepare D2". D2's redirect URLs (step 2) move to D3's package, since they
  need D3's address.
- **D2, step 1, done 26 Nov 2026** (report 48, section 10): new sign-ups are off on the live project. The reads before
  (07:02:46 SGT, `disable_signup: False`) and after (07:08:24, `True`) are traced; anonymous sign-ins stay off.
- **Approach B decided, 26 Nov 2026** ("Approach B (no GitHub)", report 47 section 3): D3's row above now reads
  "deploys only by the owner's command", in place of "automatic production deploys only from the reviewed branch".
- **D3, 26 Nov 2026:** prepared as report 49, for the P4.4 session's review: the CLI, the project without Git, the web
  settings, the project settings, the upload for D4, and D2's step 2. Nothing is deployed in D3.
- **D3 done, and D2 done, 26 Nov 2026** (report 49 section 15; report 48 section 11). The owner ran D3 from 07:28 to
  about 08:15:
  - the project `internpilot-web` exists with no Git connection and no deployment, on Node 24.x with Root Directory
    `apps/web`; its production address is `internpilot-web.vercel.app`;
  - its nine settings are read back, with no forbidden name;
  - the Supabase Site URL and the one redirect URL are that address.

  Two deviations, both handled: `link`'s token file, deleted; and the CLI's Git-branch question, met with
  `--yes --force`.
- **D4, 26 Nov 2026:** prepared as report 50 at the owner's "Yes, prepare D4", for the P4.4 session's review.
  Revision 2, the same day: the pinned CLI refuses a first Preview deployment.
  - D4a: a production build held back from the domain (`deploy --prod --skip-domain`), protected at its own address,
    after a dry run listing every file; its build log, anonymous checks, and the owner's look traced.
  - D4b: the promotion of that same deployment to `internpilot-web.vercel.app`, then anonymous checks, the region,
    the settings page, and a scan of its public assets, removed at once on any finding.

  Each needs its own approval.
- **D4a done, 26 Nov 2026** (report 50, section 15). Approved ("Approve D4a") and run from 09:24 to 10:10. The
  production build, held back from the domain and protected, is Ready; Vercel received 103 files; the functions are
  in `syd1`. The owner looked at every page, and the look is traced. Six deviations, all handled. D4b is next.
- **D4 done, 26 Nov 2026** (report 50, section 16). D4b was approved ("Approve D4b"); the deployment was promoted at
  about 10:15. The web app runs at `https://internpilot-web.vercel.app`, behind its sign-in, with new sign-ups off.
  - Anonymous requests: health 200, `/` to `/login`, signed-in pages to `/login`, `/api/jobs` 401.
  - The settings page shows `SUBMISSION_MODE` `disabled` and no forbidden name.
  - Two scans of the public assets found nothing.

  **Item 2 is done,** and nothing of it stays open:
  - the functions run in `syd1`, as configured; the runtime log's region is the edge's;
  - the 10:23 visit was the owner's ("Yes, that was me").
- **After D4, the clean-up, 26 Nov 2026** (report 50, section 16):
  - D3's sign-in ended (11:49), its token revoked and removed;
  - D1's build copy moved to the Trash;
  - the older sign-in of 22 Nov and the four Preview settings kept, at the owner's decision;
  - the evidence, the fetched files, the pinned CLI and the upload folder kept for the next deploy.

## 5. Item 3: controlled live internship discovery

**What exists:** read-only adapters for the Greenhouse Job Board and Lever Postings public APIs, GET only, behind two
switches (`WORKER_MODE=live_readonly` and `ENABLE_REAL_JOB_FETCH=true`): one alone never reads a real board (report 10,
section 3).
- **The network client:** an allowlist, a guard against redirects to other hosts, a 5 MB cap, bounded retries that
  honour `Retry-After`, one request a second per host; at most 50 Greenhouse detail fetches and 20 Lever pages a scan
  (`agents/src/internpilot/net.py`, `sources/`).
- **Sources are off by default;** the owner enables one on the settings page (`upsert_job_source`).
- **Two paths:** the P2 scan stores jobs for the web app's jobs page, but nothing connects those to scoring yet. The
  daily run reads Greenhouse boards itself, in the same run as screening and CVs (report 06). This plan uses the
  daily run's path; the connection from the jobs table is development, not needed here.
- The last real scan was on 26 Oct; the live check of the EU-hosted boards is still open (report 10).

| Gate | What | Who | Approval |
|---|---|---|---|
| V1 | **The source list:** each board, its public API endpoint, its terms and rate limits; the worker's egress allowlist | me, offline; the owner chooses the boards | a decision |
| V2 | **One supervised, read-only run** on one board, both switches on for that run only; counts and stored records checked | the owner | its own approval |
| V3 | **Widening,** board by board | the owner | each its own |

- **Kept apart:** discovery reads postings; it never grants permission to apply. `SUBMISSION_MODE` stays `disabled`.
- **Never:** LinkedIn, scraping, logins, CAPTCHA or MFA workarounds; only documented public endpoints.
- **Risks:** a provider's rate limit or terms (V1, one board at a time); text in a posting that reads like an
  instruction, which stays data.
- **V1 and V2, 26 Nov 2026:** prepared as report 51 at the owner's "Yes, prepare it", for the P4.4 session's
  review. Nothing approved, nothing run.
  - V1, the source list: Greenhouse only (the daily run has no Lever option); the boards approved on 26 Oct, the
    two EU-hosted boards, or another the owner names. Recommended for V2: `stripe`; the EU check first in V3.
  - V2: one owner-run command, GET only to `boards-api.greenhouse.io`, at most 52 requests, no credentials,
    nothing written to the live database; a new private run folder and a counts-only trace. A trace helper
    outside the product, pinned by its SHA-256; rehearsed offline against a fake API.
- **V1 and V2 reviewed, 26 Nov 2026** (report 51, section 17): correct, and the V2 procedure sound. Three text
  clarifications and one known limitation; the helper, the blocks and the export unchanged. Next: the owner's board
  choice, then V2's own approval.
- **V1 decided and V2 approved, 26 Nov 2026** (report 51, section 18): the owner chose `stripe` ("stripe
  (recommended)", about 13:05) and approved V2 ("Approve V2", about 13:08). The owner runs blocks V2-1 and V2-2 as at
  `07d9c14`; the P4.4 session reads the trace.
- **V2 done, 26 Nov 2026** (report 51, section 19): run by the owner from 12:55:25 for 55.6 s; `COMPLETED`, as expected.
  - 52 GET requests, all 200, to `boards-api.greenhouse.io` only.
  - 772 postings stored in a new private run folder; 50 descriptions read and screened (35 ineligible, 15 waiting
    for the owner's confirmation).
  - No CV, nothing sent, nothing written to the live database.
  - Next, the owner's: V3 (the EU check first, each run with its own approval) or item 4.

## 6. Item 4: relevance scoring and tailored CV generation

**What exists:** the daily run screens, scores and routes each posting (report 06).
- **Requirement checks** answer pass, fail or unknown; an unknown never counts as a pass.
- **The relevance score** has five dimensions weighted 35, 25, 15, 15 and 10, capped at 60 when only the title
  matches. From 80, a CV is prepared automatically; 65 to 79 goes to the owner's review; below 65 is archived; three
  CVs a run at most.
- **CVs use approved registry entries only;** an entry pending review fails the package's checks. No file is ever
  overwritten. Files stay in the private run folder on the Mac; storing them in the database is not built.
- **Weights and themes are provisional,** not calibrated on real postings (report 07). Nothing is written by a model.

| Gate | What | Who | Approval |
|---|---|---|---|
| C1 | **The owner's confirmation** of the screening profile: track weights and thresholds | the owner | a decision |
| C2 | **One supervised daily run** on the postings of V2: screening, scores, CV packages and their checks, all local | the owner | its own approval |
| C3 | **The owner's review** of the packages, in the run folder | the owner | — |

- **Facts:** only approved candidate facts; unknowns stay `needs_review`; no invented employer, date, metric or
  eligibility.
- **Risks:** uncalibrated weights (C1, then C3's review); missing document tools on the Mac (the run holds a CV
  back and makes it later).
- **C1, C2 and C3, 26 Nov 2026:** prepared as report 52 at the owner's "Item 4 (recommended)", for the P4.4 session's
  review. Nothing approved, nothing run.
  - C1: an owner-run view of the profile's settings beside the code's constants (no agent reads the profile);
    confirming writes a new profile version, append-only.
  - C2: on V2's store alone it would make no CV (none shortlisted; the store keeps no description text; the
    document tools are missing). Meaningful with postings the owner picks, descriptions pasted (up to 20, no live
    read), in a new folder seeded from a checked copy of V2's store; CVs need two installs first (the `docx` library,
    LibreOffice), each its own approval.
  - C3: the owner's review in the run folder, decisions in their own words; nothing submitted.
- **C1 to C3 reviewed, 26 Nov 2026** (report 52, section 17): correct. Nothing blocks C1, a screening-only C2 or later
  packages for T1 and T2; one wording made precise, two notes recorded; the helpers, the blocks and the export
  unchanged. Next: the owner's C1, starting with its `show` block.
- **C1 done, 26 Nov 2026** (report 52, section 18): the owner confirmed the settings as shown ("Confirm as shown",
  about 13:30). A new profile version, `2026-11-18.1+c1-20261126`, fingerprint `ff97e87b…5300`; the current file
  unchanged; no change asked for. Next, the owner's choice: CVs (the T1 and T2 install packages first) or screening only.
- **T1 and T2, 26 Nov 2026:** prepared as report 53 at the owner's "CVs: prepare installs", for the P4.4 session's review.
  Nothing downloaded, nothing installed.
  - T1: `docx` 9.8.1 and its 22 dependencies, pinned from the root lock at `bcab860`, by one `npm ci` into
    `build/p52-item4/node_modules` (scripts off, `registry.npmjs.org` only), then a checker.
  - T2: LibreOffice 26.2.7 (recommended), its official SHA-256 checked before installing, with the signature, the Team ID
    and Gatekeeper; after installing, one offline conversion inside a deny-network sandbox.
  - C2 then needs a sandboxed run block and, recommended, a helper revision (v2) with its own review.
- **T1 and T2 reviewed, 26 Nov 2026** (report 53, section 15): correct. T1 ready for the owner's approval; block T2-2 made
  fail-closed (a checksum re-check before mounting, each step only after the one before), the checkers unchanged.
- **T1 approved, 26 Nov 2026** (report 53, section 16): "Approve T1", about 14:12; the owner runs blocks T1-1 to T1-3 as
  at `486d053`. T2 waits for its own approval.
- **T1 done, 26 Nov 2026** (report 53, section 17): PASSED, as expected. `docx` 9.8.1 and 22 packages installed in
  `build/p52-item4/node_modules`; 22 GET requests to `registry.npmjs.org` only, all 200; the builder resolves `docx` 9.8.1;
  the export unchanged; `~/.npm` untouched. Next: T2's own approval.
- **T2 approved, 26 Nov 2026** (report 53, section 18): "Approve T2", about 14:14; the owner runs T2-0 to T2-3 as in
  report 53 (the blocks unchanged since `486d053`).
- **T2, 26 Nov 2026** (report 53, sections 19 and 20): LibreOffice is installed from the official image (checksum,
  signature, Team ID 7P5S3ZLCN7, notarisation all passed). The offline conversion works inside the deny-network sandbox:
  8.2 s, 0 denials, a dedicated profile, nothing new in `~/Library`. Both checks failed on one line only, a wrong expected
  version in report 53 (26.2.7.3 is the official 26.2.7 build), corrected. A deviation: the install ran after the failed
  check. Open: the owner's "T2 done", and an offered re-run of T2-3 for a clean record. Next: the C2 v2 package.
  "0 denials" means none were logged: macOS's log of sandbox denials is best-effort (report 53, section 21, appended).
- **T2 done, 26 Nov 2026** (report 53, section 22): the owner accepted one formal re-run ("Yes, re-run it", about 14:24)
  and ran block T2-3 with the corrected `--expect-version 26.2.7.3` ("Re-check done", about 14:29). Trace
  `t2-check_20261126T062856Z`: `PASSED`. Version, signature, Team ID and Gatekeeper ok; the sandboxed conversion ok in
  3.7 s; the PDF ok; no denial logged; a second dedicated test profile (49 files); nothing new in `~/Library`. T2 is done,
  as expected after the corrected re-check.
- **C2 v2, 26 Nov 2026:** prepared as report 54 for the P4.4 session's review. The daily run with CVs runs inside the
  deny-network sandbox and proves it with two probes. The whole process group is ended on the time limit or Ctrl-C.
  LibreOffice uses a dedicated profile in the run folder, and each CV's check IDs go in the trace. The helper is quoted
  in full and pinned. Rehearsed offline with real rendering: 16 of 16 scenarios, 3 synthetic CVs passing 19 of 19 checks
  each. Next: the owner's postings file (C2-0) and C2's own approval.
- **C2 v2 reviewed, 26 Nov 2026** (report 54, section 17): correct, with nothing blocking. The P4.4 session also tested
  the inner part itself under the pinned profile (both probes denied) and under a permissive one (refused). Its three
  notes are already documented. C2's approval waits only for the owner's postings file (C2-0).
- **C2 v2 review accepted, 26 Nov 2026** (report 54, section 18): the owner accepts the review at `138dfdb` (about
  15:00). The owner is preparing about 12 real postings: 6 high-potential, 3 moderate, 2 borderline and 1 negative
  control, in Singapore, compatible with January to June 2027. The existing tooling is used, with no further feature
  work. C2 runs only once the file is ready and after the owner's separate approval. By code, the negative control
  cannot be shortlisted, and a posting whose stated window is the full January to June goes to "Needs your decision",
  with no CV.
- **C2-0 done, 26 Nov 2026** (report 54, sections 19 and 20). At the owner's instruction (about 16:15: "public job
  research and local preparation of the postings file only"), the P4.4 session researched and wrote
  `private/internpilot2/c2_postings.json` (16:22): 6 real postings, 3 high, 1 moderate, 1 borderline and 1 negative
  control. Official text; validated with the export's loader; identity keys unique; no past-application match. Two
  postings continue V2's Stripe records by requisition ID, which corrects section 18's identity rule (section 20).
  Expected: no CV, since the four Singapore high and moderate postings state January to June windows (G4 unknown). C2
  has not run; the owner's approval of C2 is next.
- **C2 approved, 26 Nov 2026** (report 54, section 21): "Approve C2", about 16:30. It covers one supervised local run on
  the 6 postings, with blocks C2-1 and C2-2 as reviewed (unchanged since `138dfdb`). The owner runs the blocks; the P4.4
  session reads the trace and relays counts, states and CV check IDs.
- **C2 inputs changed, 26 Nov 2026** (report 54, section 22). C2 has not run, and the approval no longer covers the
  inputs.
  - At the owner's request:
    - posting 1 was recorded in the application history (version 2026-11-26.1, 17 confirmed submissions, no date
      invented; the 18 Nov version kept);
    - posting 1 was replaced by the owner's second priority, the first having been probably applied to already. The
      postings file is now `1c0fcb19…`;
    - availability was reviewed: no profile change, no code change required, two optional changes for separate approval.
  - The run's checks give: no CV (four postings held for confirmation, posting 4 archived by the owner's exclusion list,
    the negative control ineligible).
  - This corrects the G4 expectation in the "review accepted" and "C2-0 done" lines above: the daily run checks dates
    with R-PERIOD, not G4, so January-to-June windows pass with C1's whole-month availability.
  - Next: the owner's decision on posting 4, then a fresh approval of C2 on the final inputs.
- **Two owner-confirmed facts and eight postings, 26 Nov 2026** (report 54, section 23). C2 has not run.
  - Recorded as owner-confirmed: a credit-bearing internship, and Microsoft Office proficiency.
  - A new profile version, `…+facts-20261126`, fingerprint `9def8412…`. It adds Office as a verified skill at the owner's
    word "proficient"; C1's version is kept.
  - A new registry version, `2026-11-26.1`, with one note only. No block is approved, since no submitted CV states
    Office.
  - The postings are now 8 (`29d1f19d…`): posting 4 removed (excluded employer), three new ones added, the negative
    control kept.
  - The offline preview: postings 3 and 6 clear, so C2 may make its first CVs; 5 held for confirmation; the negative
    control ineligible.
  - Four gaps proposed for separate approval; no code changed.
  - Block C2-2 amended in two values (the profile name and fingerprint), for the P4.4 session's review, then the
    owner's final approval of C2.
- **C2 approved (final), 26 Nov 2026** (report 54, section 24): "Approve C2", about 17:16 (checked at 17:16:55).
  - It covers one supervised local run on the 8 postings, with block C2-1 and the amended C2-2.
  - The P4.4 session reviewed `b33e244`: correct, nothing blocking.
  - It checked the state before the run: the four input fingerprints, the pins, the export's digest recomputed, and no
    earlier run.
  - The owner runs C2; the P4.4 session reads the trace and relays the facts.
- **C2 done, as expected, 26 Nov 2026** (report 54, section 25). Trace `c2-daily_20261126T091811Z`, from the owner's
  run at 17:18: `COMPLETED` in 12.0 s inside the sandbox.
  - Seen 8: new 6, unchanged 2.
  - **The first 2 real CVs** (postings 3 and 6), both QA passed with 19 of 19 checks. 5 postings are held for
    confirmation, and the negative control is `INELIGIBLE`.
  - Probes denied, tripwire 0, denials logged 0 (gauge 2 of 2), no leftovers, safeguards all 0. 2 messages written,
    none sent. The four inputs and V2's state are unchanged after the run.
  - Every section 13 check holds, and the results match the offline preview.
  - Next: the owner's private review of the CVs and the queue, then C3. Gaps (a) to (d) remain proposals.
- **C2 closed, C3 prepared, 26 Nov 2026** (report 54, section 26; report 55). The owner accepted C2's results and asked
  to close C2 and prepare C3 (before 17:27). C3 has two parts:
  - the owner's private review of the two CVs, on factual accuracy, JD alignment, achievement selection, writing,
    readability and application readiness;
  - five improvement proposals, each for separate approval: the credit-bearing hold (code and profile); Microsoft
    Office in the registry (registry only if a submitted CV states it, otherwise code and registry); the LLM hold from
    a list-marker misread (code); "one or more of" lists as OR groups (code); and an owner-resolution helper for held
    roles (code).
  - The proposed order is 3 and 4, then 1, 2 and 5. Any code change needs a new export, new pins and a review.
  - Nothing changed: no code, weights, profile, registry or evidence.
- **C3 improvements implemented, 26 Nov 2026** (report 55, sections 12 to 31). The owner approved the five
  improvements and a revised CV policy (before 17:35).
  - Seven local code commits, `cd0d072` to `692938d` (the sixth a fix the rehearsal found; the seventh the owner's
    reused / revised / new classification, `cv_action`):
    - CV bands 80, 65 and 50, all with a CV, archive below 50; a cap of 10;
    - the credit-bearing field;
    - owner-confirmed skills evidence and its composer;
    - parser fixes for duties, "needs", "Skills for Success", LLM use and OR groups;
    - owner resolutions with a CLI, and new CV versions only on changed content.
  - Weights unchanged. The worker suite: 1,269 passed, 35 skipped, 0 failed.
  - The P4.4 session's review: correct, with one fix (R-COHORT never resolvable by accepting the gap), made in
    `1ddfc18`.
  - The final frozen export `1ddfc18` (`19f71e78…`, 84 files) and helper v3 (`d67040b4…`, unchanged), rehearsed
    offline.
  - The private updates: profile `…+c3-20261126` (`9ccdabd5…`, credit-bearing confirmed) and registry `2026-11-26.2`
    (the owner-confirmed source; no composed block yet).
  - The preview: postings 1, 5 and 7 new; 6 reused; 3 reused, then revised after the block's approval; 2 and 4 held;
    8 ineligible.
  - The final blocks are in report 55, section 24, NOT APPROVED.
  - A revision of a CV under review is made only on the owner's `redraft_cv` decision (an owner override in the state
    machine, which the web app and migration 007 mirror). Posting 6 is reused; posting 3 is revised after the owner
    approves the composed block (report 55, section 23).
- **C3 accepted; final inputs approved, 26 Nov 2026** (report 55, section 25). Before 19:45, the owner accepted the
  package and the fix `1ddfc18`, with its 1,269 passed and 0 failed.
  - The owner approved the exact Office wording, the 9 composed blocks (each verified to differ from its original by
    that one replacement only), and the narrowed A10 pattern.
  - Registry `2026-11-26.3` was written, with `.2` kept. The resolutions file holds posting 3's redraft decision
    (`res-0001`).
  - The final preview is exactly as expected: new 3 (postings 1, 5 and 7), revised 1 (posting 3, v2), reused 1 (posting
    6), held 2 (postings 2 and 4), ineligible 1 (posting 8). That is 4 CVs, within the 8 left for 26 Nov.
  - The cap is cumulative per day in the run's state. A requirement before live automation: enforce the 10-per-day cap
    in the database, across every path that makes CVs.
  - The applicable blocks are C3-1b and C3-2b, NOT APPROVED to run. The LibreOffice cleanup is deferred. The owner's CV
    content review stays open.
- **C3 run approved; first attempt refused, 26 Nov 2026** (report 55, section 26). The owner said "Approve the run" at
  about 19:49.
  - The attempt at 19:48:50 (trace `c3-daily_20261126T114850Z`) passed every check up to the seed, then was refused
    fail-closed: nothing copied, no run.
  - The cause: a Finder `.DS_Store` file in the C2 run folder's `cv/`, written during the owner's private CV review.
    C2's records are unchanged.
  - The owner's choice: (a) move that file to the Trash and re-run the same blocks (recommended), or (b) first make the
    helper ignore Finder metadata (a code change).
  - A requirement either way: the seed check should tolerate operating-system metadata files while refusing anything
    else.
- **Option (a) chosen; the blocks handed over again, 26 Nov 2026** (report 55, section 26.5). The owner said "Move it
  and re-run"; it was acted on at 19:52.
  - At 19:52:13 the P4.4 session moved the Finder file to the owner's Trash, where it can be recovered. Nothing else in
    the C2 run folder was touched.
  - Its read-only recheck: the seed rules now pass; the inputs, the helper and the sandbox are unchanged; the only C3
    trace is the refused one.
  - Blocks C3-1b and C3-2b were handed to the owner again. C2's `cv/` folder stays closed in Finder until the run ends.
  - A requirement before the next cycle (option (b)): the helper should ignore Finder metadata in the seed folder while
    still refusing anything else. It is a code change, so it needs a new helper SHA-256, a review and new blocks.
  - The owner's review of the two C2 CVs stays open.
- **C3 done, as previewed, 26 Nov 2026** (report 55, section 27). The owner ran C3-1b and C3-2b and reported "C3
  done"; the P4.4 session's `date` read 19:53:46.
  - Trace `c3-daily_20261126T115307Z`: `COMPLETED` in 15.5 s, every check ok. The builder cross-checked the trace.
  - 4 CVs made, exactly as previewed: new 3 (postings 1, 5 and 7), revised 1 (posting 3, v2; v1 kept), reused 1
    (posting 6). All 6 CVs in the folder passed 19 of 19 checks. Postings 2 and 4 stay held; posting 8 is ineligible.
  - 6 CVs made on 26 Nov in all, within the cap of 10. Safeguards all 0; 4 messages written, none sent; both probes
    denied; no process left; the seed folder and the inputs unchanged.
  - Next: the owner's private review of the new CVs, alongside the C2 CVs' review; posting 1's duration before any
    application; the two requirements (the cap in the database before live automation; the Finder-metadata fix before
    the next cycle, which the next run, seeded from this run's folder, also needs).
- **The owner's review of the C3 CVs; an analysis recorded, 26 Nov 2026** (report 55, section 28). The owner verified
  the hashes, the PDF and DOCX text, the page and the QA, and found that the CVs for postings 5, 6 and 7 are identical
  in text: they share one plan.
  - The P4.4 session's analysis (code read and an in-memory simulation; nothing written): A7 requires every achievement
    in every CV; the theme tags are coarse; ties are broken by registry order; all three postings fall in one career
    family.
  - With approved entries only, choices made per posting give 3 distinct CVs.
  - Minimum changes proposed, each for the owner's separate approval: registry metadata (positioning profiles; core or
    optional marks), a deterministic career family in the generator, and a revised A7. The weights, thresholds,
    eligibility rules and facts stay unchanged.
  - The owner's CV content review stays open.
- **Career positioning and the revised A7 implemented locally, 26 Nov 2026** (report 55, section 29). The owner
  approved the minimum career-specific positioning and the core and optional distinction (before 20:21).
  - Seven local commits, `9c889d5` to `db22529`:
    - four career families from a deterministic classifier, and a JD-specific vocabulary of 23 tags read from the
      posting and from each registry entry;
    - summaries, skills blocks and bullets chosen and ordered by family and JD, with tie-breaking by specificity and a
      breadth rule, so the first registry entry is no default;
    - core and optional achievements, with recorded omissions toward about 450 to 500 words;
    - the revised A7, an exact-text owner approval path for summaries and statements (CLI `pending_text`), the A8 fix,
      and a read-only preview for the five-posting comparison (CLI `preview_positioning`).
  - Weights, the minimum score, the daily cap, eligibility and approved facts unchanged; relevance scores pinned by a
    test. The worker suite: 1,342 passed, 35 skipped, 0 failed. The frozen export `db22529` (`6c544e8a…`, 89 files);
    helper v3 unchanged.
  - Nothing ran for real; no CV was regenerated. Next: the P4.4 session's private registry changes, the real
    five-posting comparison, an independent review, then the owner's single package.
- **Positioning calibrated after the P4.4 review, 26 Nov 2026** (report 55, section 30). The review found the code
  sound, but the real preview showed calibration defects (an AI title classified as delivery; broad or off-target
  summaries and skills blocks; relevant achievements left out; Office variants not chosen).
  - Seven generic rules fixed in `91898b5` (partners, process improvement, commercial impact, finance titles, title
    intent, the breadth rule, the Office variant), with synthetic tests; phrasing kept synthetic in `9ea55a5`.
  - Relevance scores, thresholds, eligibility and the A7 rules unchanged. The worker suite: 1,366 passed, 35 skipped, 0
    failed. The frozen export `9ea55a5` (`52c1756f…`, 89 files) supersedes `db22529`.
  - Next: the P4.4 session re-runs the real preview, then the review and the owner's package.
- **C3 closed; Application Mode, 26 Nov 2026** (report 55, section 31). The owner accepted the reviewed CV content
  (before 21:28) and moved the project to Application Mode under a feature freeze.
  - The CVs in use: posting 6 v1, posting 3 v2, and postings 5, 7 and 1 v1. No CV is regenerated without a meaningful
    improvement or a factual correction. The pending drafts and summaries stay pending.
  - The local history was remediated by the P4.4 session: the two calibration commits are one, `cefc258`; the docs
    commit is `9516428`. Nothing sensitive is reachable from the branch.
  - The five postings were confirmed open, and the application package is ready privately. Nothing is submitted.
- **Go-live readiness: the builder's package, 1 Dec 2026** (report 56). Six tasks, each with status, blockers and
  exact steps. Nothing ran on a live system; nothing is installed.
  - (a) Helper v4 ignores Finder metadata in the seed folder: done, rehearsed.
  - (b) The daily CV cap in the database: proposal 010 and the run's database mode, built and tested locally, applied
    nowhere. Applying it needs its own live gate and a decision (report 56, sections 4.4 and 4.5).
  - (c) GitHub synchronization (S6): scans, the pull request text and the push blocks prepared.
  - (d) Controlled live discovery: discovery helper v2 with the profile pinned, and the blocks.
  - (e) Notification testing: the dry-run outbox checked; a real test email is blocked by E1 and E2.
  - (f) Daily automation (A1): scheduler wrapper v1 and the launchd entry, prepared, not installed.
- **After the P4.4 review, 1 Dec 2026** (report 56, section 10). The package is sound. One privacy fix was made:
  two posting texts in the screening tests were replaced with new synthetic wording (`5d53812`, tests only; the
  source and the frozen copy `7f40ab8` are unchanged).
  - The two earlier lines stay in two older commits of the push range. Whether to rewrite those is the owner's
    decision. **S6 waits** for it, and for the P4.4 session's scans of the new head.
  - The full term scan did not print clean as first written. The triage found no private data; the scan tool is
    now revision 2.
  - The owner's direction of 1 Dec: the closed items stay closed; the freeze tasks continue; the aim is qualified
    application volume. Externally researched opportunities go through existing inputs and a separate conditional
    review queue, with no change to scoring, mandatory requirements or eligibility logic.
- **The owner's decision on the two earlier lines, 1 Dec 2026** (report 56, section 11): "Accept them". They stay
  in the history; no rewrite; the fix `5d53812` stands.
  - The P4.4 rescans of `0cc6d79` were clean: the full term scan, and the supplementary scan apart from the two
    old commit lines.
  - The pull request text was read again and corrected: it names the two accepted fragments and says what the
    three scans covered.
  - **The push is not approved yet.** S6 waits for the scans of the new head and for the owner's own approval.

## 7. Item 5: owner review and email notifications

**What exists:** the review pages (queue, role page with the owner's decisions, tracker) compile and need proposal
007, now applied; they have not been opened in a browser against live data. Email templates, idempotency, attempt
tracking and a dry-run sender are tested; **no live sender exists** (`EMAIL_DELIVERY_MODE`: `disabled` or `dry_run`).

| Gate | What | Who | Approval |
|---|---|---|---|
| R1 | **A browser check of each owner decision** on the review pages, locally or on the preview of D4 | the owner | its own approval |
| E1 | **The email provider** | the owner | a decision |
| E2 | **The live sender, with tests:** new code, the one development item of this plan. It sends only to the owner's own address, only messages the run recorded, at most three attempts each, each attempt appended to `notification_attempts` (proposal 007). The CV alert already goes out only after the CV's checks pass | me, on approval | development approval |
| E3 | **The provider's secret** in the secret manager; the provider on the worker's egress allowlist | the owner | its own approval |
| E4 | **One supervised message,** to the owner's own address only | the owner | its own approval |

- **Email only after approval,** only to the owner; never to an employer.
- **Until E4,** notifications stay files from the dry-run sender, and the owner reviews in the web app.

## 8. Item 6: daily automation

**What exists:** the daily run, by hand. The 09:00 Singapore gate is implemented and tested, not enabled (report 06).
- **The kit's schedule** (ADR-004) has `pg_cron` queue the P2 scan at 00:00 UTC for the worker. That is not the 2.0
  daily run, which is not a step of the queue.
- **For the 2.0 daily run,** report 06 asks for a reviewed scheduler entry on a machine that is on at that time, and
  one supervised run first. No such entry exists in the repository.

| Gate | What | Who | Approval |
|---|---|---|---|
| A1 | **The scheduler entry,** prepared for review: the owner's Mac, 09:00 Singapore, the reviewed settings, the caps (`MAX_CV_PACKAGES_PER_RUN`, `MAX_EVALUATIONS_PER_RUN`), a log without personal data | me, offline | none |
| A2 | **Several clean supervised runs** by hand first (C2 and after) | the owner | each its own |
| A3 | **Installing the entry** | the owner | its own approval |
| A4 | **The stop switch,** tried once: unloading the entry, and `ENABLE_REAL_JOB_FETCH=false` | the owner | — |

- **A run that may not have finished** is checked from its records, never repeated blindly.
- **Risks:** a run while the Mac sleeps (the 09:00 gate runs it once per local date when due); a provider's change
  (the run records it; a failed listing closes nothing).

## 9. Out of scope

- Any application submission, employer contact or ATS account; `SUBMISSION_MODE` other than `disabled`.
- LinkedIn, scraping, or any undocumented source.
- Model calls (`MODEL_CALLS_ENABLED`), unless the owner approves them separately.
- New features. The one development item named here, the live email sender (E2), needs its own approval.
- Hosting the worker elsewhere than the owner's Mac (ADR-002's Railway): it needs a least-privilege role first (F3),
  and the queue taught the 2.0 steps.
- Connecting the P2 jobs table to the daily run, and storing CVs in the database: development, not needed here.

## 10. The owner's decisions, in order

1. S2: the identity on the unpushed commits: **decided, keep** ("Keep it", 25 Nov 2026).
2. S3 and S4: **done** (25 Nov 2026): the branch pushed, draft pull request #1, merged as merge commit `8cf8985`,
   every SHA kept. The record commits after `44fc212`: their own scanned push and pull request, a separate decision.
   **S6 prepared** (1 Dec 2026, report 56, section 5): the scans, the pull request text and the push blocks.
   **It waits** for the owner's decision on two earlier test lines and for the scans of the new head (report 56,
   section 10).
   **Decided on 1 Dec** (report 56, section 11): the two lines are accepted in the history, with no rewrite. S6 now
   waits for the scans of the new head and for the owner's own approval of the push.
3. D1 and D2: **done** (26 Nov 2026): the clean install and build (report 47, section 11); new sign-ups off on the
   live project (report 48, section 10); the Site URL and the one redirect URL (report 48, section 11).
4. D3 and D4: the hosting project, then the preview and production. Approach B **decided** (26 Nov 2026,
   report 47 section 3): no Git connection; deploys only by the owner's command. D3 and D4 **done** (26 Nov 2026,
   reports 49 section 15 and 50 section 16): the web app is live at `https://internpilot-web.vercel.app`, behind its
   sign-in.
5. V1 and V2: the first board, then one supervised read-only run. Prepared and reviewed (report 51, section 17).
   **V1 decided: `stripe`; V2 approved and done** (26 Nov 2026, report 51, sections 18 and 19): `COMPLETED`, as
   expected. A further controlled run is **prepared** (report 56, section 6), with the profile pinned.
6. C1 and C2: the screening profile, then one supervised daily run. Prepared and reviewed (report 52, section 17).
   **C1 done** (26 Nov 2026, section 18: confirmed as shown). The owner chose CVs: **T1 done; T2 done** (report 53,
   sections 17 and 22); **C2 v2 prepared, reviewed (correct) and accepted by the owner** (report 54, sections 17
   and 18); **the postings file ready** (C2-0, sections 19 and 20); **C2 approved** (about 16:30, section
   21), then **the inputs changed at the owner's request** (sections 22 and 23): two owner-confirmed facts, a new profile
   version and 8 postings; block C2-2 amended and reviewed; **C2 approved (final)** (about 17:16, section 24); **C2
   done, as expected** (section 25): `COMPLETED`, the first 2 real CVs, both passing 19 of 19 checks. **C2 closed**
   (section 26). **C3:** the owner's private review of the two CVs (open), and five improvement proposals (report 55),
   **approved and implemented locally** (sections 12 to 24), **accepted by the owner, final inputs approved** (section
   25); **the C3 run approved, its first attempt refused by the seed check over a Finder file** (section 26); **option
   (a) chosen: the file moved to the Trash, blocks C3-1b and C3-2b handed over again** (section 26.5); **C3 done, as
   previewed** (section 27): `COMPLETED`, 4 CVs (new 3, revised 1, reused 1), each passing 19 of 19 checks; **the
   owner's independent review: the CVs for postings 5, 6 and 7 are identical in text; an analysis and minimum changes
   proposed** (section 28); **career positioning and the revised A7 approved and implemented locally** (section 29),
   **calibrated after the P4.4 review** (section 30, export `9ea55a5`). **C3 closed** (section 31): the owner accepted
   the reviewed CV content on 26 Nov; Application Mode, under a feature freeze; the application package is ready
   privately. Posting 1's duration stays open before any application. **Helper v4** ignores Finder metadata in the
   seed folder (report 56, section 3); the next supervised run's blocks are prepared.
7. R1: the browser check of the review pages.
8. E1 to E4: the email provider, the sender's development, the secret, one message. The dry-run outbox is checked
   (report 56, section 7); **E1 and E2 block any real test email.**
9. A2 to A4: the supervised runs, then the scheduler entry and its stop switch. A requirement before live
   automation (report 55, section 25.4): enforce the 10-per-day CV cap in the database across every path that makes
   CVs, not only in a run's state file. **Proposal 010 is built and tested locally, applied nowhere** (report 56,
   section 4). **A1 prepared** (report 56, section 8): the scheduler wrapper and the launchd entry, not installed.
10. Separately, at any time: GitHub's default branch, the old branches, `main`, the P0 base commits, the env files'
    modes (644), the backups' retention, and the three GitHub apps' access to all repositories (report 45,
    section 8).

## 11. The P4.4 session's review (25 Nov 2026)

**The verdict** on `ec88e5d` (report 42 and this plan), relayed: "accurate, with three small fixes". They are folded
in.

**What the reviewer verified**, from local references, code and records; nothing fetched, no hosted contact:
- **The branches:** every head in report 42's section 4; GitHub's default branch `p2/job-scout`; `internpilot-v2` at
  `9f35ce5` and GitHub's `main` at `2386047`.
- **The guards:**
  - `config.py`: `SUBMISSION_MODE` disabled by default (line 30); `EMAIL_DELIVERY_MODE` only disabled or dry run; the
    refusal to start (lines 88 to 90); `MODEL_CALLS_ENABLED` and `ENABLE_REAL_JOB_FETCH` false;
  - `env.ts` refuses the worker's secrets and any `SUBMISSION_MODE` but disabled;
  - `net.py` is GET only: HTTPS, the allowlist, the guard against other hosts, at most two redirects to allowlisted
    hosts, 5 MB, `Retry-After`, one second between requests to a host. Greenhouse 50 detail fetches, Lever 20 pages;
    the daily run reads Greenhouse through `pipeline/discovery.py`.
- **The ignore rules:** `agents/.env`, `agents/.env.save` and `apps/web/.env.local` are ignored and untracked, as are
  `private/`, `build/` and `fixtures/private/`; `.env.example` is the only tracked env-like file.
- **Docker:** `.dockerignore` lacks `.env`; the Dockerfile copies only `pyproject.toml` and `src`.

**The three fixes:**
1. **The `zvgc` test host is not the live ref.** The P4.4 session compared it by identity fingerprint only, reading
   neither the approval nor any env file. It computed the tool's own `DbIdentity` fingerprint for 24 candidate refs
   (the string, its first and last 20 characters, and every one-character deletion) and compared each with the
   `approved_identity` of `live-connect_20261125T012231Z.json`. A control reproduced its own recorded fingerprint.
   No candidate matched. Report 42's section 6 and gate S1 say so now.
2. **The identity is in both fields,** author and committer: 100 of 123 commits at `152c063`, 101 of 124 at
   `ec88e5d`. Gate S1 scans both and recomputes the counts at scan time; a rewrite would change both.
3. **What S2 weighs:** the identity is not a noreply address. It is already on GitHub in every branch, so keeping it
   adds no new exposure. A rewrite breaks the SHA citations and the export's name, and would still not remove it
   from GitHub without S5. A noreply identity for future commits is an option for the owner. Gate S2 lists these.

**My own recount,** by hash only, agrees: 100 and 23 at `152c063`, 101 and 23 at `ec88e5d`, none mixed; and 2 of
5, 31 of 31, 7 of 7 and 2 of 2 on the four branches on GitHub.

**Nothing else changed.**

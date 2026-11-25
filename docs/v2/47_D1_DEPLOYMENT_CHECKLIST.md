# 47 · Gate D1: the deployment checklist (offline)

26 Nov 2026 · plan 43, section 4, gate D1 · for the P4.4 session's review.

- **Outcome: the checklist is ready, and nothing in the code blocks D1's build.** Three points come first:
  1. **Sign-ups are still ON on the live project** (read at L3, report 32 section 17). Deploying puts the Supabase
     URL and the publishable key in every visitor's browser. D2 turns sign-ups off before any public address.
  2. **GitHub's layout can deploy the wrong code.** The default branch is `p2/job-scout`. GitHub also has a `main`
     branch holding the original kit upload. **I recommend deploying without connecting GitHub to the hosting
     project** (section 3). That changes plan 43's D3 row, so it is the owner's decision.
  3. **A possible finding:** the browser bundle may carry the three coursework-exercise names that report 10 kept
     on purpose. The D1 scan settles it (section 6).
- **What the owner runs** (section 5):
  - a clean export of exactly `internpilot-v2`'s content;
  - `npm ci`, the only download, with its own approval;
  - type check, lint, tests and a production build with synthetic settings.

  Then I scan the build offline.
- **Preparation only.** I installed, built, fetched and pushed nothing, and contacted no hosted service. Every fact
  below comes from the code at `44fc212`, this Mac and this clone's own git objects.

## 1. The web tier's settings, from the code

Every `process.env` read under `apps/web`, outside tests. Paths in this report are under `apps/web/src`.

| Variable | In the browser? | Needed? | Value in production | Read at |
|---|---|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | **yes:** written into the bundle at build time | yes | the live project's URL | `lib/env.ts:27`; `lib/supabase/client.ts:6` (the browser client); `lib/supabase/proxy.ts:12`; `lib/supabase/server.ts:18` |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | **yes** | yes, at least 10 characters | the live publishable key | the same four places |
| `OWNER_USER_ID` | no | yes, a UUID | the owner's Auth user id | `lib/auth/require-owner.ts:38`, through `getServerEnv()` |
| `APP_BASE_URL` | no | yes, in practice | `https://` and the production address | `lib/auth/require-owner.ts:52`, the same-origin check. With the default `http://localhost:3000`, the two Route Handlers that run it (`POST /api/scans`, `POST /api/profile/cv-upload`) refuse every request on the deployment: it fails closed |
| `SUBMISSION_MODE` | no | set it explicitly | `disabled` | `lib/env.ts:38-41`: any other value makes `getServerEnv()` throw. The settings page shows it (`lib/env.ts:47`) |
| `CRON_SECRET` | no | **no** | leave it unset | only the schema names it. No route reads it, and there is no cron (P7) |
| `NODE_ENV` | — | — | set by Next.js and the host | `lib/env.ts:35` |
| `VERCEL_GIT_COMMIT_SHA` | shown by `/api/health`, which needs no sign-in | — | set by Vercel for Git deployments only | `app/api/health/route.ts:3` |

**Never on the web tier:**
- **`env.ts`'s `FORBIDDEN_ON_WEB`:** `SUPABASE_SECRET_KEY`, `SUPABASE_DATABASE_URL`, `ANTHROPIC_API_KEY`,
  `CLAUDE_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`.
  - In production, `getServerEnv()` throws when any of them is set.
  - The check runs at the first request that calls it, not at start-up, whatever its message says.
- **Every other worker setting in `.env.example`:** `SUPABASE_URL`, `MODEL_CALLS_ENABLED`, `WORKER_MODE`,
  `WORKER_ID`, the `ENABLE_*` switches, the daily limits and caps, `APP_TIMEZONE`, `WORKER_EGRESS_ALLOWLIST`, the
  three `STORAGE_BUCKET_*`, `DAILY_RUN_LOCAL_TIME`, the score thresholds, `MAX_CV_PACKAGES_PER_RUN`,
  `EMAIL_DELIVERY_MODE`, `SOFFICE_BIN`. No web code reads them.

**Public by design: the two `NEXT_PUBLIC_*` values.**
- After D4, the live project's ref (it is in the URL) and the publishable key sit in every visitor's browser. That is
  how a browser Supabase client works, and the publishable key has only the anonymous role's rights.
- The protection is the database's own (row-level security and `require_owner()`, validated in P4.4 and P4.5),
  sign-ups off (D2), and the app's owner check.
- Until now the full ref was kept out of tracked files. After D4 it is public.

**The web tier holds no secret.** Every setting above is either public or an identifier. They still go only into the
host's encrypted store, never into a file in the repository. `.gitignore` already excludes `.env*` (except
`.env.example`), `.next/`, `.vercel/` and `node_modules/`.

**One small gap, not fixed here:** the settings page's list of forbidden names (`app/(app)/settings/page.tsx:7`)
has four of `env.ts`'s five: it lacks `SUPABASE_SERVICE_ROLE_KEY`. Only the page's display is affected; `env.ts`
still refuses the variable. A one-line follow-up, outside D1.

## 2. What the build needs, from the repository

| Item | Fact |
|---|---|
| Lockfile | `package-lock.json` at the root, version 3. npm workspaces: `apps/web` and `packages/*`. 571 packages, every one from `registry.npmjs.org` with a SHA-512 integrity hash; no Git or file sources |
| Install scripts | two packages: `unrs-resolver` 1.12.2, and the optional macOS package `fsevents` 2.3.3, as report 26 found |
| Unchanged since report 26 | the lockfile, every package manifest, the web app and its configuration are identical at `b7a6597` and `44fc212`. There, `npm ci` added 477 packages on this Mac and the web tests passed 102 (12 files) |
| Node | Next.js 16.4.6 needs Node 20.9 or later. The root asks for `>=20`; `apps/web` sets nothing; there is no `.nvmrc`. This Mac: Node 24.15.0, npm 11.12.1, arm64 |
| Next.js configuration | `cacheComponents`, `partialPrefetching` and the Tailwind loader for CSS. No `env` block (which would put server values into the bundle), no browser source maps, no remote images |
| Downloads during the build | none expected: no `next/font`, no remote CSS or images. `NEXT_TELEMETRY_DISABLED=1` turns telemetry off. The CLI may stop once with a notice about the pinned version's security advisory; running it again completes (`06_OPERATIONS` section 2) |
| Hosting files | none: no `vercel.json`, no `.vercelignore`, no workflows. Vercel detects Next.js itself |
| Public folder | none: `apps/web/public` does not exist |
| Workspace packages | `packages/contracts` (a type check only) and `packages/cv-builder` (no scripts). The web app imports neither |
| Last recorded results | lint clean and the build completing: 18 Nov, at P4.1 (`05_REGRESSION_TEST_REPORT`); not run since. Type check and tests: report 26 |

## 3. The hazard, and the approach I recommend

**What GitHub holds,** as this clone last saw it (its last fetch, 26 Oct, plus what S3 and S4 recorded since):

| Branch | Commit | What it is |
|---|---|---|
| `p2/job-scout` | `2e2cfbf` | **the default branch:** P2's old code, original history, which keeps personal data (report 10) |
| `main` | `2386047` | the original kit upload, as a zip file and a folder; 2 commits; not an ancestor of the other branches |
| `p1/foundation-profile` | `93a81ca` | P1, original history |
| `internpilot-v2` | `8cf8985` | the sanitized line, with P4.4 and P4.5 merged (S4) |
| `p44/gate-d-tooling` | `44fc212` | the head of pull request #1, kept; the record commits' later push would go to it |

**What a Vercel project connected to GitHub does:**
- **At import, it builds at once, as production,** from a branch it picks itself. That is the default branch, and I
  could not confirm offline how it treats a branch named `main`.
- **After that, it builds a preview of every pushed branch and every pull request.**

So connecting GitHub as it stands could publish P2's old code. With no build step, the kit upload could be served as
plain files, its zip included. Any later push of an old branch would be built too.

**Recommended: approach B, deploying without connecting GitHub.**
- D3 creates the Vercel project with the Vercel CLI, with no Git connection. Creating it deploys nothing.
- D4 deploys the tree D1 scanned, by command: a preview first, protected by Vercel Authentication, then production.

Why:
- **It closes all three paths at once** (the default branch, `main`, previews of pushed branches), whatever GitHub
  holds.
- **It needs no GitHub change first.** S5 stays the owner's separate decision.
- **It keeps D3 and D4 apart:** nothing is deployed until D4's command.
- **It deploys exactly the content D1 built and scanned.**
- **Every step is a Terminal command with its output in a file,** as the trace rule asks.

Costs:
- **One more install at D3:** the Vercel CLI, at a pinned version, with its own approval.
- **A Vercel login token on the Mac,** until `vercel logout`.
- **`/api/health` shows `build_sha: null`,** since the export carries no Git data. D4 identifies the deployment by
  its own ID and scans what it serves instead.
- **No automatic deploys:** each later release is a deliberate command after its own scan.
- **A change to plan 43's D3 row,** which says "automatic production deploys only from the reviewed branch".

**The alternative: approach A, connecting GitHub, only after S5.**
- **First, S5:** the default branch becomes `internpilot-v2`, and `main` is removed or aligned with it.
- **D2 before D3.**
- **The import with no environment variables.** It still builds once, at once, as production; without settings it
  can reach nothing.
- **Right after the import:**
  - the production branch set to `internpilot-v2`;
  - the Ignored Build Step set to build only that branch;
  - preview protection on;
  - the variables in Production only.
- **D4 checks** that `/api/health` reports the deployed commit and that its tree is the one D1 scanned.

Its weak points: the first build cannot be prevented; a missed setting exposes previews of old branches; and D3
waits for S5.

**Under either approach:**
- **The target named explicitly:** the deployment target or production branch is never left to a default.
- **The variables only in Vercel's encrypted store,** for Production; for Preview only if D4's protected preview
  needs them. None of the worker's settings.
- **Node 24.x,** matching D1's build. D4 checks the version in the build log.
- **The functions' region next to the database:** Sydney (`syd1`), since the live database is in ap-southeast-2. A
  recommendation for D3, if the plan allows it.
- **No custom domain** in the minimal plan: the `vercel.app` address.
- **The freeze:** D4 deploys the tree D1 scanned, `42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f`, the content of
  `8cf8985`. Anything newer, for example after the record commits are merged, needs D1 again.

**Decided, 26 Nov 2026:** the owner chose approach B, in their words "Approach B (no GitHub)". The P4.4 session
relayed it (about 07:10); it answered "Which deployment approach should D3 use?". Plan 43's D3 row now reads
accordingly. D3's package follows.

## 4. D2, before any public address: the owner's dashboard steps

| Step | When | What |
|---|---|---|
| 1 | after D1, before D3 | Authentication, the sign-up setting: new users may not sign up. Anonymous sign-ins stay off |
| 2 | after D3 names the address, before D4 | Authentication, URL configuration: the Site URL becomes `https://` and the production address; the redirect URLs hold only that address. **Never a wildcard such as `https://*.vercel.app/**`:** it would accept every site hosted on Vercel |
| 3 | after each change | the trace: one read of Auth's public settings, as L3 did (report 32, sections 16 and 17), showing sign-ups off. Its command comes with D2's package; the live env file was retired, so the publishable key would be typed at a hidden prompt |

Why it matters:
- **The app signs in with a password only** (`lib/auth/actions.ts`); it offers no sign-up.
- **With the URL and the key public,** anyone could call Supabase's sign-up endpoint directly while sign-ups are on.
  They would get an Auth user, not data: the owner check and row-level security keep them out. They should not get
  even that.
- **The Site URL only matters for links in emails Supabase itself sends,** such as a password reset started from the
  dashboard. The app has no callback route.

## 5. The owner's commands: clean export, install, checks, build

**Where:** a new folder outside the repository, `~/code/internpilot-d1`. Next.js infers its workspace root from the
lockfiles above the app, and warns when it finds more than one. The main checkout and this worktree both have one;
this folder has exactly one, the export's own.

**How, for each block:**
- **One paste per block,** in the owner's own Terminal (zsh).
- **No comments inside the blocks:** zsh does not treat `#` as a comment at its prompt.
- **Every variable is braced,** because zsh reads `$NAME:r…` as a modifier (report 46).
- **The logs** go to `~/code/internpilot-d1/evidence`. They hold synthetic values only, and I read them afterwards.

### Set these first

```bash
D1=~/code/internpilot-d1
SRC=~/code/internpilot-ai/build/p44-gate-d-tooling
TREE=42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f
OUT=${D1}/42dfd45
LOGS=${D1}/evidence
CLEAN=(env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=${HOME} NEXT_TELEMETRY_DISABLED=1)
```

- **`TREE`** is the content of `44fc212`, which pull request #1 merged. The merge's other parent, `9f35ce5`, is an
  ancestor of `44fc212`, so the merge keeps `44fc212`'s tree: `TREE` is also `8cf8985`'s content. After any later
  fetch, `git rev-parse 8cf8985^{tree}` must print the same value.
- **`CLEAN`** runs each tool with only these settings, so nothing from the shell's own environment reaches the
  install, the checks or the build. Node is in `/usr/local/bin` on this Mac.

### Step 0: the clean export (offline; downloads nothing)

```bash
mkdir -p "${D1}" "${LOGS}" && mkdir "${OUT}" && git -C "${SRC}" archive --format=tar "${TREE}" | tar -x -C "${OUT}" && echo "exported"
```

```bash
G="$(mktemp -d)" && git init -q "${G}" && git -C "${OUT}" --git-dir="${G}/.git" --work-tree=. add -A -f . && git -C "${OUT}" --git-dir="${G}/.git" write-tree | tee "${LOGS}/d1-0-tree.log"; rm -rf "${G}"
```

```bash
{ date -u +%FT%TZ; uname -m; "${CLEAN[@]}" node --version; "${CLEAN[@]}" npm --version; ls -A "${OUT}/apps/web" | grep -c '^\.env'; } 2>&1 | tee "${LOGS}/d1-0-versions.log"
```

**Expected:**
- `exported`;
- then exactly `42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f`: the folder holds that tree, byte for byte. The second
  block hashes it in a throwaway repository and touches no real one;
- then the time, `arm64`, `v24.15.0`, `11.12.1` and `0` (no `.env` file in the app's folder).

**Stop if** the folder already exists (the first `mkdir` refuses), the tree differs, or Node or npm is another
version. Send the log; change nothing.

### Step 1: the install (downloads from `registry.npmjs.org`; needs the owner's approval)

```bash
cd "${OUT}" && { "${CLEAN[@]}" npm ci --no-audit --no-fund; echo "npm ci exit $?"; } 2>&1 | tee "${LOGS}/d1-1-npm-ci.log"
```

**Expected:**
- `added 477 packages`;
- npm's one warning that eslint 9.39.5 is no longer supported;
- `npm ci exit 0`.

**What it does:**
- It installs exactly what the lockfile pins, checked against each hash.
- `--no-audit` and `--no-fund` leave out the audit request and the funding messages.
- The two install scripts run, as in report 26. `--ignore-scripts` would skip them, but it is untested here.

**Stop if** the exit is not 0, any line shows `ERR!`, or the count differs. I compare a different count with the
lockfile before anything goes on.

### Step 2: the checks (offline)

```bash
cd "${OUT}" && { "${CLEAN[@]}" npm run typecheck; echo "typecheck exit $?"; "${CLEAN[@]}" npm run lint; echo "lint exit $?"; "${CLEAN[@]}" npm test; echo "test exit $?"; } 2>&1 | tee "${LOGS}/d1-2-checks.log"
```

**Expected:**
- type check, for the web app and `packages/contracts`: exit 0;
- lint: exit 0;
- tests: 12 files, 102 passed, exit 0.

### Step 3: the production build, with synthetic settings (no download expected)

```bash
cd "${OUT}" && { "${CLEAN[@]}" NEXT_PUBLIC_SUPABASE_URL=https://d1-public-url-canary.invalid NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=d1-public-key-canary-0001 OWNER_USER_ID=00000000-0000-4000-8000-00000000d1d1 APP_BASE_URL=https://d1-server-url-canary.invalid SUBMISSION_MODE=disabled npm run build; echo "build exit $?"; } 2>&1 | tee -a "${LOGS}/d1-3-build.log"
```

- **No real value enters the build.** The four values are canaries that the scan looks for:
  - the two public ones must appear in the browser assets, proving the mechanism;
  - the two server-only ones must not appear in anything served.
- **`.invalid` never resolves,** so nothing can reach a real address.

**Expected:**
- the route table, then `build exit 0`;
- no warning about multiple lockfiles;
- no download.

**If the first run stops** with the security-advisory notice: run the same block again. `tee -a` keeps both runs in
the one log.

### Step 4: the hand-over

- **The owner tells the P4.4 session** "D1 build done", or pastes the last lines. The logs stay in
  `~/code/internpilot-d1/evidence`.
- **I then run the bundle scan,** offline. It reads `~/code/internpilot-d1/42dfd45/apps/web` and one fingerprint
  from the live evidence:

  `<the worker's venv python> -I -B d1_bundle_scan.py <s1_scan.py> <worktree> <export of 598de23> "<owner email>" ~/code/internpilot-d1/42dfd45/apps/web`

- **The scanner** is `p47-d1_bundle_scan.py` in the shared notes folder, outside the repository, next to
  `p46-s1_scan.py`.

## 6. The bundle scan: what it checks and what passes

**One set of rules.** The scanner executes `s1_scan.py`'s own definitions from that file, so both scans use the same
rules:
- the 14 credential patterns;
- report 10's terms, derived from the sanitization diff (45 removed, 6 kept);
- the 5 direct identifiers;
- the live-ref fingerprint test.

**What is served:**
- `.next/static`;
- the prerendered documents under `.next/server/app` and `.next/server/pages`;
- a public folder (there is none).

The rest (server code, manifests, the build cache) is scanned too and reported apart: it is not served, but a
credential or the live ref there would still stop D1.

| Check | Where | Passes when |
|---|---|---|
| Credentials | everywhere | none |
| The live ref, by fingerprint: in a Supabase context, and every 20-40 character token | everywhere | none (the build used no real setting) |
| Report 10's terms; the owner's email, its parts, the GitHub handle, the macOS user name | served output | none, but see the possible finding below |
| Local paths: the home folder's path, temporary paths | served output | none (server files hold this Mac's paths, as expected for a local build) |
| The public canaries (URL, key) | browser assets | present: the public values are written into the bundle, as expected |
| The server-only canaries (owner id, base URL) | served output | absent: server settings do not reach the browser |
| Source maps | served output | none |

**The possible finding: the guard constant.**
- **What it is:** `EXCLUDED_EXERCISES` in `lib/profile/review.ts:8` holds the three coursework-exercise names, kept on
  purpose by report 10.
- **How it could reach the browser:** the client form `app/(app)/profile/review/review-form.tsx` imports two other
  functions from the same module. If the build keeps the whole module in the browser chunk, the names are served.
- **The preview:** a scan of the web app's 72 non-test source files at `44fc212` found report 10's terms only
  there: all six kept terms, which are the three names in two spellings. It found no removed term, no direct
  identifier, no credential, no local path and no ref-shaped token anywhere else.

**If the scan finds the names in `.next/static`:**
- **The exposure:** the chunk is served without sign-in, since `/_next/static` is outside the sign-in gate
  (`proxy.ts:9`). Only the profile review page links to it.
- **The rule:** CLAUDE.md rule 6 keeps personal data out of the client bundle.
- **What I would recommend:** a small change before D4, so that the list stays in server code. It is not a feature,
  but it is a code change: its own approval, scan, push and merge, then D1 again on the new tree.
- **Or the owner accepts it,** as report 10 accepted the names in the private repository.

**The scanner's self-test, on synthetic files.** Every plant was found, in the right tier:
- a fake Supabase secret key (masked);
- a home-folder path;
- a fake ref in a Supabase host (fingerprinted, not live);
- the four canaries;
- a source map;
- a copy of the guard module (the six kept terms).

## 7. Rollback, and what D1 does not include

**Rollback:**
- **D1 changes nothing hosted.** Its only traces are the folder `~/code/internpilot-d1` (kept until D4, then deleted
  by the owner) and npm's cache. Nothing to roll back.
- **D2:** the Site URL and the redirect URLs can be set back. Sign-ups stay off.
- **D3 and D4, for their own packages:**
  - a bad production deployment is replaced by the previous one, then deleted, since every deployment keeps its own
    address;
  - removing the project ends everything;
  - deploying changes nothing in the database: no migration, no data. `docs/07_DEPLOY_RUNBOOK.md` likewise rolls
    back the web deployment and leaves the database out of it.
- **If a scan ever finds something in served output after D4:** remove the deployment first, then decide.

**Not in D1, each with its own approval:**
- **D2,** the owner's dashboard steps.
- **D3,** the hosting project: the CLI install and login, the settings and the variables.
- **D4,** the preview and production, against the kit's release gate: "Demo web deployed behind auth; 0 exposed PII
  and `SUBMISSION_MODE=disabled`".
- **Every S5 decision:** the default branch, `main`, the old branches, the record commits' push, the GitHub apps'
  access.
- **The rest:**
  - the worker's hosting, outside the minimal plan;
  - a cron and `CRON_SECRET`;
  - a custom domain;
  - email.
- **From README step 6:** `npm run dev` (interactive) and `npm run worker:test`. The worker test needs the worker's
  virtual environment, which the export lacks, and deploying the web app does not change the worker. Its last whole
  suite: 1170 passed, 35 skipped, on 25 Nov (report 41).

## 8. Checked offline for this report

- **Every statement about the code,** at `44fc212`, tree `42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f`.
- **The lockfile,** read with Python: no install.
- **This Mac's versions:** `node --version`, `npm --version`, `uname -m`.
- **The remote branches,** from this clone's own refs: no fetch.
- **The scanner:** its self-test, and the preview over the source.
- **Step 0,** rehearsed with the set-up block and step 0's three blocks exactly as written, the folder redirected to
  a scratch folder:
  - 515 files exported, as many as the tree holds;
  - the tree check printed `42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f`;
  - the versions printed `arm64`, `v24.15.0`, `11.12.1` and `0`;
  - a second run refused, because the folder existed.
- **Every command block,** parsed with `zsh -n`.
- **Nothing installed, built, fetched or pushed.**

## 9. Next

1. The P4.4 session's review of this report: done, correct as written (section 10).
2. The owner's approval of step 1, the install. Steps 0, 2 and 3 are expected to download nothing, but they are the
   owner's own too.
3. My bundle scan, recorded as a section of this report.
4. Then D2, step 1: sign-ups off, before D3.
5. The owner's choice of approach B or A, before D3's package is prepared.

## 10. The P4.4 session's review (26 Nov 2026)

**The verdict** on `970e400` (S4's record) and `78fa175` (this report), relayed: correct as written, nothing to
change. It agrees with approach B. The choice of B or A stays the owner's, before D3.

**What the reviewer checked,** offline:
- **The settings (section 1).** The `process.env` reads under `apps/web/src`, outside tests:
  - `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, four times each;
  - `NODE_ENV`, `SUBMISSION_MODE` and `VERCEL_GIT_COMMIT_SHA`;
  - three reads by name, `process.env[k]`: `env.ts`'s leak check and the settings page's two lists.

  Also: `APP_BASE_URL` defaults to `localhost` and drives the same-origin check (`require-owner.ts:52`);
  `CRON_SECRET` is only in the schema; the settings page's missing name is display only; `next.config.ts` has no
  `env` block and no browser source maps.
- **The lockfile (section 2):**
  - version 3: 571 packages, all from `registry.npmjs.org` with integrity hashes, plus the 3 workspace links;
  - the install scripts of `fsevents` 2.3.3 and `unrs-resolver` 1.12.2;
  - Next.js 16.4.6 needs Node 20.9.0 or later, and the root `>=20`;
  - on the clean `PATH`, Node v24.15.0 and npm 11.12.1 are in `/usr/local/bin`.
- **The freeze (section 3):** `44fc212`'s tree is `42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f`. A `--no-ff` merge of
  `44fc212` into `9f35ce5` has the same tree, so it is `8cf8985`'s content too.
- **The possible finding (section 6):** `review-form.tsx` is a client component and imports `documentCompatibility`
  and `expectedCorroboration` from the module that defines `EXCLUDED_EXERCISES`. The bundle scan settles whether
  the names reach `.next/static`; the report's handling of it is right.
- **The blocks:** all 7 parse with `zsh -n`, with no unbraced variable before a colon. Step 3 ends with
  `| tee -a "${LOGS}/d1-3-build.log"`.

**Nothing changed** in the steps. Next, the owner decides on step 1 (the install) and, before D3, on approach B or
A. D2's step 1 (sign-ups off) comes after D1, with its own small package.

## 11. D1 run by the owner (26 Nov 2026)

**The approval,** relayed by the P4.4 session after its review: "Yes, run D1", answering "Run D1's clean export,
install and build now?". Its time comes from the run's own logs: the first one is from 00:08:22 SGT.

**The run,** from section 5's blocks in the owner's Terminal, as their logs in `~/code/internpilot-d1/evidence`
show (SGT, 26 Nov):

| Step | Log, time | Result | As expected? |
|---|---|---|---|
| 0, the export and its tree | `d1-0-tree.log`, 00:08:22 | `42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f` | yes |
| 0, the versions | `d1-0-versions.log`, 00:08:27 | `2026-11-25T16:08:26Z`, `arm64`, `v24.15.0`, `11.12.1`, `0` | yes |
| 1, the install | `d1-1-npm-ci.log`, 00:08:49 | `added 477 packages in 12s`; the one eslint 9.39.5 warning; `npm ci exit 0` | yes |
| 2, the checks | `d1-2-checks.log`, 00:09:15 | type check exit 0, for the web app and `packages/contracts`; lint exit 0; tests: 12 files, 102 passed, exit 0 | yes. Also one notice from Vite about a future default (`vitest.config.ts` loaded as CommonJS); not a failure |
| 3, the build | `d1-3-build.log`, 00:09:32 | Next.js 16.4.6 (Turbopack): compiled, TypeScript checked, 21 static pages, the route table, `build exit 0`, in one run | yes: no lockfile warning, no advisory stop, no download line |

- **The routes:** 2 static (`/`, `/_not-found`), 3 partial prerenders (`/history/[id]`, `/jobs/[id]`,
  `/review/[id]`), the rest dynamic, and the proxy.
- **The output:** `.next` holds 108 MB: `static` 21 files (1.0 MB), `server` 585 files (35 MB), `cache` 23 files
  (71 MB). No public folder, no symbolic link.
- **The logs' SHA-256,** first 16 characters: tree `370dbe7cab598f6e`, versions `ff612ed32fbe6b1f`, install
  `7fdce2e585f7e1ed`, checks `9d5f300226d959a8`, build `b51149c6176b64b7`.

**The owner reported** "D1 build done". The P4.4 session read the same logs and found no npm or next process still
running.

### 11.1 My bundle scan (section 6)

Run offline at 00:15:22-00:15:53 SGT (31 s), over the whole `.next` of
`~/code/internpilot-d1/42dfd45/apps/web`. Revision 2 of the scanner, with S1's rules executed from S1's own file.

| Tier | Files | Bytes | What it found |
|---|---|---|---|
| **Served: browser assets** (`.next/static`) | 21 | 1,043,891 | **nothing.** The two public canaries once each; no server canary; no source map |
| **Served: prerendered documents** (under `.next/server/app` and `pages`) | 216 | 596,305 | **nothing.** No canary; no source map |
| Not served: server code and manifests | 403 | 35,412,076 | see below; 171 server source maps |
| Not served: the build cache | 23 | 74,422,414 | one byte sequence shaped like a URL with a password (below) |

**In the served output:** no credential, no live ref, none of report 10's terms, no identifier, no local path, no
source map. **The possible finding does not occur:** the three exercise names never reach the browser.

**In the files that are not served,** every match is explained:

| Match | Count | Where | Judged |
|---|---|---|---|
| The macOS home path and user name | 8 each | `required-server-files.json` and `.js` | the build's own absolute paths, written by Next.js for its server |
| Report 10's kept terms (the guard constant) | 3 each | the server chunks of `lib/profile/review.ts` and `review-form.tsx` | server code, as expected |
| Report 10's removed term #12 (4 letters) | 13 | Next.js's own source, inside server source maps | a common word in the framework's code, not personal data |
| "Quoted password assignment" | 66 | `@supabase/auth-js`'s source (`GoTrueClient.ts` 48, `GoTrueAdminApi.ts` 18), inside server source maps | example values in the library's comments, each a plain lowercase word; not credentials |
| "URL with a password" | 1 | a compressed Turbopack cache file | random bytes in binary data; its "user" part is not even valid text |
| The public canaries | 6 each | server code | Next.js writes public values into server code too, as expected |
| The server canaries | 0 | — | read at run time, never written into the build |

**The live ref:** 2,093 distinct tokens (7, 291, 1,786 and 9 by tier), 21,402 candidates fingerprinted: no match.

### 11.2 The P4.4 session's independent scan of the same `.next`, for comparison

| Check | Its result | Agrees? |
|---|---|---|
| Served | 111 files, 1.2 MB: nothing found | yes. My served tier is broader on purpose: 237 files, because it also counts the route manifests and the partial-prerender segment files under `server/app` |
| Canaries | public: 1 served chunk each, 6 server files; server: absent everywhere | yes |
| Credentials (private keys, `sb_secret`, JWTs, `sk-ant`, secret-name assignments, URLs with passwords) | 0 served, 0 elsewhere | yes for served. Elsewhere, my patterns are wider (S1's quoted password assignment) and include the build cache: the 67 extra matches above are documentation and noise |
| The owner's email, its local part, the GitHub handle | 0 | yes |
| The home path and the user name | 0 served; 8 in 2 server files | yes |
| The exercise names | 0 served; 3 each in server code | yes |
| The live ref | 2,115 tokens, 21,922 candidates, 0 matches | yes (the token rules differ slightly) |

### 11.3 A mistake of mine, corrected before this record

- **What happened:** today's earlier runs gave the scanner git's configured address as "the owner's email". S1 used
  the owner's school address, whose domain is its "school mail domain". So the school address, its local part and its
  domain were not among the identifiers of:
  - the self-test and the preview (section 6);
  - the staged scans of `78fa175` and `8108eaf`;
  - a first run of this scan, stopped before it finished.
- **The correction:**
  - the scanner's revision 2 takes S1's address plus any other, here git's;
  - the self-test was repeated, with both addresses planted: all found;
  - the preview was repeated: the same result, only the six kept terms;
  - today's commits were checked for the school address, its local part and its domain: 0;
  - this scan ran with both addresses.
- **Revision 2's other change:** before each term or identifier pattern, a substring check, which is a necessary
  condition of a match, so it only skips work. It also covers the four non-ASCII letters that Python's
  case-insensitive matching equates with i, s and k; the self-test plants one of them.

### 11.4 Verdict, and a note for D3 and D4

- **D1 passes.** The install, the checks and the build ran as expected, and nothing in the served output breaks a
  rule. The clean install and production build of plan 43's D1 are done.
- **The note for D3/D4,** from the P4.4 session: an uploaded prebuilt `.next` (`vercel deploy --prebuilt`) would
  carry the two files with this Mac's paths, and the 171 server source maps, to Vercel's storage (not served). A remote
  build from the exported source avoids that. D3/D4's package weighs it.
- **Next:** D2's step 1 (sign-ups off), its package being prepared; the owner's choice of approach B or A before D3.

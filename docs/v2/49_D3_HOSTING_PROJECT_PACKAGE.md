# 49 · Gate D3: the hosting project, with no Git connection (the owner's package)

26 Nov 2026 · plan 43, section 4, gate D3; approach B (report 47, section 3) · prepared for the P4.4 session's review ·
nothing run.

- **What D3 does:**
  - installs the Vercel CLI at a pinned version, in a folder of its own;
  - signs in, with the token kept in that folder;
  - creates the project `internpilot-web`, with no Git connection;
  - sets its build settings, region and preview protection;
  - stores the five web settings, each typed at a hidden prompt and checked before it is sent;
  - reads every step back. **Nothing is deployed.**
- **Then D2's step 2:** the Supabase Site URL and the one redirect URL, from the production address that D3 reads back.
- **Recommended for D4:** upload only the web build's 104 files of tree `42dfd45`, from a fresh export, and let Vercel
  build them. No `--prebuilt`.
- **Not checked offline:** the Vercel CLI's exact behaviour, since there was no hosted contact and no install. Every
  step reads its result back, and a stop rule covers any difference (section 9).
- **Found on this Mac:** an older Vercel CLI sign-in, from 22 Nov (section 2). D3 leaves it alone; what to do with it
  is the owner's separate decision.

## 1. In short

| Step | Who and where | What | Contacts |
|---|---|---|---|
| 0 | the owner, Terminal | folders; a fresh export of the web build set; its check | nothing |
| 1 | the owner, Terminal | pick the CLI version, then install it in `~/code/internpilot-d3/cli` | the npm registry |
| 2 | the owner, Terminal and browser | telemetry off; sign in | Vercel |
| 3 | the owner, Terminal | create the project; link the export to it | Vercel |
| 4 | the owner, the Vercel dashboard | the project settings and the production address (section 5) | Vercel |
| 5 | the owner, Terminal | the five web settings, through the checking helper | Vercel |
| 6 | the owner, Terminal | read everything back | Vercel |
| 7 | the owner, the Supabase dashboard | D2's step 2 (section 7) | Supabase |

- **Each step starts only after the one before it gave its expected result.**
- **The logs** go to `~/code/internpilot-d3/evidence`. They hold the Vercel account's name and the project's IDs, but
  no setting's value and no token. They stay outside the repository.

## 2. The CLI (point 1)

- **A pinned version.** I cannot look up versions offline, so step 1a picks one by a rule and writes it to a file:
  the newest stable release published at least 14 days ago. A brand-new release has had no time to be checked.
  Step 1b installs exactly that version, with `--save-exact`, into `~/code/internpilot-d3/cli`.
- **Its own folder, not a global install.** `npm install` there writes the folder's `package.json` and
  `package-lock.json`, so the install can be repeated exactly with `npm ci`. The CLI runs from
  `~/code/internpilot-d3/cli/node_modules/.bin/vercel`, never from the PATH. As in D1, install scripts are allowed;
  `--ignore-scripts` is an option, untested.
- **Run in a clean environment:** every command runs under `env -i`, with only `PATH`, `HOME`, `TERM` and the
  telemetry switch.
- **Telemetry off, twice:**
  - `VERCEL_TELEMETRY_DISABLED=1` on every command;
  - `vercel telemetry disable` once, then `vercel telemetry status` as the read-back.

  The CLI may still look up its own latest version on npm; that carries no project data.
- **The token.** On this Mac the CLI keeps its sign-in in `~/Library/Application Support/com.vercel.cli/auth.json`,
  a file of mode 600. An `auth.json` of 22 Nov is there now, from an earlier use; I listed names only, not contents.
  - **D3 keeps its own sign-in apart:** every command passes `--global-config ~/code/internpilot-d3/global`, so the
    new token lands in that folder. Step 2 lists the default folder before and after, to show it was not touched.
  - **`vercel logout`,** with the same option, ends D3's sign-in. Do it after D4, or keep the sign-in for later
    deploys; either way, deleting `~/code/internpilot-d3` removes it from the Mac.
  - **The older sign-in of 22 Nov** is outside D3. The owner may sign it out, or revoke its token in Vercel's account
    settings, as a separate decision.
- **Never bare `vercel`.** Run without a command, the CLI deploys. Every command here names its command (`project`,
  `link`, `env`, `telemetry`, `login`, `whoami`). None of `deploy`, `--prod`, `promote`, `build` or `pull` is used in D3.

## 3. The project, without Git (point 2)

- **Created by name:** `vercel project add internpilot-web`. Creating it deploys nothing. The name becomes part of a
  public address, so it holds no personal data. If the account already has a project of that name, stop and choose
  another.
- **No Git connection, at any point:**
  - the export holds no `.git`;
  - no command names a repository;
  - the dashboard's Git page stays unconnected.

  The Vercel GitHub app's access to all repositories (report 11) changes nothing here: a connection is made only on
  purpose, per project.
- **Linked locally:** `vercel link --yes --project internpilot-web` in the export writes `.vercel/project.json`, with
  the account and project IDs, which are not secrets. The CLI never uploads `.vercel`. It may add `.vercel` to a new
  `.gitignore` in the export; that one line is harmless.
- **The production address.** It may be `internpilot-web.vercel.app`, or that name with a suffix if it is taken.
  Step 4 reads it in the dashboard, under the project's Domains, and adds `internpilot-web.vercel.app` there if no
  address is shown yet. If Vercel offers another name, use the name it gives. `APP_BASE_URL` and D2's step 2 both
  need this exact address.

## 4. The web settings in Vercel's encrypted store (point 3)

| Name | Production | Preview | The helper's check before sending |
|---|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | yes | yes | exactly `https://<ref>.supabase.co`, and the ref's fingerprint equals live-connect's `approved_identity`, as in report 48 |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | yes | yes | `key_kind()` says publishable. **A secret key is refused:** in this variable it would reach every browser |
| `OWNER_USER_ID` | yes | yes | a lower-case UUID, as the Auth user id is written |
| `APP_BASE_URL` | yes | **no** | exactly `https://<name>.vercel.app`, the address from step 4 |
| `SUBMISSION_MODE` | yes | yes | exactly `disabled` |

**How the values travel:**
- **Typed once, at hidden prompts** (`getpass`). The helper then adds each name to its environments through
  `vercel env add <name> <environment> --yes --force`, with the value on the CLI's standard input. The two options
  were added during the run (section 15): `--yes` answers the CLI's Git-branch question for Preview with its
  default, all Preview branches; `--force` lets a re-run overwrite a name already added, with the same checked value.
- **Never on a command line, in a shell variable, in the history or in a log.** The helper masks the values in
  anything the CLI prints.
- **It refuses on the first check that fails,** before anything is sent. It stops at the first refusal by the CLI.
- **It adds only these five names.** Nothing of `FORBIDDEN_ON_WEB`, nothing of the worker's, and not `CRON_SECRET`.

**Preview gets four of them, for D4's protected preview.** The owner signs in on the preview to look at each page, as
plan 43's D4 asks, and that needs the Supabase settings.
- **`APP_BASE_URL` stays unset there:** previews have changing addresses. The two Route Handlers that check the origin
  then refuse on a preview, which fails closed (report 47, section 1).
- **Only the owner's Vercel account can open a preview,** under Vercel Authentication. The owner's own sign-in comes on
  top of that.

**The read-back:** `vercel env ls` lists names and environments, never values. A small check then confirms that the
five names are there, and none of the names that must never be on the web tier.

## 5. The project settings (point 4)

| Setting | Value | How it is set | How it is read back |
|---|---|---|---|
| Framework | Next.js | dashboard: Settings, Build and Deployment (often detected) | `vercel project inspect`; D4's build log |
| Root Directory | `apps/web` | dashboard, same page | `vercel project inspect`; D4's build log |
| Files outside the Root Directory in the build | included (the default for new projects) | dashboard, same page | D4's install, which needs the root's lockfile and `packages/` |
| Build, install and output commands | left at the defaults | — | D4's build log: `next build`, Next.js 16.4.6, the install's package count |
| Node.js | 24.x | dashboard, same page | `vercel project inspect`; D4's build log |
| Functions' region | Sydney, `syd1`, if the plan allows it | dashboard: Settings, Functions | D4: the `x-vercel-id` response header names the region |
| Deployment Protection | Vercel Authentication, standard protection (the default for new projects) | dashboard: Settings, Deployment Protection | D4: an anonymous request to the preview is refused |
| Git | not connected | dashboard: Settings, Git (no change) | the same page, and `vercel project inspect` |

- **Why Node 24.x is set explicitly:** the root's `engines` asks only `>=20`, and D1 built with Node 24.15.0.
- **The npm workspaces install at the root:** with the Root Directory at `apps/web`, Vercel finds the root's
  lockfile and installs from there. D4 checks this in its log.
- **If `vercel project inspect` is missing** from the pinned version, the dashboard pages are the read-back, guided
  as in D2. D4's checks then prove each setting from what the deployment actually does.

## 6. What D4 will upload (point 5)

| Option | What goes to Vercel | Judged |
|---|---|---|
| **The web build set, built by Vercel (recommended)** | 104 files, 655,766 bytes: the root's `package.json` and `package-lock.json`, `apps/web` and `packages/`, from a fresh export of tree `42dfd45` | the same inputs as D1's build, and nothing else. No docs, worker, database or test fixtures beyond the web app's own tests |
| The whole export | all 515 files of the tree, like the private repository | works, but puts `docs/`, `agents/`, `db/` and the rest into Vercel's storage, for no gain |
| `--prebuilt`, from a local build | the output built on this Mac | rejected: it carries this Mac's paths in `required-server-files` and 171 server source maps (report 47, section 11.4) |

- **The served output stays what D1 scanned.** Vercel builds the same tree's web files with the same lockfile. D4
  scans what is served again, this time with the real public values in it.
- **The CLI's default ignore list skips, among others,** `.git`, `.vercel`, `node_modules`, `.next` and local env
  files. The fresh export holds none of them, so the upload is exactly the export. Step 0's check proves the
  export's content, file by file.

## 7. D2's step 2: the Site URL and the redirect URL (point 6)

After step 4 has the address, and before D4:

1. **Supabase dashboard,** the live project (its ref starts `zvgc`): Authentication, URL Configuration.
2. **Site URL:** `https://` and the production address, in place of `http://localhost:3000`.
3. **Redirect URLs:** add exactly that same URL. **No wildcard.** Leave any existing entry as it is, and paste the
   list for the P4.4 session.
4. **Change nothing else.**

**The trace.** Auth's public settings do not include these two values, so no read like report 48's exists. Instead:
- the owner pastes the two values (public addresses, not secrets);
- a screenshot cropped to the two fields is saved in `private/internpilot2/live_evidence/`.

This is the one step with no read-back.

## 8. The commands, in order

**How to paste:**
- One block at a time, in the owner's own Terminal (zsh).
- No comments in the blocks, and every variable braced (report 46).
- Blocks with Python end at the line `PY`.
- Step 5's helper asks for the five values at hidden prompts.

### Set these first

```bash
D3=~/code/internpilot-d3
SRC=~/code/internpilot-ai/build/p44-gate-d-tooling
TREE=42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f
NAME=internpilot-web
CLI=${D3}/cli
GLOBAL=${D3}/global
UP=${D3}/upload
LOGS=${D3}/evidence
NPM=(env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=${HOME})
VC=(env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=${HOME} TERM=${TERM} VERCEL_TELEMETRY_DISABLED=1 ${CLI}/node_modules/.bin/vercel --global-config ${GLOBAL})
```

### Step 0: the folders and the export (contacts nothing)

```bash
mkdir -p "${D3}" "${LOGS}" && mkdir "${CLI}" "${GLOBAL}" "${UP}" && git -C "${SRC}" archive --format=tar "${TREE}" package.json package-lock.json apps/web packages | tar -x -C "${UP}" && echo "exported"
```

```bash
G="$(mktemp -d)" && git init -q "${G}" && git -C "${UP}" --git-dir="${G}/.git" --work-tree=. add -A -f . && git -C "${UP}" --git-dir="${G}/.git" ls-files -s | awk '{print $1, $2, $4}' | sort > "${G}/up.txt" && git -C "${SRC}" ls-tree -r "${TREE}" -- package.json package-lock.json apps/web packages | awk '{print $1, $3, $4}' | sort > "${G}/tree.txt" && { wc -l < "${G}/up.txt"; cmp "${G}/up.txt" "${G}/tree.txt" && echo "the upload folder is exactly the web build set of the tree"; } 2>&1 | tee "${LOGS}/d3-0-upload.log"; rm -rf "${G}"
```

**Expected:**
- `exported`;
- then `104`;
- then the line saying the upload folder is exactly the web build set.

The first `mkdir` refuses if a folder exists.

### Step 1a: pick the CLI version (reads the npm registry)

```bash
cd "${D3}" && "${NPM[@]}" npm view vercel time --json > "${D3}/vercel-times.json" && ~/code/internpilot-ai/agents/.venv/bin/python -I -B - "${D3}/vercel-times.json" "${D3}/cli-version.txt" <<'PY' | tee "${LOGS}/d3-1a-cli-version.log"
import datetime, json, re, sys
times = json.load(open(sys.argv[1], encoding="utf-8"))
now = datetime.datetime.now(datetime.timezone.utc)
stable = []
for version, stamp in times.items():
    if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        stable.append((tuple(int(x) for x in version.split(".")), version, datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))))
stable.sort()
old = [s for s in stable if (now - s[2]).days >= 14]
if not old:
    sys.exit("STOPPED: no stable version is 14 or more days old")
pick = old[-1]
open(sys.argv[2], "w", encoding="utf-8").write(pick[1] + "\n")
print("newest stable release: " + stable[-1][1] + ", published " + stable[-1][2].date().isoformat())
print("pinned: " + pick[1] + ", published " + pick[2].date().isoformat())
PY
```

**Expected:** two lines, the newest stable release and the pinned one. Paste them; the P4.4 session may look at the
version before step 1b.

### Step 1b: install it (downloads from the npm registry)

```bash
VER="$(cat "${D3}/cli-version.txt")" && cd "${CLI}" && printf '%s\n' '{"name": "internpilot-d3-cli", "private": true}' > package.json && { "${NPM[@]}" npm install --save-exact --no-audit --no-fund "vercel@${VER}"; echo "npm install exit $?"; ls "${CLI}/node_modules/@vercel"; "${VC[@]}" --version; } 2>&1 | tee "${LOGS}/d3-1b-cli-install.log"
```

**Expected:**
- `added … packages` and `npm install exit 0`;
- the `@vercel` folder's listing. If the pinned version has the native launcher, as 66.6.0 does (section 14),
  `vc-native-darwin-arm64` is among them: the binary came from the npm registry with the rest;
- a version line with the pinned version, and no line about downloading anything.

### Step 2: telemetry off, then the sign-in (contacts Vercel)

```bash
cd "${D3}" && { "${VC[@]}" telemetry disable; "${VC[@]}" telemetry status; } 2>&1 | tee "${LOGS}/d3-2a-telemetry.log"
```

```bash
cd "${D3}" && ls -la "${HOME}/Library/Application Support/com.vercel.cli" > "${LOGS}/d3-2b-default-folder-before.log" 2>&1; "${VC[@]}" login
```

The sign-in opens Vercel in the browser, or prints a code to confirm there. The owner completes it in the browser;
nothing is typed into the Terminal.

```bash
cd "${D3}" && { "${VC[@]}" whoami; ls -la "${GLOBAL}"; ls -la "${HOME}/Library/Application Support/com.vercel.cli"; } 2>&1 | tee "${LOGS}/d3-2c-signed-in.log"
```

**Expected:**
- telemetry reported as disabled;
- after the sign-in: the account's name, an `auth.json` in `~/code/internpilot-d3/global`, and the default folder as
  it was before.

### Step 3: the project and the link (contacts Vercel)

```bash
cd "${D3}" && { "${VC[@]}" project add "${NAME}"; echo "project add exit $?"; "${VC[@]}" project ls; } 2>&1 | tee "${LOGS}/d3-3-project.log"
```

```bash
cd "${UP}" && { "${VC[@]}" link --yes --project "${NAME}"; echo "link exit $?"; ls -A "${UP}"; ls -A "${UP}/.vercel"; } 2>&1 | tee "${LOGS}/d3-4-link.log"
```

**Expected:**
- the project added, then listed with no production deployment;
- `link exit 0`;
- the export holding `.vercel` (and perhaps a one-line `.gitignore`) beside `apps`, `package-lock.json`,
  `package.json` and `packages`.

**If `link` asks questions,** answer:
- the owner's own account as the scope;
- yes, link to the existing project;
- `internpilot-web` as its name.

### Step 4: the dashboard (section 5), then its read-back

In Vercel's dashboard, open the project `internpilot-web`:
1. **Settings, Build and Deployment:** Next.js; Root Directory `apps/web`, with files outside it included; Node.js
   24.x. Save.
2. **Settings, Functions:** the region Sydney (`syd1`). Save.
3. **Settings, Deployment Protection:** Vercel Authentication on, standard protection.
4. **Settings, Git:** leave it unconnected.
5. **Settings, Domains:** note the production address. If none is shown, add `internpilot-web.vercel.app`; if Vercel
   gives another name, note that one.

```bash
cd "${UP}" && "${VC[@]}" project inspect "${NAME}" 2>&1 | tee "${LOGS}/d3-5-project-inspect.log"
```

### Step 5: the five web settings, through the helper (contacts Vercel)

```bash
cd "${UP}" && ~/code/internpilot-ai/agents/.venv/bin/python -I -B - "${CLI}/node_modules/.bin/vercel" "${GLOBAL}" "${UP}" <<'PY' 2>&1 | tee "${LOGS}/d3-6-env-add.log"
import getpass, json, re, subprocess, sys
from pathlib import Path
cli, gconf, up = sys.argv[1:4]
root = Path.home() / "code" / "internpilot-ai"
sys.path.insert(0, str(root / "build" / "p44-gate-d-tooling" / "build" / "p45-live-tools" / "598de23" / "agents" / "src"))
from internpilot.api_keys import key_kind
from internpilot.targets import identify
approved = json.loads((root / "private" / "internpilot2" / "live_evidence" / "live-connect_20261125T012231Z.json").read_text(encoding="utf-8"))["approved_identity"]


def live_url(v):
    m = re.fullmatch(r"https://([a-z0-9]{20})\.supabase\.co", v)
    return bool(m) and identify("postgresql://postgres." + m.group(1) + "@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres").fingerprint() == approved


SETTINGS = [
    ("NEXT_PUBLIC_SUPABASE_URL", "the live project's URL, https://<ref>.supabase.co", live_url, ("production", "preview")),
    ("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "the publishable key, sb_publishable_...", lambda v: key_kind(v) == "publishable", ("production", "preview")),
    ("OWNER_USER_ID", "the owner's Auth user id, a lower-case UUID", lambda v: bool(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", v)), ("production", "preview")),
    ("APP_BASE_URL", "the production address, https://<name>.vercel.app", lambda v: bool(re.fullmatch(r"https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.vercel\.app", v)), ("production",)),
    ("SUBMISSION_MODE", "disabled", lambda v: v == "disabled", ("production", "preview")),
]
values = {}
for name, hint, ok, envs in SETTINGS:
    v = getpass.getpass(name + " (" + hint + ", hidden): ").strip()
    if not ok(v):
        sys.exit("REFUSED: " + name + " is not " + hint + "; nothing was added")
    values[name] = v
print("all five values pass their checks; APP_BASE_URL is https://" + values["APP_BASE_URL"][8:])
hidden = [values[n] for n in ("NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "OWNER_USER_ID")]
env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(Path.home()), "VERCEL_TELEMETRY_DISABLED": "1"}
added = 0
for name, hint, ok, envs in SETTINGS:
    for target in envs:
        try:
            r = subprocess.run([cli, "--global-config", gconf, "env", "add", name, target, "--yes", "--force"], input=values[name], text=True, capture_output=True, cwd=up, env=env, timeout=120)
        except subprocess.TimeoutExpired:
            sys.exit("STOPPED: the CLI did not finish adding " + name + " for " + target + " within 120 seconds (it may have asked a question); nothing more was added")
        out = r.stdout + r.stderr
        for h in hidden:
            out = out.replace(h, "<value>")
        print(name + " for " + target + ": exit " + str(r.returncode) + " | " + " ".join(out.split())[-160:])
        if r.returncode:
            sys.exit("STOPPED: the CLI refused " + name + " for " + target + "; nothing more was added")
        added += 1
print("added " + str(added) + " of 9")
PY
```

**Expected:**
- one line confirming that all five values passed, with the production address;
- nine lines, each with `exit 0`;
- `added 9 of 9`.

### Step 6: read the settings back (contacts Vercel)

```bash
cd "${UP}" && "${VC[@]}" env ls 2>&1 | tee "${LOGS}/d3-7-env-ls.log"
```

```bash
~/code/internpilot-ai/agents/.venv/bin/python -I -B - "${LOGS}/d3-7-env-ls.log" <<'PY' | tee "${LOGS}/d3-7-env-check.log"
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
allowed = ["NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "OWNER_USER_ID", "APP_BASE_URL", "SUBMISSION_MODE"]
never = ["SUPABASE_SECRET_KEY", "SUPABASE_DATABASE_URL", "ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "SUPABASE_SERVICE_ROLE_KEY",
         "SUPABASE_URL", "MODEL_CALLS_ENABLED", "WORKER_MODE", "WORKER_ID", "ENABLE_GMAIL_INGESTION", "ENABLE_PRIORITY_REFRESH",
         "ENABLE_REAL_JOB_FETCH", "DAILY_CV_DRAFT_LIMIT", "DAILY_APPLICATION_LIMIT", "MAX_EVALUATIONS_PER_RUN",
         "DAILY_MODEL_COST_CAP_USD", "APP_TIMEZONE", "WORKER_EGRESS_ALLOWLIST", "STORAGE_BUCKET_ORIGINALS",
         "STORAGE_BUCKET_RESUMES", "STORAGE_BUCKET_RECEIPTS", "DAILY_RUN_LOCAL_TIME", "AUTO_TAILOR_MIN_SCORE",
         "REVIEW_MIN_SCORE", "MAX_CV_PACKAGES_PER_RUN", "EMAIL_DELIVERY_MODE", "SOFFICE_BIN", "CRON_SECRET"]
tokens = re.findall(r"[A-Z0-9_]+", text)
count = tokens.count
for n in allowed:
    print(n + ": " + str(count(n)))
bad = [n + " " + str(count(n)) for n in never if count(n)]
print("never-on-the-web names present: " + (", ".join(bad) if bad else "none"))
PY
```

**Expected:**
- a table of names and environments, with every value shown as encrypted;
- then each of the five names at least once;
- `never-on-the-web names present: none`.

### Step 7: D2's step 2

In the Supabase dashboard, as section 7 says. Then paste the two values and save the cropped screenshot.

## 9. Stop rules

| What happens | What to do |
|---|---|
| Step 0: a folder exists, the count is not 104, or the comparison fails | stop; send the log |
| Step 1a: no version is old enough, or the registry cannot be read | stop |
| Step 1b: an install error, or `--version` shows another version | stop; send the log |
| Step 1b, or any later step: the CLI says it is downloading anything (its fallback for a missing native binary), or the native package is missing for a version that has the launcher | stop; send the log |
| Step 2: `telemetry` is not a command of this version | note it and go on; the environment switch stays on every command |
| Step 2: the token does not land in `~/code/internpilot-d3/global`, or the default folder changes | stop; send both listings |
| Any output mentions a deployment, a build or a Git repository | stop at once. D3 deploys nothing; check the project's Deployments page and report |
| Step 3: the name is taken, or `link` fails | stop; choose another name, or send the log |
| Step 4: the plan offers no `syd1`, or the settings differ from section 5 | stop and report before step 5 |
| Step 5: a `REFUSED` line | nothing was added. Check the value, then run the block again |
| Step 5: a `STOPPED` line: the CLI refused, or did not finish within 120 seconds (perhaps waiting on a question it could not ask) | stop. Read back with step 6's `vercel env ls`, and report. What was added stays |
| Step 6: a name missing, or a never-on-the-web name present | stop. Remove a wrong name with `vercel env rm` and report |

## 10. Rollback

- **The settings:** each one comes out with `vercel env rm <name> <environment>`.
- **The project:** `vercel project rm internpilot-web` deletes it. Nothing was ever deployed from it, and nothing in
  the database depends on it.
- **The sign-in:** `vercel logout` with the same `--global-config`. Then delete `~/code/internpilot-d3`.
- **D2's step 2:** the Site URL can be set back to `http://localhost:3000`, and the redirect URL removed.
- **Nothing in the database changes in D3.**

## 11. Not in D3 (point 7), and what D4 will check

**Not in D3:**
- any deployment: no `vercel deploy`, no bare `vercel`, no `--prod`, no `promote`;
- a custom domain, the worker's hosting, a cron;
- the older Vercel sign-in of 22 Nov.

**D4, each part with its own approval:**
- **the protected preview,** from `~/code/internpilot-d3/upload`, built by Vercel. D4 checks:
  - the build log: Node 24, the install from the root's lockfile, `next build`, Next.js 16.4.6;
  - that an anonymous request is refused;
  - the owner's look at each page;
  - a scan of what it serves: the live ref only in the Supabase URL, nothing else of section 6 of report 47;
- **then production,** with its own checks:
  - `/api/health`;
  - the anonymous redirect to `/login`;
  - the owner's sign-in;
  - the settings page showing `SUBMISSION_MODE` `disabled` and no forbidden name;
  - the region in `x-vercel-id`.

## 12. Checked offline for this package

- **The web build set:** 104 files and 655,766 bytes in tree `42dfd45`, all ordinary files.
- **Step 0's blocks,** rehearsed as written with the folders in the scratchpad: `exported`, `104`, and the exact
  comparison. A second run refused, because the folders existed.
- **The Python of steps 1a, 5 and 6,** taken from this report and run with the network blocked: 21 of 21 checks; 22 of
  22 after section 14's changes, with the CLI not finishing a call (it stops with its `STOPPED` line).
  - **Step 1a,** on a synthetic version list with releases, pre-releases and recent versions: it pins the newest
    stable release 14 or more days old, and stops when there is none.
  - **Step 5's helper,** with a stand-in CLI that records its arguments, folder, environment and standard input, and a
    scratch home whose approved identity is a synthetic ref's fingerprint:
    - eight wrong values: each refused, the CLI never called. They include the secret key in the publishable
      variable, another project's URL, an upper-case owner id and an address with a path;
    - valid values: nine calls, the right names and environments in order, and no value in any argument;
    - each value on standard input only; the CLI given only `PATH`, `HOME` and the telemetry switch; the values masked
      in the printed output;
    - the CLI refusing the third call: stopped there.
  - **Step 6's check,** on synthetic listings: the five names counted, a forbidden name reported, and `SUPABASE_URL`
    not counted inside `NEXT_PUBLIC_SUPABASE_URL`.
- **All 14 blocks** parse with `zsh -n`, and none holds `!` or `#`. The rehearsal caught one problem before this
  commit: step 6's first draft used `(?<!…)`, whose `!` zsh could expand at the prompt. It now counts whole tokens.
- **This Mac:** no `~/code/internpilot-d3` yet, and no `vercel` on the PATH. The older CLI folder of 22 Nov: names
  only, listed in section 2.
- **Not checked,** for want of hosted contact: the CLI's commands, prompts and messages in the version step 1 will
  pin; the dashboard's labels; whether the plan offers `syd1`; when Vercel assigns the `vercel.app` address. Each
  has a read-back and a stop rule.

## 13. Next

1. The P4.4 session's review: done, correct as written; its two optional notes taken (section 14).
2. The owner's approval of D3, steps 0 to 6, then step 7 (D2's step 2).
3. The record, from the logs and the read-backs.
4. Then D4's package: the protected preview first, then production.

## 14. The P4.4 session's review (26 Nov 2026)

**The verdict** on `656f264` (D2's record), `891a9c4` (approach B) and `78b2bf5` (this report), relayed: correct as
written. Two optional notes, neither blocking.

**What the reviewer checked,** offline:
- **The blocks:** all 14 parse with `zsh -n`. None has `!`, `#` or an unbraced variable before a colon, and none
  puts `deploy`, `--prod`, `promote`, `build` or `pull` next to `vercel`. The three embedded Python programs compile.
  Step 0's comparison (mode, blob and path from `ls-files -s`, against `ls-tree -r` of the four paths) is exact.
- **The Vercel CLI,** from the copies already in this Mac's npx cache (65.3.1, 60.1.3 and 66.6.0), read without
  running them:
  - 66.6.0 is a launcher (`dist/vc.js`, with no install scripts of its own), plus a native binary delivered as
    platform optional dependencies, `@vercel/vc-native-darwin-arm64` among them;
  - its fallback downloader names only `registry.npmjs.org`;
  - so step 1b's install comes only from the npm registry, with integrity in the folder's lockfile;
  - `global-config` is present in its code.
- **The default CLI folder** (names, modes and dates only): `auth.json` (mode 600) and `config.json` of 22 Nov, and
  telemetry files from 28 Sep on, so telemetry was on in that older use. D3 never touches it.

**The two notes, both taken:**
- **(a) Step 1b reads the native package back:** its block now lists `node_modules/@vercel` before the CLI's first
  run, and expects `vc-native-darwin-arm64` there for a version with the native launcher. A stop rule covers the CLI
  ever starting its fallback download.
- **(b) Step 5's helper catches a CLI that does not finish:** a version that asks a question during `env add` (for
  example, which Git branch a Preview variable is for) gets no terminal and waits out its 120 seconds. The helper now
  stops there with "STOPPED: the CLI did not finish adding … within 120 seconds (it may have asked a question);
  nothing more was added", instead of a traceback. The stop rule then says: read back with `vercel env ls`, and
  report. The traceback would have held no value, since the arguments carry none. The message is simply clearer.

**What changed:**
- **Two blocks only:** step 1b and step 5's helper. The other 12 are byte-identical to `78b2bf5`'s, and all 14 parse.
- **The stop rules:** a new row for (a), and the step 5 row extended for (b).
- **The rehearsal:** 22 of 22, with a new case where the CLI does not finish its third call. It stops with that line,
  with no traceback, no value printed and nothing more added.

Next, the owner decides on D3's steps 0 to 6, then step 7 (D2's step 2).

## 15. D3 run by the owner (26 Nov 2026): stages 1 to 3, and one deviation

**The approval,** relayed by the P4.4 session: "Yes, run D3" (about 07:27). It answered "Run D3 (Vercel tool, project
and settings) now?". The owner runs the steps one at a time with the P4.4 session, using `78b2bf5`'s blocks. Step 5
uses `6ef4a3e`'s helper, once that was reviewed. **No command block of this report changes while D3 runs.**

**So far,** from the logs in `~/code/internpilot-d3/evidence`. The P4.4 session read them, and so did I; the account's
name and IDs are left out here.

| Step | Log, time (SGT) | Result | As expected? |
|---|---|---|---|
| 0 | `d3-0-upload.log`, 07:38 (first run 07:28) | `104`; the upload folder is exactly the web build set | yes. The blocks ran a second time at 07:38: the first `mkdir` refused, as designed, and the check repeated identically |
| 1a | `d3-1a-cli-version.log`, 07:38 | the newest stable release 67.0.0 (25 Nov); pinned **65.14.0** (9 Nov) | yes |
| 1b | `d3-1b-cli-install.log`, 07:38 | `added 1 package`, `npm install exit 0`, `Vercel CLI 65.14.0` | yes. This log is the second run's; the first run's was overwritten. The install's record is the folder's lockfile: 391 entries, all from `registry.npmjs.org` with integrity, install scripts only in `esbuild` and `fsevents` |
| 1b, the P4.4 session's read-back | `d3-1b-native.log`, 07:38 | `node_modules/@vercel` holds `vc-native-darwin-arm64`; then `chmod 700` on `global/` | yes: 65.14.0 has the native launcher, from the registry. The token folder is private (`drwx------`) |
| 2a | `d3-2a-telemetry.log`, 07:38 | "Telemetry status: Disabled", from `disable` and again from `status` | yes |
| 2b, 2c | `d3-2b-…`, `d3-2c-signed-in.log`, 07:39 | signed in to the owner's account; the token in `global/auth.json` (mode 600) | yes. The default folder is unchanged: the same names, sizes and times before and after |
| 3 | `d3-3-project.log`, 07:40 | "`vercel project add` is deprecated. Use `vercel project create`", then the project added, exit 0. Listed with no production URL and Node **26.x** | yes. The command still works, and 26.x is the default for new projects; step 4 sets 24.x |
| 3, link | `d3-4-link.log`, 07:41 | linked, exit 0; **and** "Downloading a fresh `VERCEL_OIDC_TOKEN`" and "Created .env.local file and added it to .gitignore" | **no: the deviation below** |

**The deviation: `link` also wrote a token into the upload folder.**
- **What happened:** besides `.vercel/` (`project.json` with the project's and account's IDs, and a `README.txt`),
  `link` fetched a project OIDC token. It wrote the token to `upload/.env.local`: 1,276 bytes, mode 644, one variable,
  `VERCEL_OIDC_TOKEN`; the value was not read. It also wrote `.gitignore`, with `.vercel` and `.env*` (14 bytes).
  Section 3 expected `.vercel/` and at most a one-line `.gitignore`.
- **The P4.4 session's judgment:** a short-lived token for the project. A remote build does not need it, and the app
  does not use it. The CLI's default ignore list keeps `.env.local` and `.gitignore` out of uploads, and the 104 files
  are otherwise unchanged. It asked the owner to delete `.env.local` and list the folder.
- **Mine:** I agree. It is a credential, however short-lived, in a file anyone on this Mac could read, so deleting it
  is right. Even uploaded, it could not reach the build: Next.js reads env files from the app's folder, `apps/web`,
  not from the upload's root.
- **Now:** at 07:43:32 `.env.local` was gone, deleted by the owner. `.gitignore` remains (14 bytes, harmless).
- **For D4,** from the P4.4 session:
  - check that the deployment's uploaded files are exactly the 104: none of `.env.local`, `.gitignore` or `.vercel`;
  - before deploying, check again that no `.env.local` is there, since `link` or `pull` may write one again.

**Stage 4: the dashboard, then `project inspect`.**
- **The owner's steps,** in their words: "Stage 4 done". Asked for the production address, and whether the Functions
  page shows Sydney and Deployment Protection shows Vercel Authentication on, they answered: "1 The production address
  shown: internpilot-web.vercel.app 2 yes".
- **The read-back,** `d3-5-project-inspect.log` (07:47):
  - Root Directory `apps/web`;
  - Node.js Version **24.x** (the default had been 26.x);
  - Framework Preset Next.js, with the default build, output and install commands.

  Its "Sandbox: Region iad1, Failover Regions None" is the setting of Vercel's Sandbox product, not the functions'
  region.
- **Not in the CLI's output:** the functions' region (`syd1`), the protection, the Git page, and the inclusion of files
  outside the Root Directory. The owner's answer covers the first two. D4 proves each from the deployment: the
  `x-vercel-id` header, an anonymous request to the preview, and the build log.
- **The production address is `internpilot-web.vercel.app`,** with no suffix. `APP_BASE_URL` and D2's step 2 use it.
- **The upload folder** holds `.gitignore`, `.vercel`, `apps`, `package-lock.json`, `package.json` and `packages`.
  There is no `.env.local`.

**Stage 5: the five settings, in four runs, and a second deviation.**

| Run | What happened | Sent to Vercel |
|---|---|---|
| 1 | `REFUSED` at the URL. A 46-character value, most likely the publishable key typed at the URL prompt | nothing |
| 2 | `REFUSED` at the URL: it ended with a `/`. Without it, the value has the right shape and matches the live identity, as the P4.4 session checked offline from lengths and yes/no answers, printing nothing of the value | nothing |
| 3 | all five values passed. The URL for Production: exit 0. The URL for Preview: **exit 1**, on the CLI's question "Leave empty to apply to all Preview branches. ? Git …", then "Error: An unexpected error occurred in env: Error: Cannot stop a span which is already stopped". The helper printed its `STOPPED` line | 1 of 9: the URL for Production |
| 4 | the corrected helper (`--yes --force`): "all five values pass their checks; APP_BASE_URL is https://internpilot-web.vercel.app", nine lines with exit 0, `added 9 of 9` (`d3-6-env-add.log`, 08:12:31) | all 9 |

- **The deviation:**
  - for a single Preview target, 65.14.0's `env add` asks which Git branch, unless given `--yes` or `--git-branch`,
    or run without a terminal in a way it recognises;
  - the helper gives it no terminal, so the question failed, and the CLI exited 1 rather than waiting (section 14's
    timeout catch did not come into it);
  - the cause comes from the CLI's own embedded text, which the P4.4 session read without running it.

  Its options:
  - `--yes` accepts the default choices, here all Preview branches;
  - `--force` overwrites a name already in the same environment;
  - `--value` would put the value on the command line, so it is not used.
- **The fix,** the P4.4 session's: the call gains `"--yes", "--force"`. `--force` makes the re-run safe: it
  overwrote run 3's production URL with the same checked value. Both sessions checked the fix offline against a
  stand-in CLI that asks the branch question and refuses an existing name:
  - mine, 8 of 8: the reviewed helper reproduces the failure, and re-run unchanged it stops at once;
  - the fixed one makes nine calls, all exit 0, each ending with `--yes --force`, values only on standard input and
    masked;
  - the URL check refuses a trailing slash and a 46-character key-shaped value.
- **What the CLI printed,** run 4:
  - "Overrode" for each name: its wording with `--force`;
  - the two `NEXT_PUBLIC_*` names as type Config, with its warning that such a value is exposed to anyone visiting the
    site, as section 1 says;
  - `OWNER_USER_ID`, `APP_BASE_URL` and `SUBMISSION_MODE` as type Secret: "Stored as Secret by default. This value is
    hidden in the dashboard and unavailable to pulls".
- **No value in the log:** the URL, the key and the owner id appear only as `<value>`. The P4.4 session's pattern
  check and mine both count 0 unmasked values.
- **This report's helper block now holds the version that ran.** It changes one line from `6ef4a3e`. The rehearsal,
  updated to expect the new arguments, passes 22 of 22 on it, and all 14 blocks parse.

**Stage 6: the read-back.**
- **`vercel env ls`,** `d3-7-env-ls.log` (08:13:22): nine rows:
  - `SUBMISSION_MODE`: Preview and Production, Secret;
  - `APP_BASE_URL`: Production, Secret;
  - `OWNER_USER_ID`: Preview and Production, Secret;
  - `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` and `NEXT_PUBLIC_SUPABASE_URL`: Preview and Production, Config.

  Every value shows as "Hidden" or as an encrypted blob; none is readable.
- **The check,** `d3-7-env-check.log` (08:13:26): 2, 2, 2, 1 and 2 for the five names, and "never-on-the-web names
  present: none".

**Stage 7: D2's step 2,** in Supabase, under Authentication, URL Configuration. The owner's paste:
- "the Site URL as it now reads: https://internpilot-web.vercel.app";
- "the full list of Redirect URLs. https://internpilot-web.vercel.app".

One exact URL, no wildcard, and no other entry. No screenshot has been reported, so this step's only trace is the
owner's words, as section 7 foresaw. It is recorded in report 48 too.

**D3 is done** (26 Nov 2026, 07:28 to about 08:15):
- the CLI 65.14.0 in its own folder, with its token kept private in `~/code/internpilot-d3/global`;
- the project `internpilot-web`, with no Git connection, no deployment, Node 24.x and Root Directory `apps/web`;
- the production address `internpilot-web.vercel.app`;
- the nine settings, read back with no forbidden name;
- the Supabase URLs set.

**Two deviations, both handled:** `link`'s `.env.local`, deleted; and stage 5's Git-branch question, fixed with
`--yes --force`.

**For D4, carried over:**
- the upload must be exactly the 104 files, with no `.env.local`, `.gitignore` or `.vercel`;
- check for `.env.local` before deploying;
- the build log must show Node 24, the install from the root's lockfile, `next build` and Next.js 16.4.6;
- the region from `x-vercel-id`;
- an anonymous request to the preview must be refused;
- a scan of the served output: the live ref only inside the Supabase URL.

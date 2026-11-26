# 50 · Gate D4: a protected production build, then its promotion (the owner's package)

26 Nov 2026 · plan 43, section 4, gate D4; approach B · prepared for the P4.4 session's review · nothing run.
Revision 2, the same day: section 13.

- **What D4 does:** one deployment, built by Vercel from `~/code/internpilot-d3/upload`, in two stages, each with its
  own approval.
  - **D4a builds it as a production deployment that no public address points to yet** (`deploy --prod
    --skip-domain`). Vercel Authentication protects its own address. Checked by:
    - a dry run that lists every file first;
    - its build log;
    - an anonymous request to its address, which must be refused, and to `internpilot-web.vercel.app`, which must
      still serve nothing;
    - the owner's look at each page, traced through Vercel's request log.
  - **D4b promotes that same deployment to `internpilot-web.vercel.app`** (`promote`), with no new build. Then come
    anonymous checks, the functions' region, the owner's sign-in and settings page, and a scan of every public asset.
    On any finding, the deployment is removed at once.
- **Why not a Preview deployment first:** the pinned CLI refuses one. Its own message: "Can't create a Preview
  deployment. This project has no deployments yet, and a project's first deployment is assigned to Production." A
  production deployment held back from the domain gives the same protected look. It is also built with Production's
  settings, `APP_BASE_URL` included, so nothing needs building again.
- **What Vercel receives: 103 files.** That is the web build set's 104 minus `apps/web/.gitignore`, which the CLI's
  default ignore list skips, as it skips `.vercel`. The dry run lists every file before the upload, and the build log
  counts them after.
- **Read offline from the pinned CLI (65.14.0, without running it):**
  - its default ignore list;
  - `deploy --dry`, with its JSON shape;
  - `--prod`, `--skip-domain`, and the refusal of a first Preview deployment;
  - `inspect <deployment> --logs`;
  - `promote <deployment>`;
  - `logs requests --json`;
  - `remove <deployment ID>`.
- **Preparation only.** I deployed nothing and contacted no hosted service.

## 1. In short

| Step | Who and where | What | Contacts |
|---|---|---|---|
| 0 | the owner, Terminal | the D4 folder; the pre-deploy check (it deletes `link`'s `.gitignore`) | nothing |
| A0 | the owner, Terminal | the dry run, then its check | Vercel, read-only (the linked project's settings) |
| A1 | the owner, Terminal | the production build, held back from the domain | Vercel |
| A2 | the owner, Terminal | its address and ID; its build log and check | Vercel |
| A3 | the owner, Terminal | anonymous requests: its address, and the production domain | Vercel's edge |
| A4 | the owner, browser, then Terminal | the look at each page at its address; the request log as its trace | the deployment; Vercel |
| B1 | the owner, Terminal | the promotion to `internpilot-web.vercel.app`; a read-back | Vercel |
| B2 | the owner, Terminal | anonymous requests to production | production |
| B3 | the owner, browser, then Terminal | the sign-in and the settings page; the request log | production; Vercel |
| B4 | the owner, Terminal; then me | the fetch of production's public assets; my offline scan of them | production |

- **Two approvals:** D4a covers steps 0 and A0 to A4; D4b covers B1 to B4. D4b starts only after D4a's results are
  recorded as expected.
- **Each step starts only after the one before it gave its expected result.**
- **The logs** go to `~/code/internpilot-d4/evidence`. They hold deployment addresses, which carry the account's
  name, but no setting's value. They stay outside the repository.

## 2. What Vercel receives (point 1)

- **The upload folder holds:**
  - the 104 files of the web build set;
  - `.vercel/`, the link;
  - the one-line `.gitignore` that `link` wrote. Step 0 deletes it.
- **The CLI's default ignore list,** read from 65.14.0's code: `.hg`, `.git`, `.gitmodules`, `.svn`, `CVS`, `.cache`,
  `.next`, `.now`, `.vercel`, `.npmignore`, `.dockerignore`, `.gitignore`, `.*.swp`, `.DS_Store`, `.wafpicke-*`,
  `.lock-wscript`, `.env.local`, `.env.*.local`, `.venv`, `.yarn/cache`, `.pnp*`, `npm-debug.log`, `config.gypi`,
  `node_modules`, `__pycache__` and `venv`. A `.vercelignore` would add to it; there is none. A name without a slash
  matches at any depth, so the list skips `.vercel` and, inside the set, `apps/web/.gitignore`.
- **So Vercel should receive 103 files.** Three checks:
  - **Before:** step 0 proves that the folder holds exactly the tree's 104 files (mode, blob and path for each), plus
    `.vercel`, with no env file.
  - **The dry run** (A0), the CLI's own list, made without uploading: `deploy --dry` "Inspect[s] the detected
    framework preset and source files without uploading or creating a deployment. Non-TTY output includes every file
    as JSON", and "--dry never creates anything". Its JSON carries the framework, `basePath`, `fileCount`,
    `totalSize`, `ignoredCount`, `ignored`, and every file's `path` and `size`. The check compares the paths with the
    103 expected and requires Next.js.
  - **After:** the build log's line "Downloading N deployment files" must read 103. That wording is from my
    knowledge of Vercel's build logs; it is the second check, not the only one.
- **Does the dry run contact Vercel?** Read-only. Before listing the files it resolves the linked project from
  Vercel, for its framework and Root Directory settings, as every deploy does. It uploads nothing and creates nothing.

## 3. D4a, the production build held back from the domain (points 1 to 4)

**Why it is not a Preview deployment:**
- 65.14.0 refuses a Preview deployment while the project has none (`refuseFirstDeployment`). The message is quoted at
  the top of this report; its advice is to "retry with --prod".
- Without any target, the first deployment would go to production directly ("This is the project's first deployment,
  so it will go to production"). So the target is always named.

**The deploy:** `vercel deploy --prod --skip-domain`, from the linked folder.
- `--skip-domain` is the CLI's "Disable the automatic promotion (aliasing) of the relevant domains to a new production
  deployment. You can use `vc promote` to complete the domain-assignment process later".
- The deployment is built with Production's settings, but no domain points to it. It answers only at its own address,
  `https://internpilot-web-<hash>-<account>.vercel.app`.
- That address is protected by Vercel Authentication: standard protection covers every deployment's address except
  the production domains. Step A3 checks it.
- No `--prebuilt`, no bare `vercel`, no `--yes`.

**Prompts:** none is expected in a linked folder. "Set up and deploy?", or any question about a project, means the link
is lost: answer no, and stop. `--yes` stays unused because, with the link lost, it would create and deploy a new
project.

**The build log (point 2):** `vercel inspect <deployment> --logs`, then a check. It prints the relevant lines and its
findings:
- the files received (103);
- Node 24;
- the install line: Vercel's default for npm, `npm install`, following the lockfile;
- Next.js 16.4.6;
- compiled;
- the counts of lines with warn and error. Expected: npm's eslint warning, as in D1, and no error.

**The protection (point 3):** two anonymous GETs, following no redirect, showing the status and a few headers only,
never a cookie.
- **The deployment's address:** 401, or a redirect to Vercel's sign-in, without the app's text.
- **`internpilot-web.vercel.app`:** 404, since nothing is assigned to it yet.

**The owner's look (point 4):** at the deployment's address, signed in to Vercel, then to the app with the owner's
password, open in turn:
- the dashboard, activity, jobs and one job;
- history and one entry;
- profile and its review, review, pipeline;
- settings and its sources.

**Touch nothing that writes:** no scan, no upload, no edit, no download. `APP_BASE_URL` names the production domain,
so at this address the two origin-checked routes would refuse anyway. The app's Server Functions would still write to
the live database, so no button is pressed.

**The trace:** `vercel logs requests --environment production --since 1h --limit 1000 --json`, written to a file. It
is filtered down to time, method, path and status for each page, with no IP address, user agent or query, then the
raw file is deleted.
- **If `logs requests` refuses** (65.14.0 says it serves team-owned projects only, and records are kept for a limited
  time), the trace is the owner's word plus a screenshot of the deployment's Logs page in the dashboard.

## 4. D4b, the promotion (point 6)

**`vercel promote <deployment>`:** "Promote an existing Deployment to current". It completes the domain assignment
that `--skip-domain` held back.
- The deployment is the one the owner looked at, already built with Production's settings. Nothing is built again.
- If the CLI asks to confirm the promotion of that deployment, answer yes. Any question about linking or a project:
  answer no, and stop.
- **The read-back:** `inspect`, whose summary must show the alias `internpilot-web.vercel.app`.

**Anonymous requests,** with the same helper:
- `/api/health`: 200, `ok` true, `build_sha` none (there is no Git data), the region `syd1`;
- `/`: 307 to `/login`;
- `/login`: 200, with the app's text and the region `syd1`;
- `/api/jobs`: 401, `UNAUTHENTICATED`;
- a path under `/auth/`: 404.

**The owner's sign-in,** in the browser:
- the settings page shows `SUBMISSION_MODE` `disabled`, the five web names set, and the four forbidden names absent;
- nothing that writes;
- the trace is the request log, filtered the same way, with the same fallback.

**The served-output scan** (section 5).

## 5. The served-output scan (point 5)

| Option | Judged |
|---|---|
| A protection bypass secret | weakens the protection: anyone holding the secret sees the deployment. Not recommended |
| The owner's browser cookie in a script | a session credential on a command line. Not used |
| **Production's public assets, right after the promotion, with removal on any finding (recommended)** | D1 already scanned every file of a build from the same inputs; only the two public values differ. The served output is public from the promotion on, and a finding comes down within minutes. The values expected there, the Supabase URL with the ref and the publishable key, are public by design |

- **The fetch,** by the owner, which contacts production as any visitor does:
  - the public pages: `/login`, a 404 page under `/auth/`, and `/api/health`;
  - every `/_next/static/` file they name, followed through JavaScript and CSS, and any source map named.

  All are saved under `~/code/internpilot-d4/served`, with a manifest.
- **My scan, offline:** scanner revision 3, in its production mode. It uses S1's rules as before, and accepts the
  live ref only inside `https://<ref>.supabase.co`.
- **What passes:**
  - no credential except the publishable key;
  - the live ref only inside the Supabase URL;
  - none of report 10's terms and none of the identifiers;
  - no local path;
  - no source map.
- **Its limit:** assets named only by signed-in pages cannot be reached anonymously. They are served only to someone
  who knows their exact hashed names, and D1 scanned all of them.

## 6. The commands, in order

**How to paste:**
- One block at a time, in the owner's own Terminal (zsh).
- No comments, and every variable braced.
- Blocks with Python end at the line `PY`.

### Set these first

```bash
D3=~/code/internpilot-d3
D4=~/code/internpilot-d4
SRC=~/code/internpilot-ai/build/p44-gate-d-tooling
TREE=42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f
CLI=${D3}/cli
GLOBAL=${D3}/global
UP=${D3}/upload
LOGS=${D4}/evidence
PROD=https://internpilot-web.vercel.app
PYV=~/code/internpilot-ai/agents/.venv/bin/python
VC=(env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=${HOME} TERM=${TERM} VERCEL_TELEMETRY_DISABLED=1 ${CLI}/node_modules/.bin/vercel --global-config ${GLOBAL})
```

### Step 0: the D4 folder and the pre-deploy check (contacts nothing)

```bash
mkdir -p "${D4}" "${LOGS}" && cd "${UP}" && rm -f .gitignore && "${PYV}" -I -B - "${UP}" "${SRC}" "${TREE}" <<'PY' 2>&1 | tee "${LOGS}/d4a-0-predeploy.log"
import fnmatch, os, subprocess, sys
up, src, tree = sys.argv[1:4]
top = sorted(os.listdir(up))
print("top level: " + " ".join(top))
problems = []
if not top == [".vercel", "apps", "package-lock.json", "package.json", "packages"]:
    problems.append("the top level is not exactly .vercel, apps, package-lock.json, package.json, packages")
files = []
for dp, dirs, fns in os.walk(up):
    rel = os.path.relpath(dp, up)
    if rel == ".vercel" or rel.startswith(".vercel" + os.sep):
        continue
    for fn in fns:
        files.append(os.path.normpath(os.path.join(rel, fn)))
files.sort()
env_files = [f for f in files if os.path.basename(f).startswith(".env")]
if env_files:
    problems.append("env files present: " + ", ".join(env_files))
listing = subprocess.run(["git", "-C", src, "ls-tree", "-r", tree, "--", "package.json", "package-lock.json", "apps/web", "packages"], capture_output=True, text=True, check=True).stdout
want = {}
for line in listing.splitlines():
    meta, path = line.split("\t", 1)
    mode, kind, blob = meta.split()
    want[path] = (mode, blob)
blobs = subprocess.run(["git", "hash-object", "--stdin-paths"], input="".join(os.path.join(up, f) + "\n" for f in files), capture_output=True, text=True, check=True).stdout.split()
have = {}
for f, blob in zip(files, blobs):
    have[f] = ("100755" if os.stat(os.path.join(up, f)).st_mode & 0o111 else "100644", blob)
print("files outside .vercel: " + str(len(have)) + "; in the tree's web build set: " + str(len(want)))
if not have == want:
    extra = sorted(set(have) - set(want))
    missing = sorted(set(want) - set(have))
    changed = sorted(f for f in set(have) & set(want) if not have[f] == want[f])
    problems.append("not the tree's web build set: extra " + str(extra[:5]) + ", missing " + str(missing[:5]) + ", changed " + str(changed[:5]))
DEFAULTS = [".hg", ".git", ".gitmodules", ".svn", "CVS", ".cache", ".next", ".now", ".vercel", ".npmignore", ".dockerignore", ".gitignore", ".*.swp", ".DS_Store", ".wafpicke-*", ".lock-wscript", ".env.local", ".env.*.local", ".venv", ".pnp*", "npm-debug.log", "config.gypi", "node_modules", "__pycache__", "venv"]
skipped = sorted(f for f in want if f.startswith(".yarn/cache/") or any(fnmatch.fnmatchcase(seg, pat) for seg in f.split("/") for pat in DEFAULTS))
print("the CLI's default ignore list skips: " + (", ".join(skipped) if skipped else "nothing"))
print("so Vercel should receive: " + str(len(want) - len(skipped)) + " files")
if problems:
    sys.exit("STOPPED: " + "; ".join(problems))
print("the upload folder is the tree's web build set, with no env file: ready to deploy")
PY
```

**Expected:**
- the top level: `.vercel apps package-lock.json package.json packages`;
- 104 files, matching the tree's 104;
- the list skips `apps/web/.gitignore`, so Vercel should receive 103 files;
- `ready to deploy`.

### Step A0: the dry run, then its check (Vercel, read-only; D4a's approval starts here)

```bash
cd "${UP}" && "${VC[@]}" deploy --dry --prod > "${LOGS}/d4a-0-dry.json"; echo "dry run exit $?"
```

```bash
"${PYV}" -I -B - "${LOGS}/d4a-0-dry.json" "${SRC}" "${TREE}" <<'PY' 2>&1 | tee "${LOGS}/d4a-0-dry-check.log"
import fnmatch, json, subprocess, sys
log, src, tree = sys.argv[1:4]
raw = open(log, encoding="utf-8", errors="replace").read()
start = raw.find("{")
try:
    data = json.loads(raw[start:]) if start >= 0 else None
except ValueError:
    data = None
if not isinstance(data, dict):
    sys.exit("STOPPED: the dry run's output is not the expected JSON")
DEFAULTS = [".hg", ".git", ".gitmodules", ".svn", "CVS", ".cache", ".next", ".now", ".vercel", ".npmignore", ".dockerignore", ".gitignore", ".*.swp", ".DS_Store", ".wafpicke-*", ".lock-wscript", ".env.local", ".env.*.local", ".venv", ".pnp*", "npm-debug.log", "config.gypi", "node_modules", "__pycache__", "venv"]
listing = subprocess.run(["git", "-C", src, "ls-tree", "-r", "--name-only", tree, "--", "package.json", "package-lock.json", "apps/web", "packages"], capture_output=True, text=True, check=True).stdout.split("\n")
want = sorted(p for p in listing if p and not (p.startswith(".yarn/cache/") or any(fnmatch.fnmatchcase(seg, pat) for seg in p.split("/") for pat in DEFAULTS)))
got = sorted(str(f.get("path")) for f in (data.get("files") or []) if isinstance(f, dict))
framework = data.get("framework") if isinstance(data.get("framework"), dict) else {}
base = str(data.get("basePath") or "").rstrip("/").split("/")[-2:]
print("framework: " + str(framework.get("name")) + " (" + str(framework.get("slug")) + "); base: .../" + "/".join(base))
print("files listed: " + str(len(got)) + "; fileCount " + str(data.get("fileCount")) + "; totalSize " + str(data.get("totalSize")) + " bytes; expected " + str(len(want)) + " files")
ignored = data.get("ignored") or []
print("ignored (" + str(data.get("ignoredCount")) + "): " + ", ".join(str(x) for x in ignored[:12]))
problems = []
if not got == want:
    extra = sorted(set(got) - set(want))
    missing = sorted(set(want) - set(got))
    problems.append("the file list differs: extra " + str(extra[:8]) + ", missing " + str(missing[:8]))
if not data.get("fileCount") == len(want):
    problems.append("fileCount is " + str(data.get("fileCount")))
if not str(framework.get("slug")) == "nextjs":
    problems.append("the framework is not Next.js")
if problems:
    sys.exit("STOPPED: " + "; ".join(problems))
print("the dry run lists exactly the expected files, for Next.js: ready to deploy")
PY
```

**Expected:**
- `dry run exit 0`, with no question;
- then `framework: Next.js (nextjs)`, 103 files listed, `apps/web/.gitignore` and `.vercel` among the ignored;
- `ready to deploy`.

Its standard output is a file, so the CLI writes JSON; its messages still reach the Terminal.

### Step A1: the production build, held back from the domain (contacts Vercel)

```bash
cd "${UP}" && { "${VC[@]}" deploy --prod --skip-domain; echo "deploy exit $?"; } 2>&1 | tee "${LOGS}/d4a-1-deploy.log"
```

**Expected:**
- the upload, then the build's log;
- the deployment's address, and no domain assigned;
- `deploy exit 0`;
- no question.

### Step A2: its address and ID, its build log, and the check (contacts Vercel)

```bash
DEP="$(grep -oE 'https://internpilot-[a-z0-9]+-[a-z0-9-]+\.vercel\.app' "${LOGS}/d4a-1-deploy.log" | tail -1)" && test -n "${DEP}" && echo "deployment address: ${DEP}" && ls -A "${UP}" && cd "${UP}" && "${VC[@]}" inspect "${DEP}" 2>&1 | tee "${LOGS}/d4a-2-inspect.log"
```

This is the corrected line that ran (deviation 1 in section 15). It also stops if no address is found.

```bash
cd "${UP}" && "${VC[@]}" inspect "${DEP}" --logs > "${LOGS}/d4a-2-build.log" 2>&1; "${PYV}" -I -B - "${LOGS}/d4a-2-build.log" <<'PY' | tee "${LOGS}/d4a-2-build-check.log"
import re, sys
lines = open(sys.argv[1], encoding="utf-8", errors="replace").read().splitlines()
keys = re.compile(r"deployment files|node\.js|node version|running .install|added [0-9]+ packages|npm warn|next\.js|compiled|build completed|lockfile|engines|warn|error|downloading|running build in|deploying outputs", re.I)
shown = [l.strip() for l in lines if keys.search(l)]
for l in shown[:90]:
    print("  " + l[:170])
text = "\n".join(lines)
files = re.findall(r"Downloading ([0-9]+) deployment files", text)
print("files Vercel received: " + (files[-1] if files else "not stated") + " (expected 103)")
print("Node.js 24: " + ("yes" if re.search(r"node\.js[^\n]{0,40}24|node[^\n]{0,20}v24\.", text, re.I) else "not stated"))
print("install line: " + next((l.strip()[:120] for l in lines if re.search(r"running .install", l, re.I)), "not stated"))
print("Next.js 16.4.6: " + ("yes" if "Next.js 16.4.6" in text else "no"))
print("compiled: " + ("yes" if re.search(r"compiled successfully", text, re.I) else "no"))
print("lines with warn: " + str(sum(1 for l in lines if re.search(r"warn", l, re.I))) + "; with error: " + str(sum(1 for l in lines if re.search(r"error", l, re.I))))
PY
```

**Expected:**
- the address; the folder still without an env file;
- the summary, with its ID `dpl_…`, the production target, the status Ready, and no alias;
- then the build log's findings: 103 files, Node 24, `npm install`, Next.js 16.4.6, compiled, the eslint warning, and
  no error line.

### Step A3: anonymous requests to its address and to the production domain (contacts Vercel's edge)

```bash
"${PYV}" -I -B - "deployment-anonymous=${DEP}/" "domain-before-promotion=${PROD}/api/health" <<'PY' | tee "${LOGS}/d4a-3-protection.log"
import json, sys, urllib.error, urllib.parse, urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)
for pair in sys.argv[1:]:
    label, url = pair.split("=", 1)
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "internpilot-d4-check"})
    try:
        response = opener.open(request, timeout=20)
        status, headers, body = response.status, response.headers, response.read(400000)
    except urllib.error.HTTPError as e:
        status, headers, body = e.code, e.headers, e.read(400000)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(label + ": no answer (" + type(e).__name__ + ")")
        continue
    location = headers.get("location") or ""
    if location:
        parts = urllib.parse.urlsplit(location)
        location = (parts.scheme + "://" + parts.netloc if parts.netloc else "") + parts.path
    vid = headers.get("x-vercel-id") or ""
    regions = vid.split("::")[:-1] if "::" in vid else []
    text = body.decode("utf-8", "replace")
    extra = ""
    if "json" in (headers.get("content-type") or ""):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            extra = " | json keys " + ",".join(sorted(data))
            if "ok" in data:
                extra += " ok=" + str(data.get("ok")) + " build_sha=" + str(data.get("build_sha"))
            if isinstance(data.get("error"), dict):
                extra += " error.code=" + str(data["error"].get("code"))
    print(label + ": HTTP " + str(status) + (" -> " + location if location else "") + " | regions " + ("/".join(regions) if regions else "-") + " | server " + str(headers.get("server")) + " | type " + str(headers.get("content-type")) + " | bytes " + str(len(body)) + " | app text " + ("yes" if "InternPilot" in text else "no") + extra)
PY
```

**Expected:**
- `deployment-anonymous`: `HTTP 401`, or a redirect to Vercel's sign-in, with `app text no`;
- `domain-before-promotion`: `HTTP 404`, with `app text no`.

### Step A4: the owner's look, then its trace (contacts the deployment, then Vercel)

**In the browser,** open the deployment's address and sign in, first to Vercel, then to the app. Open the pages listed
in section 3, one after the other. **Touch nothing that writes.** Then:

```bash
D3=~/code/internpilot-d3
D4=~/code/internpilot-d4
SRC=~/code/internpilot-ai/build/p44-gate-d-tooling
TREE=42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f
CLI=${D3}/cli
GLOBAL=${D3}/global
UP=${D3}/upload
LOGS=${D4}/evidence
PROD=https://internpilot-web.vercel.app
PYV=~/code/internpilot-ai/agents/.venv/bin/python
VC=(env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=${HOME} TERM=${TERM} VERCEL_TELEMETRY_DISABLED=1 ${CLI}/node_modules/.bin/vercel --global-config ${GLOBAL})
DEP="$(grep -oE 'https://internpilot-[a-z0-9]+-[a-z0-9-]+\.vercel\.app' "${LOGS}/d4a-1-deploy.log" | tail -1)" && test -n "${DEP}" && echo "deployment address found"
cd "${UP}" && "${VC[@]}" logs requests --environment production --since 1h --limit 1000 --json > "${D4}/requests-a3.jsonl" 2> "${LOGS}/d4a-4-requests-errors-3.log"; "${PYV}" -I -B - "${D4}/requests-a3.jsonl" "${DEP}" <<'PY' | tee "${LOGS}/d4a-4-pages-3.log"; rm -f "${D4}/requests-a3.jsonl"
import collections, json, sys
from urllib.parse import urlsplit
dep_host = urlsplit(sys.argv[2]).hostname if len(sys.argv) > 2 and sys.argv[2] else ""
rows, outer, inner, returned, notes = [], set(), set(), [], []
skipped = collections.Counter()
def where(host):
    if not host:
        return "no-host"
    if dep_host and host == dep_host:
        return "this-deployment"
    if host == "internpilot-web.vercel.app":
        return "production-domain"
    return "other-host"
def take(rec):
    if not isinstance(rec, dict):
        return
    inner.update(rec)
    raw = str(rec.get("requestPath") or rec.get("path") or rec.get("request_path") or rec.get("url") or "")
    path = (urlsplit(raw).path if raw.startswith("http") else raw).split("?", 1)[0]
    if not path:
        skipped["no path"] += 1
        return
    if path.startswith("/_next/") or path == "/favicon.ico":
        skipped["assets"] += 1
        return
    when = str(rec.get("timestamp") or rec.get("time") or rec.get("date") or "")[:19]
    method = str(rec.get("requestMethod") or rec.get("method") or "")
    status = str(rec.get("httpStatus") or rec.get("statusCode") or rec.get("status") or rec.get("responseStatusCode") or "")
    rows.append((when, method, path, status, where(str(rec.get("requestHostname") or ""))))
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        record = json.loads(line)
    except ValueError:
        notes.append("unreadable line skipped")
        continue
    if not isinstance(record, dict):
        continue
    outer.update(record)
    kind = record.get("type")
    if kind == "summary" or "recordsReturned" in record:
        returned.append(record.get("recordsReturned"))
        page = record.get("pagination") if isinstance(record.get("pagination"), dict) else {}
        notes.append("summary: hasMore " + json.dumps(page.get("hasMore")) + "; next page offered: " + ("yes" if page.get("next") else "no") + "; outputIncomplete " + json.dumps(record.get("outputIncomplete", False)))
        notes.append("window searched: " + json.dumps(record.get("timeRange"))[:300])
        notes.append("excluded intervals: " + json.dumps(record.get("excludedIntervals"))[:600])
        continue
    if kind == "warning":
        notes.append("warning: " + str(record.get("reason")) + " " + json.dumps(record.get("data"))[:300])
        continue
    if record.get("status") == "error":
        notes.append("error: " + str(record.get("reason")) + ": " + str(record.get("message"))[:300])
        continue
    data = record.get("data")
    if isinstance(data, list):
        for item in data:
            take(item)
    elif isinstance(data, dict):
        found = next((data[k] for k in ("requests", "records", "items", "rows") if isinstance(data.get(k), list)), None)
        if found is not None:
            for item in found:
                take(item)
        else:
            take(data)
    else:
        take(record)
print("deployment host known: " + ("yes" if dep_host else "no"))
for row in sorted(rows):
    print(" ".join(row))
counts = collections.Counter((host, path, status) for _, _, path, status, host in rows)
print("pages and statuses: " + (", ".join(h + " " + p + " " + s + " x" + str(n) for (h, p, s), n in sorted(counts.items())) or "none"))
print("page records shown: " + str(len(rows)) + "; skipped: " + (", ".join(k + " " + str(v) for k, v in sorted(skipped.items())) or "none") + "; recordsReturned reported: " + (", ".join(str(x) for x in returned) or "none"))
for note in notes:
    print(note)
if not rows:
    print("no page record recognised; outer field names: " + ", ".join(sorted(outer)) + "; inner field names: " + (", ".join(sorted(inner)) or "none"))
PY
```

This is run 4's block, which traced the look (section 15). Run 5 called the same parser from a file, for the Review page.

**Expected:** a line for each page opened, each with status 200 (`/` with 307), and nothing else. If the command
refuses, use the fallback in section 3.

### Step B1: the promotion, then its read-back (contacts Vercel; D4b's approval starts here)

```bash
cd "${UP}" && "${VC[@]}" promote "${DEP}"
```

```bash
cd "${UP}" && "${VC[@]}" inspect "${DEP}" 2>&1 | tee "${LOGS}/d4b-1-inspect.log"
```

**Expected:**
- the promotion completed;
- the summary now listing the alias `internpilot-web.vercel.app`.

### Step B2: anonymous requests to production (contacts production)

```bash
"${PYV}" -I -B - "health=${PROD}/api/health" "root=${PROD}/" "login=${PROD}/login" "jobs-api=${PROD}/api/jobs" "not-found=${PROD}/auth/d4-check" <<'PY' | tee "${LOGS}/d4b-2-anonymous.log"
import json, sys, urllib.error, urllib.parse, urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)
for pair in sys.argv[1:]:
    label, url = pair.split("=", 1)
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "internpilot-d4-check"})
    try:
        response = opener.open(request, timeout=20)
        status, headers, body = response.status, response.headers, response.read(400000)
    except urllib.error.HTTPError as e:
        status, headers, body = e.code, e.headers, e.read(400000)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(label + ": no answer (" + type(e).__name__ + ")")
        continue
    location = headers.get("location") or ""
    if location:
        parts = urllib.parse.urlsplit(location)
        location = (parts.scheme + "://" + parts.netloc if parts.netloc else "") + parts.path
    vid = headers.get("x-vercel-id") or ""
    regions = vid.split("::")[:-1] if "::" in vid else []
    text = body.decode("utf-8", "replace")
    extra = ""
    if "json" in (headers.get("content-type") or ""):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            extra = " | json keys " + ",".join(sorted(data))
            if "ok" in data:
                extra += " ok=" + str(data.get("ok")) + " build_sha=" + str(data.get("build_sha"))
            if isinstance(data.get("error"), dict):
                extra += " error.code=" + str(data["error"].get("code"))
    print(label + ": HTTP " + str(status) + (" -> " + location if location else "") + " | regions " + ("/".join(regions) if regions else "-") + " | server " + str(headers.get("server")) + " | type " + str(headers.get("content-type")) + " | bytes " + str(len(body)) + " | app text " + ("yes" if "InternPilot" in text else "no") + extra)
PY
```

**Expected:**
- `health`: 200, `ok=True build_sha=None`, regions including `syd1`;
- `root`: 307 to `/login`;
- `login`: 200, `app text yes`, regions including `syd1`;
- `jobs-api`: 401, `error.code=UNAUTHENTICATED`;
- `not-found`: 404.

### Step B3: the owner's sign-in and the settings page, then the trace (contacts production, then Vercel)

**In the browser,** open `https://internpilot-web.vercel.app`, sign in, and open the dashboard and the settings page.
The settings page must show:
- `SUBMISSION_MODE` `disabled`;
- the five web names as set;
- the four forbidden names as absent.

Touch nothing that writes. Then:

```bash
D3=~/code/internpilot-d3
D4=~/code/internpilot-d4
SRC=~/code/internpilot-ai/build/p44-gate-d-tooling
TREE=42dfd45adb5b96c36cfa3b61e4f1d0cb676f230f
CLI=${D3}/cli
GLOBAL=${D3}/global
UP=${D3}/upload
LOGS=${D4}/evidence
PROD=https://internpilot-web.vercel.app
PYV=~/code/internpilot-ai/agents/.venv/bin/python
VC=(env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=${HOME} TERM=${TERM} VERCEL_TELEMETRY_DISABLED=1 ${CLI}/node_modules/.bin/vercel --global-config ${GLOBAL})
DEP="$(grep -oE 'https://internpilot-[a-z0-9]+-[a-z0-9-]+\.vercel\.app' "${LOGS}/d4a-1-deploy.log" | tail -1)" && test -n "${DEP}" && echo "deployment address found"
cd "${UP}" && "${VC[@]}" logs requests --environment production --since 1h --limit 1000 --json > "${D4}/requests-b2.jsonl" 2> "${LOGS}/d4b-3-requests-errors-2.log"; "${PYV}" -I -B - "${D4}/requests-b2.jsonl" "${DEP}" <<'PY' | tee "${LOGS}/d4b-3-pages-2.log"; rm -f "${D4}/requests-b2.jsonl"
import collections, json, sys
from urllib.parse import urlsplit
dep_host = urlsplit(sys.argv[2]).hostname if len(sys.argv) > 2 and sys.argv[2] else ""
rows, outer, inner, returned, notes = [], set(), set(), [], []
skipped = collections.Counter()
def where(host):
    if not host:
        return "no-host"
    if dep_host and host == dep_host:
        return "this-deployment"
    if host == "internpilot-web.vercel.app":
        return "production-domain"
    return "other-host"
def take(rec):
    if not isinstance(rec, dict):
        return
    inner.update(rec)
    raw = str(rec.get("requestPath") or rec.get("path") or rec.get("request_path") or rec.get("url") or "")
    path = (urlsplit(raw).path if raw.startswith("http") else raw).split("?", 1)[0]
    if not path:
        skipped["no path"] += 1
        return
    if path.startswith("/_next/") or path == "/favicon.ico":
        skipped["assets"] += 1
        return
    when = str(rec.get("timestamp") or rec.get("time") or rec.get("date") or "")[:19]
    method = str(rec.get("requestMethod") or rec.get("method") or "")
    status = str(rec.get("httpStatus") or rec.get("statusCode") or rec.get("status") or rec.get("responseStatusCode") or "")
    rows.append((when, method, path, status, where(str(rec.get("requestHostname") or ""))))
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        record = json.loads(line)
    except ValueError:
        notes.append("unreadable line skipped")
        continue
    if not isinstance(record, dict):
        continue
    outer.update(record)
    kind = record.get("type")
    if kind == "summary" or "recordsReturned" in record:
        returned.append(record.get("recordsReturned"))
        page = record.get("pagination") if isinstance(record.get("pagination"), dict) else {}
        notes.append("summary: hasMore " + json.dumps(page.get("hasMore")) + "; next page offered: " + ("yes" if page.get("next") else "no") + "; outputIncomplete " + json.dumps(record.get("outputIncomplete", False)))
        notes.append("window searched: " + json.dumps(record.get("timeRange"))[:300])
        notes.append("excluded intervals: " + json.dumps(record.get("excludedIntervals"))[:600])
        continue
    if kind == "warning":
        notes.append("warning: " + str(record.get("reason")) + " " + json.dumps(record.get("data"))[:300])
        continue
    if record.get("status") == "error":
        notes.append("error: " + str(record.get("reason")) + ": " + str(record.get("message"))[:300])
        continue
    data = record.get("data")
    if isinstance(data, list):
        for item in data:
            take(item)
    elif isinstance(data, dict):
        found = next((data[k] for k in ("requests", "records", "items", "rows") if isinstance(data.get(k), list)), None)
        if found is not None:
            for item in found:
                take(item)
        else:
            take(data)
    else:
        take(record)
print("deployment host known: " + ("yes" if dep_host else "no"))
for row in sorted(rows):
    print(" ".join(row))
counts = collections.Counter((host, path, status) for _, _, path, status, host in rows)
print("pages and statuses: " + (", ".join(h + " " + p + " " + s + " x" + str(n) for (h, p, s), n in sorted(counts.items())) or "none"))
print("page records shown: " + str(len(rows)) + "; skipped: " + (", ".join(k + " " + str(v) for k, v in sorted(skipped.items())) or "none") + "; recordsReturned reported: " + (", ".join(str(x) for x in returned) or "none"))
for note in notes:
    print(note)
if not rows:
    print("no page record recognised; outer field names: " + ", ".join(sorted(outer)) + "; inner field names: " + (", ".join(sorted(inner)) or "none"))
PY
```

The run called the same parser from a file in the P4.4 session's scratchpad. It is shown inline here, byte for byte (section 16).

### Step B4: the fetch of production's public assets (contacts production, as any visitor)

```bash
"${PYV}" -I -B - "${PROD}" "${D4}/served" <<'PY' | tee "${LOGS}/d4b-4-fetch.log"
import hashlib, json, os, re, sys, urllib.error, urllib.parse, urllib.request
base, out = sys.argv[1].rstrip("/"), sys.argv[2]
parts = urllib.parse.urlsplit(base)
if not ((parts.scheme == "https" and parts.netloc.endswith(".vercel.app")) or (parts.scheme == "http" and parts.hostname == "127.0.0.1")):
    sys.exit("REFUSED: only an https vercel.app address, or 127.0.0.1 for a rehearsal")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)
PAGES = {"/login": "server/app/login.html", "/auth/d4-scan": "server/app/auth-d4-scan.html", "/api/health": "server/app/api-health.json"}
REF = re.compile(r"(?:/_next/)?(static/[A-Za-z0-9_-]+/[A-Za-z0-9_./~%+-]+?\.(?:js|css|woff2?|ttf|otf|png|svg|ico|jpg|jpeg|webp|gif|json|txt|map))")
MAPS = re.compile(r"sourceMappingURL=([A-Za-z0-9_./~%+-]+\.map)")
manifest, queue, seen = [], [], set()


def fetch(path):
    request = urllib.request.Request(base + path, headers={"User-Agent": "internpilot-d4-scan"})
    try:
        response = opener.open(request, timeout=30)
        return response.status, response.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def save(rel, body):
    target = os.path.join(out, ".next", rel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as f:
        f.write(body)


def follow(path, body):
    text = body.decode("utf-8", "replace")
    found = ["/_next/" + m.group(1) for m in REF.finditer(text)]
    found += [urllib.parse.urljoin(path, m.group(1)) for m in MAPS.finditer(text)]
    for asset in found:
        if asset.startswith("/_next/") and asset not in seen:
            seen.add(asset)
            queue.append(asset)


for path, rel in PAGES.items():
    status, body = fetch(path)
    save(rel, body)
    manifest.append({"url": path, "status": status, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    follow(path, body)
while queue and len(manifest) < 400:
    asset = queue.pop(0)
    status, body = fetch(asset)
    manifest.append({"url": asset, "status": status, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    if status == 200:
        save(asset[len("/_next/"):], body)
        follow(asset, body)
with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=1)
statuses = {}
for m in manifest:
    statuses[m["status"]] = statuses.get(m["status"], 0) + 1
print("pages: " + ", ".join(m["url"] + " " + str(m["status"]) for m in manifest[:3]))
print("assets fetched: " + str(len(manifest) - 3) + "; statuses " + str(dict(sorted(statuses.items()))) + "; source maps answered 200: " + str(sum(1 for m in manifest if m["url"].endswith(".map") and m["status"] == 200)))
print("saved under " + os.path.join(out, ".next") + ", with manifest.json")
PY
```

**Expected:**
- the three pages with 200, 404 and 200;
- the assets, all answered 200;
- `source maps answered 200: 0`.

Then I scan `~/code/internpilot-d4/served` offline, and report.

## 7. Stop rules

| What happens | What to do |
|---|---|
| Step 0 is not `ready to deploy` | stop; send the log. Do not deploy |
| A0: the dry run asks anything, exits other than 0, or its check is not `ready to deploy` | stop; send the logs. Nothing was uploaded |
| A1: any question | answer no; stop. The link is lost, or the CLI behaves otherwise |
| A1: an exit other than 0, or a domain assigned | stop; send the log. Remove the deployment (section 8) if one exists |
| A2: not 103 files, not Node 24, not Next.js 16.4.6, or an error line | stop. Nothing is public yet; remove the deployment (section 8) |
| A3: the deployment's address answers 200 with the app's text | it is not protected: remove it (section 8), and report |
| A3: the production domain answers anything but 404 | stop: the domain was assigned. Go on only as D4b, with its checks at once |
| A4: a page fails | stop; keep the trace; report. Nothing is public yet |
| A4 or B3: `logs requests` refuses | the fallback in section 3: the owner's word plus a screenshot of the deployment's Logs page |
| B1: a question about linking or a project | answer no; stop |
| B2: `health` not 200, `root` not 307 to `/login`, or `jobs-api` not 401 | remove the deployment (section 8), and report |
| B2: the region is not `syd1` | stop and report. A settings fix and a new deploy are their own decision |
| B3: the settings page shows anything but `disabled`, or a forbidden name present | remove the deployment at once, and report |
| B4, or my scan: any finding in the served output | remove the deployment at once, then report |

## 8. Rollback (point 7)

The removal needs its own approval. A deployment is removed by its ID, never by the project's name, which would remove
every deployment. The ID comes from step A2's log. The CLI asks for confirmation; answer yes. The output goes straight
to the Terminal, so the question can be answered.

```bash
DPL="$(grep -oE 'dpl_[A-Za-z0-9]+' "${LOGS}/d4a-2-inspect.log" | head -1)" && echo "to remove: ${DPL}" && cd "${UP}" && "${VC[@]}" remove "${DPL}"
```

- **Before the promotion,** removing it means nothing was ever public.
- **After the promotion,** `internpilot-web.vercel.app` then serves no deployment, and `/api/health` shows 404.
- **The state before D4,** which the removal restores:
  - D3's project and its settings, with no deployment;
  - the Supabase URLs as D2 left them;
  - the database untouched. Deploying never changes it.

## 9. After D4 (point 8): the owner's options

- **End D3's sign-in:** `"${VC[@]}" logout`. A later deploy signs in again.
- **Delete the working folders:** `~/code/internpilot-d1` (D1's build), `~/code/internpilot-d3` (the CLI, its
  sign-in, the upload) and `~/code/internpilot-d4` (D4's logs and fetched files, once recorded). A later deploy then
  starts again from a fresh export and install.
- **The older sign-in of 22 Nov:** sign it out by running the same CLI without `--global-config`, so that it acts on
  the default folder:

  `env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=${HOME} TERM=${TERM} ${CLI}/node_modules/.bin/vercel logout`

  Or revoke its token in Vercel's account settings.
- **The four Preview settings from D3** are unused by this plan. They can stay; nothing previews. Or they can be removed
  with `vercel env rm <name> preview`.

## 10. Not in D4

- a custom domain;
- the worker's hosting;
- a cron;
- email;
- any change to the app's code or settings;
- S5's decisions.

## 11. Checked offline for this package

- **The pinned CLI,** read without running it:
  - its default ignore list;
  - `deploy --dry`: its description, that "--dry never creates anything", the JSON it prints when its output is not a
    terminal (`printDeploymentDryRun`), and its read-only lookup of the linked project;
  - `deploy`'s first-deployment rule: a Preview target refused while the project has no deployment, and a deploy with
    no target sent to production;
  - `--prod`, `--skip-domain` (it sets `autoAssignCustomDomains` to false) and `--yes`;
  - `inspect <deployment> --logs`;
  - `promote <deployment>`;
  - `logs requests` (with `--query`, `--json`, `--limit` and `--since`; by default 100 records over 30 minutes);
  - `remove`, by deployment ID.
- **The six helpers,** run from the files these blocks are generated from:
  - **the dry-run check,** 6 of 6: exactly the expected files for Next.js pass; text before the JSON is tolerated; an
    extra `.env.local`, a missing file, another framework, or output that is not JSON stops it;
  - **the other five,** 17 of 17, with a local server on `127.0.0.1` standing in for Vercel:
    - the pre-deploy check, clean and with an `.env.local` or a changed file;
    - the build-log check;
    - the HTTP helper, with no cookie printed;
    - the requests filter, which prints field names only when they are unknown;
    - the fetch, which refuses any address that is not `vercel.app`.
- **Scanner revision 3:**
  - in D1's mode it gives revision 2's output for D1's build, line for line;
  - in production mode, the live ref inside the URL and the publishable key are expected, and a bare ref elsewhere is
    reported.
- **Every block** parses with `zsh -n`, and none holds `!` or `#`. Each Python block is byte-identical to its tested
  helper.
- **Not checked,** for want of hosted contact:
  - the deploy's and promotion's exact messages;
  - the build log's wording;
  - the `logs requests` field names;
  - how Vercel answers an anonymous request to a protected deployment address.

  Each has its expected result and a stop rule.

## 12. Next

1. The P4.4 session's review of revision 2: done, correct (section 14).
2. The owner's approval of D4a (steps 0 and A0 to A4), then the record of its results: done (section 15).
3. The owner's approval of D4b (steps B1 to B4), my scan of the fetched files, and the record: done (section 16).
   With that, plan 43's item 2, the web app's deployment, is done.

## 13. Revision 2 (26 Nov 2026): the review, and a redesign of D4a and D4b

**The P4.4 session's review of `4533260`:** correct, with an addition and a fallback.
- **What it checked offline:**
  - all 16 blocks parse, with no `!`, `#` or unbraced variable before a colon;
  - the 9 Python programs compile;
  - the CLI calls, and the absence of `--prebuilt`, `--yes` on deploy and bare `vercel`;
  - the options against 65.14.0's embedded specifications;
  - `logs requests` serves team-owned projects only, and the project's account is a team account.

  It agreed with the scan of production's public assets over a bypass secret.
- **The addition:** `deploy --dry` before each upload, with a check of its JSON file list against the 103 expected
  paths and Next.js, and a stop on anything else.
- **The fallback:** if `logs requests` refuses, the owner's word plus a screenshot of the deployment's Logs page.

**Both taken:** step A0 and its check; the fallback in section 3 and the stop rules.

**And a redesign, found while adding the dry run.** The deploy code that `--dry` sits in refuses a Preview deployment
while the project has none. So revision 1's step A1, `deploy --environment preview`, would have stopped with "Can't
create a Preview deployment".
- **D4a** is now a production build held back from the domain (`--prod --skip-domain`), protected at its own address.
  The owner looks there.
- **D4b** is the promotion of that same deployment (`promote`), not a second build.

This keeps revision 1's intent: a protected look before anything is public, and production built with Production's
settings. One build replaces two. Revision 1's steps B0 and B1 (a second pre-deploy check and `deploy --prod`) are
gone, since the promotion uploads nothing.

**For the reviewer, what changed:**
- sections 1 to 4, 6 (steps A0 to B4), 7 and 8;
- the header, and sections 9 and 11;
- one new helper, the dry-run check.

The five earlier helpers are unchanged.

## 14. The P4.4 session's review of revision 2 (26 Nov 2026)

**The verdict** on `63dcebe`, relayed: correct; the redesign is sound, and better than revision 1. Nothing else to
change.

**What the reviewer checked,** offline:
- **The claims, against 65.14.0's embedded code** (strings of the installed native binary, read without running it):
  - `refuseFirstDeployment` builds exactly the refusal quoted at the top of this report, so revision 1's A1 would
    indeed have failed;
  - the descriptions of `--skip-domain`, of `promote` (with its deployment, timeout and yes) and of `deploy --dry`
    ("Non-TTY output includes every file as JSON").
- **The blocks:** all 15 parse with `zsh -n`. None has `!`, `#` or an unbraced variable before a colon, and the 8
  embedded Python programs compile. The CLI calls are:
  - `deploy --dry --prod`, to a file (A0);
  - `deploy --prod --skip-domain` (A1);
  - `inspect` (A2 and B1);
  - `logs requests` (A4 and B3);
  - `promote` (B1);
  - `remove`, by `dpl_` ID (section 8).
- **A0's check:** it parses the JSON and computes the expected list from the tree's four paths minus the default
  ignore list, with `.yarn/cache` handled. It requires an exact match of the list, an equal `fileCount` and the
  framework slug `nextjs`, and stops otherwise.
- **The stop rules:**
  - A3's address answering 200 with the app's text means its removal;
  - the domain answering anything but 404 means going on only as D4b, with its checks at once. The reviewer judges
    that acceptable, since the app is behind sign-in and sign-ups are off;
  - the fallback for `logs requests`.

**Nothing changed** in the steps. Next, the owner decides on D4a (steps 0 and A0 to A4).

## 15. D4a run by the owner (26 Nov 2026)

**The approval,** relayed by the P4.4 session: "Approve D4a" (about 09:30). It answered "Approve D4a: build it,
protected and not yet public?", asked after the review of revision 2.
- The owner ran this report's blocks as at `fcd5e5d`, step by step with the P4.4 session. Two of them ran in corrected
  forms (below).
- **No command block of this report changes until D4 is over.** The corrections follow then.

**D4a is done, as expected,** from the logs in `~/code/internpilot-d4/evidence`. The P4.4 session read them, and so
did I. Addresses, IDs and the account's name are left out here.

| Step | Log, time (SGT) | Result | As expected? |
|---|---|---|---|
| 0 | `d4a-0-predeploy.log`, 09:24 | the top level exact; 104 files equal to the tree; `apps/web/.gitignore` skipped, so 103 expected; ready | yes |
| A0 | `d4a-0-dry.json` and its check, 09:25 | Next.js (`nextjs`); 103 files listed, `fileCount` 103, `totalSize` 655,286 bytes; ignored: `.vercel` and `apps/web/.gitignore` | yes |
| A1 | `d4a-1-deploy.log`, 09:26 | the build log streamed, with "Downloading 103 deployment files" and "Build Completed … [38s]". A production deployment at `internpilot-<hash>-<team>.vercel.app`, "Ready in 51s", and "Deployment Protection is on for this project (Vercel Authentication)"; exit 0. The production domain is nowhere in the log | yes |
| A2, first run | 09:26 to 09:29 | failed harmlessly: the address pattern found nothing (deviation 1) | no |
| A2, re-run | `d4a-2-inspect.log`, `d4a-2-build.log` and its check, 09:29 | target production, Ready, functions in `syd1`; 103 files received; Next.js 16.4.6; compiled; 7 warn lines, 0 error lines | yes, with two "not stated" lines (deviation 6) |
| A3 | `d4a-3-protection.log`, 09:30:38 | the deployment: HTTP 302 to Vercel's sign-in, no app text. The domain: HTTP 404, no app text | yes |
| A4 | five traces, 09:31 to 10:10 | the owner's look, 09:47 to 09:54 and at 10:06: every listed page opened, all 200. No POST but sign-in, no `/api` request, no 4xx or 5xx but the 09:26 favicon 404 | yes, after five runs (deviations 2 to 5) |

**A2's build log:**
- **The machine:** "Running build in Washington, D.C. – iad1". That is the build machine; the functions run in `syd1`.
- **The install:** "Installing dependencies…", then "added 469 packages in 12s" on Linux, against 477 on the Mac. The
  difference is the platform-specific optional packages.
- **Next.js:** "Detected Next.js version: 16.4.6".
- **The 7 warn lines:**
  - npm's `Unknown env config "cache-dir"`, twice;
  - eslint 9.39.5's deprecation;
  - four lines saying that `unrs-resolver`'s install script is "not yet covered by allowScripts".
- **Telemetry:** Next.js printed its telemetry notice on Vercel's builder. Turning it off would be a later build
  setting.
- **Node:** its version is not printed. The project's setting reads 24.x.

**A4, the five traces:**

| Run | Log, time (SGT) | Text | Result |
|---|---|---|---|
| 1 | about 09:31; its output overwritten by run 2 | this report's block | no record recognised: 65.14.0 puts the records under `data` |
| 2 | `d4a-4-pages.log`, 09:33 | the P4.4 session's corrected parser | 8 page records of 25: Vercel's own visit at 09:26:56 and A3's request. None of the owner's pages |
| 3 | `d4a-4-pages-2.log`, 09:43 | the extended parser (with the summary line and host labels) | the same 8. Window 08:43 to 09:43, nothing excluded: the look had not happened yet |
| 4 | `d4a-4-pages-3.log`, 10:00 | the same parser | 83 page records of 126, all this deployment's: the look from 09:47 to 09:54 |
| 5 | `d4a-4-pages-4.log`, 10:10 | the same parser, called from a file | 116 page records of 159: the Review page at 10:06:38 (the menu click) and 10:06:49 (the reload) |

- **The look:** separate visits, all 200, to:
  - the dashboard, activity, jobs and one job;
  - history and one entry;
  - profile and its review, review, pipeline;
  - settings and its sources.

  Preload bursts add more requests: 200s, and 304s after the reload. Only counts are recorded here; the record IDs in
  the paths stay out.
- **The sign-in:** seven POSTs to `/login`, all 200. The first six returned the form with its error message; the
  seventh, at 09:53:23, signed in. Before that came two redirects to Vercel's sign-in, at 09:47:13 and 09:50:19, the
  second from a fresh browser context.
- **Nothing was written:** no POST other than the sign-in, and no `/api` request.
- **The owner's words:** "Look and trace done", then "Looked right".

**The deviations, all handled:**
1. **A2's address pattern.** Vercel shortens the project's name in a deployment's address
   (`internpilot-<hash>-<team>.vercel.app`), so `internpilot-web-…` matched nothing and `inspect` got no argument.
   - The corrected line, the P4.4 session's, uses the pattern `https://internpilot-[a-z0-9]+-[a-z0-9-]+\.vercel\.app`,
     which cannot match the production domain, and a guard that stops on an empty address.
   - It found the one address, four times, in A1's log.
2. **A4's parser.** `logs requests --json` puts the records under `data`. The P4.4 session's corrected parser reads
   them there. The extended one also prints the summary (window, `hasMore`, excluded intervals) and labels each host
   without printing it.
3. **Run 1's output was overwritten** by run 2, which reused its file name. My reading before 09:33 is its only record.
   The later runs used `-2`, `-3` and `-4` file names.
4. **The owner's first answer** that every page had been opened came before any look (runs 2 and 3). The look was then
   done and traced (runs 4 and 5).
5. **Run 5 called the parser from a file,** not from a heredoc.
6. **My build-log check printed "not stated"** for the install line, since Vercel writes "Installing dependencies…"
   and not `Running "install"`, and for Node, which is not printed. This is informational: the promotion does not
   rebuild.

**The texts that ran** (runs 2 to 5 and the parser) are kept, with their SHA-256, in the shared notes folder, under
`p50-d4a-trace-blocks/`.

**After D4,** the record corrects this report's A2 address block and its A4 and B3 trace blocks to what ran.

**Next:** D4b, with its own approval: the promotion (B1), then B2 to B4 and my scan.

## 16. D4b run by the owner, and D4 done (26 Nov 2026)

**The approval,** relayed by the P4.4 session: "Approve D4b" (about 10:13). The owner ran B1 to B4 step by step with
the P4.4 session. Each block began with the set block and A2's corrected DEP line, so that it worked in any Terminal
window.

**D4b is done, and so is D4,** from the logs in `~/code/internpilot-d4/evidence`. The P4.4 session read them all; I
read B2's, B2b's and B4's myself. The account's name, deployment IDs and record IDs are left out here.

| Step | Log, time (SGT) | Result | As expected? |
|---|---|---|---|
| B1 | about 10:15 | `promote`: "Success! internpilot-web was promoted to <deployment> (<id>) [1s]" | yes |
| B1, read-back | `d4b-1-inspect.log`; then `d4b-1-inspect-domain.log` and `d4b-1-aliases.log`, about 10:24 | the deployment's own `inspect` shows no alias (deviation 7). `inspect https://internpilot-web.vercel.app` resolves to the same deployment, production, Ready. `alias ls` lists `internpilot-web.vercel.app` and `internpilot-web-<team>.vercel.app` for it | yes, by the second read-back |
| B2 | `d4b-2-anonymous.log`, 10:27 | health: 200, `ok` true, `build_sha` empty (deviation 9), regions `sin1/syd1`. `/`: 307 to `/login`. `/login`: 200, the app's text, region `sin1` (deviation 8). `/api/jobs`: 401, `UNAUTHENTICATED`. The 404 page: 404 | yes, with two deviations |
| B2b, added | `d4b-2b-anonymous-pages.log`, 10:34 | anonymous `/dashboard`, `/settings`, `/jobs` and one history entry: each 307 to `/login`, 15 bytes, no app text | yes |
| B3 | the owner's paste, about 10:39; `d4b-3-pages-2.log` | Settings: `SUBMISSION_MODE` `disabled`; "Authorized employer sends to date: 0"; the five web names set; the four forbidden names absent. The trace: the visit from 10:38:32 to 10:38:55 | yes |
| B4 | `d4b-4-fetch.log`, 10:42 | `/login` 200, `/auth/d4-scan` 404, `/api/health` 200; 9 assets (8 JavaScript, 1 CSS) under `/_next/static/immutable/chunks/`, all 200; no source map; saved with a manifest | yes |
| The scan, mine | 10:44 | no finding | yes |
| The scan, the P4.4 session's | about 10:47 | no finding | yes |

**B2's diagnosis of `/login`'s region,** the P4.4 session's. It was read-only, from `logs requests` and `logs runtime`
since 10:10, through a reader that prints no message, IP address or user agent.
- `/login` was served as a partial prerender from the edge's cache (`sin1`), with no function. That is Cache
  Components, from `cacheComponents` and `partialPrefetching` in `next.config.ts`. So the expectation of `syd1` was
  wrong for `/login`.
- `/api/jobs`'s 401 came from the proxy.
- Health is a function, and shows `sin1/syd1`.

**B3's traces:**
- **Trace 1** (`d4b-3-pages.log`, 10:36:58) ran before the look, so it shows only B2 and B2b (deviation 11).
- **Trace 2** shows the look. Window 09:41 to 10:41, nothing excluded, errors log empty.
  - `/` 307 and `/login` 200;
  - one POST to `/login` at 10:38:43, then `/` 200 and `/dashboard` 200;
  - the menu's preloads;
  - `/settings` 200 and `/settings/sources` 200.

  No other POST, no `/api` request, and no 4xx or 5xx but B2's planned 401 and 404.

**The served-output scan: no finding, twice.**
- **Mine,** with scanner revision 3 in production mode, offline, against the real live identity, at 10:44. It covered 9
  browser assets (601,960 bytes) and 3 documents (21,719 bytes). It found:
  - no credential;
  - no live ref (15 fingerprint candidates, none live);
  - no publishable key;
  - none of report 10's terms or the identifiers;
  - no local path;
  - no source map.
- **The P4.4 session's,** offline, counting pattern matches only, at about 10:47. It covered 13 files (625,750 bytes
  with the manifest) and found zero matches for each of:
  - `supabase.co`, the live ref's prefix, and a 20-letter ref before `.supabase`;
  - `sb_publishable_`, `sb_secret_` and `service_role`;
  - JWT-like tokens;
  - `sourceMappingURL`;
  - `/Users/` and `/home/` paths;
  - email-like strings and the school's domain;
  - `ANTHROPIC_API_KEY`, `CLAUDE_API_KEY` and `sk-ant-`;
  - UUID-v4 values.
- **Better than section 5 expected:** the Supabase URL and the publishable key are not in the public assets at all
  (deviation 10).
  - Only the signed-in profile page's CV upload (`app/(app)/profile/cv-upload.tsx`) loads the browser Supabase client;
    `/login` signs in through a Server Action.
  - In D1's build, those values sat in that one component's chunk, which no public page names, and D1 scanned it.

**D4 is done.** The web app runs at **`https://internpilot-web.vercel.app`**, behind its sign-in, with new sign-ups
off.
- **How it was built:** by Vercel, from the 103 files of tree `42dfd45` (the content of `8cf8985`), with Production's
  settings, Node 24.x and the functions in `syd1`, and with no Git connection.
- **The kit's release gate holds:** the web app is behind sign-in; no personal data is exposed, by two scans; and
  `SUBMISSION_MODE` is `disabled`.
- **Plan 43's item 2, the web app's deployment, is done.**

**D4b's deviations,** numbered after D4a's six:
7. **B1's expectation.** The deployment's own `inspect` keeps the aliases it had when it was created, so it shows none
   after a promotion. The promotion was confirmed by `inspect` of the domain and by `alias ls`. The CLI's bare `alias`
   would set an alias; only `alias ls` was used.
8. **B2's `/login` region.** It answered from the edge (`sin1`), not `syd1`, because it is a partial prerender served
   from cache. The expectation was wrong for `/login`, not the setting.
9. **B2's `build_sha`.** Health's value is an empty string, not none: the variable is empty without Git, and
   `?? null` keeps an empty string.
10. **The absent public values.** The Supabase URL and the publishable key, expected in the public assets, are absent
    from them.
11. **B3's traces.** Trace 1 ran before the look; trace 2, with `-2` file names, traced it. B3 used the same parser as
    A4's runs 3 to 5, called from a file.
12. **The block headers, and B2b.** Every D4b block began with the set block and A2's corrected DEP line. B2b was added
    by the P4.4 session, with the same helper as B2.

**Settled after the record;** nothing of D4 stays open:
- **The functions run in Sydney (`syd1`), as configured.** The P4.4 session settled this offline on 26 Nov, at the
  owner's request ("Yes, look into it"); nothing contacted the site. Four sources agree:
  1. **The project's setting:** Settings, Functions, `syd1` (D3, report 49 section 5, step 2). The repository has no
     `vercel.json`.
  2. **The deployment's `inspect`:** every function in `[syd1]` (`d4a-2-inspect.log`).
  3. **B2's `/api/health`,** a function, answered `x-vercel-id: sin1::syd1`.
     - Vercel's response-headers page describes that header as the regions a request passed through, plus the region
       where the function ran.
     - The request log names the edge region for the same request as `sin1`, so `syd1` is where the function ran.
     - The order of the header's parts is an inference, though one consistent with the rest.
  4. **The runtime log's region:** Vercel's runtime-logs page defines it as the edge region that processed the
     request.
     - That explains `sin1` on every line, the owner's own browsing included: the edge near the owner in Singapore,
       not where the code ran.
     - Vercel's log-drain schema keeps the two apart (`proxy.region` for the edge; `executionRegion` and
       `proxy.lambdaRegion` for the execution).
     - That the CLI's bare `region` field means the edge is an inference, from that definition and from all-`sin1`
       values on functions deployed only to `syd1`.

  The Hobby plan allows a single function region, and multi-region failover is documented for Enterprise only.
- **The visit at 10:23 was the owner's.** Someone signed in to Vercel had browsed the deployment's own address; the
  pages were cache hits. The owner confirmed it at about 10:48: "Yes, that was me".

**The corrections made to this report,** so that section 6 now reads as it ran:
- A2's address line;
- A4's trace block, run 4's;
- B3's trace block, with the parser inline. The run called the same bytes from a file.

The texts that ran are kept, with their SHA-256, in the shared notes folder, under `p50-d4a-trace-blocks/` and
`p50-d4b-blocks/`.

**After D4, the owner's options** (section 9):
- end D3's sign-in;
- delete the working folders;
- sign out or revoke the older sign-in of 22 Nov;
- keep or remove the four Preview settings;
- later, `NEXT_TELEMETRY_DISABLED` as a build setting (Next.js printed its telemetry notice on Vercel's builder).

**After D4: the owner's clean-up (26 Nov 2026),** relayed by the P4.4 session, which ran nothing against Vercel. I
checked what files can show.

| Item (section 9) | Outcome | Trace |
|---|---|---|
| D3's sign-in | **ended** by the owner at 11:49 | `~/code/internpilot-d3/evidence/d3-logout.log`: "Vercel CLI 65.14.0 / Logging out… / > Success! Logged out!". `~/code/internpilot-d3/global/auth.json` is now absent. The CLI's logout revokes the token at Vercel before it reports success, by the P4.4 session's reading of the CLI's code, and then clears the local copy |
| The older sign-in of 22 Nov | **kept**, in the owner's words "Keep it"; it may serve the owner's other Vercel projects | the default folder is unchanged, its `auth.json` dated 22 Nov |
| D1's build copy, `~/code/internpilot-d1/42dfd45` (683 MB, a re-creatable export of tree `42dfd45` with `node_modules` and the build) | **moved to the Trash** by the P4.4 session at 11:53:09, at the owner's "Yes, move it", as `~/.Trash/internpilot-d1-42dfd45-20261126`. It can be recovered until the Trash is emptied | `~/code/internpilot-d1` now holds only `evidence`; the Trash entry is there, 683 MB |
| The other working folders | **kept,** as recommended | present: `~/code/internpilot-d1/evidence`; in `~/code/internpilot-d3`, `evidence`, `cli` (the pinned 65.14.0), `upload` (ready for the next deploy) and `global` (now with no sign-in); in `~/code/internpilot-d4`, `evidence` and `served` |
| The four Preview settings | **left in place,** as recommended: unused, and nothing secret. Removing them now would need a new sign-in | not checkable without contacting Vercel; recorded as the owner's decision |

- **One early report:** the owner's first "Signed it out", at about 11:48, came before the run. There was no log yet
  and the file was unchanged; the run followed at 11:49.
- **From now on:** any later deploy, or any read of the deployment's logs, needs a fresh sign-in.

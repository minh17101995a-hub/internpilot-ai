# 50 · Gate D4: the protected preview, then production (the owner's package)

26 Nov 2026 · plan 43, section 4, gate D4; approach B · prepared for the P4.4 session's review · nothing run.

- **What D4 does:** two deployments from `~/code/internpilot-d3/upload`. Vercel builds each from the uploaded files,
  and each needs its own approval.
  - **D4a, a preview,** protected by Vercel Authentication. Checked by its build log, the refusal of an anonymous
    request, and the owner's look at each page, traced through Vercel's request log.
  - **D4b, production,** at `internpilot-web.vercel.app`. Checked by its build log, anonymous requests, the owner's
    sign-in and settings page, and the functions' region. Right after it, every public asset is scanned, and the
    deployment is removed at once on any finding.
- **What Vercel receives: 103 files.** That is the web build set's 104, minus `apps/web/.gitignore`, which the CLI's
  default ignore list skips, as it skips `.vercel`. A check before each deploy proves the folder's content; the build
  log's file count checks what arrived.
- **Read offline from the pinned CLI (65.14.0, without running it):**
  - its default ignore list;
  - `deploy --environment preview` and `--prod`, with build logs printed by default;
  - `inspect <deployment> --logs`;
  - `logs requests --json`;
  - `remove <deployment ID>`.
- **Preparation only.** I deployed nothing and contacted no hosted service.

## 1. In short

| Step | Who and where | What | Contacts |
|---|---|---|---|
| 0 | the owner, Terminal | the D4 folder; the pre-deploy check (it deletes `link`'s `.gitignore`) | nothing |
| A1 | the owner, Terminal | the preview deploy | Vercel |
| A2 | the owner, Terminal | the preview's address; its build log and check | Vercel |
| A3 | the owner, Terminal | an anonymous request to the preview | the preview |
| A4 | the owner, browser, then Terminal | the look at each page; the request log as its trace | the preview; Vercel |
| B0 | the owner, Terminal | the pre-deploy check again | nothing |
| B1 | the owner, Terminal | the production deploy | Vercel |
| B2 | the owner, Terminal | its address and ID; its build log and check | Vercel |
| B3 | the owner, Terminal | anonymous requests to production | production |
| B4 | the owner, browser, then Terminal | the sign-in and the settings page; the request log | production; Vercel |
| B5 | the owner, Terminal; then me | the fetch of production's public assets; my offline scan of them | production |

- **Two approvals:** D4a covers steps 0 and A1 to A4; D4b covers B0 to B5. D4b starts only after D4a's results are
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
- **So Vercel should receive 103 files.** The pre-deploy check proves that the folder holds exactly the tree's 104
  files (mode, blob and path for each), plus `.vercel`, with no env file anywhere. It computes the skipped files from
  that same list.
- **After the deploy:**
  - no 65.14.0 command lists a deployment's files;
  - Vercel's API has a files endpoint, but it needs the account's token, so it is not used;
  - the build log's line "Downloading N deployment files" gives the count, and it must read 103. That wording is from
    my knowledge of Vercel's build logs, to be confirmed;
  - if the line is missing, the owner looks at the deployment's Source view in the dashboard.

## 3. D4a, the preview (points 1 to 4)

- **The deploy:** `vercel deploy --environment preview`, from the linked folder. Building on Vercel is the default.
  No `--prod`, no `--prebuilt`, no bare `vercel`, and no `--yes`.
- **Prompts:**
  - the folder is linked, so none is expected;
  - "Set up and deploy?", or any question about a project, would mean the link is lost: answer no, and stop;
  - `--yes` stays unused because, with the link lost, it would create and deploy a new project with default settings.
- **The build log (point 2):** `vercel inspect <preview> --logs`, then a check. It prints the relevant lines and its
  findings:
  - the files received (103);
  - Node 24;
  - the install line: Vercel's default for npm, `npm install`, which follows the lockfile (D1 used `npm ci`);
  - Next.js 16.4.6;
  - compiled;
  - the counts of lines with warn and error. Expected: npm's eslint warning, as in D1, and no error.
- **The protection (point 3):** one anonymous GET of the preview, following no redirect. Expected: 401, or a redirect
  to Vercel's sign-in, without the app's text. It shows the status and a few headers only, never a cookie.
- **The owner's look (point 4):** signed in to Vercel in the browser, then to the app with the owner's password, open
  in turn:
  - the dashboard, activity, jobs and one job;
  - history and one entry;
  - profile and its review, review, pipeline;
  - settings and its sources.

  **Touch nothing that writes:** no scan, no upload, no edit, no download. On Preview, `APP_BASE_URL` is unset, so
  the two origin-checked routes would refuse anyway. The app's Server Functions would still write to the live
  database, so no button is pressed.
- **The trace:** `vercel logs requests --environment preview --since 1h --limit 1000 --json`, written to a file. It is
  filtered down to time, method, path and status for each page, with no IP address, user agent or query, then the raw
  file is deleted.

## 4. D4b, production (point 6)

**`vercel deploy --prod`** from the same folder. It is a new production build, not a promotion of the preview.
- Production must be built with Production's settings, and only Production has `APP_BASE_URL`.
- A new build from the same 103 files makes that certain, whatever promoting a preview would carry over.
- The served files come from the same inputs as the preview's.

**Its addresses:** the deployment's own, and the alias `internpilot-web.vercel.app`. Its ID, `dpl_…`, comes from
`inspect`, for a rollback.

**Its checks:**
- **The build log:** the same check as the preview's.
- **Anonymous requests,** with the same helper:
  - `/api/health`: 200, `ok` true, `build_sha` none (there is no Git data), the region `syd1`;
  - `/`: 307 to `/login`;
  - `/login`: 200, with the app's text and the region `syd1`;
  - `/api/jobs`: 401, `UNAUTHENTICATED`;
  - a path under `/auth/`: 404.
- **The owner's sign-in,** in the browser:
  - the settings page shows `SUBMISSION_MODE` `disabled`, the five web names set, and every forbidden name absent;
  - nothing that writes;
  - the trace is production's request log, filtered the same way.
- **The served-output scan** (section 5).

## 5. The served-output scan (point 5)

| Option | Judged |
|---|---|
| A protection bypass secret for the preview | weakens the protection: anyone holding the secret sees the preview. Not recommended |
| The owner's browser cookie in a script | a session credential on a command line. Not used |
| **Production's public assets, right after D4b, with removal on any finding (recommended)** | D1 already scanned every file of a build from the same inputs; only the two public values differ. D4b's served output is public anyway, and a finding comes down within minutes. The values expected there, the Supabase URL with the ref and the publishable key, are public by design |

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
- The steps after A1 and B1 use the address read from the deploy's log.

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

### Step A1: the preview deploy (contacts Vercel; D4a's approval)

```bash
cd "${UP}" && { "${VC[@]}" deploy --environment preview; echo "deploy exit $?"; } 2>&1 | tee "${LOGS}/d4a-1-deploy.log"
```

**Expected:**
- the upload, then the build's log;
- a line `Preview: https://internpilot-web-….vercel.app`;
- `deploy exit 0`;
- no question.

### Step A2: the preview's address, its build log, and the check (contacts Vercel)

```bash
PREVIEW="$(grep -oE 'https://internpilot-web-[a-z0-9-]+\.vercel\.app' "${LOGS}/d4a-1-deploy.log" | tail -1)" && echo "preview address: ${PREVIEW}" && ls -A "${UP}"
```

```bash
cd "${UP}" && "${VC[@]}" inspect "${PREVIEW}" --logs > "${LOGS}/d4a-2-build.log" 2>&1; "${PYV}" -I -B - "${LOGS}/d4a-2-build.log" <<'PY' | tee "${LOGS}/d4a-2-build-check.log"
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
- the address, and the folder still without an env file;
- then the build log's lines and the findings: 103 files, Node 24, `npm install`, Next.js 16.4.6, compiled, the
  eslint warning, and no error line.

### Step A3: an anonymous request to the preview (contacts the preview)

```bash
"${PYV}" -I -B - "preview-anonymous=${PREVIEW}/" <<'PY' | tee "${LOGS}/d4a-3-protection.log"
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

**Expected:** `HTTP 401`, or a redirect to Vercel's sign-in, with `app text no`.

### Step A4: the owner's look, then its trace (contacts the preview, then Vercel)

**In the browser,** open the preview's address and sign in, first to Vercel, then to the app. Open the pages listed in
section 3, one after the other. **Touch nothing that writes.** Then:

```bash
cd "${UP}" && "${VC[@]}" logs requests --environment preview --since 1h --limit 1000 --json > "${D4}/requests-preview.jsonl" 2> "${LOGS}/d4a-4-requests-errors.log"; "${PYV}" -I -B - "${D4}/requests-preview.jsonl" <<'PY' | tee "${LOGS}/d4a-4-pages.log"; rm -f "${D4}/requests-preview.jsonl"
import collections, json, sys
rows, more, keys = [], False, set()
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        record = json.loads(line)
    except ValueError:
        continue
    if not isinstance(record, dict):
        continue
    keys.update(record)
    if record.get("type") == "summary":
        more = bool(record.get("pagination"))
        continue
    path = str(record.get("requestPath") or record.get("path") or "").split("?", 1)[0]
    if not path or path.startswith("/_next/") or path == "/favicon.ico":
        continue
    rows.append((str(record.get("timestamp") or record.get("time") or "")[:19], str(record.get("requestMethod") or record.get("method") or ""), path, str(record.get("httpStatus") or record.get("statusCode") or record.get("status") or "")))
for row in sorted(rows):
    print(" ".join(row))
counts = collections.Counter((path, status) for _, _, path, status in rows)
print("pages and statuses: " + (", ".join(p + " " + s + " x" + str(n) for (p, s), n in sorted(counts.items())) or "none"))
print("records shown: " + str(len(rows)) + ("; more matched beyond the limit" if more else ""))
if not rows:
    print("no page record recognised; field names seen (names only): " + ", ".join(sorted(keys)))
PY
```

**Expected:** a line for each page opened, each with status 200 (`/` with 307), and nothing else.

### Step B0: the pre-deploy check again (contacts nothing; D4b's approval starts here)

```bash
cd "${UP}" && rm -f .gitignore && "${PYV}" -I -B - "${UP}" "${SRC}" "${TREE}" <<'PY' 2>&1 | tee "${LOGS}/d4b-0-predeploy.log"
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

**Expected:** as step 0.

### Step B1: the production deploy (contacts Vercel)

```bash
cd "${UP}" && { "${VC[@]}" deploy --prod; echo "deploy exit $?"; } 2>&1 | tee "${LOGS}/d4b-1-deploy.log"
```

**Expected:**
- the upload and the build's log;
- the production deployment's address, and `internpilot-web.vercel.app` assigned to it (the CLI's wording may
  differ);
- `deploy exit 0`.

### Step B2: production's address, its ID, its build log, and the check (contacts Vercel)

```bash
PRODDEP="$(grep -oE 'https://internpilot-web-[a-z0-9-]+\.vercel\.app' "${LOGS}/d4b-1-deploy.log" | tail -1)" && echo "production deployment: ${PRODDEP}" && cd "${UP}" && "${VC[@]}" inspect "${PRODDEP}" 2>&1 | tee "${LOGS}/d4b-2-inspect.log"
```

```bash
cd "${UP}" && "${VC[@]}" inspect "${PRODDEP}" --logs > "${LOGS}/d4b-2-build.log" 2>&1; "${PYV}" -I -B - "${LOGS}/d4b-2-build.log" <<'PY' | tee "${LOGS}/d4b-2-build-check.log"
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
- the summary, with its ID `dpl_…`, the production target, the status Ready and the alias;
- then the same build-log findings as A2.

### Step B3: anonymous requests to production (contacts production)

```bash
"${PYV}" -I -B - "health=${PROD}/api/health" "root=${PROD}/" "login=${PROD}/login" "jobs-api=${PROD}/api/jobs" "not-found=${PROD}/auth/d4-check" <<'PY' | tee "${LOGS}/d4b-3-anonymous.log"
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

### Step B4: the owner's sign-in and the settings page, then the trace (contacts production, then Vercel)

**In the browser,** open `https://internpilot-web.vercel.app`, sign in, and open the dashboard and the settings page.
The settings page must show:
- `SUBMISSION_MODE` `disabled`;
- the five web names as set;
- the four forbidden names as absent.

Touch nothing that writes. Then:

```bash
cd "${UP}" && "${VC[@]}" logs requests --environment production --since 1h --limit 1000 --json > "${D4}/requests-production.jsonl" 2> "${LOGS}/d4b-4-requests-errors.log"; "${PYV}" -I -B - "${D4}/requests-production.jsonl" <<'PY' | tee "${LOGS}/d4b-4-pages.log"; rm -f "${D4}/requests-production.jsonl"
import collections, json, sys
rows, more, keys = [], False, set()
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        record = json.loads(line)
    except ValueError:
        continue
    if not isinstance(record, dict):
        continue
    keys.update(record)
    if record.get("type") == "summary":
        more = bool(record.get("pagination"))
        continue
    path = str(record.get("requestPath") or record.get("path") or "").split("?", 1)[0]
    if not path or path.startswith("/_next/") or path == "/favicon.ico":
        continue
    rows.append((str(record.get("timestamp") or record.get("time") or "")[:19], str(record.get("requestMethod") or record.get("method") or ""), path, str(record.get("httpStatus") or record.get("statusCode") or record.get("status") or "")))
for row in sorted(rows):
    print(" ".join(row))
counts = collections.Counter((path, status) for _, _, path, status in rows)
print("pages and statuses: " + (", ".join(p + " " + s + " x" + str(n) for (p, s), n in sorted(counts.items())) or "none"))
print("records shown: " + str(len(rows)) + ("; more matched beyond the limit" if more else ""))
if not rows:
    print("no page record recognised; field names seen (names only): " + ", ".join(sorted(keys)))
PY
```

### Step B5: the fetch of production's public assets (contacts production, as any visitor)

```bash
"${PYV}" -I -B - "${PROD}" "${D4}/served" <<'PY' | tee "${LOGS}/d4b-5-fetch.log"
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
| Step 0 or B0 is not `ready to deploy` | stop; send the log. Do not deploy |
| A deploy asks any question | answer no; stop. The link is lost or the CLI behaves otherwise |
| A deploy's exit is not 0 | stop; send the log |
| The build log: not 103 files, not Node 24, not Next.js 16.4.6, or an error line | stop. For the preview, nothing is public. For production, the rollback below |
| The preview answers an anonymous request with 200 and the app's text | the protection is off: remove the preview (section 8) and report |
| A page fails in the owner's look | stop; keep the trace; report |
| B3: `health` not 200, `root` not 307 to `/login`, or `jobs-api` not 401 | remove production (section 8), and report |
| B3: the region is not `syd1` | stop and report. A settings fix and a new deploy are their own decision |
| B4: the settings page shows anything but `disabled`, or a forbidden name present | remove production at once, and report |
| B5, or my scan: any finding in the served output | remove production at once, then report |

## 8. Rollback (point 7)

Each part needs its own approval. A deployment is removed by its ID, never by the project's name, which would remove
every deployment.

**Production:** the ID comes from step B2's log. The CLI asks for confirmation; answer yes. The output goes straight
to the Terminal, so the question can be answered.

```bash
DPL="$(grep -oE 'dpl_[A-Za-z0-9]+' "${LOGS}/d4b-2-inspect.log" | head -1)" && echo "to remove: ${DPL}" && cd "${UP}" && "${VC[@]}" remove "${DPL}"
```

**The preview:**

```bash
cd "${UP}" && "${VC[@]}" inspect "${PREVIEW}" > "${LOGS}/d4a-inspect.log" 2>&1; DPLA="$(grep -oE 'dpl_[A-Za-z0-9]+' "${LOGS}/d4a-inspect.log" | head -1)" && echo "to remove: ${DPLA}" && "${VC[@]}" remove "${DPLA}"
```

- **After a production removal:** `internpilot-web.vercel.app` serves no deployment. Step B3's helper on `/api/health`
  then shows 404.
- **The state before D4,** which both removals restore:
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

## 10. Not in D4

- a custom domain;
- the worker's hosting;
- a cron;
- email;
- any change to the app's code or settings;
- S5's decisions.

## 11. Checked offline for this package

- **The pinned CLI,** read without running it: its default ignore list, `deploy`'s options (`--environment`, `--prod`,
  `--yes`, `--logs`, `--no-logs`, `--prebuilt`), `inspect <deployment> --logs`, `logs requests` (with `--query`,
  `--json`, `--limit` and `--since`; by default 100 records over 30 minutes), and `remove` (by deployment ID, with
  `--yes`, `--safe` and `--hard`).
- **The five helpers,** run from the files these blocks are generated from: 17 of 17 checks, with a local server
  on `127.0.0.1` standing in for Vercel.
  - **The pre-deploy check:** a clean folder passes (104 files; it skips `apps/web/.gitignore`; 103 expected); an
    `.env.local` stops it, and so does a changed file.
  - **The build-log check:** it finds 103 files, Node 24, the install, Next.js 16.4.6, compiled, and the warn and
    error counts.
  - **The HTTP helper:** a 401 without the app's text; health with `ok` and `build_sha` and the regions; 307 to
    `/login` with no query printed; 401 with `UNAUTHENTICATED`; 404; no cookie printed.
  - **The requests filter:** method, path and status per page, with no static asset, query, IP address or user agent.
    With unknown field names, it prints the names only.
  - **The fetch:** the pages, then nested chunks, a source map and the CSS, saved with a manifest. It refuses any
    address that is not `vercel.app`.
- **Scanner revision 3:**
  - in D1's mode it gives revision 2's output for D1's build, line for line;
  - in production mode, on the fetched stand-in, the live ref inside the URL and the publishable key are expected;
  - a bare ref elsewhere is reported as outside the URL;
  - a source map is counted.
- **Every block** parses with `zsh -n`, and none holds `!` or `#`.
- **Not checked,** for want of hosted contact:
  - the deploy's exact messages and prompts;
  - the build log's wording;
  - the `logs requests` field names (the filter falls back to printing them);
  - how Vercel answers an anonymous request to a protected preview.

  Each has its expected result and a stop rule.

## 12. Next

1. The P4.4 session's review.
2. The owner's approval of D4a (steps 0 and A1 to A4), then the record of its results.
3. The owner's approval of D4b (steps B0 to B5), my scan of the fetched files, and the record. With that, plan 43's
   item 2, the web app's deployment, is done.

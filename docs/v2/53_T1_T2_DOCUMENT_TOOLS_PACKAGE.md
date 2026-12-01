# 53 · T1 and T2: the document tools for CVs (the `docx` library and LibreOffice), the owner's packages

26 Nov 2026 · local branch `p44/gate-d-tooling` (not pushed) · prepared at the owner's "CVs: prepare installs", given in
the P4.4 session at about 13:31 (checked with `date`) · **preparation only: nothing downloaded, nothing installed.**
- **Approvals:** each install needs its own approval, and the owner runs it in their own Terminal.
- **No contact** with production, the job boards, GitHub or Vercel. Public LibreOffice pages were read for the version,
  the checksums and the documented options (section 14). No binary was downloaded.
- **Nothing new in the product.** Two small owner-run checkers sit outside it, quoted in full in appendices A and B and
  pinned by SHA-256, with the T1 pins in appendix C. Both were rehearsed offline with synthetic material.
- **Reviewed by the P4.4 session** the same day: correct. T1 is ready for the owner's approval. Block T2-2 is now
  fail-closed, with a checksum re-check just before mounting (section 15). The checkers and the pinned files are
  unchanged. The review approves nothing.
- **T1 approved by the owner,** 26 Nov 2026, about 14:12: "Approve T1" (section 16). T2 waits for its own approval.
- **T1 done, as expected,** 26 Nov 2026: `docx` 9.8.1 and its 22 packages installed, with every check passed (section 17).
- **T2 approved by the owner,** 26 Nov 2026, about 14:14: "Approve T2" (section 18).
- **T2: LibreOffice installed, and the offline conversion works** (section 19). Both checks failed on one line only: the
  expected version in this report was wrong (26.2.7.3 is the official 26.2.7 build; corrected in section 20). There was one
  deviation: the install ran after a failed check.

## 1. Outcome

- **T1, the `docx` library:**
  - **What:** exactly `docx` 9.8.1 and its full dependency tree, **22 packages**, copied from the root lock file at
    `bcab860`. Each has a sha512 integrity hash that npm verifies, and **none has an install script**.
  - **The install:** one `npm ci` into `build/p52-item4/node_modules`, so the export's builder finds it and the export's
    digest stays `a772de79…`. It runs with lifecycle scripts off, no audit, no funding, no update check, and no program
    links. It contacts **only `registry.npmjs.org`**, ignores the owner's own npm settings, and keeps its cache and logs
    in the build folder.
  - **Validated offline:** npm accepted the lock and every flag in a dry run inside the deny-network sandbox, and
    nothing was written under `~/.npm`.
  - **The check after:** `t1_check.py` proves the tree, the requests and that the builder resolves `docx` 9.8.1.
- **T2, LibreOffice: recommended 26.2.7,** "the mature version … recommended for enterprises" in the official release
  notes. The file is `LibreOffice_26.2.7_MacOS_aarch64.dmg`, 297,813,809 bytes, with the official SHA-256
  `58601808…95ae`.
  - **Before installing,** `t2_convert_check.py verify-dmg` checks: the checksum; a read-only mount; only the app inside;
    the code signature; the Team ID **7P5S3ZLCN7**; and Gatekeeper's notarisation verdict.
  - **After installing,** `check-installed` checks the app again, then converts one synthetic A4 page inside the
    deny-network sandbox, with a dedicated LibreOffice profile.
- **Network:**
  - **The sandbox works on this Mac.** A profile that denies IP networking and the connection to the DNS daemon blocks
    Python and Node, keeps the Unix sockets LibreOffice needs, and macOS logs each denial so the checks can count it.
  - **LibreOffice under it** is tested by T2's check.
  - **C2 needs changes, plainly:** its run block must start the helper inside the sandbox. Also recommended: a helper
    revision (v2) that proves the sandbox and records the denials, the check IDs and a dedicated LibreOffice profile.
    That is a new SHA with its own review and rehearsal, to prepare after T2's test.
- **Rehearsed offline:** **30 of 30 scenarios, 131 of 131 checks** (section 10).
- **The owner's decisions:** T1's approval; T2's version (26.2.7 recommended) and approval; then the C2 v2 package.

## 2. Current state (checked offline on this Mac and in the code)

| What | Found |
|---|---|
| Node, npm | v24.15.0 and 11.12.1 in `/usr/local/bin` |
| The `docx` library | **missing:** no `node_modules` the builder can resolve |
| LibreOffice | **missing** (report 52, section 6.2) |
| pdfplumber, for the CV checks | 0.11.11 in the worker's environment |
| macOS, `sandbox-exec` | macOS 27.0.1; `/usr/bin/sandbox-exec` present and working (section 5) |
| How the renderer finds its tools | `docx` is resolved from the builder's folder upwards, so `build/p52-item4/node_modules` serves the export at `build/p52-item4/bcab860`. LibreOffice is the command in `SOFFICE_BIN` (`cv/render.py`) |
| C2's network guard | a tripwire in the helper's own process only; Node and LibreOffice run as separate processes (report 52, note 3) |

## 3. T1: the `docx` library

### 3.1 The pins

All 22 are exactly the root lock file's entries at `bcab860`. Every one is fetched from `registry.npmjs.org` and has a
sha512 integrity value.

| Path in `node_modules` | Version | License | Note |
|---|---|---|---|
| `docx` | 9.8.1 | MIT | |
| `@types/node` | 26.6.6 | MIT | type definitions only |
| `@types/node/node_modules/undici-types` | 8.9.0 | MIT | |
| `hash.js` | 1.1.7 | MIT | |
| `jszip` | 3.10.2 | (MIT OR GPL-3.0-or-later) | |
| `docx/node_modules/nanoid` | 6.0.2 | MIT | declares a program; links are off |
| `xml` | 1.0.1 | MIT | |
| `xml-js` | 1.6.11 | MIT | declares a program; links are off |
| `inherits` | 2.0.4 | ISC | |
| `minimalistic-assert` | 1.0.1 | ISC | |
| `lie` | 3.3.0 | MIT | |
| `immediate` | 3.0.6 | MIT | |
| `pako` | 1.0.11 | (MIT AND Zlib) | |
| `readable-stream` | 2.3.8 | MIT | |
| `readable-stream/node_modules/isarray` | 1.0.0 | MIT | |
| `core-util-is` | 1.0.3 | MIT | |
| `process-nextick-args` | 2.0.1 | MIT | |
| `safe-buffer` | 5.1.2 | MIT | |
| `string_decoder` | 1.1.1 | MIT | |
| `util-deprecate` | 1.0.2 | MIT | |
| `setimmediate` | 1.0.5 | MIT | |
| `sax` | 1.6.1 | BlueOak-1.0.0 | |

- **No install scripts:** no entry has `hasInstallScript`, and none is marked dev, optional or peer.
- **The program links:** two packages declare command-line programs (`bin`). With `--no-bin-links`, npm creates no links
  to them, and nothing runs them.

### 3.2 How the pins were derived

- **Packages:** `packages/cv-builder` has no lock file of its own. Starting from the root lock's
  `node_modules/docx`, every dependency was resolved the way npm does: first the package's own nested `node_modules`,
  then each parent's. The 22 entries reached are copied **verbatim**: version, `resolved`, `integrity`, license and
  dependencies.
- **The two new files** in `build/p52-item4/` (appendix C):
  - `package.json`: one dependency, `"docx": "9.8.1"`. SHA-256 `27b99fe7…24b8`.
  - `package-lock.json`: lock version 3, the root entry plus the 22. SHA-256 `2c8b949f…5927`.
- **Two empty npm settings files,** `t1/user.npmrc` and `t1/global.npmrc` (SHA-256 of an empty file, `e3b0c442…b855`).
  npm refuses to load one file as both; the offline test found this.

### 3.3 The install, flag by flag

| Flag | Why |
|---|---|
| `npm --prefix build/p52-item4 ci` | Installs exactly the lock into that folder; it fails if `package.json` and the lock disagree, and if any download fails its integrity hash |
| `--ignore-scripts` | No lifecycle scripts, of any package or of the folder |
| `--no-audit --no-fund` | No security-audit request, no funding message |
| `--no-update-notifier` | npm does not look up its own newer version |
| `--no-bin-links` | No links to the two declared programs |
| `--registry=https://registry.npmjs.org/` | The one host |
| `--userconfig` and `--globalconfig` set to the two empty files | The owner's own `~/.npmrc` (registries, tokens) is never read |
| `--cache` and `--logs-dir` in `build/p52-item4/t1/` | Nothing written under `~/.npm` |
| `--loglevel=http` | One line per request, kept in the trace |
| `env -i HOME=… PATH=/usr/local/bin:/usr/bin:/bin` | No inherited `npm_config_*` variable and no proxy setting |

**Expected:** 22 GET requests, one per tarball, all to `registry.npmjs.org` and all HTTP 200, then "added 22 packages".

### 3.4 Validated offline

The exact command was run with `--dry-run --offline`, inside the deny-network sandbox (section 5), in a scratch copy of
the folder.
- npm **accepted every flag and the lock,** and built the whole tree from the lock alone ("added 22 packages" as a dry
  run, nothing installed).
- It made 0 HTTP requests.
- It wrote only into the dedicated cache and logs folder: **0 files under `~/.npm`** were newer than a marker made
  before.

### 3.5 The check after: `t1_check.py`

177 lines, SHA-256 `ee2e8072…a58a` (appendix A). It is offline and read-only, and refuses unless the environment is
exactly `HOME`, `LC_ALL` and `PATH`.

| Check | Passes when |
|---|---|
| Pinned files | `package.json` and `package-lock.json` have the SHA-256 values above |
| Packages | every lock entry is installed at its path with its name and version, and nothing else is |
| Install scripts | no installed package declares `preinstall`, `install`, `postinstall` or `prepare`, and none has a native build file |
| No program links | `node_modules/.bin` is absent |
| Requests | npm's log shows only GET, only `registry.npmjs.org`, only HTTP 200, and exactly the lock's 22 tarballs |
| The builder resolves `docx` | from the export's `packages/cv-builder`, Node resolves `docx` 9.8.1, and from `build/p52-item4/node_modules` |
| Export unchanged | the digest is `a772de79…`, and there is no `node_modules` inside the export |
| Home npm folder untouched | no file under `~/.npm` is newer than the marker made just before `npm ci` |

**The trace:** `live_evidence/t1-check_<stamp>.txt` and `.json`. It holds each check, the 22 package names and versions,
the request counts and hosts, and the result. The home folder becomes `~`. After it passes, C2's tool line shows
`docx 9.8.1`.

### 3.6 Side effects and uninstall

- **Written:**
  - `build/p52-item4/node_modules/` (the 22 packages);
  - `build/p52-item4/t1/npm-cache/` and `t1/npm-logs/`;
  - `t1/npm-ci.log` (the redacted console log);
  - `t1/marker`.
  - Nothing outside the build folder; the check proves `~/.npm` untouched.
- **To uninstall:** move `build/p52-item4/node_modules`, `t1/npm-cache` and `t1/npm-logs` to the Trash. C2 then holds CVs
  back again.

## 4. T2: LibreOffice

### 4.1 The version (official sources, read on 26 Nov 2026)

| | 26.2.7 (recommended) | 26.8.3 |
|---|---|---|
| The release notes | "Previous Branch", released 3 Nov 2026; "The mature version of LibreOffice, recommended for enterprises" | "Latest Branch", released 12 Nov 2026; "recommended for technology enthusiasts" |
| The file for Apple Silicon | `LibreOffice_26.2.7_MacOS_aarch64.dmg` | `LibreOffice_26.8.3_MacOS_aarch64.dmg` |
| Size | 297,813,809 bytes | 299,927,705 bytes |
| SHA-256 (official mirrorlist page) | `58601808ae2b919c82dc7c4d6a26389de0e167f344ca48e5b6c9189218eb95ae` | `de943203795e5057785f65515063e2db5eb60b0bb6d8e2534fec59e5cc5fb988` |
| Where | `https://download.documentfoundation.org/libreoffice/stable/26.2.7/mac/aarch64/` | `…/stable/26.8.3/mac/aarch64/` |

- **Why 26.2.7:** the CVs need a stable, well-tested converter, not new features. The official download page offers both
  and calls 26.8 its latest release.
- **No end-of-life date** was shown on the pages read.
- **What the owner downloads:** only the main disk image. No language pack, help pack or SDK.
- **The mirror does not matter:** the official server may hand the download to a mirror, but the bytes are checked
  against the official SHA-256.

### 4.2 How the owner checks the download before installing (`t2_convert_check.py verify-dmg`)

277 lines, SHA-256 `0ce6f9f3…a9ff` (appendix B). The environment must be exactly `HOME`, `LC_ALL` and
`PATH=/usr/bin:/bin`.

| Check | Passes when |
|---|---|
| The download's checksum | the image's SHA-256 is the official value |
| Mounted read-only | `hdiutil attach -nobrowse -readonly -noautoopen` at `build/p52-item4/t2/mnt-<stamp>`, hidden from Finder |
| The contents | the top level holds `LibreOffice.app`, and no other app or installer package (the usual `Applications` link and background files are only listed) |
| The version | `CFBundleShortVersionString` is 26.2.7 (bundle `org.libreoffice.script`) |
| The code signature | `codesign --verify --deep --strict` succeeds |
| The Team ID | `TeamIdentifier=7P5S3ZLCN7`, with a "Developer ID Application" authority |
| Gatekeeper | `spctl --assess --type execute`: "accepted", source "Notarized Developer ID" |
| Detached | the image is unmounted, always, even after a failure |

**About the Team ID:** 7P5S3ZLCN7 is the value LibreOffice's own bug tracker shows for "Developer ID Application: The
Document Foundation" (2020, seen through a web search; no current official page states it). The check compares it with
the real app's signature, and **any difference stops the install.**

### 4.3 The install

- Only after `verify-dmg` passes.
- The image is mounted read-only again, `ditto` copies `LibreOffice.app` to `/Applications`, and the image is detached.
  This is block T2-2; a drag in Finder does the same.
- **Nothing else is installed:** no installer package runs, and the disk image holds the app alone.

### 4.4 After installing: `t2_convert_check.py check-installed`

1. **The app again:** the same version, signature, Team ID and Gatekeeper checks on `/Applications/LibreOffice.app`. It
   also records whether macOS's download flag (quarantine) is set.
2. **One offline conversion:** the synthetic A4 test page is converted to PDF, inside the deny-network sandbox, with a
   **dedicated LibreOffice profile** in the build folder:
   - the test page: `t2/synthetic-a4.docx`, three plain sentences, no person and no employer; SHA-256 `58bc6ab4…f8c6`;
   - the command: `sandbox-exec -f t2/c2-offline.sb soffice -env:UserInstallation=file://…/t2/lo-profile-<stamp>
     --headless --norestore --nolockcheck --convert-to pdf`;
   - `-env:UserInstallation` is LibreOffice's documented option for "a non-default user profile path";
   - the time limit is 5 minutes.
3. **The PDF:** one page, A4, the expected sentence present, and fonts embedded. The last uses the CV checks' own font
   test (B4's), loaded from the export.
4. **Network attempts:** the sandbox's denials during the conversion, counted from macOS's log by the conversion's
   process, with their targets.
5. **Side effects:** the dedicated profile's files, and any new LibreOffice entry in `~/Library`, by name.

**The trace:** `live_evidence/t2-check_<stamp>` (and `t2-verify_<stamp>` for 4.2). It holds counts, versions, IDs and
names, and never the document's text.

### 4.5 The first launch and Gatekeeper

- **The download flag:** a download from the internet carries it, and the copied app keeps it.
- **The first launch:** macOS assesses an app with that flag when it first starts. A notarised app is expected to start
  from a command line without a dialog. Gatekeeper may ask Apple about the notarisation ticket; that is macOS's own
  check, outside the sandbox.
- **If the conversion in 4.4 is blocked or times out:** stop, and decide with the P4.4 session. The options are one
  opening from Finder, or removing the download flag after the passed checks. Neither is part of this package.

### 4.6 Side effects and uninstall

- **Written:**
  - `/Applications/LibreOffice.app`;
  - the disk image in `Downloads`, which can be moved to the Trash after the install;
  - the dedicated test profile in `build/p52-item4/t2/lo-profile-<stamp>` and the test PDF in `t2/out-<stamp>`.
- **LibreOffice's default profile,** used only if LibreOffice runs without `-env:UserInstallation` (for example when
  opened from Finder, or by C2 v1). It lives in the owner's Library, conventionally
  `~/Library/Application Support/LibreOffice/4/user/`. LibreOffice's help pages do not state the path, and the wiki page
  that does refused automated reading, so check-installed lists what actually appears.
- **To uninstall:** move `LibreOffice.app` from `/Applications` to the Trash, then any LibreOffice entries the checks list
  in `~/Library` (`Application Support/LibreOffice`, and possibly `Saved Application State/org.libreoffice.script…` and
  `Preferences/org.libreoffice.script.plist` after a Finder opening), then the `t2/lo-profile-*` and `t2/out-*` folders.

## 5. Point 3: keeping Node and LibreOffice offline during C2

### 5.1 What could reach the network

| Process | Possible network use | Answer |
|---|---|---|
| Node, the DOCX builder | none: `build_cv.js` uses only `fs` and the `docx` library, with no images and no links | the sandbox blocks it anyway |
| LibreOffice, headless convert | **the online update check:** on by default, weekly, "as soon as a working Internet connection is detected"; it sends the LibreOffice version, operating system and basic hardware | the sandbox denies it, and the denial is counted |
| LibreOffice | crash reporting | only after a crash, and with the user's consent; denied anyway |
| LibreOffice | content a document links to | our DOCX has none: text only, with no images, links or remote templates |
| LibreOffice | the first-start wizard and the "what's new" bar | interface only; none headless |

### 5.2 The deny-network sandbox, tested on this Mac (offline: a closed loopback port and local sockets only)

The profile `t2/c2-offline.sb` (SHA-256 `a0526421…4085`):

```
(version 1)(allow default)(deny network-outbound (remote ip))(deny network-inbound (local ip))(deny network-bind (local ip))(deny network-outbound (remote unix-socket (path-literal "/private/var/run/mDNSResponder")))
```

| Test | No sandbox | P1 `(deny network*)` | P2 deny IP | **P3 = this profile** |
|---|---|---|---|---|
| Python, TCP to `127.0.0.1:9` | refused (61) | **denied** | **denied** | **denied** |
| Python, UDP to `127.0.0.1:9` | sent | denied | denied | the same IP rule as P2 (not run separately) |
| Node, TCP to `127.0.0.1:9` | `ECONNREFUSED` | `EPERM` | `EPERM` | the same IP rule as P2 (not run separately) |
| A Unix socket in a local folder (LibreOffice uses one for its single-instance channel) | works | **denied** | works | **works** |
| The connection to the DNS daemon (`/private/var/run/mDNSResponder`) | works | | | **denied**, so no name lookup leaves the sandbox |
| Resolving `localhost` | works | works | works | works |
| File writes, subprocesses, Node | | | work | work: the npm dry run (Node) and the T2C rehearsal (file writes) ran under P3 |

- **P1 is too broad:** it also denies Unix sockets, which would likely break LibreOffice. **P3 is the profile.**
- **Each denial reaches macOS's log** with the process and the target (for example
  `python3.14(…) deny(1) network-outbound remote:*:9`). So the checks count attempts instead of assuming there were none
  (rehearsal T2C-B).
- **The limits:**
  - `sandbox-exec` is deprecated by Apple, though present and working on macOS 27.0.1;
  - LibreOffice itself under P3 is tested only after T2, by check-installed;
  - macOS's own Gatekeeper checks run outside any sandbox.

### 5.3 What C2 needs (said plainly)

1. **A block change.** C2-2's command runs the helper inside the sandbox: `env -i … /usr/bin/sandbox-exec -f
   ${B}/t2/c2-offline.sb ${PY} -I -B …/c2_daily_run.py …`. Node and LibreOffice inherit the sandbox. This is a new block
   and needs review.
2. **A helper revision, recommended: C2 v2,** a new SHA with its own review and rehearsal. It would:
   - **refuse unless the sandbox is active,** with a loopback probe that must be denied;
   - **count the run's sandbox denials** from macOS's log, as T2's check does;
   - **record each CV's check IDs** (A1-A11, B0-B8) with pass or fail, IDs only;
   - **use a dedicated LibreOffice profile** in the build folder, through `SOFFICE_BIN` with `-env:UserInstallation`,
     which changes the helper's environment check;
   - **change nothing else.**

   It is prepared after check-installed passes, because LibreOffice's behaviour under P3 decides the details.
3. **Without v2,** C2 v1 could still run under the sandbox through the block alone. But its trace would not prove the
   sandbox, and LibreOffice's default profile would go to `~/Library`.

## 6. Point 4: side effects and uninstall (summary)

| | Written | Uninstall |
|---|---|---|
| T1 | `build/p52-item4/node_modules`, `t1/npm-cache`, `t1/npm-logs`, `t1/npm-ci.log`, `t1/marker`; nothing under `~/.npm` (checked) | move them to the Trash |
| T2 | `/Applications/LibreOffice.app`; the image in `Downloads`; the test's `t2/lo-profile-<stamp>` and `t2/out-<stamp>` | move the app, then the test folders, to the Trash |
| LibreOffice's default profile | only if LibreOffice runs without a dedicated profile (Finder, or C2 v1): conventionally `~/Library/Application Support/LibreOffice/4/user/` | move it to the Trash; check-installed lists what exists |

## 7. Point 5: the first real rendering, and what to check

When C2 makes its first CV, the package checks run automatically. A CV "passed" only if every check passed:
- **Group A (A1-A11):** content against the registry;
- **Group B:**
  - **B0** the files are readable;
  - **B1** the PDF text equals the DOCX text, in order;
  - **B2** one A4 page, inside half-inch margins;
  - **B3** one column, no tables, images or text boxes;
  - **B4** 10 pt body, fonts embedded, text selectable;
  - **B5** no overlapping or clipped text;
  - **B6** the headings in order;
  - **B7** no term hyphenated across lines;
  - **B8** real bullets and right-aligned date tabs.

| Who | Checks | Where |
|---|---|---|
| The P4.4 session | each CV's result (passed or failed); the PDF, DOCX and record counts, one of each per CV; each CV file's SHA-256; network attempts; V2's folder unchanged | the C2 trace (v1 has these; v2 adds the check IDs and the sandbox's denials) |
| The owner, privately | opens each PDF: one A4 page, selectable text, reads right; reads the record beside it (`.record.json`: every check with its detail, and the statements used) | the run folder |
| A tracked record | counts, results, check IDs and hashes; **never the CV's content** | a later report |

A failed check's detail can quote the CV, so the trace takes the IDs only (report 52, section 6.1).

## 8. Point 6: the rules, unchanged

- **No personal data in git, logs or traces:**
  - the traces hold counts, versions, IDs and names of packages and files;
  - the home folder becomes `~`;
  - the test document is synthetic.
- **No contact** with production, the job boards, GitHub or Vercel:
  - npm contacts `registry.npmjs.org` only;
  - the LibreOffice download is the owner's own, from the official server;
  - Gatekeeper's own check may contact Apple.
- **Nothing downloaded or installed by the builder:**
  - only public pages were read;
  - the dry run was offline, in the sandbox, in a scratch copy;
  - every install is the owner's, each after its own approval.

## 9. The owner's commands (each for a later, separate approval; none run)

The blocks work from any folder and name no user and no secret. `B` is the build folder.

**Block T1-1: check the pinned files.** Offline.

```zsh
R=${HOME}/code/internpilot-ai
B=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "27b99fe724c1331c9f53db4b440ca5adf872b576da10d7363391052bff7324b8  ${B}/package.json" | shasum -a 256 -c
print -r -- "2c8b949f12c739aff4e3e7f83f385c4807f6ff348cccdb9c7707a6eacd155927  ${B}/package-lock.json" | shasum -a 256 -c
print -r -- "ee2e807231900e84c6cb14ae5d081c283873c3dbbc26e799e5bf7ce85ca1a58a  ${B}/helper/t1_check.py" | shasum -a 256 -c
ls -d ${B}/node_modules
```

Expected: three `OK` lines, then `No such file or directory`, because `node_modules` must not exist yet. Anything else:
stop.

**Block T1-2: the install.** The one step that contacts `registry.npmjs.org`, in the same window.

```zsh
: > ${B}/t1/marker
env -i HOME=${HOME} PATH=/usr/local/bin:/usr/bin:/bin /usr/local/bin/npm --prefix ${B} ci --ignore-scripts --no-audit --no-fund --no-update-notifier --no-bin-links --registry=https://registry.npmjs.org/ --userconfig=${B}/t1/user.npmrc --globalconfig=${B}/t1/global.npmrc --cache=${B}/t1/npm-cache --logs-dir=${B}/t1/npm-logs --loglevel=http 2>&1 | sed "s|${HOME}|~|g" | tee ${B}/t1/npm-ci.log
```

Expected: 22 lines like `npm http fetch GET 200 https://registry.npmjs.org/…tgz`, then `added 22 packages`.

**Block T1-3: the check.** Offline, in the same window.

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin ${PY} -I -B ${B}/helper/t1_check.py --root ${R} --tools ${B} --export ${B}/bcab860 --expect-digest a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8 --expect-package-sha 27b99fe724c1331c9f53db4b440ca5adf872b576da10d7363391052bff7324b8 --expect-lock-sha 2c8b949f12c739aff4e3e7f83f385c4807f6ff348cccdb9c7707a6eacd155927 --log ${B}/t1/npm-ci.log --marker ${B}/t1/marker
```

Expected: eight `ok` lines and `RESULT: PASSED`.

**Step T2-0: the download** (the owner, in their browser; not a command).
- Download `LibreOffice_26.2.7_MacOS_aarch64.dmg` from
  `https://download.documentfoundation.org/libreoffice/stable/26.2.7/mac/aarch64/`, or from libreoffice.org's download
  page with macOS (Apple Silicon) and version 26.2.7.
- Leave it in `Downloads`, and do not open it yet.

**Block T2-1: check the download.** Offline, apart from Gatekeeper's own check.

```zsh
R=${HOME}/code/internpilot-ai
B=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "0ce6f9f3e472bcdd09206b7a8f50cdac9c6724d3fa9345e819a4c2bfd523a9ff  ${B}/helper/t2_convert_check.py" | shasum -a 256 -c
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin ${PY} -I -B ${B}/helper/t2_convert_check.py verify-dmg --root ${R} --t2 ${B}/t2 --dmg ${HOME}/Downloads/LibreOffice_26.2.7_MacOS_aarch64.dmg --expect-dmg-sha 58601808ae2b919c82dc7c4d6a26389de0e167f344ca48e5b6c9189218eb95ae --expect-version 26.2.7 --expect-team 7P5S3ZLCN7
```

Expected: `OK`, then eight `ok` lines and `RESULT: PASSED`. Anything else: stop, and install nothing.

**Block T2-2: the install.** Only after T2-1 passed, in the same window. It is fail-closed (revised after the P4.4
session's review, section 15):
- **Line 1:** if the app already exists, it prints STOP.
- **Line 2:** runs only when the app does not exist. It re-checks the image's SHA-256 just before mounting, then each step
  runs only after the one before succeeded:
  - the mount point is made;
  - the image is mounted read-only;
  - the app is copied.

  The image is detached whenever it was mounted, even if the copy failed. The mount point is removed whenever it was made.
- **Line 3:** shows the result.

```zsh
[[ -e /Applications/LibreOffice.app ]] && print -r -- "STOP: /Applications/LibreOffice.app already exists; nothing installed"
[[ -e /Applications/LibreOffice.app ]] || { print -r -- "58601808ae2b919c82dc7c4d6a26389de0e167f344ca48e5b6c9189218eb95ae  ${HOME}/Downloads/LibreOffice_26.2.7_MacOS_aarch64.dmg" | shasum -a 256 -c && mkdir ${B}/t2/mnt-install && { hdiutil attach -nobrowse -readonly -noautoopen -mountpoint ${B}/t2/mnt-install ${HOME}/Downloads/LibreOffice_26.2.7_MacOS_aarch64.dmg && { ditto ${B}/t2/mnt-install/LibreOffice.app /Applications/LibreOffice.app; hdiutil detach ${B}/t2/mnt-install; }; rmdir ${B}/t2/mnt-install; }; }
ls -d /Applications/LibreOffice.app
```

**Expected:**
- the checksum's `OK`, then `hdiutil`'s mount and detach messages;
- finally `/Applications/LibreOffice.app`.

**What a failure looks like:**
- a STOP line, a checksum `FAILED`, or a mount error: nothing is copied;
- a copy error: the image is still detached, and T2-3 then fails on the signature. A partial app is moved to the Trash
  before any retry.

**Block T2-3: check the installed app and convert one test page offline.** In the same window.

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin ${PY} -I -B ${B}/helper/t2_convert_check.py check-installed --root ${R} --t2 ${B}/t2 --expect-version 26.2.7 --expect-team 7P5S3ZLCN7 --expect-sb-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --expect-docx-sha 58bc6ab4539bc7e1d1422c919372f2744de4c31f9e649ec7eb2bb4e259bfb8c6 --export ${B}/bcab860 --expect-digest a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8
```

**Expected:**
- six `ok` lines;
- the denial count (0 or more; denials are recorded, not failures);
- the dedicated profile's file count and any new `~/Library` entries;
- `RESULT: PASSED`.

If the conversion is blocked or times out: stop (section 4.5).

**Afterwards:** move the disk image in `Downloads` to the Trash. The P4.4 session reads the `t1-check_*`, `t2-verify_*` and
`t2-check_*` traces itself.

## 10. Offline rehearsal

Both checkers ran unchanged, each in a fresh process with the exact environment.
- **T1** used:
  - synthetic `node_modules` trees made from the real pinned lock (names and versions only);
  - synthetic npm logs;
  - a copy of the reviewed export inside the synthetic folder;
  - a synthetic home folder.
- **T2** used:
  - synthetic disk images holding an unsigned stand-in app, through the real `hdiutil`, `codesign` and `spctl` (local
    failure paths);
  - the same image with canned "Document Foundation" signature answers, for the success path without asking Apple;
  - a stand-in `soffice` running **inside the real sandbox profile**. It writes a real A4 PDF made by macOS's
    `cupsfilter`, and in one case first tries a network connection.

| Scenario | Exit | Result |
|---|---|---|
| T1-A: installed as pinned | 0 | passed: 22 of 22, 22 GET to `registry.npmjs.org`, `docx` 9.8.1 resolved from the T1 folder |
| T1-B to T1-N: a package missing; a wrong version; an extra package; an install script declared; another host; an audit POST; a non-200; a tarball missing from the log; program links present; `docx` not resolvable; `node_modules` inside the export; `~/.npm` written; `package.json` not as pinned | 1 | failed, each on exactly its own check |
| T1-R1, R2: an extra variable (`NPM_TOKEN`); not isolated | 2 | refused |
| T2V-A: an unsigned image, the real tools | 1 | the signature, the Team ID and Gatekeeper fail; the image detached |
| T2V-B: the signed answers | 0 | passed: the checksum, read-only mount, contents, version, signature, Team ID, Gatekeeper, detached |
| T2V-C, D: a checksum differing (nothing mounted); an extra installer in the image | 1 | failed on exactly that check |
| T2V-R1, R2: no image given; another `PATH` | 2 | refused |
| T2C-A: converts offline | 0 | passed: one A4 page, the text, fonts embedded; 0 denials; the dedicated profile written; no new `~/Library` entry |
| T2C-B: the stand-in tries a network connection | 0 | passed, with **1 denial counted by the conversion's process**, target `network-outbound remote:*:9` |
| T2C-C, D: no PDF written; a Letter page | 1 | failed on the conversion, then on the PDF |
| T2C-E: an unsigned app, the real tools | 1 | the signature, the Team ID and Gatekeeper fail |
| T2C-R1 to R3: the sandbox profile, the test document or the export differs | 2 | refused |

**Every scenario also checked:**
- the exit code;
- exactly the expected failed checks;
- no home path in either trace;
- writes only to the trace (plus, for T2C, the output and the dedicated profile);
- for T2V, nothing left mounted.

**Result: 30 of 30 scenarios, 131 of 131 checks.** The export stayed clean.

**Not covered offline:**
- the real npm download and its integrity checks;
- the real LibreOffice image, its signature and notarisation;
- LibreOffice's own behaviour under the sandbox.

T1-2, T2-1 and T2-3 show those for the first time.

## 11. The blocks, checked offline

| Check | Result |
|---|---|
| `zsh -n` on each of the six blocks | all parse |
| The owner-block rules | no `!` or `#` in any block; every variable braced; no user name, no secret |
| T1-1, run for real (offline) | three `OK` lines (`package.json`, `package-lock.json`, `t1_check.py`), then `node_modules: No such file or directory` |
| T1-2, with a stand-in for `npm` and the folder pointed at a scratch copy | the arguments exactly as in section 3.3, the marker made, the log written through `sed` and `tee`; the environment `HOME` and `PATH=/usr/local/bin:/usr/bin:/bin` |
| T1-3, with a stand-in interpreter | exactly `HOME LC_ALL PATH`, and the arguments as designed |
| T2-1: the checksum line run for real, the helper replaced by the stand-in | `…/t2_convert_check.py: OK`; `HOME LC_ALL PATH` with `PATH=/usr/bin:/bin`; `verify-dmg` with the official SHA-256, the version and the Team ID |
| T2-2, revised to be fail-closed (section 15), with `mkdir`, `hdiutil`, `ditto` and `rmdir` replaced by stand-ins that only print | Five paths: (S0) the real block with no image in `Downloads`: the checksum `FAILED`, nothing after it; (S1) a correct stand-in image: the checksum `OK`, then the mount point, mount, copy, detach and clean-up, in that order; (S2) the app already there: only `STOP`; (S3) the mount failing: no copy, no detach, the mount point removed; (S4) the copy failing: still detached and cleaned up |
| T2-3, with the stand-in | `check-installed` with the sandbox profile's and the test document's SHA-256, and the export's digest |

The npm stand-in is itself a Python file, so it also showed `LC_CTYPE`: Python adds that by itself when no locale is set
(PEP 538). The real `npm` is Node and receives exactly `HOME` and `PATH`. The checkers set `LC_ALL`, so they see exactly
their three names, as the rehearsal confirmed.

## 12. Risks

| Risk | Mitigation |
|---|---|
| A package on the registry differs from the lock | npm verifies every tarball's sha512 and stops on a mismatch; T1-3 then fails |
| npm tries another host | the check fails on any host but `registry.npmjs.org` |
| The LibreOffice image is not the official one | the official SHA-256, the signature, the Team ID and Gatekeeper's notarisation are each checked before installing |
| The Team ID is wrong in this report | the check stops on a difference, and nothing is installed; the value is then settled from an official source |
| LibreOffice does not run under the sandbox | check-installed shows it before any CV run; then C2 v2's design changes, with its own review |
| Gatekeeper blocks the first headless start | check-installed shows it; stop and decide (section 4.5) |
| `sandbox-exec` disappears in a later macOS | tested on 27.0.1; the C2 v2 helper would refuse to run without the sandbox |
| Two new checkers outside the product (177 and 277 lines) | quoted in full; 30 scenarios; pinned by SHA-256, which each trace records |

## 13. Open items, outside this package

- **C2 v2** (section 5.3), after check-installed passes.
- **The default LibreOffice profile's path** is not confirmed by an official page: the wiki refused automated reading.
  check-installed records what actually appears.
- **The Team ID's official source:** today the value comes from LibreOffice's bug tracker, and the check confirms it on
  the real app.

## 14. Files, commands and evidence of this preparation

- **Changed:**
  - this report;
  - `docs/v2/43_MINIMAL_GO_LIVE_PLAN.md` (section 6 status, section 10 item 6);
  - `docs/v2/README.md` (the index row).
  - No product code.
- **Outside git,** in `build/p52-item4/`, all pinned:
  - `package.json` and `package-lock.json`;
  - `t1/user.npmrc` and `t1/global.npmrc`;
  - `t2/c2-offline.sb` and `t2/synthetic-a4.docx`;
  - `helper/t1_check.py` and `helper/t2_convert_check.py`.
- **In the notes folder,** `p53-tools/`: the checkers, the rehearsal (`rehearse_t1t2.py`, `rehearse_t2_entry.py`),
  `SHA256SUMS`, the log, the results, seven example traces, and copies of the pinned files.
- **Commands run, all offline:**
  - the lock closure from `git show bcab860:package-lock.json`;
  - the sandbox tests (a closed loopback port, local Unix sockets, the DNS daemon's socket);
  - a macOS log query for the denials;
  - the npm dry run in the sandbox;
  - the `cupsfilter` PDF test;
  - `ruff` on both checkers (clean);
  - the rehearsal, twice (the first stopped on a bug in the harness itself);
  - the block checks (section 11).
- **Web pages read,** HTML only, through a fetch agent:
  - `libreoffice.org/download/download-libreoffice/?type=mac-aarch64`;
  - `libreoffice.org/download/release-notes/`;
  - `download.documentfoundation.org/libreoffice/stable/` and its `26.8.3`, `26.2.7` and `25.8.7` `mac/aarch64/`
    listings and the three main images' `.mirrorlist` pages;
  - LibreOffice help: `online_update.html`, `start_parameters.html`, `profile.html`, `01010300.html`,
    `profile_safe_mode.html`;
  - the wiki's `UserProfile` page (refused automated reading).
- **Two web searches:** the current version, and the Document Foundation's signing identity.

## 15. The P4.4 session's review (26 Nov 2026)

**Verdict:** correct. T1 is ready for the owner's approval; T2 waited for one text-only fix to block T2-2, now made. The
review approves nothing. It also checked `51f6e16` (C1 done): neither diff holds UUIDs, IDs, a team name, a ref, email
addresses or home paths.

**What it checked itself:**
- **The hashes:** `package.json` `27b99fe7`, `package-lock.json` `2c8b949f`, both empty npm settings files `e3b0c442`,
  `c2-offline.sb` `a0526421`, `synthetic-a4.docx` `58bc6ab4`, `t1_check.py` `ee2e8072` and `t2_convert_check.py`
  `0ce6f9f3`. Appendices A and B are byte-identical to the checkers.
- **T1's pins:** it recomputed `docx` 9.8.1's closure itself from the root lock at `bcab860`, in npm's resolution order. It
  is exactly the 22 entries, identical in version, `resolved`, integrity, license and dependencies:
  - all sha512, all from `registry.npmjs.org`;
  - no `hasInstallScript`, and none dev, optional or peer;
  - `bin` only in `docx/node_modules/nanoid` and `xml-js`;
  - lock version 3; `package.json` has one dependency and no scripts.
- **T2's version and checksum:** a fetch agent read the official mirrorlist page (no binary downloaded): 297,813,809
  bytes, SHA-256 `58601808…95ae`. The release notes call 26.2.7 the mature version recommended for enterprises.
- **The sandbox P3, run itself on this Mac:**
  - TCP and UDP to `127.0.0.1:9`: refused, and sent, outside; a permission error inside;
  - Node: `EPERM`;
  - a named Unix socket works, and `localhost` resolves;
  - a bare connection to the DNS daemon works outside and is denied inside, with no lookup made;
  - macOS logged the 3 denials.
- **The checkers:**
  - T1 runs only `node -e`, and writes its traces with "x" (never overwriting), the home folder redacted in both;
  - T2 checks the signature and the Team ID with a Developer ID authority, then Gatekeeper's "Notarized Developer ID";
  - it mounts read-only inside the build folder, and always detaches;
  - the sandboxed conversion has a timeout and is killed when it runs over; pdfplumber reads the PDF.

**Its findings, and what was done:**

| | Finding | Done |
|---|---|---|
| 1 | **Block T2-2 was not fail-closed.** Its first line, `ls -d /Applications/LibreOffice.app`, was meant as a stop, but a pasted block runs the following lines anyway, so `ditto` could copy over an existing app. Also re-check the image's SHA-256 just before mounting, to close the gap after the check | **Applied** (section 9; the checkers unchanged). Line 1 prints STOP if the app exists. Line 2 runs only when it does not: the checksum again, then the mount point, the read-only mount and the copy, each only after the one before succeeded. The image is detached whenever it was mounted, and the mount point removed whenever it was made. The suggested `[ ! -e … ]` was replaced by `[[ -e … ]] &&` and `[[ -e … ]] \|\|`, which keeps the blocks free of `!`. Re-checked: `zsh -n`, no `!` or `#`, and the five dry-run paths in section 11 |
| 2 | Minor: the Team ID 7P5S3ZLCN7 comes from a 2020 tracker entry. The check is fail-closed, so a wrong value can only stop the install, never let a bad one through | **Noted**; no change |
| 3 | Minor, for C2 v2: on a timeout, T2's checker kills only the direct `soffice` process. If LibreOffice leaves helper processes, v2 should end the whole process group | **Noted for C2 v2:** start the conversion in its own process group and end the group on a timeout |
| 4 | Notes: Gatekeeper's check and the first launch may contact Apple outside the sandbox (documented); C2 v2 is still to come | **Noted** |

**Unchanged by this review:**
- both checkers (`ee2e8072…`, `0ce6f9f3…`) and every pinned file;
- blocks T1-1 to T1-3, T2-1 and T2-3;
- the rehearsal result.

**Next:** the owner's approval of T1; T2's approval after this fix.

## 16. The owner's T1 approval (26 Nov 2026)

Given in the P4.4 session and relayed to the builder.

| | |
|---|---|
| The question | "Approve T1: install the docx library (22 pinned packages from npm)?" |
| The owner's words | "Approve T1" |
| When | about 14:12 (+08), checked with `date` |

- **The commands:** the P4.4 session gives the owner blocks T1-1, T1-2 and T1-3 exactly as in this report at `486d053`. The
  owner runs them in their own Terminal.
- **Before the run:** `build/p52-item4/node_modules` does not exist, and `t1/` holds only the two empty npm settings files.
- **The trace:** the P4.4 session reads the `t1-check_<stamp>` trace itself and relays the facts. A record of the run
  follows in its own section, from those facts only.
- **While T1 runs,** the builder runs nothing and changes no block or pinned file.
- **The approval covers T1 only.** T2 needs its own approval.

## 17. T1 done, as expected (26 Nov 2026)

**Recorded from the P4.4 session's reading** of the trace and of npm's log, and cross-checked by the builder against the
same files. The owner's words: "T1 done".

**Result:** `PASSED`, with all eight checks ok.
- **Trace:** `private/internpilot2/live_evidence/t1-check_20261126T061300Z.txt` and `.json`.
- **The helper:** `ee2e8072…`, the reviewed one.

| Check | Recorded |
|---|---|
| Pinned files | `package.json` and `package-lock.json` as in section 3.2 |
| Packages | 22 installed, 22 in the lock; 0 wrong, missing or extra |
| Install scripts | none declared; no native builds |
| No program links | `node_modules/.bin` absent |
| Requests | 22 GET, only `registry.npmjs.org`, all HTTP 200, exactly the lock's 22 tarballs |
| The builder resolves `docx` | 9.8.1, from `build/p52-item4/node_modules` |
| Export unchanged | digest `a772de79…`; no `node_modules` inside the export |
| Home npm folder untouched | 0 files under `~/.npm` newer than the marker |

**npm's log** (`t1/npm-ci.log`, 46 lines):
- 22 `http cache … (cache hit)` lines, 0 to 1 ms each. These are npm's own lookups in its new, dedicated cache during the
  run, not network requests.
- 22 `http fetch GET 200 … (cache miss)` lines, one per tarball.
- `added 22 packages in 771ms`.
- No warning and no error.

**Times and sizes:**
- The marker at 14:12:55 (+08); the log, the cache and `node_modules` at 14:12:56.
- `node_modules` 14 MB (19 top-level entries); `t1/npm-cache` 3.1 MB.
- `t1/npm-logs` holds one debug log.

**Against section 3.3's expectations, every item matched:**
- 22 GET to the one host, all 200;
- "added 22 packages";
- nothing written outside the build folder.

**What it changes:**
- C2's tool line will now show `docx 9.8.1`.
- CVs still need LibreOffice (T2), so until then a C2 run would still hold CVs back.

**Next:** T2's own approval.

## 18. The owner's T2 approval (26 Nov 2026)

Given in the P4.4 session and relayed to the builder.

| | |
|---|---|
| The question | "Approve T2: download and install LibreOffice 26.2.7?" |
| The owner's words | "Approve T2" |
| When | about 14:14 (+08), checked with `date` |

- **The steps:** the P4.4 session gives the owner, exactly as in this report (the blocks unchanged since `486d053`):
  - step T2-0, the browser download;
  - block T2-1, the check of the download;
  - block T2-2, the fail-closed install;
  - block T2-3, the check of the installed app and the offline conversion.

  The owner runs them in their own Terminal.
- **Before T2:**
  - no `/Applications/LibreOffice.app`;
  - no LibreOffice file in `Downloads`;
  - `t2/` holds only `c2-offline.sb` and `synthetic-a4.docx`;
  - no T2 trace yet.
- **The traces:** the P4.4 session reads the `t2-verify_<stamp>` and `t2-check_<stamp>` traces itself and relays the facts.
  A record of the run follows in its own section, from those facts only.
- **While T2 runs,** the builder runs nothing and touches neither the build folder nor `/Applications`.
- **The approval covers T2.** C2 v2, and C2's run, each need their own approval.

## 19. T2: LibreOffice installed, and the offline conversion works; both checks failed on the version only; one deviation (26 Nov 2026)

**Recorded from the P4.4 session's reading** of the three traces and of the owner's paste. The builder cross-checked the
traces' result fields. The owner's words "T2 done" have not been given.

| Trace | Time (+08) | Result | Why |
|---|---|---|---|
| `t2-verify_20261126T061525Z` | 14:15:25 | `REFUSED` | the image was "not found": block T2-1 ran before the download |
| `t2-verify_20261126T062032Z` | 14:20:32 | `FAILED` | one line only: the version 26.2.7.3, expected 26.2.7 |
| `t2-check_20261126T062134Z` | 14:21:34 | `FAILED` | the same line only |

All three ran the reviewed helper `0ce6f9f3…`, and no JSON trace holds a home path.

### 19.1 The sequence

1. **14:15:25:** block T2-1 ran before the download and was refused ("not found"). Block T2-2, pasted next, **stopped at
   its checksum line** ("FAILED open or read"): nothing was mounted or installed. The fail-closed revision (section 15)
   worked as designed.
2. The owner downloaded the image.
3. **14:20:32:** block T2-1 again (section 19.2). `FAILED` on the version line only.
4. **A deviation:** the owner then ran block T2-2 although T2-1 had said `FAILED`. Section 9 says "Anything else: stop, and
   install nothing".
   - T2-2 re-checked the image's checksum (`OK`), mounted it read-only, copied the app with `ditto`, and detached the image
     ("disk4" ejected). `/Applications/LibreOffice.app` now exists.
   - **The actual risk was nil.** The only failed check was the version label; the checksum (the root of trust: the
     official SHA-256), the signature, the Team ID and the notarisation all passed.
   - **The evidence** is the owner's paste, which the P4.4 session read.
5. **14:21:34:** block T2-3 (section 19.3). `FAILED` on the same version line only.

### 19.2 The download (`t2-verify_20261126T062032Z`)

| Check | Recorded |
|---|---|
| The download's checksum | ok: `LibreOffice_26.2.7_MacOS_aarch64.dmg`, 297,813,809 bytes, SHA-256 `58601808…95ae`, the official value |
| Mounted read-only | ok, hidden from Finder |
| The contents | ok: `.DS_Store`, `.background`, `Applications`, `LICENSEs`, `LibreOffice.app`, `READMEs`; no other app or installer |
| The version | **FAILED: 26.2.7.3, expected 26.2.7** (bundle `org.libreoffice.script`). The expectation was wrong (section 20) |
| The code signature | ok: deep, strict |
| The Team ID | ok: `7P5S3ZLCN7`, "Developer ID Application: The Document Foundation (7P5S3ZLCN7)". This confirms the 2020 value |
| Gatekeeper | ok: accepted, "Notarized Developer ID" |
| Detached | ok |

### 19.3 The installed app and the conversion (`t2-check_20261126T062134Z`)

| Check | Recorded |
|---|---|
| The version | **FAILED: 26.2.7.3, expected 26.2.7** (section 20) |
| The code signature | ok |
| The Team ID | ok: `7P5S3ZLCN7`. Authority chain: The Document Foundation, then the Developer ID Certification Authority, then Apple Root CA |
| Gatekeeper | ok: accepted, "Notarized Developer ID" |
| The download flag (quarantine) | set on the installed app |
| The conversion, in the sandbox | ok: exit 0 after 8.2 s; the PDF written |
| The PDF | ok: 1 page, A4, the expected text, fonts embedded (1); SHA-256 `c0d1091b…` |
| Network attempts denied by the sandbox | **0** by the conversion process and 0 by other `soffice` processes (log query exit 0) |
| The dedicated profile | 49 files under `t2/lo-profile-20261126T062134Z` (top level `.lock`, `cache`, `user`) |
| New entries in `~/Library` | none. The P4.4 session also found no LibreOffice entry in `~/Library/Application Support` |

### 19.4 What T2 shows

- **The install:** LibreOffice 26.2.7 (bundle version 26.2.7.3) is installed from the official image. Before installing, it
  passed the checksum, the signature, the Team ID 7P5S3ZLCN7 and the notarisation.
- **Headless conversion works inside the deny-network sandbox P3,** with a dedicated profile, in 8.2 s. macOS logged no
  denial, so **LibreOffice made no network attempt** during the conversion.
- **The first headless start was not blocked,** with the download flag set, so section 4.5's contingency was not needed.
- **No default LibreOffice profile was made** in `~/Library`. The side effects stayed in the build folder and
  `/Applications`.
- **Open:**
  - the owner's "T2 done";
  - a clean `PASSED` record: a re-run of block T2-3 with the corrected version, offered by the P4.4 session, its own
    go-ahead.

## 20. Correction: the expected version (appended; the blocks stay as they ran)

- **What was wrong.** The expected version "26.2.7" was the builder's error. It appears in sections 4.1, 4.2 and 4.4 and in
  blocks T2-1 and T2-3. The app's `CFBundleShortVersionString` and `CFBundleVersion` for the official 26.2.7 release are
  both **26.2.7.3**, because LibreOffice's bundle carries the build number.
- **Why 26.2.7.3 is the official release:** the image's SHA-256 equals the official 26.2.7 file's (`58601808…95ae`).
- **The value to expect is `26.2.7.3`.** Blocks T2-1 and T2-3 are kept as they ran. A re-run of T2-3 passes
  `--expect-version 26.2.7.3` in place of `26.2.7`, and nothing else changes. No checker changes.
- **The lesson:** take an expected version from the published file itself, its `Info.plist`, not from the release's name.

## 21. Correction: what the denial log shows (appended; section 19 stays as written)

- **What was over-stated.** Section 19.4 says that because macOS logged no denial, "LibreOffice made no network attempt"
  during the conversion. The log cannot show that.
- **Why:** preparing C2 v2 showed that macOS's log of sandbox denials is best-effort (report 54, section 4).
  - In tests where both probe connections were refused every time, the two denials were logged sometimes twice and
    sometimes not at all.
  - C2 v2's rehearsal run A logged 0 of the 2.
- **What T2 does show is unchanged:**
  - the conversion worked inside the deny-network sandbox P3;
  - no denial was logged. The "0" in section 19.3's table means none were logged, not that none happened;
  - any attempt would have been refused by the sandbox either way. So the result stands: LibreOffice converts offline
    inside P3.
- **For later runs:** C2 v2 proves the sandbox is active in each run with two probes. Its trace gives the log's denials
  together with how many of the two known probe denials the log caught.

## 22. T2 done, as expected, after the corrected re-check (26 Nov 2026)

**Recorded from the P4.4 session's reading of the trace.** The builder cross-checked the trace's text and its result
fields.
- **The owner's words:**
  - "Yes, re-run it", about 14:24 (+08), accepting the P4.4 session's offer of one formal re-run (section 19.4);
  - then "Re-check done", about 14:29.
- **The block:** T2-3 exactly as in section 9, with `--expect-version 26.2.7.3` in place of `26.2.7` (section 20).
  - The P4.4 session put the `R`, `B` and `PY` lines and the helper's checksum line in front of it, so that it would run
    in any window.
  - Nothing else changed. The checker is the reviewed `0ce6f9f3…`.
- **This approves nothing further.**

### 22.1 The re-check (`t2-check_20261126T062856Z`, 14:28:56 +08): `PASSED`

| Check | Recorded |
|---|---|
| The version | ok: 26.2.7.3, expected 26.2.7.3 (bundle `org.libreoffice.script`) |
| The code signature | ok: valid on disk, deep, strict |
| The Team ID | ok: `7P5S3ZLCN7`, "Developer ID Application: The Document Foundation (7P5S3ZLCN7)"; the same authority chain as in section 19.3 |
| Gatekeeper | ok: accepted, "Notarized Developer ID" |
| The download flag (quarantine) | still set on the installed app |
| The conversion, in the sandbox | ok: exit 0 after 3.7 s; the PDF written |
| The PDF | ok: 1 page, A4, the expected text, fonts embedded (1); SHA-256 `8e5fbc9c…` (a new file; the first run's was `c0d1091b…`) |
| Denials logged during the conversion | 0 by the conversion process and 0 by other `soffice` processes; targets none (log query exit 0). This means none were logged (section 21) |
| The dedicated profile | 49 files under `t2/lo-profile-20261126T062856Z` (top level `.lock`, `cache`, `user`), a second test folder beside `t2/lo-profile-20261126T062134Z` |
| New entries in `~/Library` | none. `~/Library/Application Support` still holds no LibreOffice entry: the P4.4 session's check, and the builder's names-only listing agrees |

### 22.2 T2's outcome

- **T2 is done, as expected.**
  - LibreOffice 26.2.7 (bundle 26.2.7.3), from the official image, passes every check of the installed app.
  - It converts offline inside the deny-network sandbox P3, with a dedicated profile.
- **The record stays whole:**
  - the first checks failed only on the wrong expected version (sections 19 and 20);
  - the deviation stays recorded (section 19.1, step 4);
  - the corrected re-check passed.
- **The side effects, all in places section 6 names:**
  - `/Applications/LibreOffice.app`;
  - two test profile folders and two output folders in `build/p52-item4/t2/`;
  - nothing in `~/Library`.

  Section 6 gives the uninstall.
- **Next on the CV path:** C2 v2 (report 54, for the P4.4 session's review), the owner's postings file, then C2's own
  approval.

## Appendix A: `t1_check.py` (SHA-256 `ee2e807231900e84c6cb14ae5d081c283873c3dbbc26e799e5bf7ce85ca1a58a`)

```python
#!/usr/bin/env python3
"""T1 check (docs/v2/53): after `npm ci`, prove the docx library was installed exactly as pinned, and record a trace.

Owner-run, offline, read-only. It reads the T1 folder (package.json, package-lock.json, node_modules, npm's console
log), the export and the names under ~/.npm; it changes nothing. Checks:
  - the two pinned files' SHA-256;
  - every package of the lock installed at its path, with its name and version, and nothing else;
  - no installed package declares an install script (with --ignore-scripts none would run anyway);
  - npm's log: only GET requests, only to registry.npmjs.org, each HTTP 200, exactly the lock's tarballs;
  - the export's CV builder resolves docx 9.8.1 from this T1 folder;
  - the export's digest unchanged and no node_modules inside it;
  - nothing written under ~/.npm since the marker the block made before `npm ci`.
Exit codes: 0 every check passed, 1 a check failed, 2 refused (an input missing).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

REGISTRY_HOST = "registry.npmjs.org"
ENV_NAMES = {"HOME", "LC_ALL", "PATH"}
INSTALL_SCRIPTS = ("preinstall", "install", "postinstall", "prepare")
FETCH = re.compile(r"http fetch (\w+) (\d{3}) (\S+)")
JS = ("const path=require('path'),fs=require('fs');const m=require.resolve('docx');let d=path.dirname(m);"
      "for(let i=0;i<8;i++){const f=path.join(d,'package.json');if(fs.existsSync(f)){const j=JSON.parse("
      "fs.readFileSync(f,'utf8'));if(j.name==='docx'){process.stdout.write(String(j.version)+' '+d);break}}d=path.dirname(d)}")


class Refused(Exception):
    pass


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def export_digest(export: Path) -> str:
    """As in reports 51 and 52: SHA-256 over sorted (relative path, NUL, file SHA-256, newline)."""
    rels = sorted(p.relative_to(export).as_posix() for p in export.rglob("*") if p.is_file() and not p.is_symlink())
    h = hashlib.sha256()
    for rel in rels:
        h.update(rel.encode() + b"\0" + _sha(export / rel).encode() + b"\n")
    return h.hexdigest()


def installed_packages(nm: Path) -> dict[str, dict[str, Any]]:
    """Every package root under node_modules (scoped or not, nested or not) -> its package.json."""
    out: dict[str, dict[str, Any]] = {}

    def walk(base: Path, rel: str) -> None:
        if not base.is_dir():
            return
        for child in sorted(base.iterdir()):
            if child.name.startswith("."):
                continue
            roots = sorted(child.iterdir()) if child.name.startswith("@") and child.is_dir() else [child]
            for root in roots:
                pj = root / "package.json"
                if root.is_dir() and pj.is_file():
                    key = f"{rel}/{root.relative_to(base).as_posix()}"
                    out[key] = json.loads(pj.read_text(encoding="utf-8"))
                    walk(root / "node_modules", f"{key}/node_modules")

    walk(nm, "node_modules")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, help="repository folder whose private/ holds live_evidence/")
    ap.add_argument("--tools", required=True, help="the T1 folder (build/p52-item4)")
    ap.add_argument("--export", required=True)
    ap.add_argument("--expect-digest", required=True)
    ap.add_argument("--expect-package-sha", required=True)
    ap.add_argument("--expect-lock-sha", required=True)
    ap.add_argument("--log", required=True, help="npm's console log of the install")
    ap.add_argument("--marker", required=True, help="the file the block made just before npm ci")
    a = ap.parse_args(argv)
    root, tools, export = Path(a.root).resolve(), Path(a.tools).resolve(), Path(a.export).resolve()
    evidence = root / "private" / "internpilot2" / "live_evidence"
    if not evidence.is_dir():
        print("REFUSED: private/internpilot2/live_evidence/ was not found under --root")
        return 2
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    home = os.environ.get("HOME", "")
    lines: list[str] = []
    data: dict[str, Any] = {"trace_version": 1, "stamp": stamp, "helper_sha256": _sha(Path(__file__).resolve()), "checks": []}

    def say(text: str) -> None:
        text = text.replace(home, "~") if home else text
        lines.append(text)
        print(text)

    def check(name: str, ok: bool, detail: str) -> None:
        data["checks"].append({"check": name, "ok": bool(ok), "detail": detail})
        say(f"check {name}: {'ok' if ok else 'FAILED'} ({detail})")

    say(f"T1 check (report 53), trace t1-check_{stamp}; helper sha256 {data['helper_sha256']}")
    verdict, code = "REFUSED", 2
    try:
        if not (sys.flags.isolated and sys.dont_write_bytecode):
            raise Refused("run with python -I -B")
        if set(os.environ) != ENV_NAMES:
            raise Refused("environment names differ (values not shown)")
        for f in (tools / "package.json", tools / "package-lock.json", Path(a.log), Path(a.marker)):
            if not f.is_file():
                raise Refused(f"missing: {f.name}")
        check("pinned files", _sha(tools / "package.json") == a.expect_package_sha and
              _sha(tools / "package-lock.json") == a.expect_lock_sha, "package.json and package-lock.json against report 53")
        lock = json.loads((tools / "package-lock.json").read_text(encoding="utf-8"))
        want = {p: e for p, e in lock["packages"].items() if p}
        have = installed_packages(tools / "node_modules")
        wrong = [p for p, e in want.items() if p not in have or have[p].get("version") != e["version"]
                 or have[p].get("name") != p.rsplit("node_modules/", 1)[1]]
        extra = sorted(set(have) - set(want))
        check("packages", not wrong and not extra and len(have) == len(want),
              f"{len(have)} installed, {len(want)} in the lock; wrong or missing {len(wrong)}; extra {len(extra)}")
        data["packages"] = sorted(f"{p.rsplit('node_modules/', 1)[1]}@{have[p].get('version')}" for p in have)
        scripts = sorted(f"{p.rsplit('node_modules/', 1)[1]}:{s}" for p, j in have.items()
                         for s in INSTALL_SCRIPTS if s in (j.get("scripts") or {}))
        gyp = sorted(p.rsplit("node_modules/", 1)[1] for p in have if (tools / p / "binding.gyp").is_file())
        check("install scripts", not scripts and not gyp,
              f"declared: {', '.join(scripts) or 'none'}; native builds: {', '.join(gyp) or 'none'}")
        check("no program links", not (tools / "node_modules" / ".bin").exists(), "node_modules/.bin absent (--no-bin-links)")
        fetched = [m.groups() for m in (FETCH.search(x) for x in Path(a.log).read_text(encoding="utf-8").splitlines()) if m]
        hosts = sorted({(urlsplit(u).hostname or "") for _, _, u in fetched})
        bad = [(meth, st) for meth, st, _ in fetched if meth != "GET" or st != "200"]
        urls = {u for _, _, u in fetched}
        resolved = {e["resolved"] for e in want.values()}
        data["requests"] = {"count": len(fetched), "hosts": hosts, "not_get_or_not_200": len(bad),
                            "distinct_urls": len(urls), "lock_tarballs": len(resolved)}
        check("requests", hosts == [REGISTRY_HOST] and not bad and urls == resolved,
              f"{len(fetched)} GET lines, hosts {hosts}, all 200: {not bad}, "
              f"exactly the lock's {len(resolved)} tarballs: {urls == resolved}")
        builder = export / "packages" / "cv-builder"
        r = subprocess.run(["node", "-e", JS], cwd=builder, capture_output=True, text=True, timeout=30, check=False)
        ver, _, where = r.stdout.strip().partition(" ")
        inside = bool(where) and Path(where).resolve().is_relative_to(tools / "node_modules")
        data["docx"] = {"version": ver or None, "from_t1_folder": inside}
        check("builder resolves docx", ver == "9.8.1" and inside,
              f"version {ver or 'none'}; from build/p52-item4/node_modules: {inside}")
        digest = export_digest(export)
        check("export unchanged", digest == a.expect_digest and not (export / "node_modules").exists(),
              f"digest {digest[:8]}…; no node_modules inside the export")
        npmdir = Path(home) / ".npm"
        mark = Path(a.marker).stat().st_mtime
        newer = [p for p in npmdir.rglob("*") if p.lstat().st_mtime > mark] if npmdir.is_dir() else []
        check("home npm folder untouched", not newer, f"{len(newer)} files under ~/.npm newer than the marker")
        ok = all(c["ok"] for c in data["checks"])
        verdict, code = ("PASSED", 0) if ok else ("FAILED", 1)
        return code
    except Refused as e:
        say("REFUSED: " + str(e))
        return 2
    finally:
        data["verdict"], data["exit_code"] = verdict, code
        say(f"RESULT: {verdict}")
        say(f"trace files: private/internpilot2/live_evidence/t1-check_{stamp}.txt and .json")
        with open(evidence / f"t1-check_{stamp}.txt", "x", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        body = json.dumps(data, indent=1, sort_keys=True)
        with open(evidence / f"t1-check_{stamp}.json", "x", encoding="utf-8") as f:
            f.write(body.replace(home, "~") if home else body)


if __name__ == "__main__":
    sys.exit(main())
```

## Appendix B: `t2_convert_check.py` (SHA-256 `0ce6f9f3e472bcdd09206b7a8f50cdac9c6724d3fa9345e819a4c2bfd523a9ff`)

```python
#!/usr/bin/env python3
"""T2 checks (docs/v2/53): the LibreOffice download before installing, and the installed app with one offline conversion.

Owner-run, in the owner's own Terminal, under `env -i`. Two modes:

  verify-dmg       the downloaded disk image: its SHA-256 against the official value; mounted read-only and hidden from
                   Finder; its top level (LibreOffice.app only, no installer); the app's version, code signature,
                   Team ID and Gatekeeper's assessment; always detached afterwards.
  check-installed  /Applications/LibreOffice.app: version, code signature, Team ID, Gatekeeper's assessment; then a
                   synthetic A4 DOCX converted to PDF by LibreOffice headless, inside the deny-network sandbox profile,
                   with a dedicated LibreOffice user profile folder; the PDF checked (one A4 page, the expected text,
                   fonts embedded, with the export's own CV-check function); the sandbox's network denials for the
                   conversion counted from macOS's log; new LibreOffice entries in ~/Library listed by name.

Gatekeeper's assessment (spctl) is macOS's own check and may ask Apple about the notarisation ticket; it runs outside
the sandbox. Nothing else here contacts anything. The trace (counts, versions, IDs, names; no document text) goes to
private/internpilot2/live_evidence/. Exit codes: 0 every check passed, 1 a check failed, 2 refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ENV_NAMES = {"HOME", "LC_ALL", "PATH"}
TEXT = "InternPilot T2 conversion test page"
A4 = (595.3, 841.9)
LIBRARY_DIRS = ("Application Support", "Preferences", "Caches", "Saved Application State", "Containers",
                "Group Containers", "HTTPStorages", "WebKit", "Logs")
CONVERT_TIMEOUT_S = 300


class Refused(Exception):
    pass


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_digest(export: Path) -> str:
    """As in reports 51 and 52: SHA-256 over sorted (relative path, NUL, file SHA-256, newline)."""
    rels = sorted(p.relative_to(export).as_posix() for p in export.rglob("*") if p.is_file() and not p.is_symlink())
    h = hashlib.sha256()
    for rel in rels:
        h.update(rel.encode() + b"\0" + _sha(export / rel).encode() + b"\n")
    return h.hexdigest()


def run(cmd: list[str], timeout: int = 120) -> tuple[int, str]:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    return r.returncode, (r.stdout + r.stderr)


def app_checks(app: Path, version: str, team: str, check) -> dict[str, Any]:
    info: dict[str, Any] = {}
    plist = app / "Contents" / "Info.plist"
    if not plist.is_file():
        check("app present", False, f"{app.name}/Contents/Info.plist not found")
        return info
    with open(plist, "rb") as f:
        pl = plistlib.load(f)
    info["version"], info["bundle_id"] = pl.get("CFBundleShortVersionString"), pl.get("CFBundleIdentifier")
    check("version", info["version"] == version, f"{info['version']} (expected {version}); bundle {info['bundle_id']}")
    rc, out = run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app)], 600)
    check("code signature", rc == 0, "valid on disk, deep, strict" if rc == 0 else out.strip().splitlines()[-1][:160])
    rc, out = run(["/usr/bin/codesign", "-dv", "--verbose=4", str(app)])
    tid = re.search(r"^TeamIdentifier=(\S+)", out, re.M)
    auth = re.findall(r"^Authority=(.+)$", out, re.M)
    info["team"], info["authority"] = tid.group(1) if tid else None, auth
    check("Team ID", info["team"] == team and any(a.startswith("Developer ID Application:") for a in auth),
          f"{info['team']} (expected {team}); {auth[0] if auth else 'no authority'}")
    rc, out = run(["/usr/sbin/spctl", "--assess", "--type", "execute", "-vv", str(app)])
    src = re.search(r"source=(.+)", out)
    info["gatekeeper"] = (src.group(1).strip() if src else None, rc)
    check("Gatekeeper", rc == 0 and "accepted" in out and bool(src) and "Notarized Developer ID" in src.group(1),
          f"{'accepted' if rc == 0 else 'rejected'}; source {src.group(1).strip() if src else 'not shown'}")
    rc, _ = run(["/usr/bin/xattr", "-p", "com.apple.quarantine", str(app)])
    info["quarantine_flag"] = rc == 0
    return info


def library_entries(home: Path) -> set[str]:
    out: set[str] = set()
    for d in LIBRARY_DIRS:
        base = home / "Library" / d
        if base.is_dir():
            for p in base.iterdir():
                if "libreoffice" in p.name.lower():
                    out.add(f"{d}/{p.name}")
    return out


def denials(start: str, end: str, pid: int) -> dict[str, Any]:
    rc, out = run(["/usr/bin/log", "show", "--start", start, "--end", end, "--style", "compact", "--predicate",
                   'eventMessage CONTAINS "deny(1) network"'], 300)
    mine = [x for x in out.splitlines() if f"({pid})" in x]
    named = [x for x in out.splitlines() if "soffice" in x.lower() and x not in mine]
    targets = sorted({m.group(1) for x in mine + named for m in [re.search(r"deny\(1\) (network-\S+ \S+)", x)] if m})
    return {"query_exit": rc, "by_the_conversion_process": len(mine), "by_other_soffice_processes": len(named),
            "targets": targets}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("verify-dmg", "check-installed"))
    ap.add_argument("--root", required=True, help="repository folder whose private/ holds live_evidence/")
    ap.add_argument("--expect-version", required=True)
    ap.add_argument("--expect-team", required=True)
    ap.add_argument("--dmg", help="verify-dmg: the downloaded disk image")
    ap.add_argument("--expect-dmg-sha", help="verify-dmg: the official SHA-256")
    ap.add_argument("--t2", required=True, help="the T2 folder (build/p52-item4/t2): the mount point and the test files")
    ap.add_argument("--app", default="/Applications/LibreOffice.app")
    ap.add_argument("--expect-sb-sha", help="check-installed: the sandbox profile's SHA-256")
    ap.add_argument("--expect-docx-sha", help="check-installed: the synthetic document's SHA-256")
    ap.add_argument("--export", help="check-installed: the reviewed export (for the CV-check function)")
    ap.add_argument("--expect-digest", help="check-installed: the export's digest")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    evidence = root / "private" / "internpilot2" / "live_evidence"
    if not evidence.is_dir():
        print("REFUSED: private/internpilot2/live_evidence/ was not found under --root")
        return 2
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = "t2-verify" if a.mode == "verify-dmg" else "t2-check"
    home = os.environ.get("HOME", "")
    lines: list[str] = []
    data: dict[str, Any] = {"trace_version": 1, "mode": a.mode, "stamp": stamp, "checks": [],
                            "helper_sha256": _sha(Path(__file__).resolve())}

    def say(text: str) -> None:
        text = text.replace(home, "~") if home else text
        lines.append(text)
        print(text, flush=True)

    def check(cname: str, ok: bool, detail: str) -> None:
        data["checks"].append({"check": cname, "ok": bool(ok), "detail": detail.replace(home, "~") if home else detail})
        say(f"check {cname}: {'ok' if ok else 'FAILED'} ({detail})")

    say(f"T2 {a.mode} (report 53), trace {name}_{stamp}; helper sha256 {data['helper_sha256']}")
    verdict, code = "REFUSED", 2
    try:
        if not (sys.flags.isolated and sys.dont_write_bytecode):
            raise Refused("run with python -I -B")
        if set(os.environ) != ENV_NAMES or os.environ.get("PATH") != "/usr/bin:/bin":
            raise Refused("the environment must be exactly HOME, LC_ALL and PATH=/usr/bin:/bin (values not shown)")
        if a.mode == "verify-dmg":
            if not (a.dmg and a.expect_dmg_sha):
                raise Refused("verify-dmg needs --dmg and --expect-dmg-sha")
            if not Path(a.t2).is_dir():
                raise Refused("the T2 folder was not found")
            dmg = Path(a.dmg).expanduser().resolve()
            if not dmg.is_file():
                raise Refused(f"not found: {dmg.name}")
            digest = _sha(dmg)
            data["dmg"] = {"file": dmg.name, "bytes": dmg.stat().st_size, "sha256": digest}
            check("download checksum", digest == a.expect_dmg_sha,
                  f"{dmg.name}, {dmg.stat().st_size} bytes, sha256 {digest[:12]}…")
            if digest == a.expect_dmg_sha:
                mnt = Path(a.t2).resolve() / f"mnt-{stamp}"
                mnt.mkdir()
                rc, out = run(["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mnt),
                               str(dmg)], 300)
                try:
                    check("mounted read-only", rc == 0, "hidden from Finder" if rc == 0 else out.strip()[-160:])
                    if rc == 0:
                        top = sorted(p.name for p in mnt.iterdir())
                        installers = [n for n in top if n.lower().endswith((".pkg", ".mpkg", ".app")) and n != "LibreOffice.app"]
                        data["dmg"]["top_level"] = top
                        check("contents", "LibreOffice.app" in top and not installers,
                              f"top level: {', '.join(top)}; other installers or apps: {', '.join(installers) or 'none'}")
                        data["app"] = app_checks(mnt / "LibreOffice.app", a.expect_version, a.expect_team, check)
                finally:
                    if rc == 0:
                        drc, _ = run(["/usr/bin/hdiutil", "detach", str(mnt)], 120)
                        check("detached", drc == 0,
                              "the image is no longer mounted" if drc == 0 else "detach failed: detach it in Finder")
                    if mnt.is_dir() and not any(mnt.iterdir()):
                        mnt.rmdir()
        else:
            for opt in ("expect_sb_sha", "expect_docx_sha", "export", "expect_digest"):
                if not getattr(a, opt):
                    raise Refused(f"check-installed needs --{opt.replace('_', '-')}")
            t2, export = Path(a.t2).resolve(), Path(a.export).resolve()
            sb, docx = t2 / "c2-offline.sb", t2 / "synthetic-a4.docx"
            if export_digest(export) != a.expect_digest:
                raise Refused("the export's digest is not the reviewed one")
            if not (sb.is_file() and _sha(sb) == a.expect_sb_sha and docx.is_file() and _sha(docx) == a.expect_docx_sha):
                raise Refused("the sandbox profile or the synthetic document is not the reviewed one")
            sys.path.insert(0, str(export / "agents" / "src"))
            import pdfplumber  # noqa: E402

            from internpilot.cv import qa  # noqa: E402  (the CV checks' own font test)
            if export / "agents" / "src" not in Path(str(qa.__file__)).resolve().parents:
                raise Refused("the CV-check code was not loaded from the export")
            app = Path(a.app)
            data["app"] = app_checks(app, a.expect_version, a.expect_team, check)
            soffice = app / "Contents" / "MacOS" / "soffice"
            before = library_entries(Path(home))
            profile, outdir = t2 / f"lo-profile-{stamp}", t2 / f"out-{stamp}"
            outdir.mkdir()
            cmd = ["/usr/bin/sandbox-exec", "-f", str(sb), str(soffice), f"-env:UserInstallation=file://{profile}", "--headless",
                   "--norestore", "--nolockcheck", "--convert-to", "pdf", "--outdir", str(outdir), str(docx)]
            start_local = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            t0 = time.monotonic()
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                _o, _e = proc.communicate(timeout=CONVERT_TIMEOUT_S)
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                rc = None
            secs = round(time.monotonic() - t0, 1)
            time.sleep(2)
            end_local = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            pdf = outdir / "synthetic-a4.pdf"
            data["conversion"] = {"exit_code": rc, "seconds": secs, "pdf": pdf.is_file()}
            check("conversion in the sandbox", rc == 0 and pdf.is_file(),
                  f"exit {rc if rc is not None else 'timeout'} after {secs} s; PDF {'written' if pdf.is_file() else 'missing'}")
            if pdf.is_file():
                with pdfplumber.open(pdf) as doc:
                    pages = len(doc.pages)
                    pg = doc.pages[0]
                    a4 = abs(pg.width - A4[0]) < 2 and abs(pg.height - A4[1]) < 2
                    text_ok = TEXT in (pg.extract_text() or "")
                    embedded, nfonts = qa._fonts_embedded(pg)
                data["pdf"] = {"pages": pages, "a4": a4, "text": text_ok, "fonts_embedded": embedded, "fonts": nfonts,
                               "sha256": _sha(pdf)}
                check("PDF", pages == 1 and a4 and text_ok and embedded,
                      f"{pages} page(s); A4 {a4}; the expected text {text_ok}; fonts embedded {embedded} ({nfonts})")
            den = denials(start_local, end_local, proc.pid)
            data["network_denials"] = den
            say(f"network attempts denied by the sandbox during the conversion: {den['by_the_conversion_process']} by the "
                f"conversion process, {den['by_other_soffice_processes']} by other soffice processes; targets: "
                f"{', '.join(den['targets']) or 'none'} (log query exit {den['query_exit']})")
            after = library_entries(Path(home))
            files = [p for p in profile.rglob("*") if p.is_file()] if profile.is_dir() else []
            data["side_effects"] = {"dedicated_profile_files": len(files),
                                    "dedicated_profile_top": sorted(p.name for p in profile.iterdir())
                                    if profile.is_dir() else [],
                                    "library_new": sorted(after - before), "library_before": sorted(before)}
            say(f"dedicated LibreOffice profile: {len(files)} files under t2/lo-profile-{stamp}; new entries in ~/Library: "
                f"{', '.join(sorted(after - before)) or 'none'}")
        ok = bool(data["checks"]) and all(c["ok"] for c in data["checks"])
        verdict, code = ("PASSED", 0) if ok else ("FAILED", 1)
        return code
    except Refused as e:
        say("REFUSED: " + str(e))
        return 2
    finally:
        data["verdict"], data["exit_code"] = verdict, code
        say(f"RESULT: {verdict}")
        say(f"trace files: private/internpilot2/live_evidence/{name}_{stamp}.txt and .json")
        with open(evidence / f"{name}_{stamp}.txt", "x", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        body = json.dumps(data, indent=1, sort_keys=True, default=str)
        with open(evidence / f"{name}_{stamp}.json", "x", encoding="utf-8") as f:
            f.write(body.replace(home, "~") if home else body)


if __name__ == "__main__":
    sys.exit(main())
```

## Appendix C: the T1 pins

`build/p52-item4/package.json` (SHA-256 `27b99fe724c1331c9f53db4b440ca5adf872b576da10d7363391052bff7324b8`):

```json
{
  "name": "internpilot-cv-tools",
  "private": true,
  "description": "The docx library for the approved CV builder (report 53, T1); pinned by package-lock.json",
  "dependencies": {
    "docx": "9.8.1"
  }
}
```

`build/p52-item4/package-lock.json` (SHA-256 `2c8b949f12c739aff4e3e7f83f385c4807f6ff348cccdb9c7707a6eacd155927`):

```json
{
  "name": "internpilot-cv-tools",
  "lockfileVersion": 3,
  "requires": true,
  "packages": {
    "": {
      "name": "internpilot-cv-tools",
      "dependencies": {
        "docx": "9.8.1"
      }
    },
    "node_modules/@types/node": {
      "version": "26.6.6",
      "resolved": "https://registry.npmjs.org/@types/node/-/node-26.6.6.tgz",
      "integrity": "sha512-MzQj+8Kx3XI40OmUAE6Qoh58ZMNstNNMwn2nfd3qWsfe7nDNSqJNzes4njhz6AHwrSHOffSLwXU6yb474Q4aog==",
      "license": "MIT",
      "dependencies": {
        "undici-types": "~8.9.0"
      }
    },
    "node_modules/@types/node/node_modules/undici-types": {
      "version": "8.9.0",
      "resolved": "https://registry.npmjs.org/undici-types/-/undici-types-8.9.0.tgz",
      "integrity": "sha512-KTDyRTYX8sWmKXAikPHHSyc63CRPETMctyjKFupcC6OBLXT3xsN0e9aF7m+mIXutFWpUXuedtowG7iLOzp0kQg==",
      "license": "MIT"
    },
    "node_modules/core-util-is": {
      "version": "1.0.3",
      "resolved": "https://registry.npmjs.org/core-util-is/-/core-util-is-1.0.3.tgz",
      "integrity": "sha512-ZQBvi1DcpJ4GDqanjucZ2Hj3wEO5pZDS89BWbkcrvdxksJorwUDDZamX9ldFkp9aw2lmBDLgkObEA4DWNJ9FYQ==",
      "license": "MIT"
    },
    "node_modules/docx": {
      "version": "9.8.1",
      "resolved": "https://registry.npmjs.org/docx/-/docx-9.8.1.tgz",
      "integrity": "sha512-bv4yDxgiV9aRyh327HG+V36wG0f23wk32SDhXGQpUhnykVtIPaR1K4ISi8E+DYJ7OcRQRkR8Y70QYlSS08V1cA==",
      "license": "MIT",
      "dependencies": {
        "@types/node": "^26.6.2",
        "hash.js": "^1.1.7",
        "jszip": "^3.10.1",
        "nanoid": "^6.0.1",
        "xml": "^1.0.1",
        "xml-js": "^1.6.8"
      },
      "engines": {
        "node": ">=10"
      }
    },
    "node_modules/docx/node_modules/nanoid": {
      "version": "6.0.2",
      "resolved": "https://registry.npmjs.org/nanoid/-/nanoid-6.0.2.tgz",
      "integrity": "sha512-hIvVOb9Qr1p/9CNNLOe0OlWvgx/ziTsVwKN/GDSsuArN2K0wDiafP3s0SWmsm7o2BdnyS8Z9Z64NFBUbn6ziBg==",
      "funding": [
        {
          "type": "github",
          "url": "https://github.com/sponsors/ai"
        }
      ],
      "license": "MIT",
      "bin": {
        "nanoid": "bin/nanoid.js"
      },
      "engines": {
        "node": "^22 || ^24 || >=26"
      }
    },
    "node_modules/hash.js": {
      "version": "1.1.7",
      "resolved": "https://registry.npmjs.org/hash.js/-/hash.js-1.1.7.tgz",
      "integrity": "sha512-taOaskGt4z4SOANNseOviYDvjEJinIkRgmp7LbKP2YTTmVxWBl87s/uzK9r+44BclBSp2X7K1hqeNfz9JbBeXA==",
      "license": "MIT",
      "dependencies": {
        "inherits": "^2.0.3",
        "minimalistic-assert": "^1.0.1"
      }
    },
    "node_modules/immediate": {
      "version": "3.0.6",
      "resolved": "https://registry.npmjs.org/immediate/-/immediate-3.0.6.tgz",
      "integrity": "sha512-XXOFtyqDjNDAQxVfYxuF7g9Il/IbWmmlQg2MYKOH8ExIT1qg6xc4zyS3HaEEATgs1btfzxq15ciUiY7gjSXRGQ==",
      "license": "MIT"
    },
    "node_modules/inherits": {
      "version": "2.0.4",
      "resolved": "https://registry.npmjs.org/inherits/-/inherits-2.0.4.tgz",
      "integrity": "sha512-k/vGaX4/Yla3WzyMCvTQOXYeIHvqOKtnqBduzTHpzpQZzAskKMhZ2K+EnBiSM9zGSoIFeMpXKxa4dYeZIQqewQ==",
      "license": "ISC"
    },
    "node_modules/jszip": {
      "version": "3.10.2",
      "resolved": "https://registry.npmjs.org/jszip/-/jszip-3.10.2.tgz",
      "integrity": "sha512-3l+rb15IOWtUhU0H5MFqES/T6Kh7abYwjosBey/vD6hDt8zoEffkSC5Ws5SGtgVw3gBx2NEbhTeSW1+kWkpyTQ==",
      "license": "(MIT OR GPL-3.0-or-later)",
      "dependencies": {
        "lie": "~3.3.0",
        "pako": "~1.0.2",
        "readable-stream": "~2.3.6",
        "setimmediate": "^1.0.5"
      }
    },
    "node_modules/lie": {
      "version": "3.3.0",
      "resolved": "https://registry.npmjs.org/lie/-/lie-3.3.0.tgz",
      "integrity": "sha512-UaiMJzeWRlEujzAuw5LokY1L5ecNQYZKfmyZ9L7wDHb/p5etKaxXhohBcrw0EYby+G/NA52vRSN4N39dxHAIwQ==",
      "license": "MIT",
      "dependencies": {
        "immediate": "~3.0.5"
      }
    },
    "node_modules/minimalistic-assert": {
      "version": "1.0.1",
      "resolved": "https://registry.npmjs.org/minimalistic-assert/-/minimalistic-assert-1.0.1.tgz",
      "integrity": "sha512-UtJcAD4yEaGtjPezWuO9wC4nwUnVH/8/Im3yEHQP4b67cXlD/Qr9hdITCU1xDbSEXg2XKNaP8jsReV7vQd00/A==",
      "license": "ISC"
    },
    "node_modules/pako": {
      "version": "1.0.11",
      "resolved": "https://registry.npmjs.org/pako/-/pako-1.0.11.tgz",
      "integrity": "sha512-4hLB8Py4zZce5s4yd9XzopqwVv/yGNhV1Bl8NTmCq1763HeK2+EwVTv+leGeL13Dnh2wfbqowVPXCIO0z4taYw==",
      "license": "(MIT AND Zlib)"
    },
    "node_modules/process-nextick-args": {
      "version": "2.0.1",
      "resolved": "https://registry.npmjs.org/process-nextick-args/-/process-nextick-args-2.0.1.tgz",
      "integrity": "sha512-3ouUOpQhtgrbOa17J7+uxOTpITYWaGP7/AhoR3+A+/1e9skrzelGi/dXzEYyvbxubEF6Wn2ypscTKiKJFFn1ag==",
      "license": "MIT"
    },
    "node_modules/readable-stream": {
      "version": "2.3.8",
      "resolved": "https://registry.npmjs.org/readable-stream/-/readable-stream-2.3.8.tgz",
      "integrity": "sha512-8p0AUk4XODgIewSi0l8Epjs+EVnWiK7NoDIEGU0HhE7+ZyY8D1IMY7odu5lRrFXGg71L15KG8QrPmum45RTtdA==",
      "license": "MIT",
      "dependencies": {
        "core-util-is": "~1.0.0",
        "inherits": "~2.0.3",
        "isarray": "~1.0.0",
        "process-nextick-args": "~2.0.0",
        "safe-buffer": "~5.1.1",
        "string_decoder": "~1.1.1",
        "util-deprecate": "~1.0.1"
      }
    },
    "node_modules/readable-stream/node_modules/isarray": {
      "version": "1.0.0",
      "resolved": "https://registry.npmjs.org/isarray/-/isarray-1.0.0.tgz",
      "integrity": "sha512-VLghIWNM6ELQzo7zwmcg0NmTVyWKYjvIeM83yjp0wRDTmUnrM678fQbcKBo6n2CJEF0szoG//ytg+TKla89ALQ==",
      "license": "MIT"
    },
    "node_modules/safe-buffer": {
      "version": "5.1.2",
      "resolved": "https://registry.npmjs.org/safe-buffer/-/safe-buffer-5.1.2.tgz",
      "integrity": "sha512-Gd2UZBJDkXlY7GbJxfsE8/nvKkUEU1G38c1siN6QP6a9PT9MmHB8GnpscSmMJSoF8LOIrt8ud/wPtojys4G6+g==",
      "license": "MIT"
    },
    "node_modules/sax": {
      "version": "1.6.1",
      "resolved": "https://registry.npmjs.org/sax/-/sax-1.6.1.tgz",
      "integrity": "sha512-42tBVwLWnaQvW5zc4HbZrTuWccECCZfBi92FDuwtqxasH+JbPB3/FOKb1m222K42R4WxuxzzMsTswfzgtSu64Q==",
      "license": "BlueOak-1.0.0",
      "engines": {
        "node": ">=11.0.0"
      }
    },
    "node_modules/setimmediate": {
      "version": "1.0.5",
      "resolved": "https://registry.npmjs.org/setimmediate/-/setimmediate-1.0.5.tgz",
      "integrity": "sha512-MATJdZp8sLqDl/68LfQmbP8zKPLQNV6BIZoIgrscFDQ+RsvK/BxeDQOgyxKKoh0y/8h3BqVFnCqQ/gd+reiIXA==",
      "license": "MIT"
    },
    "node_modules/string_decoder": {
      "version": "1.1.1",
      "resolved": "https://registry.npmjs.org/string_decoder/-/string_decoder-1.1.1.tgz",
      "integrity": "sha512-n/ShnvDi6FHbbVfviro+WojiFzv+s8MPMHBczVePfUpDJLwoLT0ht1l4YwBCbi8pJAveEEdnkHyPyTP/mzRfwg==",
      "license": "MIT",
      "dependencies": {
        "safe-buffer": "~5.1.0"
      }
    },
    "node_modules/util-deprecate": {
      "version": "1.0.2",
      "resolved": "https://registry.npmjs.org/util-deprecate/-/util-deprecate-1.0.2.tgz",
      "integrity": "sha512-EPD5q1uXyFxJpCrLnCc1nHnq3gOa6DZBocAIiI2TaSCA7VCJ1UJDMagCzIkXNsUYfD1daK//LTEQ8xiIbrHtcw==",
      "license": "MIT"
    },
    "node_modules/xml": {
      "version": "1.0.1",
      "resolved": "https://registry.npmjs.org/xml/-/xml-1.0.1.tgz",
      "integrity": "sha512-huCv9IH9Tcf95zuYCsQraZtWnJvBtLVE0QHMOs8bWyZAFZNDcYjsPq1nEx8jKA9y+Beo9v+7OBPRisQTjinQMw==",
      "license": "MIT"
    },
    "node_modules/xml-js": {
      "version": "1.6.11",
      "resolved": "https://registry.npmjs.org/xml-js/-/xml-js-1.6.11.tgz",
      "integrity": "sha512-7rVi2KMfwfWFl+GpPg6m80IVMWXLRjO+PxTq7V2CDhoGak0wzYzFgUY2m4XJ47OGdXd8eLE8EmwfAmdjw7lC1g==",
      "license": "MIT",
      "dependencies": {
        "sax": "^1.2.4"
      },
      "bin": {
        "xml-js": "bin/cli.js"
      }
    }
  }
}
```

# 52 · Item 4: relevance scoring and tailored CVs (C1, C2, C3), the owner's package

26 Nov 2026 · local branch `p44/gate-d-tooling` (not pushed) · prepared at the owner's "Item 4 (recommended)", given in the
P4.4 session at about 12:58 (checked with `date`) · **preparation only: nothing approved, nothing run.**
- **No contact** with production, the job boards, GitHub or Vercel; no web page was read for this package.
- **Nothing new in the product.** The daily run is used unchanged.
- **Two owner-run helpers** follow report 51's approach. They live outside the product and are quoted in full in
  appendices A and B, each pinned by its SHA-256. Both were rehearsed offline with synthetic data only.
- **Approvals:** C1 is the owner's decision. C2 needs its own approval. The two installs C2 needs for CVs (section 6.3)
  need their own approvals too.
- **Reviewed by the P4.4 session** the same day: correct. Nothing blocks C1, a screening-only C2 or later packages for T1
  and T2 (section 17). Note 1 is clarified in sections 7 and 11; notes 2 and 3 are recorded in sections 14 and 17. The
  helpers, the blocks and the export are unchanged. The review approves nothing.
- **C1 done,** 26 Nov 2026: the owner confirmed the settings as shown; a new profile version, its fingerprint recorded
  (section 18).

## 1. Outcome

- **C1, without any agent reading the profile.**
  - The owner runs `c1_profile_settings.py show`. It prints only the settings: the role-family weights, the default
    weight, the adjacent industries and a count. The code's constants sit beside them.
  - Confirming runs `confirm`, which writes a **new profile file**: append-only, never overwriting, and the current file
    is never changed.
- **C2, as things stand, would make no CV, for three independent reasons:**
  - none of V2's 50 evaluated postings reached the automatic-CV route;
  - V2's store keeps description hashes, not the text, and a CV is made only for a posting in the run's own input;
  - **the document tools are missing on this Mac:** the `docx` library and LibreOffice.
- **What makes C2 meaningful:**
  - **postings the owner picks**, each with its official description pasted into a private file: up to 20, no live read;
  - for CVs, **two installs first** (T1: `docx` 9.8.1; T2: LibreOffice), each with its own approval.

  Without the installs, C2 still screens, scores and routes the owner's postings, and records the CVs as owed.
- **C2 uses V2's results read-only.** It works in a new folder seeded with a checked copy of V2's `state.json`. V2's
  folder is compared with V2's trace before and after the run.
- **C3:** the owner reviews in the run folder (the review queue, the CVs and each CV's record), and decides in their own
  words. Nothing is submitted.
- **Rehearsed offline:** **35 of 35 scenarios, 334 of 334 checks** (section 11).

## 2. Current state, checked in the code (`bcab860`; `agents/src` and `packages/cv-builder` unchanged since)

| What | Fact | Where |
|---|---|---|
| Screening | Requirement checks answer pass, fail or unknown; an unknown never counts as a pass | `screening/requirements.py` |
| The score | Five dimensions: evidence match 35, career alignment 25, industry advantage 15, skill readiness 15, seniority and scope 10; capped at 60 when only the title can be read. Deterministic | `screening/relevance.py` lines 18-20 |
| The routes | From 80 (and eligible, with the description read): a CV is prepared automatically. 65 to 79: the owner's review. Below 65: archived. At most 3 CVs a run, and the cap holds across reruns on one date | `pipeline/policy.py`, `pipeline/run.py` |
| Where the settings live | **The owner's private profile:** the role-family weights (0 to 1), the default weight (0.4 unless set) and the adjacent industries. **The code:** the dimension weights, the cap and the thresholds. The daily run has no option to change these; changing them is development | `screening/profile.py` lines 61-64; `relevance.py`; `cli/daily_run.py` (only `--max-cv`) |
| CVs | Deterministic selection and ordering of registry entries: no text is written, and no model is used. **Approved entries only;** a pending entry fails the checks. Files are never overwritten, and a new version gets a new name. The candidate's name is in the file names | `cv/tailor.py`, `cv/package.py`, `cv/registry.py` |
| The package checks | **Group A,** against the registry: nothing unsupported, no wrong date, no number not on record. **Group B,** extraction and layout: the PDF says what the DOCX says, one A4 page, real text, fonts embedded. A failed CV is never announced | `cv/qa.py` |
| The document tools | The DOCX comes from `packages/cv-builder/build_cv.js` (Node, the pinned `docx` 9.8.1); LibreOffice converts it to PDF. Without them, the daily run holds CVs back and records them as owed | `cv/render.py` |
| V2's store | 772 opportunities; 50 evaluated (35 `INELIGIBLE`, 15 `NEEDS_CONFIRMATION`), 722 `SOURCE_LIMITED`, 0 shortlisted. **The store keeps each description's hash, not its text** | report 51, section 19; `pipeline/identity.py` |
| CVs need the posting in the run's input | Both the new evaluations and the "CV still owed" carry-over need the posting listed in that run's own input | `pipeline/run.py` lines 300-450 |
| Descriptions in repeat runs | The daily run does not tell the adapter which descriptions it already has, so a repeat run on a big board re-reads the same 50. (The P2 scan does pass them) | `cli/daily_run.py`; `scan.py` line 129 |
| The owner's decisions | The state machine allows an owner override: a needs-confirmation or archived role moves to the shortlist with a written reason. **No local tool applies one;** the review pages of item 5 do, on the database | `pipeline/state.py` lines 72-75 |

## 3. Point 1: C1, without any agent reading the profile

- **What the owner runs:** `c1_profile_settings.py show` (block C1-1). The owner's own process reads the profile.
- **What it prints and records**, as text and JSON in `live_evidence/c1-show_<stamp>`, which the P4.4 session may read:
  - the profile's file name, version and fingerprint (SHA-256);
  - each role family's weight, and the weight actually used (the default for a family not listed);
  - the default weight, beside the code's 0.4;
  - the adjacent industries;
  - the number of industries with evidence on record;
  - whether provenance is recorded for these settings;
  - the code's constants: the dimension weights, the cap, the thresholds, the CV cap, and the families, industries and
    themes by name.
- **What it never prints or records:** the facts, the provenance text and the evidence IDs. The facts include
  availability, degrees, languages, skills, programmes, experience and employers. Rehearsal: none of the synthetic
  profile's facts reached a trace.
- **What the owner decides:**
  - confirm the settings as shown; or
  - change a role-family weight or the default weight; or
  - ask for development to change a code constant: the dimension weights or the thresholds.
- **What confirming changes** (block C1-2, `confirm`):
  - a **new file** `private/internpilot2/screening_profile.c1-<stamp>.json`, with permissions 600; it is never
    overwritten, and a second confirm makes another file;
  - its version is `<old version>+c1-<date>`;
  - for the weights, its provenance reads "owner confirmed on <date> (C1, report 52)", plus any changes;
  - **the current file is never changed;** the helper checks this.
- **The confirm's guards:**
  - it refuses unless the profile's fingerprint is the one `show` printed;
  - every change is validated with the code's own profile model before writing (a known family, a weight from 0 to 1);
  - it reads the new file back and records the new fingerprint.
- **The effect:**
  - C2 uses the new version only when its `--profile` names the file and `--expect-profile-sha` matches it.
  - A new fingerprint changes the daily run's input hash, so any posting in that run is screened again with it.
  - Revert: the old file is still there, so a later run names it again.
- **In git:** only the version, the fingerprint and the owner's words. The weights stay in the private trace.

## 4. Point 2: what C2 would really produce

### 4.1 On V2's store as it stands: no CV

| Reason | Detail |
|---|---|
| No posting reached the automatic-CV route | Of V2's 50 evaluated postings, 35 are ineligible and 15 need the owner's confirmation; none was shortlisted |
| The texts are not in the store | A CV is made only for a posting in the run's own input, and V2's store holds description hashes. A run with no input is refused by the daily run itself (it needs `--postings` or `--greenhouse`) |
| The tools are missing | Section 6.2: neither the `docx` library nor LibreOffice is on this Mac |

### 4.2 What would not help

- **Another live read of `stripe`.** The daily run would re-read the same 50 descriptions (section 2), and it needs its
  own approval anyway.
- **Lower thresholds.** They are code constants, so changing them is development, and that is not calibration. It stays
  the owner's call under C1.

### 4.3 What makes C2 meaningful, without a new live read

1. **Postings the owner picks (recommended).** Up to 20, through the daily run's documented `--postings` file (report 06,
   section 6).
   - **Where from:** the owner opens each official posting in their own browser and pastes its description into the
     private file (block C2-0). Good sources are V2's review queue (its Singapore postings among the 722 without a
     description) or any official employer page.
   - **The system reads nothing** from a job board.
   - **A picked posting already in V2's store** (the same link) continues its record: the description is now there, so
     it is screened and scored.
2. **The owner's answers on the 15.**
   - V2's review queue lists each one's open points.
   - An answer that is a fact, such as an approval or an availability, means a new profile version (the owner's own
     edit, append-only, like C1). It also means the posting's description goes into the postings file again.
   - An override, moving a role to the shortlist with a written reason, exists in the state machine, but no local tool
     applies it. That is item 5's review pages (R1), or development.
3. **The document tools,** for CVs: T1 and T2 (section 6.3). Without them, C2 records CVs as owed.

### 4.4 What C2 then produces

| | Without T1 and T2 | With T1 and T2 |
|---|---|---|
| The owner's postings | Screened, scored and routed | The same |
| CVs | none; each shortlisted role records "a CV is owed" | at most 3: DOCX, PDF and a review record each, after the package checks |
| Messages | written as files, never sent; the day's digest only once a date (on 26 Nov, V2 already wrote it) | plus one "CV ready" file per CV that passes |
| The trace | counts and hashes only | the same, plus each CV's check result and file hashes |

The rehearsal shows both columns with synthetic data. "With" used placeholder tools that write small files, because
this Mac has no LibreOffice; real rendering is first exercised in C2 after T1 and T2.

## 5. Point 3: how C2 uses V2's results

- **V2's folder is only read.**
  - Before the run, the helper compares its three files (`state.json`, the run report, the review queue) with the
    SHA-256 values in V2's own trace, `v2-discovery_20261126T045524Z.json`. On any difference it refuses and copies
    nothing (rehearsal R05).
  - After the run it compares them again; any change fails the run.
- **A new folder,** `private/internpilot2/c2_run/<stamp>/`, starts from a **byte copy of V2's `state.json`**; the copy's
  hash is checked. The run then appends there: new opportunities, new events, any CVs.
- **V2's two trace files are never written,** and nothing else under `discovery_v2/` is touched.

## 6. Point 4: the CVs

### 6.1 How they are made

- **Deterministic, no model:** every string in a CV is an approved registry entry. Only selection and order depend on the
  posting.
- **Approved entries only;** a pending entry fails the package's checks. Screening never counts an unknown as a pass:
  an unknown routes the role to the owner (`needs_review` in the checks).
- **At most 3 a run:** the daily run's cap, which the helper refuses to raise; `--max-cv` may lower it to 0. The cap holds
  across reruns on one date.
- **Never overwritten:** the builder refuses an existing file (`WOULD_OVERWRITE`), and a new version takes a new number.
- **Private run folder only:** `c2_run/<stamp>/cv/…`. Each CV gets a DOCX, a PDF and a `.record.json` (the checks, the
  statements used, the template, registry and description hashes). The file names hold the candidate's name, so the
  trace never lists them.
- **The package checks:** Groups A and B (section 2). A failed CV is kept and visible to the owner, never announced.

### 6.2 The document tools on this Mac (checked offline, names and versions only)

| Tool | Found |
|---|---|
| Node | **v24.15.0** at `/usr/local/bin/node`; npm 11.12.1 |
| The `docx` library (9.8.1, for `packages/cv-builder`) | **missing:** not in any `node_modules` the builder can resolve (the worktree, the repository folder and their parents) |
| LibreOffice | **missing:** no app in `/Applications` or `~/Applications`, no Homebrew cask, nothing found by Spotlight |
| pdfplumber, for the checks | **0.11.11** in the worker's environment (pdfminer.six 20260107, pypdfium2 5.15.2) |

So no CV has ever been rendered on this Mac. Report 07 already said macOS and LibreOffice were not exercised.

### 6.3 The two installs CVs need (not prepared here; each its own approval and package)

| | T1: the `docx` library | T2: LibreOffice |
|---|---|---|
| What | exactly `docx` 9.8.1, the version and integrity hash in the repository's lock file | the current LibreOffice for macOS, from the official site |
| Where | `build/p52-item4/node_modules`, the export's parent folder. The builder resolves it there, and the export's digest stays the same | `/Applications/LibreOffice.app`, the path `SOFFICE_BIN` names |
| Contact | the npm registry, once (lifecycle scripts off) | the download site, once; installed by the owner |
| Side effects | that folder only | LibreOffice's own user profile in the owner's Library, made at the first conversion |
| Check after | the C2 helper's tool line shows `docx 9.8.1` (rehearsal C2-H shows the detection) | the tool line shows LibreOffice's version, and "CVs can be made" |

## 7. Point 5: the trace, the stop rules, the revert, and what to check

**The trace:** `private/internpilot2/live_evidence/c2-daily_<stamp>.txt` and `.json`, which the P4.4 session reads.
- **It holds:**
  - each check, with the tools by version;
  - the daily run's own counts;
  - the store's counts (opportunities, states, with a description, CVs, CVs owed, events);
  - the run report's counts, and each CV's version and check result with a short hash;
  - the files by kind;
  - the SHA-256 of `state.json`, the run report, the review queue and each CV file;
  - network attempts, V2's folder compared, database modules, and the result.
- **It never holds** posting text, a title, an employer, the candidate's name or a CV file name. The home folder becomes
  `~` in both files, so the limitation of report 51's note 1 does not apply to this helper.

**Automatic stop rules:**

| | Rule | Result | Rehearsal |
|---|---|---|---|
| 1 | **Any check fails:** the Python flags; exactly ten environment names with their values (both live-read switches **off**); the limits only lowered; the export's digest; where the code and the builder come from; the settings; the profile (and, when `--expect-profile-sha` is given, its fingerprint); the inputs; the postings (1 to 20, each with an https link and a description); V2's folder against V2's trace; the folder new; no database driver | `REFUSED`, exit 2; nothing copied, no folder | C1-R1-R8, C2-R01-R14 |
| 2 | **A network connection or name lookup** in the helper's process | stop (`STOPPED`, exit 3). Node and LibreOffice run as separate processes, so this tripwire does not cover them; they are given no address | C2-E |
| 3 | **30 minutes:** each CV may try several layouts, each up to 4 minutes | stop | C2-F |
| 4 | **Ctrl-C** | stop | C2-G |

**After a stop:** the new folder holds the seed copy, and the daily run's files only if it had already finished.

**The revert:**
- move `c2_run/<stamp>/` to the Trash;
- V2's folder and traces are untouched;
- a C1 version file stays, and is used only when a run names it;
- the owner's postings file stays, private.

**What the P4.4 session checks afterwards:**
- the result;
- network attempts 0;
- V2's folder unchanged;
- the profile's fingerprint is C1's;
- the postings counted;
- CVs at most 3, with their check results;
- CVs owed when the tools are missing;
- the safeguards all 0;
- messages written, none sent;
- no database driver;
- files only in the new folder.

## 8. C3: how the owner reviews the packages

- **In the run folder,** `review_queue_<date>.md` lists, by section:
  - CVs ready for review;
  - CVs that failed their checks (not announced);
  - the shortlist;
  - the roles needing the owner's decision;
  - the postings that could not be read.

  For each role it gives the official link, the job key, the score, the fit, the open points, the CV versions and
  their check results.
- **The CVs and their records** sit beside it in `cv/`. The owner opens the PDF and the DOCX, and reads the record: the
  checks, and which approved statements were used.
- **The owner decides in their own words** to the P4.4 session (for example "this CV is fine", "not this role"), and a
  report records it. No local tool records decisions; the web review pages are item 5 (R1), and they show the database,
  not a local run.
- **Nothing is submitted.** `SUBMISSION_MODE` stays `disabled`. The owner applies on the employer's site, if they choose,
  and only the owner can say a submission happened.

## 9. Point 6: what stays out

- **No submission, no employer contact, no email:**
  - `SUBMISSION_MODE` is `disabled` and `DAILY_APPLICATION_LIMIT` is 0, checked as variables and by
    `assert_development_policy()`;
  - messages are files only.
- **No model calls:** `MODEL_CALLS_ENABLED=false`, and no model client in the daily run. CVs are made of approved entries.
- **No writes to the live database:** no database credential is in the environment, and no database driver loads
  (checked).
- **No job-board contact:** both live-read switches are off; the helper never passes `--greenhouse`; the tripwire stops
  any connection from its process. Postings come only from the owner's own file. A new live read would need its own
  approval.
- **No real personal data in git, logs, fixtures or traces:**
  - the traces hold counts and hashes;
  - the tracked records hold versions, fingerprints and counts;
  - the rehearsal used the repository's synthetic profile and registry.
- **Posting text is data:** descriptions are screened as text, never followed as instructions, and no link inside one is
  opened.

## 10. The owner's commands (each for a later go-ahead; none run)

The commands work from any folder and name no user and no secret.

**Block C1-1: show the settings.** Local. It reads the profile in the owner's process and prints the settings only.

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "87da23fef7878056d2bcc1e20f7dd847b410e13fb6b704e1104d5ee8d320765b  ${H}/helper/c1_profile_settings.py" | shasum -a 256 -c
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin ${PY} -I -B ${H}/helper/c1_profile_settings.py show --root ${R} --export ${H}/bcab860 --expect-digest a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8
```

Expected: `…/c1_profile_settings.py: OK`, then the settings, then `RESULT: DONE: settings shown`.

**Block C1-2: confirm.** Only after the owner's decision, in the same window. The owner pastes the fingerprint that
`show` printed between the quotes. To change a weight, add `--set FAMILY=WEIGHT` (repeatable) or
`--default-track-weight WEIGHT` at the end of the second line.

```zsh
FP='<the fingerprint printed by show>'
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin ${PY} -I -B ${H}/helper/c1_profile_settings.py confirm --root ${R} --export ${H}/bcab860 --expect-digest a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8 --expect-profile-sha "${FP}"
```

Expected: `NEW VERSION written: screening_profile.c1-<stamp>.json`, its new fingerprint, and `RESULT: DONE`.

**Step C2-0: the postings file** (the owner's own work, private; not a command).
- **Where:** a new file `private/internpilot2/c2_postings.json`, a JSON list of 1 to 20 postings.
- **Fields:** each posting needs `employer`, `title`, `url` (the official `https` link), `location`, `location_signal`
  (`singapore`, `regional`, `remote_unspecified`, `elsewhere` or `unknown`) and `description` (the official text,
  pasted). `requisition_id` is optional.
- **A posting from V2's review queue:** use its listed official link exactly, so the run continues that record.
- **The shape,** with placeholders only:

```json
[
 {"employer": "<Employer>", "title": "<Job title>", "url": "https://<official posting link>",
  "location": "<City>", "location_signal": "singapore", "description": "<the official job description, pasted>"}
]
```

**Block C2-1: check the helper and the folders.** Offline.

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "bf0294530470792ab4f18f3064858d436798c56bd0e0e355ef10894c6b5f8c5d  ${H}/helper/c2_daily_run.py" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/live_evidence ${R}/private/internpilot2/discovery_v2/20261126T045524Z ${H}/bcab860/packages/cv-builder
```

**Block C2-2: the run.** Local only, in the same window. The two first lines take C1's new file name and fingerprint,
from C1-2's output.

```zsh
PROFILE='<the file name C1 confirm wrote>'
FP='<the fingerprint C1 confirm printed>'
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run.py --root ${R} --export ${H}/bcab860 --expect-digest a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8 --profile "${PROFILE}" --expect-profile-sha "${FP}" --postings c2_postings.json
```

**What the owner sees:**
- the check lines, including the tools by version;
- the seed copy;
- the daily run's counts, including `applications submitted 0; employer forms opened 0; employer messages 0; real emails 0`;
- the totals and `RESULT: COMPLETED`.

**Exit codes:** 0 completed; 3 stopped; 2 refused before the run; 1 failed.

**If C1 is skipped** (no confirmed version): name the current profile file in `PROFILE` and leave out
`--expect-profile-sha` with its value. The trace then records which profile and fingerprint the run used.

## 11. Offline rehearsal

Each helper ran unchanged in a fresh process, with:
- the exact environment;
- a synthetic private folder: the repository's synthetic profile and registry, and an empty history;
- for C2, a V2-style seed store made by the real daily run (12 postings, 4 with text) and a V2-style trace;
- the reviewed export.

Where noted, C2's document tools were replaced inside the process by placeholders that write small files.

| Scenario | Exit | Result |
|---|---|---|
| C1-A: show | 0 | the settings and constants; no fact in the trace |
| C1-B: confirm as shown | 0 | a new version; the current file unchanged; the provenance note |
| C1-C: confirm with changes (two weights, the default) | 0 | the new values; the current file unchanged |
| C1-R1 to R8: a different fingerprint; an unknown family; a weight out of range; an extra variable; a wrong digest; a profile outside the folder; `show` with `--set`; `confirm` without a fingerprint | 2 | refused; nothing written but the trace |
| C1-D, then C2 on the confirmed version (its fingerprint checked) | 0, 0 | completed |
| C2-A: the tools missing (this Mac as it is) | 0 | completed: 5 postings screened (3 continuing seed records, 2 new); 0 CVs; the CVs owed recorded |
| C2-B: placeholder tools | 0 | completed: 3 CVs (the cap), each with its record; 3 "CV ready" files written, not sent |
| C2-C, C2-D: the CV cap lowered to 1, then 0 | 0 | 1 CV, then none |
| C2-E: a placeholder that tries a network connection | 3 | stopped by the tripwire; 1 attempt recorded |
| C2-F: the time limit lowered to 3 s | 3 | stopped; the folder holds the seed copy |
| C2-G: Ctrl-C at 4 s | 3 | stopped |
| C2-H: a `docx` 9.8.1 package present (a scratch copy of the export), LibreOffice missing | 0 | the tool line shows `docx 9.8.1`; CVs still held back |
| C2-R01 to R14: a switch on; a credential variable; another `PATH`; a wrong digest; V2's folder differing; a posting without a description; an `http` link; 21 postings; no postings file; a profile fingerprint different from `--expect-profile-sha`; the CV cap raised; the folder existing; not isolated; no evidence folder | 2 | refused; no folder, nothing copied |

Without `--expect-profile-sha`, C2 accepts whichever profile file `--profile` names: the "if C1 is skipped" path of
section 10. The fingerprint check guards a run that names C1's version together with its fingerprint (review note 1).

**Every scenario also checked:**
- the exit code and the result;
- one text and one JSON trace (none without the evidence folder);
- no synthetic fact, posting text, employer, candidate name or home path in either trace;
- the current profile unchanged;
- writes only to the run folder, the trace and, for a confirm, the new version.

**For C2, also:**
- the V2-style folder unchanged by the run;
- no database module;
- CV counts against the placeholder's own count;
- network attempts as expected;
- the safeguards all 0 when completed.

**Result: 35 of 35 scenarios, 334 of 334 checks.** It was run twice: once before the final lint fixes, and once on the
final helpers, whose traces record their SHA-256. The export was still clean afterwards.

**Not covered offline:** real DOCX and PDF rendering and their checks (no LibreOffice or `docx` here), the owner's real
profile, registry and postings, and the real V2 store. Only C2 shows those.

## 12. The blocks, checked offline

| Check | Result |
|---|---|
| `zsh -n` on each of the four blocks | all parse |
| The owner-block rules | no `!` or `#` in any block; every variable braced; no user name, no secret |
| C1-1's and C2-1's checksum lines, run for real (they read only the helper file) | `…/c1_profile_settings.py: OK` and `…/c2_daily_run.py: OK` |
| C2-1's folder listing, run for real (names only) | the export's `packages/cv-builder`, V2's run folder and `live_evidence` exist |
| C1-1 and C1-2, with a stand-in for `${PY}` | The stand-in is a Python file that prints what it receives, started directly as the real interpreter is. C1's real helper was **not** started, because it would read the owner's profile. The stand-in saw exactly `HOME LC_ALL PATH` (`PATH=/usr/bin:/bin`). The arguments were `show …` and `confirm … --expect-profile-sha <the fingerprint printed by show>`, as designed |
| C2-2, with the same stand-in | It saw exactly the ten names: `DAILY_APPLICATION_LIMIT=0 EMAIL_DELIVERY_MODE=disabled ENABLE_REAL_JOB_FETCH=false HOME LC_ALL=en_US.UTF-8 MODEL_CALLS_ENABLED=false PATH=/usr/local/bin:/usr/bin:/bin SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice SUBMISSION_MODE=disabled WORKER_MODE=dry_run`. The arguments were `--root … --export …/bcab860 --expect-digest a772…efbd8 --profile <…> --expect-profile-sha <…> --postings c2_postings.json` |

## 13. Risks

| Risk | Mitigation |
|---|---|
| The weights are uncalibrated | C1 first; then C2's scores on the owner's own postings; then C3's review |
| C2 may still make no CV, even with picked postings | Only an eligible posting scoring 80 or more gets one. That is a result: the scores show why (C3) |
| Pasted descriptions differ from the official text | The owner pastes from the official page. The description hash in the store shows any later change, and the review queue says to read the posting again before applying |
| LibreOffice or Node misbehave when installed | Bounded in time (60 s to build, 180 s to convert, 30 minutes in all); a failed render holds the CV back for a later run; nothing is overwritten |
| The tripwire covers only the helper's process | Node and LibreOffice are given only local files; no address is passed to them |
| The run folder holds personal data (CVs, screening) | Private and git-ignored; the traces hold counts and hashes only |
| Two new helpers outside the product (254 and 436 lines) | Quoted in full here; 35 scenarios rehearsed; pinned by SHA-256, which each trace records |

## 14. Open items, outside this package

- T1 and T2 (section 6.3): each needs its own package and approval if the owner wants CVs. Those packages must address
  Node's and LibreOffice's own network use, which the helper's tripwire does not cover: LibreOffice's first-run and
  update checks (turned off, or checked), and possibly a macOS sandbox profile that denies network. They must also
  record LibreOffice's user profile, made at the first conversion (review note 3).
- Recording the owner's decisions locally (overrides, reviews) is development, or item 5 once the daily run's results
  reach the database. That bridge is local-only by design today.
- The description memory for repeat live runs (section 2) is development, if V3 widens to big boards.
- The thresholds and dimension weights, if the owner wants them changed under C1, are development.

## 15. Files, commands and evidence of this preparation

- **Changed:**
  - this report;
  - `docs/v2/43_MINIMAL_GO_LIVE_PLAN.md` (section 6 status, section 10 item 6);
  - `docs/v2/README.md` (the index row).
  - No product code.
- **Outside git:**
  - the export `build/p52-item4/bcab860/` (`git archive bcab860 agents/src packages/cv-builder`, 79 files, byte-identical,
    digest `a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8`);
  - the helper copies in `build/p52-item4/helper/`;
  - the notes folder `p52-item4-helpers/`: the helpers, the rehearsal (`rehearse_item4.py`, `rehearse_item4_entry.py`),
    `SHA256SUMS`, the log, the results and nine example traces.
- **Commands run, all offline:**
  - reads of the code and the reports;
  - the tool checks: `node --version`, `npm --version`, package versions read from files, LibreOffice looked for by
    path, cask and Spotlight;
  - `git archive` and a blob-by-blob comparison;
  - the digest;
  - `ruff` on both helpers (clean);
  - the rehearsal, twice;
  - the block checks (section 12).
- **No web read** for this package.

## 17. The P4.4 session's review (26 Nov 2026)

**Verdict:** correct. Nothing blocks C1, a screening-only C2, or later packages for T1 and T2. The review approves
nothing. It also checked the two commits before this report, `649f878` (report 51's correction note) and `1bede50`
(V2 done): their content is right, and none of the three diffs holds UUIDs, IDs, a team name, a ref, email addresses or
home paths.

**What it checked itself, offline:**
- **The helpers:** `c1_profile_settings.py` is `87da23fe…765b` and `c2_daily_run.py` is `bf029453…8c5d`. Appendices A and B
  are byte-identical to the files in `build/p52-item4/helper/`.
- **The export:** 79 files, byte-identical to `bcab860`'s `agents/src` and `packages/cv-builder`, blob by blob. Digest
  `a772de79…efbd8`; no `__pycache__`, no `node_modules`.
- **The code:**
  - `relevance.py`: the weights 35/25/15/15/10 and the title-only cap 60;
  - `policy.py`: 80, 65 and 3 CVs;
  - `profile.py`: the default weight 0.4, within 0 to 1;
  - `render.py`: Node `build_cv.js` and `SOFFICE_BIN`, with timeouts, and `docx` resolved from the builder's folder
    upwards;
  - `state.py`: the override pairs, `NEEDS_CONFIRMATION` to `SHORTLISTED` among them.
- **The tools:** Node v24.15.0 and npm 11.12.1 present; no LibreOffice app; pdfplumber 0.11.11 in the worker's
  environment.
- **Both helpers under the real interpreter,** through a wrapper with sockets blocked, in a temporary root holding only
  the repository's synthetic profile (never the owner's):
  - **C1 `show`:** exit 0. It printed only the weights, the default, the adjacent industries, the evidence count, the
    provenance flags and the code constants; no fact.
  - **C1 refusals:** an extra variable; `confirm` with a wrong fingerprint (no file written); `confirm` with an unknown
    family.
  - **C1 `confirm` as shown:** a new file, mode 600, its version `+c1-<date>`, a new fingerprint; the current file
    unchanged.
  - **C2 refusals:** `ENABLE_REAL_JOB_FETCH=true`; a wrong digest; the right digest with no inputs (no `c2_run` folder
    made).
  - **Network attempts:** 0 throughout. The export stayed clean, and the owner's real `live_evidence/` and profile folder
    were untouched.

**Its three notes, and what was done:**

| Note | What | Done |
|---|---|---|
| 1 | Section 11's "an unconfirmed profile" (C2-R10) is really a fingerprint different from `--expect-profile-sha`. Without that option, C2 accepts whichever profile file is named: the documented "if C1 is skipped" path | Worded precisely in section 11's table, with a sentence after it, and in section 7's stop rule 1. No helper or block changed |
| 2 | Cosmetic: a missing input reads "REFUSED: REFUSED: … was not found under private/" in C1, and "REFUSED before the run: REFUSED: …" in C2, because the privacy check's own message already starts with "REFUSED" | **Noted only;** no change now, so the reviewed SHA-256 values stand |
| 3 | For T1 and T2 later: the tripwire does not cover Node or LibreOffice. Address those processes' network use: LibreOffice's first-run and update checks (turn them off or check them), and possibly a macOS sandbox profile that denies network. Record LibreOffice's user profile, made at the first conversion | **Noted** in section 14, for the T1 and T2 packages |

**Unchanged by this review:**
- both helpers (SHA-256 `87da23fe…765b` and `bf029453…8c5d`);
- the five blocks;
- the export (digest `a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8`);
- the rehearsal result, and appendices A and B.

**Next:** the owner's C1, starting with block C1-1 (`show`).

## 18. C1 done (26 Nov 2026)

**Recorded from the P4.4 session's reading of the two traces.** The builder cross-checked their result fields, but not
the settings themselves.

**The sequence:**
- The owner ran block C1-1 at 13:29:07 (+08), then block C1-2 at 13:30:05.
- Asked "Confirm your screening settings as shown?", the owner replied "Confirm as shown" at about 13:30, checked with
  `date`. C1-2 had already run by then.

| | C1-1, `show` | C1-2, `confirm` |
|---|---|---|
| Trace | `c1-show_20261126T052907Z` (`.txt`, `.json`) | `c1-confirm_20261126T053005Z` (`.txt`, `.json`) |
| Result | `DONE`: the settings shown | `DONE`: a new version written; changes none |
| The helper | `87da23fe…`, the reviewed one | the same |
| The profile read | `screening_profile.json`, version `2026-11-18.1`, fingerprint `8b4c62de…6c5c` | the same |
| Provenance recorded for the settings | none | |
| The new version | | `screening_profile.c1-20261126T053005Z.json`, permissions 600; version `2026-11-18.1+c1-20261126`; fingerprint `ff97e87b3793cf714c6ccb11a4def4dd812790b0702e30f367fde1fad0235300` |

**Facts to note:**
- **The current file is unchanged:** its file SHA-256 matches both traces' records, and its modification time is still
  18 Nov.
- **The owner asked for no change,** neither to the profile's weights nor to the code's constants shown beside them, so no
  development follows from C1.
- **The settings themselves stay in the private traces.** This record holds only the version, the fingerprint and the
  owner's words.
- **One deviation, harmless:** the C1-2 block the owner received also repeated C1-1's three lines (`R`, `H`, `PY`) and had
  `FP` already filled in from the `show` trace, so it would run in any window. The command line itself was as in
  section 10.

**For C2:** block C2-2 takes `PROFILE='screening_profile.c1-20261126T053005Z.json'` and this version's fingerprint
(`ff97e87b…5300`) in `FP`, so the run checks it is the confirmed version.

**Next, the owner's choice:**
- **CVs:** the T1 and T2 install packages first, each with its own approval; or
- **screening only.**

Either way, the postings file (step C2-0) is the owner's own work.

## Appendix A: `c1_profile_settings.py` (SHA-256 `87da23fef7878056d2bcc1e20f7dd847b410e13fb6b704e1104d5ee8d320765b`)

```python
#!/usr/bin/env python3
"""C1 (docs/v2/52): the screening profile's settings beside the code's defaults; or a confirmed new profile version.

Owner-run, in the owner's own Terminal, under `env -i`. The owner's own process reads the private profile; this helper
prints and records only the settings: the role-family weights, the default weight, the adjacent industries, a count of
industries with evidence, and whether provenance is recorded for them. It never prints or records the facts (dates,
degrees, languages, skills, programmes, experience, employers, the provenance text).

    show     print the settings and the code's constants beside them; write a settings-only trace
    confirm  write a NEW profile file (append-only: the current file is never changed) with the confirmed settings,
             any `--set FAMILY=WEIGHT` changes and a provenance note; validated with the code's own model first

Exit codes: 0 done, 2 refused (nothing written but the trace).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ENV_NAMES = {"HOME", "LC_ALL", "PATH"}
SETTINGS_KEYS = ("track_weights", "default_track_weight", "adjacent_industries")


class Refused(Exception):
    pass


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def export_digest(export: Path) -> tuple[str, int]:
    """SHA-256 over every file of the export (sorted relative path, NUL, file SHA-256, newline); as in report 51."""
    rels = []
    for p in export.rglob("*"):
        if p.is_symlink():
            raise Refused("the export contains a symbolic link")
        if p.is_file():
            rels.append(p.relative_to(export).as_posix())
    h = hashlib.sha256()
    for rel in sorted(rels):
        h.update(rel.encode() + b"\0" + _sha_file(export / rel).encode() + b"\n")
    return h.hexdigest(), len(rels)


class Trace:
    def __init__(self, path: Path, home: str) -> None:
        self.path, self.home, self.lines = path, home, []

    def line(self, text: str) -> None:
        if self.home:
            text = text.replace(self.home, "~")
        self.lines.append(text)
        print(text)

    def write(self, data: dict[str, Any]) -> None:
        with open(self.path.with_suffix(".txt"), "x", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")
        body = json.dumps(data, indent=1, sort_keys=True, default=str)
        with open(self.path.with_suffix(".json"), "x", encoding="utf-8") as f:
            f.write(body.replace(self.home, "~") if self.home else body)


def load(a: argparse.Namespace, root: Path, trace: Trace, data: dict[str, Any]) -> dict[str, Any]:
    if not (sys.flags.isolated and sys.dont_write_bytecode):
        raise Refused("run with python -I -B")
    names = set(os.environ)
    if names != ENV_NAMES:
        raise Refused("environment names differ: extra " + (", ".join(sorted(names - ENV_NAMES)) or "none") + "; missing "
                      + (", ".join(sorted(ENV_NAMES - names)) or "none") + " (values not shown)")
    export = Path(a.export).resolve()
    digest, nfiles = export_digest(export)
    if digest != a.expect_digest:
        raise Refused(f"the export digest is {digest}, not the reviewed one")
    src = export / "agents" / "src"
    sys.path.insert(0, str(src))
    import internpilot  # noqa: E402
    import internpilot.pipeline.policy as policy
    import internpilot.privacy as privacy
    import internpilot.screening.profile as prof
    import internpilot.screening.relevance as rel
    for mod in (internpilot, policy, privacy, prof, rel):
        if src not in Path(str(mod.__file__)).resolve().parents:
            raise Refused(f"{mod.__name__} was not loaded from the export")
    trace.line(f"check python, environment, export ({digest[:8]}…, {nfiles} files), code origin: ok")
    inputs = root / "private" / "internpilot2"
    try:
        path = privacy.private_path(inputs / a.profile, root / "private", must_exist=True)
    except privacy.PrivatePathError as e:
        raise Refused(str(e)) from e
    if path.parent != inputs.resolve():
        raise Refused("the profile must be directly in private/internpilot2/")
    try:
        p = prof.load_profile(path)
    except prof.ProfileError as e:
        raise Refused(str(e)) from e
    raw = json.loads(path.read_text(encoding="utf-8"))
    data["profile"] = {"file": path.name, "version": p.profile_version, "sha256": p.sha256(), "file_sha256": _sha_file(path)}
    return {"prof": prof, "rel": rel, "policy": policy, "profile": p, "raw": raw, "path": path, "inputs": inputs}


def settings_view(ctx: dict[str, Any]) -> dict[str, Any]:
    p, rel, pol = ctx["profile"], ctx["rel"], ctx["policy"].Policy()
    weights = {f: p.track_weights.get(f) for f in rel.FAMILIES}
    return {
        "role_family_weights": {f: {"yours": w, "used": w if w is not None else p.default_track_weight}
                                for f, w in weights.items()},
        "default_track_weight": {"yours": p.default_track_weight, "code_default": 0.4},
        "adjacent_industries": list(p.adjacent_industries),
        "industries_with_evidence": sum(1 for v in p.industries.values() if v),
        "provenance_recorded": {k: k in p.provenance for k in SETTINGS_KEYS},
        "code": {"dimension_weights": dict(rel.WEIGHTS), "title_only_cap": rel.TITLE_ONLY_CAP,
                 "automatic_cv_from": pol.auto_tailor_min, "owner_review_from": pol.review_min,
                 "cvs_per_run": pol.max_cv_packages_per_run, "families": list(rel.FAMILIES),
                 "industries": list(rel.INDUSTRIES), "themes": list(rel.THEMES)},
    }


def show_lines(trace: Trace, v: dict[str, Any]) -> None:
    trace.line("role-family weights (career alignment, 25 of 100 points; a family not on your list uses the default):")
    trace.line(f"  {'family':18s} {'yours':>6s} {'used':>6s}")
    for f, w in v["role_family_weights"].items():
        trace.line(f"  {f:18s} {('-' if w['yours'] is None else format(w['yours'], 'g')):>6s} {format(w['used'], 'g'):>6s}")
    d = v["default_track_weight"]
    trace.line(f"default weight: yours {d['yours']:g}; the code's default {d['code_default']:g}")
    trace.line("adjacent industries (industry advantage 65 instead of 35): " + (", ".join(v["adjacent_industries"]) or "none"))
    n_ind = len(v["code"]["industries"])
    trace.line(f"industries with evidence on record: {v['industries_with_evidence']} of {n_ind} (names not shown)")
    trace.line("provenance recorded: " + ", ".join(f"{k} {'yes' if b else 'no'}" for k, b in v["provenance_recorded"].items())
               + " (text not shown)")
    c = v["code"]
    trace.line("code constants (not in the profile; changing them is development):")
    trace.line("  dimension weights: " + ", ".join(f"{k} {w}" for k, w in c["dimension_weights"].items()))
    trace.line(f"  title-only cap {c['title_only_cap']:g}; automatic CV from {c['automatic_cv_from']:g}; owner's review from "
               f"{c['owner_review_from']:g}; archived below; at most {c['cvs_per_run']} CVs a run")
    trace.line(f"  role families ({len(c['families'])}): " + ", ".join(c["families"]))
    trace.line(f"  industries ({len(c['industries'])}): " + ", ".join(c["industries"]))
    trace.line(f"  themes ({len(c['themes'])}): " + "; ".join(c["themes"]))


def confirm(a: argparse.Namespace, ctx: dict[str, Any], trace: Trace, data: dict[str, Any], stamp: str) -> Path:
    p, raw, rel = ctx["profile"], ctx["raw"], ctx["rel"]
    if p.sha256() != a.expect_profile_sha:
        raise Refused("the profile is not the one that was shown (its fingerprint differs); run show again")
    weights = dict(raw.get("track_weights") or {})
    changes: dict[str, Any] = {}
    for item in a.set or []:
        fam, sep, val = item.partition("=")
        if not sep or fam not in rel.FAMILIES:
            raise Refused(f"--set needs FAMILY=WEIGHT with a family from: {', '.join(rel.FAMILIES)}")
        try:
            w = float(val)
        except ValueError as e:
            raise Refused(f"--set {fam}: the weight is not a number") from e
        if not 0 <= w <= 1:
            raise Refused(f"--set {fam}: the weight must be between 0 and 1")
        changes[f"track_weights.{fam}"] = {"from": weights.get(fam), "to": w}
        weights[fam] = w
    new = dict(raw)
    new["track_weights"] = weights
    if a.default_track_weight is not None:
        if not 0 <= a.default_track_weight <= 1:
            raise Refused("--default-track-weight must be between 0 and 1")
        changes["default_track_weight"] = {"from": raw.get("default_track_weight", 0.4), "to": a.default_track_weight}
        new["default_track_weight"] = a.default_track_weight
    day = stamp[:8]
    new["profile_version"] = f"{p.profile_version}+c1-{day}"
    note = f"owner confirmed on {day[:4]}-{day[4:6]}-{day[6:]} (C1, report 52)"
    note += "; changed: " + ", ".join(changes) if changes else ""
    prov = dict(raw.get("provenance") or {})
    prov["track_weights"] = note
    prov["default_track_weight"] = note
    new["provenance"] = prov
    try:
        checked = ctx["prof"].ScreeningProfile.model_validate(new)
    except Exception as e:  # noqa: BLE001  (field paths only; values are private)
        errs = getattr(e, "errors", lambda: [])()
        raise Refused("the new version failed validation: " + "; ".join(".".join(map(str, x["loc"])) for x in errs[:5])) from e
    target = ctx["inputs"] / f"screening_profile.c1-{stamp}.json"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)        # never overwrites
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(new, f, indent=1, ensure_ascii=False)
        f.write("\n")
    again = ctx["prof"].load_profile(target)
    if again.sha256() != checked.sha256():
        raise Refused("the written file does not read back as validated")
    if _sha_file(ctx["path"]) != data["profile"]["file_sha256"]:
        raise Refused("the current profile file changed during the run")
    data["new_profile"] = {"file": target.name, "version": again.profile_version, "sha256": again.sha256(), "changes": changes}
    return target


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=("show", "confirm"))
    ap.add_argument("--root", required=True)
    ap.add_argument("--export", required=True)
    ap.add_argument("--expect-digest", required=True)
    ap.add_argument("--profile", default="screening_profile.json", help="a file name in private/internpilot2/")
    ap.add_argument("--expect-profile-sha", help="confirm: the profile fingerprint that show printed")
    ap.add_argument("--set", action="append", metavar="FAMILY=WEIGHT", help="confirm: change one role-family weight (0-1)")
    ap.add_argument("--default-track-weight", type=float, help="confirm: change the default weight (0-1)")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    evidence = root / "private" / "internpilot2" / "live_evidence"
    if not evidence.is_dir():
        print("REFUSED: private/internpilot2/live_evidence/ was not found under --root; nothing was written")
        return 2
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    trace = Trace(evidence / f"c1-{a.mode}_{stamp}", os.environ.get("HOME", ""))
    data: dict[str, Any] = {"trace_version": 1, "mode": a.mode, "stamp": stamp,
                            "helper_sha256": _sha_file(Path(__file__).resolve())}
    trace.line(f"C1 {a.mode} (report 52), trace c1-{a.mode}_{stamp}; helper sha256 {data['helper_sha256']}")
    verdict, why, code = "REFUSED", "", 2
    try:
        if a.mode == "confirm" and not a.expect_profile_sha:
            raise Refused("confirm needs --expect-profile-sha (the fingerprint show printed)")
        if a.mode == "show" and (a.set or a.default_track_weight is not None or a.expect_profile_sha):
            raise Refused("show changes nothing: --set, --default-track-weight and --expect-profile-sha belong to confirm")
        ctx = load(a, root, trace, data)
        pf = data["profile"]
        trace.line(f"profile: {pf['file']}, version {pf['version']}, fingerprint {pf['sha256']}")
        data["settings"] = settings_view(ctx)
        show_lines(trace, data["settings"])
        if a.mode == "confirm":
            confirm(a, ctx, trace, data, stamp)
            n = data["new_profile"]
            trace.line(f"NEW VERSION written: {n['file']}, version {n['version']}, fingerprint {n['sha256']}")
            trace.line("changes: " + (", ".join(f"{k} {v['from']} -> {v['to']}" for k, v in n["changes"].items()) or
                                      "none (the settings confirmed as shown)"))
            trace.line(f"the current file is unchanged ({data['profile']['file']}); the daily run uses the new one only when "
                       "its --profile names it")
        verdict, why, code = "DONE", "settings shown" if a.mode == "show" else "new version written", 0
        return 0
    except Refused as e:
        why = str(e)
        trace.line("REFUSED: " + why)
        return 2
    finally:
        data["verdict"], data["reason"], data["exit_code"] = verdict, why, code
        trace.line(f"RESULT: {verdict}: {why}")
        trace.line(f"trace files: private/internpilot2/live_evidence/c1-{a.mode}_{stamp}.txt and .json")
        trace.write(data)


if __name__ == "__main__":
    sys.exit(main())
```

## Appendix B: `c2_daily_run.py` (SHA-256 `bf0294530470792ab4f18f3064858d436798c56bd0e0e355ef10894c6b5f8c5d`)

```python
#!/usr/bin/env python3
"""C2 (docs/v2/52): one supervised daily run, all local, on postings the owner picked, in a new folder seeded from V2.

Owner-run, in the owner's own Terminal, under `env -i` with the run's settings only (both live-read switches OFF).
Before the run it checks the Python flags, the environment, the export's digest, where the code is loaded from, the
worker settings, the inputs (the owner's postings file: count, an https link and a description for each), V2's run
folder against V2's own trace, that the new folder is new, and the document tools (recorded, not required: without
them the daily run holds CVs back). It then copies V2's `state.json` into the new folder (V2's folder is only read)
and calls the daily run's documented entry `internpilot.cli.daily_run.main(argv, root)` with `--postings`, never
`--greenhouse`. A tripwire in this process stops the run at any network connection attempt. At the end it writes a
counts-only trace (no posting text, no title, no employer, no candidate name, no CV file name) to
private/internpilot2/live_evidence/.

Exit codes: 0 completed, 1 failed, 2 refused before the run, 3 stopped (a network attempt, the time limit or Ctrl-C).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import plistlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
ENV_EXPECTED = {
    "WORKER_MODE": "dry_run",
    "ENABLE_REAL_JOB_FETCH": "false",
    "SUBMISSION_MODE": "disabled",
    "DAILY_APPLICATION_LIMIT": "0",
    "MODEL_CALLS_ENABLED": "false",
    "EMAIL_DELIVERY_MODE": "disabled",
    "SOFFICE_BIN": SOFFICE,
    "PATH": "/usr/local/bin:/usr/bin:/bin",
}
ENV_PLAIN = {"HOME", "LC_ALL"}
INPUTS = ("evidence_registry.json", "history_manifest.json")
V2_FILES = ("state.json", "run_report_2026-11-26.json", "review_queue_2026-11-26.md")
MAX_POSTINGS, MAX_CV, MAX_SECONDS = 20, 3, 1800
DB_MODULES = {"psycopg", "psycopg2", "psycopg_pool", "asyncpg", "supabase", "postgrest"}


class Refused(Exception):
    pass


class StopRun(BaseException):
    """The time limit, the owner's Ctrl-C or a network attempt. BaseException, so no handler inside the run swallows it."""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def export_digest(export: Path) -> tuple[str, int]:
    """SHA-256 over every file of the export (sorted relative path, NUL, file SHA-256, newline); as in report 51."""
    rels = []
    for p in export.rglob("*"):
        if p.is_symlink():
            raise Refused("the export contains a symbolic link")
        if p.is_file():
            rels.append(p.relative_to(export).as_posix())
    h = hashlib.sha256()
    for rel in sorted(rels):
        h.update(rel.encode() + b"\0" + _sha_file(export / rel).encode() + b"\n")
    return h.hexdigest(), len(rels)


class Trace:
    """Append-only text trace, flushed line by line; the terminal shows the same lines. The home folder becomes ~."""

    def __init__(self, path: Path, home: str) -> None:
        self.home = home
        self._f = open(path, "x", encoding="utf-8")  # noqa: SIM115  (kept open line by line; "x" never overwrites)

    def red(self, text: str) -> str:
        return text.replace(self.home, "~") if self.home else text

    def line(self, text: str) -> None:
        text = self.red(text)
        self._f.write(text + "\n")
        self._f.flush()
        os.fsync(self._f.fileno())
        sys.__stdout__.write(text + "\n")
        sys.__stdout__.flush()

    def close(self) -> None:
        self._f.close()


class Tripwire:
    """Refuses every network connection or name lookup in this process and stops the run (subprocesses not covered)."""

    def __init__(self) -> None:
        self.attempts: list[str] = []

    def install(self) -> None:
        def refuse(*a: Any, **k: Any) -> Any:
            self.attempts.append(_now())
            raise StopRun("a network connection was attempted")

        socket.socket.connect = refuse  # type: ignore[method-assign]
        socket.socket.connect_ex = refuse  # type: ignore[method-assign]
        socket.create_connection = refuse  # type: ignore[assignment]
        socket.getaddrinfo = refuse  # type: ignore[assignment]


def tools(builder: Path) -> dict[str, Any]:
    """Names and versions only. Mirrors the daily run's own test (node, the docx library from the builder's folder,
    LibreOffice at SOFFICE_BIN); the daily run decides with its own tools_ready()."""
    out: dict[str, Any] = {"node": None, "docx": None, "libreoffice": None}
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30, check=False)
        out["node"] = r.stdout.strip() or None
        if builder.is_file():
            # resolve 'docx' as the builder does, then read the version from that package's own package.json
            js = ("const path=require('path'),fs=require('fs');let d=path.dirname(require.resolve('docx'));"
                  "for(let i=0;i<8;i++){const f=path.join(d,'package.json');if(fs.existsSync(f)){const j=JSON.parse("
                  "fs.readFileSync(f,'utf8'));if(j.name==='docx'){process.stdout.write(String(j.version));break}}d=path.dirname(d)}")
            r = subprocess.run([node, "-e", js], cwd=builder.parent, capture_output=True, text=True, timeout=30, check=False)
            out["docx"] = r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None
    plist = Path(SOFFICE).parents[1] / "Info.plist"
    if Path(SOFFICE).is_file() and plist.is_file():
        with open(plist, "rb") as f:
            out["libreoffice"] = str(plistlib.load(f).get("CFBundleShortVersionString") or "present")
    return out


def preflight(a: argparse.Namespace, root: Path, trace: Trace, data: dict[str, Any]) -> dict[str, Any]:
    def ok(name: str, detail: str) -> None:
        data["checks"].append({"check": name, "result": "ok", "detail": detail})
        trace.line(f"check {name}: ok ({detail})")

    if not (sys.flags.isolated and sys.dont_write_bytecode and sys.version_info >= (3, 12)):
        raise Refused("run with python -I -B (isolated, no bytecode files), Python 3.12 or later")
    ok("python", f"{sys.version.split()[0]}, isolated, no bytecode files")
    names, want = set(os.environ), ENV_PLAIN | set(ENV_EXPECTED)
    if names != want:
        raise Refused("environment names differ: extra " + (", ".join(sorted(names - want)) or "none")
                      + "; missing " + (", ".join(sorted(want - names)) or "none") + " (values not shown)")
    wrong = sorted(k for k, v in ENV_EXPECTED.items() if os.environ.get(k) != v)
    if wrong:
        raise Refused("environment values differ for " + ", ".join(wrong))
    ok("environment", f"exactly {len(want)} names; both live-read switches off; " +
       ", ".join(f"{k}={v}" for k, v in ENV_EXPECTED.items() if k not in ("PATH", "SOFFICE_BIN")))
    if not (1 <= a.max_postings <= MAX_POSTINGS and 0 <= a.max_cv <= MAX_CV and 1 <= a.max_seconds <= MAX_SECONDS):
        raise Refused(f"the limits may only be lowered (postings 1-{MAX_POSTINGS}, CVs 0-{MAX_CV}, seconds 1-{MAX_SECONDS})")

    export = Path(a.export).resolve()
    if not (export / "agents" / "src" / "internpilot" / "cli" / "daily_run.py").is_file():
        raise Refused("the export folder does not hold agents/src/internpilot")
    digest, nfiles = export_digest(export)
    data["export"] = {"digest": digest, "files": nfiles}
    if digest != a.expect_digest:
        raise Refused(f"the export digest is {digest}, not the reviewed one")
    ok("export", f"digest {digest}, {nfiles} files")
    src = export / "agents" / "src"
    sys.path.insert(0, str(src))
    import internpilot  # noqa: E402  (loaded from the export, checked next)
    import internpilot.cli.daily_run as dr
    import internpilot.config as config
    import internpilot.cv.render as render
    import internpilot.privacy as privacy
    import internpilot.screening.profile as prof
    for mod in (internpilot, dr, config, render, privacy, prof):
        if src not in Path(str(mod.__file__)).resolve().parents:
            raise Refused(f"{mod.__name__} was not loaded from the export")
    builder = render.builder_path() if (export / "packages" / "cv-builder" / "build_cv.js").is_file() else None
    if builder is None or export not in builder.resolve().parents:
        raise Refused("the CV builder is not the export's own packages/cv-builder/build_cv.js")
    ok("code origin", "internpilot, the daily run and the CV builder from the export")

    s = config.Settings()
    try:
        s.assert_development_policy()
    except RuntimeError as e:
        raise Refused(str(e)) from e
    creds = (s.SUPABASE_DATABASE_URL, s.SUPABASE_URL, s.SUPABASE_SECRET_KEY, s.ANTHROPIC_API_KEY)
    if s.live_reads_allowed or s.WORKER_MODE != "dry_run" or s.ENABLE_REAL_JOB_FETCH or s.MODEL_CALLS_ENABLED \
            or s.EMAIL_DELIVERY_MODE != "disabled" or any(c is not None for c in creds):
        raise Refused("the worker settings are not the reviewed ones")
    ok("settings", "live reads off (both switches); SUBMISSION_MODE disabled; DAILY_APPLICATION_LIMIT 0; model calls off; "
                   "email disabled; credentials unset 4/4")

    inputs = root / "private" / "internpilot2"

    def private_file(name: str) -> Path:
        try:
            path = privacy.private_path(inputs / name, root / "private", must_exist=True)
        except privacy.PrivatePathError as e:
            raise Refused(str(e)) from e
        if path.parent != inputs.resolve():
            raise Refused(f"{Path(name).name} must be directly in private/internpilot2/")
        return path

    profile_path = private_file(a.profile)
    try:
        profile = prof.load_profile(profile_path)
    except prof.ProfileError as e:
        raise Refused(str(e)) from e
    data["profile"] = {"file": profile_path.name, "version": profile.profile_version, "sha256": profile.sha256()}
    if a.expect_profile_sha and profile.sha256() != a.expect_profile_sha:
        raise Refused("the profile is not the confirmed version (its fingerprint differs)")
    ok("profile", f"{profile_path.name}, version {profile.profile_version}, fingerprint {profile.sha256()}")
    for n in INPUTS:
        private_file(n)
    postings_path = private_file(a.postings)
    try:
        postings = dr.load_postings(postings_path)
    except Exception as e:  # noqa: BLE001  (the error type only; the content is private)
        raise Refused(f"the postings file could not be read ({type(e).__name__})") from e
    no_https = sum(1 for p in postings if not str(p.url).startswith("https://"))
    no_text = sum(1 for p in postings if not (p.description or "").strip())
    data["postings"] = {"file": postings_path.name, "count": len(postings), "without_https_link": no_https,
                        "without_description": no_text, "file_sha256": _sha_file(postings_path)}
    if not 1 <= len(postings) <= a.max_postings or no_https or no_text:
        raise Refused(f"the postings file needs 1-{a.max_postings} postings, each with an https link and a description "
                      f"(found {len(postings)}; {no_https} without https; {no_text} without a description)")
    ok("postings", f"{len(postings)} owner-picked, each with an https link and a description; inputs 3/3 present")

    evidence = inputs / "live_evidence"
    try:
        v2 = json.loads((evidence / a.v2_trace).read_text(encoding="utf-8"))
        want_sha = v2["outputs"]["sha256"]
        v2_dir = inputs / "discovery_v2" / v2["stamp"]
    except (OSError, ValueError, KeyError) as e:
        raise Refused("V2's trace could not be read for its file hashes") from e
    if v2.get("verdict") != "COMPLETED" or set(want_sha) != set(V2_FILES):
        raise Refused("V2's trace does not record a completed run with its three files")
    got = {f: _sha_file(v2_dir / f) if (v2_dir / f).is_file() else None for f in V2_FILES}
    if got != want_sha:
        raise Refused("V2's run folder differs from V2's trace; nothing is copied")
    data["v2"] = {"trace": a.v2_trace, "folder": f"discovery_v2/{v2['stamp']}", "sha256_before": got}
    ok("V2 folder", f"3/3 files match V2's trace (discovery_v2/{v2['stamp']}); it is only read")

    run_dir = inputs / "c2_run" / data["stamp"]
    try:
        privacy.private_path(run_dir, root / "private")
    except privacy.PrivatePathError as e:
        raise Refused(str(e)) from e
    if run_dir.exists():
        raise Refused("the run folder already exists")
    ok("run folder", f"new: private/internpilot2/c2_run/{data['stamp']}")

    t = tools(builder)
    ready = render.tools_ready()
    data["tools"] = {**t, "daily_run_tools_ready": ready}
    ok("document tools", f"node {t['node'] or 'missing'}; docx {t['docx'] or 'missing'}; "
       f"LibreOffice {t['libreoffice'] or 'missing'}; "
       + (f"CVs can be made (at most {a.max_cv})" if ready else "CVs will be held back (the daily run records them as owed)"))
    loaded = sorted(m for m in sys.modules if m.split(".")[0] in DB_MODULES)
    if loaded:
        raise Refused("a database module is loaded: " + ", ".join(loaded))
    ok("database", "no database driver loaded; no database credential in the environment")
    return {"dr": dr, "inputs": inputs, "run_dir": run_dir, "v2_dir": v2_dir, "want_sha": want_sha,
            "postings": postings_path, "profile": profile_path}


def after_run(ctx: dict[str, Any], data: dict[str, Any]) -> None:
    run_dir, dr = ctx["run_dir"], ctx["dr"]
    data["v2"]["sha256_after"] = {f: _sha_file(ctx["v2_dir"] / f) if (ctx["v2_dir"] / f).is_file() else None for f in V2_FILES}
    data["v2"]["unchanged"] = data["v2"]["sha256_after"] == ctx["want_sha"]
    info: dict[str, Any] = {"run_folder_created": run_dir.is_dir()}
    if run_dir.is_dir():
        files = sorted(p.relative_to(run_dir).as_posix() for p in run_dir.rglob("*") if p.is_file())
        cv = [f for f in files if f.startswith("cv/")]
        info.update(files=len(files), outbox_eml=sum(1 for f in files if f.startswith("outbox/") and f.endswith(".eml")),
                    temp_files=sum(1 for f in files if Path(f).name.startswith(".state_")),
                    cv_files={"pdf": sum(f.endswith(".pdf") for f in cv), "docx": sum(f.endswith(".docx") for f in cv),
                              "record": sum(f.endswith(".record.json") for f in cv), "other": sum(
                                  not f.endswith((".pdf", ".docx", ".record.json")) for f in cv)},
                    cv_sha256=sorted(_sha_file(run_dir / f) for f in cv if f.endswith((".pdf", ".docx"))))
        named = [f for f in files if f == "state.json" or re.fullmatch(r"(run_report_[0-9-]+\.json|review_queue_[0-9-]+\.md)", f)]
        info["sha256"] = {f: _sha_file(run_dir / f) for f in named}
        if (run_dir / "state.json").is_file():
            st = dr.Store.load(run_dir / "state.json")
            opps = list(st.opportunities.values())
            info["store"] = {"opportunities": len(opps), "states": dict(sorted(Counter(o.state for o in opps).items())),
                             "with_description": sum(1 for o in opps
                                                     if o.snapshots and o.snapshots[-1].get("description_sha256")),
                             "cv_versions": sum(len(o.resume_versions) for o in opps), "cv_owed": sum(
                                 1 for o in opps if o.auto_tailor_pending and not o.resume_versions), "events": len(st.events)}
        reports = sorted(run_dir.glob("run_report_*.json"))
        if reports:
            rr = json.loads(reports[-1].read_text(encoding="utf-8"))
            notes = rr.get("notifications") or []
            info["run_report"] = {
                **{k: rr.get(k) for k in ("seen", "new", "changed", "unchanged", "closed", "evaluated", "auto_tailor_planned",
                                          "events_added")},
                "by_state": rr.get("by_state"),
                "cv_packages": [{"version": p.get("version"), "qa_status": p.get("qa_status"),
                                 "cv_sha256": str(p.get("cv_sha256"))[:12]} for p in rr.get("packages") or []],
                "messages_written_as_files_not_sent": dict(Counter(str(n.get("kind")) for n in notes if n.get("sent_now"))),
                "warnings": len(rr.get("warnings") or []),
                "tools_missing_warning": any("document tools are not available" in str(w) for w in rr.get("warnings") or []),
                "safeguards": rr.get("safeguards"),
            }
    data["outputs"] = info
    data["database"] = {"driver_loaded": sorted(m for m in sys.modules if m.split(".")[0] in DB_MODULES)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, help="repository folder whose private/ holds the inputs")
    ap.add_argument("--export", required=True, help="the reviewed export (agents/src and packages/cv-builder)")
    ap.add_argument("--expect-digest", required=True, help="the export digest named in report 52")
    ap.add_argument("--profile", required=True, help="a profile file name in private/internpilot2/ (C1's new version)")
    ap.add_argument("--expect-profile-sha", help="the confirmed profile's fingerprint from C1's trace")
    ap.add_argument("--postings", required=True, help="the owner's postings file name in private/internpilot2/")
    ap.add_argument("--v2-trace", default="v2-discovery_20261126T045524Z.json", help="V2's JSON trace in live_evidence/")
    ap.add_argument("--max-postings", type=int, default=MAX_POSTINGS, help="may only be lowered")
    ap.add_argument("--max-cv", type=int, default=MAX_CV, help="may only be lowered")
    ap.add_argument("--max-seconds", type=int, default=MAX_SECONDS, help="may only be lowered")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    evidence = root / "private" / "internpilot2" / "live_evidence"
    if not evidence.is_dir():
        print("REFUSED: private/internpilot2/live_evidence/ was not found under --root; nothing was run")
        return 2
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    trace = Trace(evidence / f"c2-daily_{stamp}.txt", os.environ.get("HOME", ""))
    data: dict[str, Any] = {"trace_version": 1, "stamp": stamp, "checks": [],
                            "helper_sha256": _sha_file(Path(__file__).resolve())}
    trace.line(f"C2 supervised daily run (report 52), trace c2-daily_{stamp}")
    trace.line(f"helper sha256 {data['helper_sha256']}")
    verdict, why, code, ctx = "", "", None, None
    wire = Tripwire()
    try:
        try:
            ctx = preflight(a, root, trace, data)
        except Refused as e:
            verdict, why = "REFUSED", str(e)
            trace.line("REFUSED before the run: " + why)
            return 2
        run_dir = ctx["run_dir"]
        run_dir.mkdir(parents=True)
        shutil.copyfile(ctx["v2_dir"] / "state.json", run_dir / "state.json")
        if _sha_file(run_dir / "state.json") != ctx["want_sha"]["state.json"]:
            raise Refused("the seed copy does not match V2's state.json")
        trace.line("seed: V2's state.json copied into the new folder (V2's folder only read)")
        inputs = ctx["inputs"]
        argv2 = ["--postings", str(ctx["postings"]), "--profile", str(ctx["profile"]), "--registry", str(inputs / INPUTS[0]),
                 "--history", str(inputs / INPUTS[1]), "--state-dir", str(run_dir), "--max-cv", str(a.max_cv)]
        data["daily_run_options"] = ["--postings", "--profile", "--registry", "--history", "--state-dir", f"--max-cv {a.max_cv}"]

        def _alarm(_sig: int, _frm: Any) -> None:
            raise StopRun(f"time limit of {a.max_seconds} s reached")

        out = io.StringIO()
        started = time.monotonic()
        data["started_at"] = _now()
        trace.line(f"START {data['started_at']}: daily run, local only, at most {a.max_cv} CVs, {a.max_seconds} s limit; "
                   "Ctrl-C stops it")
        wire.install()
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(a.max_seconds)
        try:
            with contextlib.redirect_stdout(out):
                code = ctx["dr"].main(argv2, root=root)
        except StopRun as e:
            verdict, why = "STOPPED", str(e)
        except KeyboardInterrupt:
            verdict, why = "STOPPED", "Ctrl-C by the owner"
        except SystemExit as e:
            verdict, why = "FAILED", f"the daily run exited with {e.code}"
        except Exception as e:  # noqa: BLE001  (recorded, not hidden)
            verdict, why = "FAILED", f"{type(e).__name__}: {trace.red(str(e))[:200]}"
        finally:
            signal.alarm(0)
        if wire.attempts and verdict != "STOPPED":
            verdict, why = "STOPPED", f"a network connection was attempted ({len(wire.attempts)})"
        data["ended_at"], data["seconds"] = _now(), round(time.monotonic() - started, 1)
        data["daily_run_exit_code"] = code
        data["daily_run_output"] = [trace.red(x) for x in out.getvalue().splitlines()]
        trace.line(f"END {data['ended_at']} after {data['seconds']} s; daily run exit code "
                   + (str(code) if code is not None else "not returned (stopped)"))
        for ln in data["daily_run_output"]:
            trace.line("  | " + ln)
        if not verdict:
            verdict, why = ("COMPLETED", "no stop rule fired") if code == 0 else ("FAILED", f"the daily run returned {code}")
        after_run(ctx, data)
        if not data["v2"]["unchanged"]:
            verdict, why = "FAILED", "V2's run folder changed during the run"
        o, v = data["outputs"], data["v2"]
        trace.line(f"network attempts in this process: {len(wire.attempts)}")
        trace.line(f"V2 folder unchanged: {v['unchanged']} (3 files compared with V2's trace)")
        trace.line(f"run folder created: {o['run_folder_created']}")
        for key in ("store", "run_report"):
            if key in o:
                trace.line(f"{key}: " + json.dumps(o[key], sort_keys=True))
        if o.get("run_folder_created"):
            trace.line(f"files {o['files']}; outbox messages {o['outbox_eml']} (written, not sent); CV files {o['cv_files']}; "
                       f"temporary files {o['temp_files']}")
            for f, h in o["sha256"].items():
                trace.line(f"sha256 {f} {h}")
            for h in o["cv_sha256"]:
                trace.line(f"sha256 cv file {h}")
        trace.line(f"database: driver loaded {data['database']['driver_loaded'] or 'none'}")
        return {"COMPLETED": 0, "STOPPED": 3}.get(verdict, 1)
    except KeyboardInterrupt:
        verdict, why = "STOPPED", "Ctrl-C by the owner"
        return 3
    except Exception as e:  # noqa: BLE001  (recorded, not hidden)
        verdict, why = "FAILED", f"{type(e).__name__}: {trace.red(str(e))[:200]}"
        return 1
    finally:
        data["verdict"], data["reason"], data["network_attempts"] = verdict, why, len(wire.attempts)
        trace.line(f"RESULT: {verdict}: {why}")
        jpath = evidence / f"c2-daily_{stamp}.json"
        body = json.dumps(data, indent=1, sort_keys=True, default=str)
        with open(jpath, "x", encoding="utf-8") as f:
            f.write(trace.red(body))
        trace.line(f"trace files: private/internpilot2/live_evidence/c2-daily_{stamp}.txt and .json")
        trace.close()


if __name__ == "__main__":
    sys.exit(main())
```

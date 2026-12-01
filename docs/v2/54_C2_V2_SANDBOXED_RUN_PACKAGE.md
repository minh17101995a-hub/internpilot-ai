# 54 · C2 v2: the supervised daily run with CVs, inside the deny-network sandbox, the owner's package

26 Nov 2026 · local branch `p44/gate-d-tooling` (not pushed) · prepared at the P4.4 session's request as the next step on
the CV path the owner chose ("CVs: prepare installs"; T1 done, T2 installed: report 53, sections 17 and 19) ·
**preparation only: nothing approved, nothing run on the owner's data.**
- **No contact** with production, the job boards, GitHub or Vercel; nothing downloaded, installed or read from the web.
- **Nothing new in the product.** C2 v2 is a revision of report 52's owner-run helper, outside the product, quoted in full
  in appendix A and pinned by SHA-256.
- **The rehearsal** used the repository's synthetic profile and registry with the real tools now on the Mac: the `docx`
  library (T1) and LibreOffice (T2). **CVs were rendered for real, offline, inside the sandbox.**

## 1. Outcome

- **What C2 v2 adds to C2 v1:**
  - the deny-network sandbox, which the run proves on itself;
  - the denials macOS logged during the run;
  - each CV's check IDs, IDs only;
  - a dedicated LibreOffice profile inside the run folder;
  - **the whole process group ended on the time limit or Ctrl-C** (note 3 of report 53's review);
  - leftover processes swept.

  Everything else is v1's: the checks before the run, the seed copy of V2's store, the counts-only trace, the limits.
- **One design change from report 53, section 5.3, said plainly:**
  - **Why:** inside the sandbox, `ps` cannot start (it is a setuid program) and `log` refuses ("Cannot run while
    sandboxed"); both were tested.
  - **So the helper has two parts:** an **outer** part, outside the sandbox, which checks, launches, times out, sweeps,
    and reads macOS's log; and an **inner** part, which `sandbox-exec` starts inside the pinned profile.
  - **The C2-2 block** therefore does not prefix `sandbox-exec`. It gives the helper the pinned profile, and the helper
    proves the sandbox from inside it.
- **A finding: macOS's log of sandbox denials is best-effort.**
  - With both probe connections refused every time, the denials were logged in some runs and not in others.
  - So the log cannot prove "no network attempt". The proof is the sandbox itself, which refuses either way, together with
    the inner part's two probes, which show it is active in that run.
  - The trace now gives the log's denials together with how many of the two known probe denials it caught.
  - This also corrects one sentence of report 53, section 19.4 (report 53, section 21, appended).
- **Rehearsed offline: 16 of 16 scenarios, 160 of 160 checks.**
  - **Real CVs:** 3 rendered from synthetic data inside the sandbox, **each passing all 19 package checks**.
  - **The time limit and Ctrl-C** ended the run's whole process group while the CVs were being made, with nothing left
    running.
  - **A permissive profile** was refused by the inner part's probes.
- **The owner's next steps:**
  - the postings file (step C2-0, the owner's own work, as report 52 says);
  - C2's approval, with blocks C2-1 and C2-2 below.

## 2. What changed from C2 v1 (report 52)

| | C2 v1 (`c2_daily_run.py`, `bf029453…`) | C2 v2 (`c2_daily_run_v2.py`, `c8246b0a…`) |
|---|---|---|
| Network guard | a tripwire in the helper's process only | the same tripwire in the inner process, **plus the deny-network sandbox around the inner process and everything it starts** (Node, LibreOffice) |
| Proof of the guard | none beyond the tripwire | **the inner part's two probes,** which must both be refused: a loopback TCP connection and the DNS daemon's socket. Otherwise it refuses to run |
| The sandbox profile | | `--sandbox-profile` with `--expect-sandbox-sha` (`c2-offline.sb`, `a0526421…`, from report 53) |
| Network evidence | tripwire count | the tripwire count; the denials macOS logged during the run (best-effort); how many of the 2 probe denials the log caught |
| LibreOffice's profile | the default, under `~/Library` | **dedicated, inside the run folder** (`c2_run/<stamp>/lo-profile`), through `SOFFICE_BIN` with `-env:UserInstallation` |
| Time limit, Ctrl-C | an alarm in the helper's own process; no process group, so a process that Node or LibreOffice started could outlive the run, and nothing checked for one | the inner part runs in its own process group: **SIGTERM to the whole group, then SIGKILL after 5 s**. Ctrl-C reaches only the outer part, which ends the group |
| Leftovers | not checked | after the run, any process of this run (in its group, or naming its run folder) is ended and counted |
| CV checks in the trace | each CV's result | each CV's result **and its check IDs with pass or fail** (A1-A11, B1-B8; B0 appears only when a file cannot be read). IDs only, never the detail, which can quote the CV |
| Inputs, limits, V2's folder, seed, trace format | | unchanged |

## 3. How C2 v2 works

1. **Outer, before the run:** report 52, section 7's checks, plus the sandbox profile's SHA-256 (`a0526421…`) and
   `/usr/bin/sandbox-exec` present.
   - As in v1, the document tools are recorded by version, not checked: the rehearsal saw Node `v24.15.0`, `docx 9.8.1`
     and LibreOffice `26.2.7.3`.
   - A missing tool shows as "missing"; the daily run then makes no CV and says so (report 52, rehearsal C2-A).
2. **Outer:** copies V2's `state.json` into the new run folder (checked by hash).
3. **Outer:** starts `/usr/bin/sandbox-exec -f c2-offline.sb python -I -B c2_daily_run_v2.py --inner …` in a new session,
   so in its own process group. `SOFFICE_BIN` names the dedicated profile in the run folder.
4. **Inner, inside the sandbox:**
   - checks the Python flags and the exact environment;
   - **probes:** a TCP connection to `127.0.0.1:9` and a connection to `/private/var/run/mDNSResponder` must both fail
     with a permission error. It prints the result at once, so even a stopped run keeps it, and refuses if either was not
     denied;
   - loads the daily run from the export (its origin checked) and installs v1's tripwire;
   - runs `daily_run.main` with `--postings` and never `--greenhouse`;
   - prints the daily run's own count lines, then one result line.
5. **Outer, while waiting:** at the time limit, or on the owner's Ctrl-C, it ends the whole group (section 5).
6. **Outer, after the run:**
   - ends any leftover process of this run;
   - reads macOS's log for the run's window;
   - compares V2's folder with V2's trace again;
   - counts the store, the run report and the files, the hashes, and each CV's check IDs;
   - writes the trace.

## 4. The sandbox: proof, evidence, limits

- **The profile:** `build/p52-item4/t2/c2-offline.sb`, reviewed in report 53, section 5.2. It denies outgoing IP, incoming
  and binding IP, and the DNS daemon's socket. It keeps local Unix sockets, which LibreOffice needs.
- **The proof, per run:** the inner part's two probes are refused with a permission error, or the run does not start.
  Rehearsal F ran the helper with a permissive profile, `(version 1)(allow default)`: the TCP probe got "connection
  refused" instead of a permission error, the DNS daemon's socket connected, and the run was refused.
- **T2 is the evidence that LibreOffice works under it:** a real conversion in the sandbox in 8.2 s (report 53, section 19).
  The rehearsal here rendered real CVs under it.
- **macOS's log is best-effort.**
  - In isolated tests, the two probe denials were logged sometimes twice, sometimes not at all, with both connections
    refused each time.
  - In the rehearsal, scenario A's log caught 0 of the 2.
  - So "denials logged: 0" means none were logged, not that none happened. Any attempt is still refused by the sandbox.
  - The trace says how many of the 2 probe denials the log caught: a gauge of that run's log.
- **Limits:**
  - `sandbox-exec` is deprecated by Apple, though present and working on macOS 27.0.1;
  - the outer part runs outside the sandbox, because it must run `ps` and `log`. It contacts nothing: it starts the inner
    part, signals processes, reads the log and writes files.

## 5. The process group and leftovers (report 53's review, note 3)

- **Why it works:** the inner part starts in a new session, so it leads a process group that its children (Node,
  LibreOffice) join. The owner's Ctrl-C goes to the Terminal's foreground group, the outer part only. The outer part then
  ends the inner group in an orderly way.
- **Ending:** SIGTERM to the whole group. The leader is reaped each round, so a zombie does not count; macOS answers a
  group check that holds only a zombie with a permission error, which the rehearsal found and the helper now handles.
  SIGKILL follows if a living member remains after 5 s.
- **The sweep:** after any run, completed or not, `ps` lists processes still in the group, or naming the run folder, which
  LibreOffice's dedicated-profile path makes unique. They are ended and counted.
- **Rehearsal:** with a 4 s limit (D) and Ctrl-C at 4.5 s (E), the group was signalled after the first of the three CVs
  was finished, and afterwards no process naming the run folder was alive.

## 6. The CVs' checks in the trace

- **What the trace takes:** for each CV, from its private `.record.json`: the CV's short hash, version and check result,
  and each check's ID with pass or fail. For example `CV 32fe1df36043 v1: QA passed; 19 checks; failed: none`.
- **The checks:**
  - **Group A (A1-A11):** content against the registry;
  - **Group B (B1-B8):** the PDF text equal to the DOCX text, one A4 page inside the margins, one column, 10 pt with
    fonts embedded and text selectable, no overlap, the headings in order, no hyphen split, real bullets and tabs;
  - **B0** (files readable) appears only for a file that cannot be read.
- **Never in the trace:** the check details, which can quote the CV, and the CV file names, which hold the candidate's
  name.

## 7. LibreOffice's dedicated profile

- **The setting:** the inner part's `SOFFICE_BIN` is `…/soffice -env:UserInstallation=file://<run folder>/lo-profile`.
  This is LibreOffice's documented option, and the renderer splits `SOFFICE_BIN` into the program and its options.
- **The result:** the profile, 49 files in the rehearsal, lives and dies with the run folder; moving the folder to the
  Trash reverts it. The rehearsal found **nothing new in `~/Library`**, as T2 did.

## 8. The trace

`private/internpilot2/live_evidence/c2-daily_<stamp>.txt` and `.json`.
- **It holds everything from v1** (report 52, section 7), plus:
  - the sandbox profile's hash;
  - the inner part's probe results;
  - the tripwire count;
  - the denials logged for the run, with their targets, and the probe gauge;
  - the process-group and leftover counts;
  - LibreOffice's profile file count;
  - each CV's check IDs.
- **It never holds** posting text, a title, an employer, the candidate's name, a CV file name or a check's detail. The
  home folder becomes `~` in both files.

## 9. Stop rules

| | Rule | Result | Rehearsal |
|---|---|---|---|
| 1 | **Any check before the run fails** (v1's list, report 52, section 7): the Python flags; the exact environment, with both switches off; the limits only lowered; the export's digest; the code's and the builder's origin; the settings; the profile and its fingerprint; the inputs; the postings; V2's folder against V2's trace; the run folder new; no database driver. Also the sandbox profile's SHA-256 | `REFUSED`, exit 2; nothing copied | G, R01-R09 |
| 2 | **The inner part's probes are not both refused** (no sandbox, or a permissive one) | `REFUSED`, exit 2; the daily run never starts; the run folder holds only the seed copy | F |
| 3 | **A network attempt in the inner Python process** (the tripwire) | `STOPPED`, exit 3 | report 52, C2-E (same code) |
| 4 | **30 minutes** | the whole group ended; `STOPPED` | D (lowered to 4 s) |
| 5 | **Ctrl-C** | the whole group ended; `STOPPED` | E |
| 6 | **V2's folder changed during the run** | `FAILED` | (as v1) |

## 10. The owner's commands (for C2's own, later approval; none run)

**Step C2-0: the postings file** is the owner's own work, exactly as in report 52, section 10:
`private/internpilot2/c2_postings.json`, 1 to 20 postings, each with an official `https` link and the description pasted.

**Block C2-1: check the helper, the profile and the inputs.** Offline. It names no user and no secret.

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "c8246b0a355c2e9fa2326aa9df887d39814497560cf64e8fd68659b2a74f0ed6  ${H}/helper/c2_daily_run_v2.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/c2_postings.json ${R}/private/internpilot2/discovery_v2/20261126T045524Z ${R}/private/internpilot2/live_evidence /Applications/LibreOffice.app ${H}/node_modules/docx
```

Expected: two `OK` lines, then the five names. Anything else: stop.

**Block C2-2: the run.** Local only, in the same window. It names C1's confirmed profile version and fingerprint (report
52, section 18).

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v2.py --root ${R} --export ${H}/bcab860 --expect-digest a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8 --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.c1-20261126T053005Z.json --expect-profile-sha ff97e87b3793cf714c6ccb11a4def4dd812790b0702e30f367fde1fad0235300 --postings c2_postings.json
```

**What the owner sees:**
- the check lines, including the tools by version;
- the seed copy, and START;
- END, with the sandbox probes "denied";
- the daily run's counts, including `applications submitted 0; employer forms opened 0; employer messages 0; real emails 0`;
- the network, process and file lines;
- one line per CV with its check result;
- `RESULT: COMPLETED`.

**Exit codes:** 0 completed; 3 stopped; 2 refused; 1 failed.

## 11. Offline rehearsal

Each scenario ran the helper unchanged in a fresh process with the exact environment.
- **The inputs:**
  - a synthetic private folder: the repository's synthetic profile and registry, and an empty history;
  - a V2-style seed store made by the real daily run (12 postings, 4 with text) and a V2-style trace;
  - 5 synthetic owner postings with text: 3 continuing seed records and 2 new.
- **The real material:** the reviewed export in `build/p52-item4` (so `docx` resolves from T1's folder), the pinned
  sandbox profile, and the installed LibreOffice.

| Scenario | Exit | Result |
|---|---|---|
| A: real CVs, cap 3 | 0 | completed, the sandboxed part in 8.4 s: **3 CVs rendered, each passing 19 of 19 checks**; probes denied; tripwire 0; denials logged 0; no leftover; LibreOffice profile 49 files in the run folder; nothing new in `~/Library` |
| B: real CVs, cap 1 | 0 | completed: 1 CV, 19 of 19 |
| C: cap 0 | 0 | completed: no CV; LibreOffice not started |
| D: time limit 4 s, while the CVs were being made | 3 | stopped after the first of three CVs: the group signalled; no process of the run left; the sandbox proof kept |
| E: Ctrl-C at 4.5 s | 3 | stopped, the same |
| F: a permissive sandbox profile, `(allow default)` only | 2 | refused by the inner part: the TCP probe "not denied (connection refused)", the DNS daemon's socket "connected"; the run folder held only the seed copy |
| G: the sandbox profile not as pinned | 2 | refused before anything ran |
| R01-R09: a switch on; a credential variable; a wrong digest; a posting without a description; V2's folder differing; the CV cap raised; the run folder existing; not isolated; no evidence folder | 2 | refused |

**Every scenario also checked:**
- the exit code and the result;
- one text and one JSON trace (none without the evidence folder);
- no synthetic fact, posting text, employer, candidate name or home path in either trace;
- V2's folder unchanged;
- writes only to the run folder and the trace;
- nothing new in `~/Library`.

**For each completed run, also:**
- the sandbox proved;
- no denial logged for the run;
- no process left;
- the safeguards all 0;
- one PDF, one DOCX and one record per CV;
- each CV's 19 check IDs.

**For each stopped run, also:**
- the group signalled;
- nothing of the run alive afterwards;
- the sandbox proof kept.

**Result: 16 of 16 scenarios, 160 of 160 checks,** on the final helper, whose traces record its SHA-256 `c8246b0a…`. The
export stayed clean.

**Found and fixed by the rehearsal** (the first run passed 11 of 16):
- **Ending a group whose leader had died raised a permission error:** a zombie-only group, on macOS. The helper now reaps
  the leader and decides with `ps`.
- **The probe denials were missing from macOS's log,** so the denial count became best-effort, with a gauge (section 4).
- **The harness expected 20 check IDs;** a readable CV has 19, because B0 appears only for an unreadable file.
- **A stopped run lost its sandbox proof;** the inner part now prints the probes at once.

**Not covered:** the owner's real profile, registry and postings, and so the real CVs' content. Only C2 shows those, and
only the owner sees them.

## 12. The blocks, checked offline

| Check | Result |
|---|---|
| `zsh -n` on both blocks | both parse |
| The owner-block rules | no `!` or `#`; every variable braced; no user name, no secret |
| C2-1's two checksum lines, run for real | `…/c2_daily_run_v2.py: OK` and `…/c2-offline.sb: OK` |
| C2-1's listing, run for real (names only) | V2's folder, `live_evidence`, `/Applications/LibreOffice.app` and `node_modules/docx` exist. `c2_postings.json` does not exist yet: it is the owner's step C2-0 |
| C2-2 with a stand-in interpreter (a Python file that prints what it receives, started directly) | exactly the ten names, with the values above; the arguments as designed, including the sandbox profile and its SHA-256, and C1's profile version and fingerprint |

## 13. What to check after C2 (the first real CVs)

| Who | Checks | Where |
|---|---|---|
| The P4.4 session | the result; the document tools' versions (`docx 9.8.1`, LibreOffice `26.2.7.3`); the sandbox probes "denied"; tripwire 0; the denials logged (expected 0) and the probe gauge; no leftover process; V2's folder unchanged; the profile's fingerprint is C1's; the postings counted; CVs at most 3, one PDF, DOCX and record each; **each CV's check result and failed check IDs**; the safeguards all 0; messages written, none sent; LibreOffice's profile only in the run folder; nothing new in `~/Library`; no database driver | the C2 trace |
| The owner, privately | the review queue; each CV's PDF (one A4 page, selectable, reads right); each CV's record beside it | the run folder |
| A tracked record | counts, results, check IDs and hashes; never a CV's content | a later report |

## 14. Risks

| Risk | Mitigation |
|---|---|
| The real registry's CVs fail a check that the synthetic ones passed | That is a result, not harm: the CV is kept, never announced, and its failed check IDs are in the trace; the owner reads the details privately |
| The weights still uncalibrated | C1 confirmed them as shown; C2's scores on the owner's own postings are the first calibration evidence (C3) |
| macOS's log misses denials | The sandbox refuses regardless; the probes prove it active per run; the gauge shows the log's completeness |
| `sandbox-exec` disappears in a later macOS | The inner part's probes would then fail, and the run would be refused, not run unprotected |
| LibreOffice leaves a process behind | The group end and the sweep, both rehearsed |
| A new helper version (612 lines) | Quoted in full; 16 scenarios with real tools; pinned by SHA-256, which each trace records |

## 15. Open items

- T2's close: the owner's "T2 done", and the offered re-run of T2-3 with `--expect-version 26.2.7.3` (report 53,
  sections 19.4 and 20).
- C2's own approval, after the owner's postings file exists.
- C3, the owner's review of the packages (report 52, section 8).
- Recording the owner's decisions locally (overrides, reviews) remains development, or item 5 once the daily run's
  results reach the database (report 52, section 14).

## 16. Files, commands and evidence of this preparation

- **Changed:**
  - this report;
  - report 53 (section 21 appended: the denial log is best-effort, so section 19.4's sentence is corrected);
  - `docs/v2/43_MINIMAL_GO_LIVE_PLAN.md` (section 6 status);
  - `docs/v2/README.md`.
  - No product code.
- **Outside git:**
  - `build/p52-item4/helper/c2_daily_run_v2.py` (SHA-256 `c8246b0a…0ed6`);
  - the notes folder `p54-c2v2/`: the helper, `rehearse_c2v2.py`, `SHA256SUMS`, the log, the results and five example
    traces.
- **Commands run, all offline:**
  - the sandbox tests: `sandbox-exec` passes the environment unchanged; `ps` and `log` cannot run inside; signalling a
    sandboxed group works; the log's catch of the probe denials varies;
  - `ruff` on the helper (clean);
  - the rehearsal: first 11 of 16 scenarios; after the fixes 16 of 16 (158 checks); then, with the early probe print and
    its added check for each stopped run, 16 of 16 and 160 of 160;
  - the block checks (section 12).
  - LibreOffice and Node were run only on synthetic data, offline, inside the sandbox.

## 17. The P4.4 session's review (26 Nov 2026)

**Verdict:** correct, with nothing blocking. C2's approval now waits only for the owner's postings file (step C2-0). The
review approves nothing.

It also checked three commits, and none of the three diffs holds UUIDs, IDs, a team name, a ref, email addresses or home
paths:
- `dc63758`, T2 recorded;
- `138dfdb`, this report, with report 53's section 21;
- `3c0aefb`, T2 done.

**What it checked itself:**
- **The helper:** `c2_daily_run_v2.py` is `c8246b0a…0ed6`, and appendix A is byte-identical (612 lines). Against v1 there
  are 370 changed lines, matching section 2: the outer/inner split, the probes, the process group, the sweep, the log
  reading, the check IDs and the dedicated LibreOffice profile.
- **The inner part, read line by line:**
  - `-I -B` is required;
  - the environment check takes exactly the ten names, with `SOFFICE_BIN` being the program plus `-env:UserInstallation`
    in the run folder;
  - the probes are a TCP connection to `127.0.0.1:9` and a Unix-socket connection to the DNS daemon. Only a permission
    error counts as "denied", and both must be denied, or the part refuses. The probe line is printed early;
  - the daily run is loaded from the export, with its origin checked;
  - the tripwire is installed;
  - `daily_run.main` runs with `--postings` and never `--greenhouse`.
- **The outer part, read:**
  - `sandbox-exec -f <pinned profile>`, in a new session;
  - SIGTERM to the group, then SIGKILL after the grace period;
  - the sweep, by process group or by the run folder's unique path in `ps`;
  - `log show` for the run's window.
- **Its own test of the inner part,** run directly under `sandbox-exec` from a temporary root, with the exact environment:
  - **under the pinned `c2-offline.sb` (`a0526421…`):** the probes gave `{"ip": "denied", "dns_daemon": "denied"}`. The
    inner part then loaded the daily run from the export, which refused a deliberately bare postings name (exit 2).
    Result `FAILED`, tripwire 0;
  - **under a permissive `(version 1)(allow default)`:** the probes gave
    `{"ip": "not denied (ConnectionRefusedError)", "dns_daemon": "connected"}`, so `REFUSED`, exit 2;
  - 0 files were written in the temporary run folder, and the export stayed clean.
- **Block C2-2** names C1's confirmed `screening_profile.c1-20261126T053005Z.json` with the fingerprint `ff97e87b…`,
  matching C1's traces.

**Its notes, none blocking, and what was done:**

| | Note | Done |
|---|---|---|
| 1 | The outer part runs outside the sandbox, because it needs `ps` and `log`. It contacts nothing | **Noted;** already documented (section 4, limits) |
| 2 | The denial log is best-effort; the probes are the proof in each run | **Noted;** already documented, with the gauge (sections 4 and 8) |
| 3 | Section 15's first open item, T2's close, is now closed by `3c0aefb` | **Noted:** closed by report 53, section 22. Section 15 stays as written |

**Unchanged by this review:**
- the helper (`c8246b0a…`), the sandbox profile (`a0526421…`) and every pinned value;
- blocks C2-1 and C2-2;
- the rehearsal result.

**Next:** the owner's step C2-0, the postings file; then C2's own approval.

## 18. The owner's acceptance and the postings plan (26 Nov 2026)

**Recorded from the P4.4 session's message,** which quotes the owner's message in the P4.4 session at about 15:00 (+08).
This approves nothing, and nothing was run.

**The owner's words:**
- "I accept the independent review of C2 v2 at commit `138dfdb`."
- "Use the existing C2 v2 tooling without further feature development."
- "Do not execute C2 until the postings file is ready and I give separate approval."
- "Please keep the negative-control posting out of the application shortlist."
- No production contact, emails, submissions, GitHub push or deploys.

**The owner's plan for the postings file (step C2-0):**
- about 12 real internship postings, within the limit of 20: 6 high-potential, 3 moderate, 2 borderline and 1 negative
  control;
- in Singapore, and compatible with January to June 2027.

**The P4.4 session's guidance to the owner,** read from the export's code, with no tooling change:
- the postings schema: `FIELDS` in `cli/daily_run.py` and `DiscoveredPosting` in `pipeline/run.py`;
- a draft skeleton at `private/internpilot2/c2_postings.draft.json`:
  - each posting has a private `_c2_label` key, which the loader drops. The P4.4 session checked that with the real loader;
  - the run reads `private/internpilot2/c2_postings.json`, the name in blocks C2-1 and C2-2, so the finished draft
    takes that name;
- the identity rule, so that V2's Stripe records continue: employer "Stripe", the exact link, no `requisition_id`;
- the history rule against reapplying;
- the strict G4 month rule: a stated "January–June" window goes to unknown (needs confirmation), not to a pass;
- a negative control that fails whatever the profile says: a location outside Singapore (G6 fails) or a full-time role
  (G5 fails);
- the evaluation plan for after the run.

**The builder's reading of the same code** (the reviewed export at `build/p52-item4/bcab860`; read only, nothing run). It
agrees, and shows what the run will do with such a file:
- **The private label:** `load_postings` keeps only the ten `FIELDS` keys: `employer`, `title`, `url`, `location`,
  `location_signal`, `requisition_id`, `description`, `listed`, `internship_type` and `source`. So `_c2_label` never
  reaches the store.
- **The identity:** `job_identity` keys a posting by its ATS link first, then by a requisition ID, then by the link
  itself. The exact link is what keeps a V2 record continuing.
- **G4** (`eligibility/gates.py`):
  - a stated window passes only when it lies strictly inside the availability months;
  - a window that touches or crosses a boundary month is unknown, because the exact days are not stated;
  - a posting that states no window is also unknown.
- **The routing** (`pipeline/policy.py`, `decide`):
  - **any failed eligibility gate,** G5 or G6 included, gives `INELIGIBLE`, whatever the score. **So the code keeps the
    negative control out of the shortlist;**
  - **any unknown eligibility gate** gives `NEEDS_CONFIRMATION` ("Needs your decision", no automatic CV), or `ARCHIVED`
    below the review band;
  - **only an eligible posting can be `SHORTLISTED`:**
    - with an automatic CV at a score of 80 or more. At most 3 CVs per run, ordered by score;
    - without one at a score of 65 to 79.
- **What to expect:**
  - a high-potential posting whose stated window is the full January to June 2027 will be in "Needs your decision", with
    no CV in this run;
  - so C2 may make fewer CVs than six high-potential postings suggest. That is the rule working, not a fault, and worth
    counting that way in the evaluation.

**Next:**
1. The owner finishes the postings file.
2. The owner gives C2's own, separate approval, for blocks C2-1 and C2-2 as reviewed.
3. The P4.4 session reads the trace (section 13).

## 19. Step C2-0: the postings file is ready (26 Nov 2026)

**Recorded from the P4.4 session's message.** This approves nothing, and C2 has not run.

**The owner's instruction,** in the P4.4 session at about 16:15 (+08):
- "I want you to handle the preparation of the C2 postings file."
- Research 6 real internships: 3 high, 1 moderate, 1 borderline and 1 negative control. This replaces section 18's plan
  of about 12.
- "I approve public job research and local preparation of the postings file only. This research must remain separate
  from the network-isolated C2 execution."
- No production access, no candidate information sent out, no C2 run, no CVs, no submissions, no code change, no push
  and no deploy. Then stop and ask for C2's approval.

So the P4.4 session did step C2-0 at the owner's instruction, rather than the owner, as section 10 planned.

**What the P4.4 session did:**
- read V2's local store: titles, links and locations only;
- searched the web with generic terms only, carrying no candidate information;
- fetched the official postings, spaced politely: through Greenhouse's documented public API for two employers, and from
  the employers' own pages for the other two;
- excluded six postings found closed or filled, two of them returning 404;
- kept each description as the official text, converted from HTML to plain text with the wording unchanged.

**The file:** `private/internpilot2/c2_postings.json`, the name that blocks C2-1 and C2-2 use.
- **Written** at 16:22 by an atomic replace of the confirmed empty template: mode 600, 31,926 bytes, 6 postings.
- **Fields:** only report 52's documented ones (`employer`, `title`, `url`, `location`, `location_signal`,
  `requisition_id`, `description`). No category labels and no `source`.
- **Validated** with the export's `load_postings`:
  - 6 read; `https` 6 of 6; descriptions 6 of 6;
  - the identity keys unique;
  - past-application matches: none for all 6.
- **Git ignores it,** and the main checkout's status is unchanged. The builder's names-only check agrees: the file exists
  under that name, and git ignores it.

**The postings, by category.** The categories are kept outside the file.

| | Category | Location | Stated window | In the store |
|---|---|---|---|---|
| 1 | high | Singapore | January to June 2027 | a new record |
| 2 | high | Singapore | January to June 2027 | a new record, keyed by its Greenhouse board link |
| 3 | high | Singapore | 6 months, January to June 2027; the text says full time | a new record |
| 4 | moderate | Singapore | January to June 2027 | a new record |
| 5 | borderline | Singapore | none stated | continues a V2 Stripe record (`req:stripe:<job id>`) |
| 6 | negative control | outside Singapore | not recorded | continues a V2 Stripe record (`req:stripe:<job id>`) |

Apart from Stripe, V2's board (report 51), this report records no employer, title or job ID. A tracked record holds
categories, counts and hashes only (sections 8 and 13). The details are in the private file and the P4.4 session's record.

**The builder's reading of the code for this file** (read only, nothing run):
- **No `source`:**
  - `DiscoveredPosting.source` defaults to `fixture`. The daily run uses it only as the provenance of the JD-verified
    event (`pipeline/run.py`). V2's records carry `greenhouse_api`, from discovery.
  - So the gap is cosmetic in C2. It would matter only if a later step imported this store, and that step should then
    set the provenance right.
- **Posting 3's "full time" does not fail G5.** Its title carries an internship signal, and `eligibility/roles.py` keeps
  such titles internships ("Full-time Marketing Intern (6 months)" is its own example).

**What to expect.** This is the P4.4 session's expectation, and the builder's reading of section 18's rules agrees:
- **Postings 1 to 4** state January to June 2027. Under G4's strict month rule, a window that touches a boundary month
  of the availability is unknown, unless the profile's availability is wider. So these will likely go to
  `NEEDS_CONFIRMATION` (or `ARCHIVED` below 65), with no CV.
- **Posting 5** states no dates, so G4 is unknown, with the same routes.
- **Posting 6** is outside Singapore, so it fails G6: `INELIGIBLE`.
- **So C2 will likely make no CV.**
  - Node and LibreOffice then do not start, as in rehearsal C.
  - The trace will show 0 CVs and 0 files in LibreOffice's dedicated profile: expected, not a fault.
  - The two probes still prove the sandbox.
- **What the run still tests:**
  - eligibility, scoring and ranking;
  - the negative control kept out of the shortlist;
  - V2 continuation. Postings 5 and 6 should count as continuing (changed or unchanged), not new, so the counts should
    read "seen 6: new 4".

**Next:** the owner's own approval of C2, for blocks C2-1 and C2-2 as reviewed. The P4.4 session is asking for it.

## 20. Correction: how a V2 Stripe record continues (appended; section 18 stays as written)

- **What was wrong.** Two statements in section 18 are wrong for V2's Stripe records:
  - the P4.4 session's guidance: employer "Stripe", the exact link, no `requisition_id`;
  - the builder's reading: "The exact link is what keeps a V2 record continuing."
- **Why:**
  - an ATS key comes only from a Greenhouse board link (`boards.` or `job-boards.greenhouse.io/<board>/jobs/<id>`), a
    Lever link or a Workable link (`pipeline/identity.py`);
  - V2's discovery sets `requisition_id` to the job ID (`external_job_id`), and the link to the posting's own
    `original_url` (`pipeline/discovery.py`). V2's Stripe links are not Greenhouse board links;
  - so V2 keyed its Stripe records by requisition: `req:stripe:<job id>`. The P4.4 session checked this against V2's
    store; the builder checked the code only.
- **The rule:** a continuing V2 Stripe entry needs `requisition_id` set to that job ID. Without it, the key becomes
  `url:stripe:…`, and the store gets a duplicate record.
- **The postings file follows the corrected rule:** postings 5 and 6 continue V2's records, and the identity keys are
  unique (section 19).
- **The lesson:** take the identity basis from the stored records, not from the link's shape.

## 21. The owner's approval of C2 (26 Nov 2026)

**Recorded from the P4.4 session's message.**
- **The question:** "Approve C2: one supervised local run on these 6 postings?"
- **The owner's answer:** "Approve C2", in the P4.4 session at about 16:30 (+08). The P4.4 session checked the time with
  `date`.
- **What it covers:** one supervised local run on the 6 postings of section 19, by blocks C2-1 and C2-2 exactly as in
  section 10, unchanged since `138dfdb`. It covers no later run.
- **The state before C2,** as the P4.4 session found it:
  - no `private/internpilot2/c2_run` folder, and no `c2-daily` traces;
  - `c2_postings.json` present, fingerprint `407590f5…`;
  - C1's profile version present (mode 600);
  - `/Applications/LibreOffice.app` and `node_modules/docx` present;
  - the helper (`c8246b0a…`) and the sandbox profile (`a0526421…`) match their pins.
- **Afterwards:**
  - the P4.4 session reads the `c2-daily` trace itself and relays the facts: counts, states and CV check IDs only;
  - the builder records C2 from those facts, against section 13's checks and section 19's expectations. It runs nothing
    meanwhile.

## 22. The C2 inputs changed at the owner's request; C2 has not run, and section 21's approval no longer covers them (26 Nov 2026)

**Recorded from the P4.4 session's message.**
- Sections 19 to 21 stay as written.
- The owner's request names employers, so it is paraphrased here by category. This report still names no employer, title
  or job ID apart from Stripe.
- Nothing was run on the builder's side.

### 22.1 The owner's request

Received in the P4.4 session before 16:43 (+08), when the P4.4 session first checked the time for this step.
- **Posting 1 (high):** the owner has already applied to that role.
  - Record it in the local application history "using the existing workflow". "The application date is unknown; do not
    invent it."
  - Remove it from the postings file and replace it with "the first suitable, open and previously unapplied role" from
    the owner's priority list of three. "Verify official posting status, eligibility requirements and application
    history before selecting the replacement."
  - "Keep the other five postings unchanged."
- **Availability, verbatim:**
  - "My academic term ends in early December 2026."
  - "January–June 2027 is my preferred internship period."
  - "December 2026–May 2027 is also acceptable if the internship starts after my academic term ends."
  - "I am open to starting in December 2026."
  - "Do not assume December 1 is my exact available start date."
  - "Keep the six-month academic internship requirement separate from the availability gate."
  - "Unknown or ambiguous dates should require confirmation rather than automatic rejection."
  - "Propose the minimum necessary profile update. If code changes are required, present the exact issue and proposed
    correction for separate approval."
- "Do not execute C2 yet. No production access, application submissions, email sending, GitHub push or deployment."

### 22.2 The application history (16:46 +08)

The existing workflow is the private manifest plus the check in `docs/v2/06`, section 5.
- **Kept:** the 18 Nov version, byte-identical, as `private/internpilot2/history_manifest.v2026-11-18.1.json` (mode 600,
  90,759 bytes, SHA-256 `0c480cfc…`). It is versioned rather than edited in place, as CLAUDE.md rule 10 asks.
- **The new version, `2026-11-26.1`** (generated on 2026-11-26), with one record appended:
  - the status `SUBMITTED_USER_CONFIRMED`;
  - the owner's confirmation: reported on 2026-11-26, by the owner's statement in chat. `submitted_on` is null, because
    the date is unknown and none was recorded. The record is marked not independently verified;
  - no files; the official posting link.
- **Totals:** confirmed submissions went from 16 to 17. Nothing else changed, and the JSON layout is the same.
- **The file:** 91,942 bytes, mode 600, SHA-256 `58b3bde5…`; the tool's manifest hash `74cc4e53…`.
- **The documented check** (`v2_history_import.py --manifest`, through the export's code, offline):

  | | Records | Submitted | Baseline | Files | Exit |
  |---|---|---|---|---|---|
  | Before | 50 | 16 | matches | 103 of 103 | 0 |
  | After | 51 | 17 | matches | 103 of 103 | 0 |

  The three known missing-file notes are unchanged.
- **The builder's names-only listing:** `history_manifest.json`, which the helper reads, and the kept
  `history_manifest.v2026-11-18.1.json` both exist.

### 22.3 The replacement

Public pages only; nothing about the candidate was sent.
- **Priority 1 was skipped.**
  - The history index matches it as "probable" (same employer and title) to a record reported as submitted on 16 Nov,
    one of the 16. So it is not "previously unapplied".
  - The run would hold it too, by `pipeline/run.py`'s suspected-repeat rule.
  - That record has no link and no requisition number. The owner can say if it was a different requisition.
- **Priority 2 was chosen,** checked on the employer's official pages:
  - live: the page's structured data says it was posted on 25 Sep 2026, and the ATS job feed shows it open for
    applications;
  - in Singapore;
  - its title states January to June 2027, and the text describes a credit-bearing internship of 16 to 24 weeks starting
    January 2027;
  - for bachelor's or master's students, at least 40 hours a week;
  - no language or citizenship requirement;
  - no history match.
- **Priority 3** was not checked (not needed).

### 22.4 The postings file (`private/internpilot2/c2_postings.json`)

- **What changed:** entry 1 was replaced. Entries 2 to 6 are identical to the 16:22 version (compared as data). The JSON
  layout is the same, and the fields are still report 52's seven.
- **Entry 1:**
  - its `requisition_id` is set to the ATS ID, so its identity basis is "requisition";
  - its description is the employer's official text with its structure, from the ATS job feed, plus the page's footer.
    Its words equal the page's structured-data text exactly.
- **The final file:** written at 16:50 (+08) by an atomic replace. 34,962 bytes, mode 600, SHA-256
  `1c0fcb19a596ba3603aa98f1625d3cbe8998dbf8982a763fba132eb5c25c813d`.
- **A deviation:**
  - the first replacement, at 16:47 (SHA-256 `c2c10b4a…`), had the description flattened to one line;
  - the skill check finds sections by line, so it read the posting's preferred tools as mandatory;
  - it was replaced at 16:50 with the structured text, with the same words.
  - **The lesson:** keep a description's headings on their own lines.
- **The 16:22 version** is kept in the P4.4 session's scratch folder, not in the repository.

### 22.5 Revalidation (the export's code, offline, read only)

- **The loader:** 6 postings read; `https` 6 of 6; descriptions 6 of 6. The identity keys are unique.
- **History matches:** none for all 6. The removed posting now matches the new record exactly, which blocks a
  recommendation.
- **V2's state is unchanged:** `7c01b931…`, 772 keys, both Stripe keys present, and no key for the new posting's employer.
- **Modes:** 600 on the postings file, both history versions, C1's profile and the registry.
- **C1's profile fingerprint is unchanged:** `ff97e87b3793cf714c6ccb11a4def4dd812790b0702e30f367fde1fad0235300`.

### 22.6 What the run's checks give

These are the same check functions the run uses, without a relevance score. Nothing was written, and this was not the
C2 run.

| Posting | Category | Result | Why |
|---|---|---|---|
| 1 | high, new | needs confirmation | the school condition (credit-bearing); the dates pass |
| 2 | high | needs confirmation | the degree wording names bachelor's students only; the dates pass |
| 3 | high | needs confirmation | a required tool is not on the record; the dates pass |
| 4 | moderate | `ARCHIVED` | its employer is on the owner's own exclusion list, excluded "for this round" (the profile's provenance); the dates pass |
| 5 | borderline, Stripe | needs confirmation | degree and skills. It states no dates, which is an open condition only |
| 6 | negative control, Stripe | `INELIGIBLE` | the location fails |

- **So C2 would still make no CV,** as section 19 said, but for these reasons.
- **With the score,** a posting held for confirmation but scoring below 65 would be `ARCHIVED` instead (section 18).

### 22.7 Corrections to sections 18 and 19 (appended; both stay as written)

- **The date check.**
  - **What was wrong:** section 18's builder's reading and section 19's "What to expect" named G4's strict month rule
    in `eligibility/gates.py`. The daily run does not use that G4: `screening/decision.py` imports only `g8` (the
    exclusion list) from it.
  - **What the run uses:** dates go through `screening/requirements.py`'s `period_check` (R-PERIOD).
    - It counts a boundary month as inside when the availability covers that month whole: the first month when the
      availability starts on the 1st, the last month when it ends on that month's last day.
    - A window that starts before or ends after the availability, or that uses a month the availability only partly
      covers, is held for confirmation.
    - No dates at all is a non-blocking condition.
  - **So:** with C1's availability in whole months, January to June 2027, the January-to-June windows of postings 1 to 4
    pass. Posting 5's missing dates are a non-blocking condition.
  - **The builder checked this in the code** (read only).
- **The failed checks.**
  - **What was wrong:** section 18 said a failed eligibility gate, "G5 or G6 included", gives `INELIGIBLE`.
  - **What the run uses:** its own checks in `screening/requirements.py`: R-PERIOD, R-LOCATION, R-ROLE, R-DEGREE,
    R-SKILL and others. `screening/decision.py` maps them as follows:
    - any failed check gives `INELIGIBLE`, whatever the score;
    - a blocking unknown gives `NEEDS_CONFIRMATION`, or `ARCHIVED` below 65;
    - a non-blocking unknown is listed as a condition and leaves the posting eligible;
    - a match on the owner's exclusion list gives `ARCHIVED`.
  - **What still holds:**
    - the negative control fails R-LOCATION (not G6) and stays out of the shortlist;
    - section 19's note on posting 3's "full time" holds under R-ROLE, which uses the same classifier
      (`eligibility/roles.py`).
- **The exclusion list.**
  - Section 19 missed that posting 4's employer is on the owner's exclusion list.
  - The P4.4 session chose that posting at C2-0 without running the checks first. It records that as its oversight.

### 22.8 The availability review

No profile change is proposed, so the fingerprint stays C1's.
- **January to June 2027** already passes, as whole months.
- **A posting that starts in December 2026** (for example, December 2026 to May 2027) is held for confirmation ("starts
  before your availability"), never rejected.
- **Setting 2026-12-01** would pass "December 2026 to May 2027" automatically, and the owner said not to assume that
  date.
- **Any other December day** would be invented, and it would also need a code fix.
  - With a mid-month start (tested with a test value only), "starting December 2026" with no end date becomes a
    non-blocking condition.
  - The reason: `period_check`'s start-only branch does not check a partly available start month. The builder's reading
    of the code agrees.
- **The six-month academic requirement** is not in the profile or in any V2 check.
  - R-PERIOD's length check compares only a posting's stated minimum with the length of the availability.
  - So nothing derives availability from the requirement, and nothing rejects on it.
  - But the run won't flag a posting shorter than six months either: posting 1 states 16 to 24 weeks.
- **Unknown dates are never a rejection.** Vague, conflicting and partly overlapping dates are held. No dates at all is
  an open condition.
- **Code changes:** none required. Two optional ones go to the owner, each only for separate approval:
  - (a) if a December date is set later, hold "starting December 2026" when the start month is only partly available;
  - (b) make "no dates" hold a posting for confirmation.
- **The builder's note on (b):** today, a posting with no dates that is otherwise clear stays eligible, so it can be
  shortlisted and get an automatic CV at a score of 80 or more (`screening/decision.py`). That is the case (b) would
  change.

### 22.9 The approval status

- **Section 21's approval no longer applies.** It covered the 16:22 file (`407590f5…`). The postings file and the history
  have changed since, so C2 needs the owner's fresh approval on the final inputs. The owner said not to run C2 yet.
- **Pending first:** the owner's decision on posting 4, to keep it or replace it.
- **Blocks C2-1 and C2-2 are unchanged,** and still name `c2_postings.json`. Block C2-2 passes the file by name, not by
  hash. Two checks would tie the run to the approved inputs:
  - the trace's JSON records the file's SHA-256 (`postings.file_sha256`), so the record after the run can confirm it
    equals the approved file's;
  - the helper reads `history_manifest.json`, so confirm just before the run that this is the new version
    (`58b3bde5…`).

## 23. Two owner-confirmed facts, a new profile version and eight postings; block C2-2 amended for review (26 Nov 2026)

**Recorded from the P4.4 session's message.**
- Earlier sections stay as written.
- Categories, counts and hashes only: no employer, title or job ID apart from Stripe.
- C2 has not run. The builder ran nothing apart from the offline block checks in section 23.8.

### 23.1 The owner's request

Pasted in the P4.4 session; received before 17:02 (+08). It is quoted verbatim, except where it names an employer, a
school or a programme; those words are bracketed.
- **The credit-bearing internship:** "Credit-bearing internship — Confirmed. My internship under [the owner's programme]
  is a credit-bearing internship. Please record this as an owner-confirmed fact and use it to resolve the
  school-condition blocker for [posting 1]. Keep the internship duration requirement separate. Do not assume every
  internship between 16 and 24 weeks automatically satisfies [the school's] requirements."
- **Microsoft Office:** "Microsoft Office — Confirmed. I confirm that I am proficient in Microsoft Office. Please update
  my candidate profile and evidence registry accordingly, with owner-confirmed provenance."
  - "Microsoft Office: Proficient."
  - "Excel: Retain the existing Intermediate proficiency."
  - "Do not infer advanced Excel, VBA, macros or other specialized capabilities."
  - "Do not add unconfirmed technical skills."
  - Re-evaluate [posting 3].
- **The sample:**
  - remove [posting 4] "because [its employer] is excluded for this round";
  - "Keep the other five postings";
  - "Find three additional suitable internships, prioritizing genuine eligibility and career alignment";
  - check a named priority role first;
  - "Target eight postings in total";
  - "Retain [the Stripe posting outside Singapore] as the negative control";
  - "rerun the existing offline eligibility preview for every posting."
- **Integrity:**
  - "Preserve the previous profile version."
  - "Record the two new facts as explicitly confirmed by the owner."
  - "Update the profile version and fingerprint using the existing approved workflow."
  - "Reconcile the new profile with the confirmed C1 evidence."
  - "Preserve application history and employer exclusions."
  - "Do not change availability dates, eligibility logic or scoring weights."
  - "Do not invent supporting documents or proficiency levels."
- "Avoid additional development unless a genuine defect prevents the confirmed facts from being represented correctly."
- "Approved: these two candidate facts, local profile updates, public job research, postings-file preparation and
  offline eligibility checks."
- "Do not execute C2, access production, send emails, submit applications, push GitHub or deploy."
- "Stop when the updated inputs are ready and request my final C2 execution approval."

### 23.2 The profile's new version (17:02 +08)

It was made with C1's confirm pattern: a new file created exclusively (`O_EXCL`), mode 600, validated with the code's
model and read back. C1's file is unchanged. C1's helper can change only weights, so it was not used.
- **The new file:** `private/internpilot2/screening_profile.facts-20261126T090203Z.json`, version
  `2026-11-18.1+c1-20261126+facts-20261126`.
  - Fingerprint `9def841205eeb16f29e7c42e00a863d94841dd73639b2563a9c43d7df331c54f`.
  - File SHA-256 `308ef809…`, 3,369 bytes.
- **The changes against C1's version** (fingerprint `ff97e87b…`), and nothing else:
  - `verified_skills` gains "Microsoft Office";
  - `skill_levels` gains "Microsoft Office": "proficient", the owner's own word. Excel stays "intermediate";
  - two new provenance entries quote the owner: the Microsoft Office confirmation, and the credit-bearing fact, marked
    "recorded only". No earlier provenance text changed.
- **Unchanged:** the availability dates, exclusions, aliases, weights, industries, skills recorded as not held, school
  approval, degree, languages and remote setting.
- **How the code reads "proficient":**
  - its level scale is basic, intermediate, advanced and expert, and it ranks a level outside the scale as basic;
  - levels are compared only when a posting asks for an advanced level, so an advanced requirement stays unmet
    (`screening/requirements.py`; the builder's reading agrees);
  - nothing above the owner's word is inferred.

### 23.3 The evidence registry's new version (17:02 +08)

- **Kept:** the 18 Nov version, byte-identical, as `evidence_registry.v2026-11-18.1.json` (mode 600, `879cb62f…`).
- **Now:** `evidence_registry.json` is version `2026-11-26.1`: mode 600, 63,632 bytes, file SHA-256 `a0db2586…`. Its
  canonical hash is `000f7983…`; it was `a4ea645f…`.
- **The only change:** one note quoting the owner's Microsoft Office confirmation.
- **No block was added or marked approved:**
  - the schema approves an entry only through a source CV of kind `owner_submitted` or `owner_approved`;
  - no submitted CV states Office (0 of 44 statements; 0 approved skill blocks);
  - making up a source CV would invent a document.
- **Approved statements 33 and approved skill blocks 9:** both unchanged.

### 23.4 The eight postings

`private/internpilot2/c2_postings.json`, written at 17:08 (+08) by an atomic replace: mode 600, 50,464 bytes, SHA-256
`29d1f19d9ba4e54c4dcf91f37a266c586c0eed10c5340c9ec37b4ce634fc3c2f`.

| | Category | Dates stated | Note |
|---|---|---|---|
| 1 | high | January to June 2027 | the replacement of 16:50 (section 22) |
| 2 | high | January to June 2027 | kept |
| 3 | high | January to June 2027 | kept |
| 4 | borderline (Stripe, Singapore) | none | kept; continues a V2 record |
| 5 | new | none | |
| 6 | new | January to June 2027 | requisition ID set |
| 7 | new | January to June 2027 | requisition ID set |
| 8 | negative control (Stripe, outside Singapore) | not recorded | kept; continues a V2 record |

- **Kept and removed:** the five kept postings are identical to the 16:50 file. The moderate posting, whose employer is
  excluded, is removed.
- **The three new postings** were checked on the employers' official pages or ATS job feeds:
  - all open, in Singapore, product or AI roles, and open to master's students;
  - no history match, and no employer on the exclusion list.
- **Descriptions** are the official text, with headings on their own lines. For postings 6 and 7, the text is the feed
  text plus the page's footer, and its words equal the page's structured data exactly.
- **The research** used generic web searches with no candidate information; nothing about the candidate was sent.
  - Skipped as not genuinely eligible: one role open only to bachelor's students; one closed role; a third role at an
    employer where the owner has already applied twice.
  - One employer's site refused automated access, and it was not retried.
- **The 16:50 file** is kept in the P4.4 session's scratch folder.

### 23.5 Revalidation (the export's code, offline, read only)

- **Postings:** 8 read; `https` 8 of 8; descriptions 8 of 8; identity keys unique.
- **History** `2026-11-26.1` (`58b3bde5…`, unchanged): no match for any of the 8.
- **Modes:** 600 on every input and every kept version.
- **V2's state:** unchanged (`7c01b931…`).
- **No run yet:** no `c2_run` folder and 0 `c2-daily` traces. The main checkout's status is unchanged.

### 23.6 The offline preview

The run's own check functions, without a score; nothing was written. Results with the new profile:

| Posting | Result | Why |
|---|---|---|
| 1 | needs confirmation | R-SCHOOL, blocking: the posting states a credit-bearing internship (gap (a)) |
| 2 | needs confirmation | R-DEGREE: the wording names bachelor's students only |
| 3 | **clear** | R-SKILL (Microsoft Office) is resolved by the new fact |
| 4 | needs confirmation | R-DEGREE; R-SKILL: two skills recorded as not held |
| 5 | needs confirmation | R-SKILL: an AI skill that the posting names is not on the record |
| 6 | **clear** | |
| 7 | needs confirmation | R-SKILL, blocking: the posting lists tools as "one or more of", and the check reads each one as mandatory (gap (c)) |
| 8 | ineligible | R-LOCATION fails; R-SKILL and R-COHORT open. The negative control works |

- **Against C1's profile,** only posting 3 changes: needs confirmation, then clear. Postings 1 and 6 were checked with
  both profiles and are unchanged.
- **Automatic-CV candidates:** postings 3 and 6, subject to the score (80 or more; at most 3). So C2 may now make its
  first CVs.
- **Expected counts:** seen 8, new 6. Postings 4 and 8 continue V2's records.
- **The builder's notes:**
  - a CV for posting 3 would not state Microsoft Office. CVs use approved registry entries only, and none states it
    (section 23.3; gap (b));
  - if CVs are made, Node and LibreOffice start inside the sandbox, so section 13's checks apply in full: each CV's 19
    check IDs, LibreOffice's profile in the run folder, and nothing new in `~/Library`.

### 23.7 Gaps found

These are proposals only, each for the owner's separate approval. No code was changed.
- **(a) The credit-bearing fact can't be used.**
  - **Why:** the screening profile has no field for it (`extra="forbid"`). `requirements._SCHOOL` matches
    "credit-bearing" together with endorsement letters and leave of absence, and always returns a blocking unknown.
  - **Proposal:**
    - an optional profile field for the owner's credit-bearing status (`owner_confirmed`, `documented` or `unknown`).
      It is left out of `sha256()` when unknown, so older fingerprints don't change;
    - split the pattern, so that a posting whose only school condition is credit-bearing status becomes a non-blocking
      condition when the owner has confirmed it. Endorsement letters and leave of absence stay blocking;
    - duration stays separate: R-PERIOD is untouched, and there is no six-month rule;
    - tests.
  - **Effect:** posting 1 becomes clear. It needs a new export, new pins and a new review before any run.
- **(b) No source kind for an owner-confirmed fact.** The registry has none, so a confirmed skill cannot reach a CV until
  the owner approves a CV that states it.
- **(c) "One or more of" lists.** R-SKILL treats each item of a list such as "one or more of the following: A, B, C" as
  mandatory (posting 7).
- **(d) From section 22.8:** the start-only branch and partly available start months, and whether "no dates" should hold
  a posting.

### 23.8 Block C2-2, amended (for the P4.4 session's review)

The new profile is a new file, so only two values change in section 10's block C2-2:
- `--profile screening_profile.facts-20261126T090203Z.json` (it was `screening_profile.c1-20261126T053005Z.json`);
- `--expect-profile-sha 9def8412…` (it was `ff97e87b…`).

Everything else is unchanged: the environment, the export digest, the helper and sandbox pins, the postings name, and
block C2-1. Section 13's check "the profile's fingerprint is C1's" now reads as this version's fingerprint.

**Block C2-2 (amended):**

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v2.py --root ${R} --export ${H}/bcab860 --expect-digest a772de79a954f2acb9acbeec487baebda8a9856acc243647c368ac9fa96efbd8 --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.facts-20261126T090203Z.json --expect-profile-sha 9def841205eeb16f29e7c42e00a863d94841dd73639b2563a9c43d7df331c54f --postings c2_postings.json
```

**Checked offline:**

| Check | Result |
|---|---|
| Against section 10's block C2-2, word by word | differs in exactly the two values above |
| `zsh -n` | parses |
| The owner-block rules | no `!` or `#`; every variable braced; no user name, no secret |
| With a stand-in interpreter (prints what it receives) | exactly the ten names, with the values as before; the 19 arguments, with the new profile name and fingerprint |
| The helper accepts the new name | it takes any file directly in `private/internpilot2/`, loads it with the export's model, and refuses unless `profile.sha256()` equals `--expect-profile-sha` (appendix A) |
| The builder's names-only listing | the new profile, C1's profile and both registry versions exist; there is no `c2_run` folder |

**What ties the run to the approved inputs** (as in section 22.9):
- the trace records the profile's file, version and fingerprint, and the postings file's SHA-256. So the record after the
  run can confirm `9def8412…` and `29d1f19d…`;
- the helper reads `evidence_registry.json` and `history_manifest.json` by name. So confirm just before the run that
  they are `a0db2586…` and `58b3bde5…`.

### 23.9 The approval status

- **Section 21's approval** covered a superseded file.
- **The P4.4 session is asking the owner for the final C2 approval:**
  - one supervised local run on these 8 postings;
  - blocks C2-1 and C2-2, with C2-2 amended as in section 23.8 after the P4.4 session's review;
  - the inputs: postings `29d1f19d…`, profile `9def8412…`, registry `2026-11-26.1`, history `2026-11-26.1`.
- **The P4.4 session will relay the owner's answer verbatim.**

## 24. The owner's final approval of C2 (26 Nov 2026)

**Recorded from the P4.4 session's message.**
- Earlier sections stay as written.
- The builder ran nothing, and touches neither `build/p52-item4` nor `private/` while C2 runs.

**The approval:**
- **The question shown:** "Approve C2 on these eight postings with the new profile?"
- **The owner's answer:** "Approve C2", in the P4.4 session at about 17:16 (+08). The P4.4 session checked the time with
  `date`, at 17:16:55.
- **What it covers:** one supervised local run on the 8 postings of section 23.4, by block C2-1 (section 10, unchanged)
  and block C2-2 as amended in section 23.8. It covers no later run.

### 24.1 The P4.4 session's review of `b33e244`: correct, nothing blocking

- **Block C2-2,** compared word by word with section 10's: exactly two values differ, `--profile` and
  `--expect-profile-sha`. They equal the new profile's file name and fingerprint. Everything else is unchanged, and
  `zsh -n` parses it.
- **The helper** (`c8246b0a…`) takes any file directly in `private/internpilot2/`, and refuses unless `profile.sha256()`
  equals `--expect-profile-sha`.
- **A privacy scan** of the commit's 218 added lines found no employer other than Stripe, no school or programme, and no
  IDs, email addresses, home paths or slugs.
- **Section 23.8's note, agreed:** the trace records neither the registry's nor the history's fingerprint. The P4.4
  session checked both just before giving the blocks (section 24.2), and will check them again after the run.

### 24.2 The state before C2 (checked 17:16 to 17:17 +08)

| Item | Recorded |
|---|---|
| Postings | `29d1f19d…` |
| Registry | `a0db2586…` (version `2026-11-26.1`) |
| History | `58b3bde5…` (version `2026-11-26.1`) |
| Profile file | `308ef809…` (fingerprint `9def8412…`) |
| Modes | 600 on all four |
| Helper and sandbox profile | both match their pins (`c8246b0a…`, `a0526421…`) |
| The export's digest | recomputed: `a772de79…` (79 files), equal to the block's pin |
| V2's state | `7c01b931…` |
| LibreOffice and `node_modules/docx` | present |
| Earlier runs | no `c2_run` folder, and 0 `c2-daily` traces |

### 24.3 Afterwards

- **The P4.4 session** reads the `c2-daily` trace itself and relays the facts only: counts, states, CV check IDs, and the
  four input fingerprints after the run.
- **The builder records C2 from those facts,** against section 13's checks and section 23.6's expectations:
  - seen 8, new 6;
  - automatic CVs at most 2 (postings 3 and 6, subject to the score);
  - the negative control ineligible;
  - and section 13's checks:
    - the sandbox probes denied, tripwire 0, no leftover process;
    - V2's folder unchanged;
    - the profile `9def8412…` and the postings `29d1f19d…` in the trace;
    - the safeguards all 0, and nothing new in `~/Library`;
    - if CVs are made: each CV's 19 check IDs, and LibreOffice's profile only in the run folder.

## 25. C2 done, as expected: the first real CVs (26 Nov 2026)

**Recorded from the P4.4 session's reading** of the trace, the run's store and the file checks.
- **The builder cross-checked the trace itself,** the text and the JSON: every fact below that the trace holds matches.
  The builder opened nothing else under `private/`.
- **Earlier sections stay as written.**
- **The content rule:** categories, positions, counts and hashes only. No employer, title or job ID apart from Stripe,
  and never CV content.

### 25.1 The run

- The owner ran blocks C2-1 and C2-2 (amended, section 23.8) in their own Terminal and reported "C2 done". The P4.4
  session checked the time with `date`, at 17:18:41 (+08).
- **The trace:** `private/internpilot2/live_evidence/c2-daily_20261126T091811Z.txt` (4,686 bytes) and `.json` (7,594
  bytes). It records the helper `c8246b0a…`.
- **The run:** START 09:18:12.080Z, END 09:18:24.081Z (17:18:12 to 17:18:24 +08). The sandboxed part took 12.0 s, with
  inner exit code 0.
- **`RESULT: COMPLETED`**, "no stop rule fired"; 0 stderr lines.

### 25.2 The checks before the run: all ok

| Check | Recorded |
|---|---|
| Python | 3.14.6, isolated, no bytecode files |
| Environment | exactly 10 names; both live-read switches off |
| Sandbox profile | `a0526421…` |
| Export | digest `a772de79…` (79 files) |
| Code origin | the export |
| Settings | live reads off; `SUBMISSION_MODE` disabled; `DAILY_APPLICATION_LIMIT` 0; model calls off; email disabled; credentials unset 4 of 4 |
| Profile | `screening_profile.facts-20261126T090203Z.json`, version `…+facts-20261126`, fingerprint `9def8412…`: the approved one |
| Postings | 8, each with an `https` link and a description; inputs 3 of 3 present; file SHA-256 `29d1f19d…`: the approved one |
| V2's folder | 3 of 3 files match V2's trace |
| Run folder | new: `c2_run/20261126T091811Z` |
| Document tools | Node v24.15.0, `docx 9.8.1`, LibreOffice 26.2.7.3, with a dedicated profile in the run folder |
| Database | no driver loaded |
| Seed | V2's `state.json` copied; V2's folder only read |

### 25.3 The daily run's counts

| | Recorded |
|---|---|
| Postings | seen 8: new 6, changed 0, unchanged 2, closed 0; evaluated 8. **As expected** ("seen 8, new 6") |
| Store states | `INELIGIBLE` 35, `NEEDS_CONFIRMATION` 19, `READY_FOR_OWNER_REVIEW` 2, `SOURCE_LIMITED` 722 |
| Store totals | 778 opportunities (772 from V2 plus 6 new); events 1,680 (36 added); CVs owed 0; CV versions 2 |
| CVs | planned 2, created 2, QA passed 2 |
| Messages | 2 written as files (dry run, nothing sent); warnings 0 |
| Safeguards | applications submitted 0; employer forms opened 0; employer messages 0; real emails 0 |

### 25.4 The eight postings

From the run's store; the P4.4 session read only the state, the score and the eligibility of the 8 keys. **The results
match section 23.6's offline preview exactly.**

| Posting | Category | State | Score | Note |
|---|---|---|---|---|
| 1 | high | `NEEDS_CONFIRMATION` | 71.2 | held, as in section 23.6 (R-SCHOOL; gap (a)) |
| 2 | high | `NEEDS_CONFIRMATION` | 82.3 | above 80, but held on the degree wording |
| 3 | high | `READY_FOR_OWNER_REVIEW` | 86.6 | clear: **CV made** |
| 4 | borderline (Stripe, Singapore) | `NEEDS_CONFIRMATION` | 73.8 | held, as in section 23.6 |
| 5 | new | `NEEDS_CONFIRMATION` | 81.2 | above 80, but held on R-SKILL |
| 6 | new | `READY_FOR_OWNER_REVIEW` | 92.2 | clear: **CV made** |
| 7 | new | `NEEDS_CONFIRMATION` | 73.6 | held, as in section 23.6 (R-SKILL; gap (c)) |
| 8 | negative control (Stripe, outside Singapore) | `INELIGIBLE` | 75.3 | kept out of the shortlist: **the negative control works** |

### 25.5 The CVs

| CV | Version | QA | Checks | Failed |
|---|---|---|---|---|
| `4f6c750f9a64` | 1 | passed | 19: A1-A11, B1-B8 | none |
| `62a09688e3f3` | 1 | passed | 19: A1-A11, B1-B8 | none |

- **The files:** PDF 2, DOCX 2, record 2, other 0; temporary files 0.
- **The 4 CV files' SHA-256:** `0a2923c9…`, `4f6c750f…`, `62a09688…`, `fef17d97…`. The P4.4 session checked them
  against the trace, and all match.
- **The run's outputs,** also matching the trace: review queue `a86114fc…`, run report `af5f02e0…`, `state.json`
  `fab32585…`.
- **The run folder:** 11 files, plus 49 in LibreOffice's dedicated profile. The outbox holds 2 `.eml` messages, written,
  not sent.
- **Opened by nobody but the owner:** neither the P4.4 session nor the builder opened any CV, record, message or the
  review queue. Those are the owner's private checks (section 13).

### 25.6 Network, processes and leftovers

- **Sandbox probes:** ip "denied", dns_daemon "denied".
- **Tripwire attempts:** 0.
- **Denials logged for this run:** 0, with no targets.
  - The probe gauge caught 2 of 2 (log query exit 0).
  - So, as far as the gauge can show, this run's log was complete (section 4). Rehearsal A's gauge had caught 0 of 2.
- **Processes:** group signalled 0, leftovers 0. The P4.4 session found no LibreOffice, helper or `docx` process at
  17:19.
- **`~/Library`:** nothing LibreOffice-related changed since 17:17 (the P4.4 session's search, to depth 4).

### 25.7 The inputs after the run (the P4.4 session, 17:19:40 +08): all unchanged

| Input | After the run |
|---|---|
| Postings | `29d1f19d…` |
| Registry | `a0db2586…` |
| History | `58b3bde5…` |
| Profile file | `308ef809…` |
| V2's `state.json` | `7c01b931…`. The trace also says V2's 3 files are unchanged, before and after |

### 25.8 Against section 13's checks and section 23.6's expectations

| Check | Result |
|---|---|
| The result | `COMPLETED` |
| The document tools' versions | `docx 9.8.1`, LibreOffice `26.2.7.3` |
| The sandbox probes | both "denied" |
| Tripwire | 0 |
| Denials logged, and the probe gauge | 0; 2 of 2 |
| Leftover processes | none |
| V2's folder | unchanged |
| The profile's fingerprint | `9def8412…`, the approved version (section 13's "C1's" reads as this version's, section 23.8) |
| The postings counted | 8, file `29d1f19d…` |
| CVs at most 3, with one PDF, DOCX and record each | 2 CVs: 2 PDFs, 2 DOCX files, 2 records |
| Each CV's result and failed check IDs | both passed 19 of 19; failed none |
| The safeguards | all 0 |
| Messages | 2 written, none sent |
| LibreOffice's profile only in the run folder; nothing new in `~/Library` | 49 files in the run folder; nothing changed in `~/Library` |
| No database driver | none loaded |
| Seen 8, new 6 (section 23.6) | seen 8: new 6, unchanged 2 |
| Automatic CVs at most 2: postings 3 and 6 (section 23.6) | 2: postings 3 and 6 |
| The negative control ineligible (section 23.6) | `INELIGIBLE` |

**Every check holds. C2 is done, as expected.**

### 25.9 Observations (not faults)

- **File modes:**
  - the outputs and traces are mode 644 inside `private/internpilot2` (mode 700). That matches the earlier traces
    (`c1-confirm`, `t2-check`, `v2-discovery`);
  - `state.json` and LibreOffice's profile are 600 and 700.
- **Two postings scored 80 or more but stay held on open points:** posting 2 on the degree wording, posting 5 on an
  AI-skill mapping.
  - No local tool applies an owner override, so their CVs need the owner's decision first.
  - This links to gaps (a) to (d), which remain proposals (section 23.7).
- **Neither CV states Microsoft Office** (gap (b)).

### 25.10 Next: the owner's own private checks

- **The review queue,** and each CV's PDF with its record beside it, in `c2_run/20261126T091811Z`. Each PDF should be one
  A4 page, with selectable text, and read right.
- **Nothing was submitted,** and nothing can be without the owner's explicit approval.
- **Then C3** (report 52, section 8). Any of gaps (a) to (d) needs its own approval.

**The builder's deferred scan** (section 24): `b33e244..66c5faa`, run after C2 ended, with both addresses: no matches,
no ref-shaped tokens, no binary files.

## 26. C2 closed (26 Nov 2026)

**Recorded from the P4.4 session's message.** Earlier sections stay as written.

**The owner's words,** received in the P4.4 session before 17:27 (+08), when the P4.4 session checked the time with
`date`. Employers are bracketed: "I accept the C2 execution results. The run successfully processed eight real
internship postings, generated two CVs for [postings 6 and 3], and passed all technical and privacy checks. Please
formally close C2 and prepare C3."

**C2 is closed at the owner's acceptance.** The final state:
- trace `c2-daily_20261126T091811Z`, `COMPLETED`;
- 2 CVs, each passing 19 of 19 checks;
- 5 postings held for confirmation, and 1 ineligible (the negative control);
- the inputs unchanged; 2 messages written, none sent; nothing submitted.

**What stays as it is:**
- the helper (`c8246b0a…`), the sandbox profile (`a0526421…`), the export (`a772de79…`) and blocks C2-1 and C2-2 (as
  amended);
- no further C2 run is approved.

**C3 is next.** It is the owner's private review of the two CVs (report 52, section 8), together with the five
improvement proposals in report 55, each for the owner's separate approval. The owner reports a decision in their own
words, and a report records it.

## Appendix A: `c2_daily_run_v2.py` (SHA-256 `c8246b0a355c2e9fa2326aa9df887d39814497560cf64e8fd68659b2a74f0ed6`)

```python
#!/usr/bin/env python3
"""C2 v2 (docs/v2/54): one supervised daily run, all local, with CVs, inside a deny-network sandbox.

Owner-run, in the owner's own Terminal, under `env -i` with the run's settings only (both live-read switches OFF). One
file, two parts:

  outer (the default)  checks before the run, as C2 v1 (report 52), plus the pinned sandbox profile; copies V2's
                       `state.json` into a new run folder; starts the inner part inside the sandbox
                       (`/usr/bin/sandbox-exec -f <profile>`) in its own process group; enforces the time limit and
                       Ctrl-C by ending that whole group; afterwards ends any leftover process of this run, counts the
                       sandbox's network denials for the run from macOS's log, and records each CV's check IDs. These
                       steps need `ps` and `log`, which cannot run inside the sandbox, so they stay outside it.
  inner (`--inner`)    inside the sandbox: proves the sandbox is active (a loopback connection and the DNS daemon's
                       socket must both be refused), installs C2 v1's tripwire, and calls the daily run's documented
                       entry `internpilot.cli.daily_run.main(argv, root)` with `--postings`, never `--greenhouse`.
                       LibreOffice gets a dedicated profile inside the run folder through `SOFFICE_BIN`.

The trace (counts, IDs and hashes; no posting text, title, employer, candidate name or CV file name) goes to
private/internpilot2/live_evidence/. Exit codes: 0 completed, 1 failed, 2 refused before the run, 3 stopped.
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
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
DNS_SOCKET = "/private/var/run/mDNSResponder"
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
MAX_POSTINGS, MAX_CV, MAX_SECONDS, GRACE = 20, 3, 1800, 5
DB_MODULES = {"psycopg", "psycopg2", "psycopg_pool", "asyncpg", "supabase", "postgrest"}
PROBE_TARGETS = ("remote:*:9", DNS_SOCKET)


class Refused(Exception):
    pass


class StopRun(BaseException):
    """A network attempt in the inner part. BaseException, so no handler inside the run swallows it."""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def export_digest(export: Path) -> tuple[str, int]:
    """SHA-256 over every file of the export (sorted relative path, NUL, file SHA-256, newline); as in reports 51-53."""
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


def env_check(soffice_bin: str) -> None:
    names, want = set(os.environ), ENV_PLAIN | set(ENV_EXPECTED)
    if names != want:
        raise Refused("environment names differ: extra " + (", ".join(sorted(names - want)) or "none")
                      + "; missing " + (", ".join(sorted(want - names)) or "none") + " (values not shown)")
    expected = {**ENV_EXPECTED, "SOFFICE_BIN": soffice_bin}
    wrong = sorted(k for k, v in expected.items() if os.environ.get(k) != v)
    if wrong:
        raise Refused("environment values differ for " + ", ".join(wrong))


# ------------------------------------------------------------------------------------------------------------ inner
def inner_main(argv: list[str]) -> int:
    """Inside the sandbox. Prints the daily run's own lines (prefixed) and one final `INNER {json}` line."""
    ap = argparse.ArgumentParser()
    for n in ("root", "export", "profile", "postings", "state-dir", "max-cv"):
        ap.add_argument("--" + n, required=True)
    a = ap.parse_args(argv)
    res: dict[str, Any] = {"verdict": "", "reason": "", "probes": {}, "tripwire_attempts": 0, "daily_run_exit_code": None}
    run_dir = Path(a.state_dir).resolve()
    attempts: list[str] = []
    out = io.StringIO()
    try:
        if not (sys.flags.isolated and sys.dont_write_bytecode):
            raise Refused("the inner part must run with python -I -B")
        env_check(f"{SOFFICE} -env:UserInstallation=file://{run_dir}/lo-profile")
        for label, fn in (("ip", lambda: socket.create_connection(("127.0.0.1", 9), timeout=2)),
                          ("dns_daemon", lambda: socket.socket(socket.AF_UNIX).connect(DNS_SOCKET))):
            try:
                fn()
                res["probes"][label] = "connected"
            except PermissionError:
                res["probes"][label] = "denied"
            except OSError as e:
                res["probes"][label] = f"not denied ({type(e).__name__})"
        sys.__stdout__.write("PROBES " + json.dumps(res["probes"]) + "\n")      # early, so a stopped run keeps it
        sys.__stdout__.flush()
        if res["probes"] != {"ip": "denied", "dns_daemon": "denied"}:
            raise Refused("not inside the deny-network sandbox: " + json.dumps(res["probes"]))
        src = Path(a.export).resolve() / "agents" / "src"
        sys.path.insert(0, str(src))
        import internpilot.cli.daily_run as dr  # noqa: E402
        if src not in Path(str(dr.__file__)).resolve().parents:
            raise Refused("the daily run was not loaded from the export")

        def refuse(*_a: Any, **_k: Any) -> Any:
            attempts.append(_now())
            raise StopRun("a network connection was attempted")

        socket.socket.connect = refuse  # type: ignore[method-assign]
        socket.socket.connect_ex = refuse  # type: ignore[method-assign]
        socket.create_connection = refuse  # type: ignore[assignment]
        socket.getaddrinfo = refuse  # type: ignore[assignment]
        inputs = Path(a.root).resolve() / "private" / "internpilot2"
        argv2 = ["--postings", a.postings, "--profile", a.profile, "--registry", str(inputs / INPUTS[0]),
                 "--history", str(inputs / INPUTS[1]), "--state-dir", str(run_dir), "--max-cv", a.max_cv]
        try:
            with contextlib.redirect_stdout(out):
                code = dr.main(argv2, root=Path(a.root).resolve())
            res["daily_run_exit_code"] = code
            res["verdict"], res["reason"] = ("COMPLETED", "") if code == 0 else ("FAILED", f"the daily run returned {code}")
        except StopRun as e:
            res["verdict"], res["reason"] = "STOPPED", str(e)
        except SystemExit as e:
            res["verdict"], res["reason"] = "FAILED", f"the daily run exited with {e.code}"
        except Exception as e:  # noqa: BLE001  (recorded, not hidden)
            res["verdict"], res["reason"] = "FAILED", f"{type(e).__name__}: {str(e)[:200]}"
    except Refused as e:
        res["verdict"], res["reason"] = "REFUSED", str(e)
    finally:
        res["tripwire_attempts"] = len(attempts)
        for ln in out.getvalue().splitlines():
            sys.__stdout__.write("| " + ln + "\n")
        sys.__stdout__.write("INNER " + json.dumps(res) + "\n")
        sys.__stdout__.flush()
    return {"COMPLETED": 0, "REFUSED": 2, "STOPPED": 3}.get(res["verdict"], 1)


# ------------------------------------------------------------------------------------------------------------ outer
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


def tools(builder: Path) -> dict[str, Any]:
    """Names and versions only, as C2 v1."""
    out: dict[str, Any] = {"node": None, "docx": None, "libreoffice": None}
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30, check=False)
        out["node"] = r.stdout.strip() or None
        if builder.is_file():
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
    env_check(SOFFICE)
    ok("environment", f"exactly {len(ENV_PLAIN) + len(ENV_EXPECTED)} names; both live-read switches off; " +
       ", ".join(f"{k}={v}" for k, v in ENV_EXPECTED.items() if k not in ("PATH", "SOFFICE_BIN")))
    if not (1 <= a.max_postings <= MAX_POSTINGS and 0 <= a.max_cv <= MAX_CV and 1 <= a.max_seconds <= MAX_SECONDS):
        raise Refused(f"the limits may only be lowered (postings 1-{MAX_POSTINGS}, CVs 0-{MAX_CV}, seconds 1-{MAX_SECONDS})")
    sb = Path(a.sandbox_profile).resolve()
    if not (Path(SANDBOX_EXEC).is_file() and sb.is_file() and _sha_file(sb) == a.expect_sandbox_sha):
        raise Refused("the sandbox profile is not the reviewed one, or sandbox-exec is missing")
    ok("sandbox profile", f"{sb.name}, sha256 {a.expect_sandbox_sha[:12]}…; the inner part proves it is active")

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
        raise Refused("the profile fingerprint differs from --expect-profile-sha")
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
    data["tools"] = t
    ok("document tools", f"node {t['node'] or 'missing'}; docx {t['docx'] or 'missing'}; "
       f"LibreOffice {t['libreoffice'] or 'missing'} (with a dedicated profile in the run folder)")
    loaded = sorted(m for m in sys.modules if m.split(".")[0] in DB_MODULES)
    if loaded:
        raise Refused("a database module is loaded: " + ", ".join(loaded))
    ok("database", "no database driver loaded; no database credential in the environment")
    return {"dr": dr, "inputs": inputs, "run_dir": run_dir, "v2_dir": v2_dir, "want_sha": want_sha, "sb": sb,
            "postings": postings_path, "profile": profile_path, "export": export}


def group_alive(pgid: int) -> bool:
    """True while a living (not zombie) process is in the group. On macOS, signal 0 to a group holding only a zombie
    raises PermissionError, so `ps` decides."""
    r = subprocess.run(["/bin/ps", "-A", "-o", "pid=,pgid=,stat="], capture_output=True, text=True, check=False)
    for ln in r.stdout.splitlines():
        parts = ln.split()
        if len(parts) == 3 and parts[1] == str(pgid) and not parts[2].startswith("Z"):
            return True
    return False


def end_group(proc: subprocess.Popen) -> int:
    """SIGTERM to the run's whole process group, then SIGKILL after the grace period (the inner part, Node and
    LibreOffice alike). Returns 1 if the group was signalled, 0 if nothing was left to signal."""
    pgid = proc.pid
    proc.poll()
    if not group_alive(pgid):
        return 0
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pgid, signal.SIGTERM)
    deadline = time.monotonic() + GRACE
    while time.monotonic() < deadline:
        proc.poll()                      # reap the leader, so a zombie does not count as alive
        if not group_alive(pgid):
            return 1
        time.sleep(0.1)
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pgid, signal.SIGKILL)
    proc.poll()
    return 1


def leftovers(run_dir: Path, pgid: int) -> list[int]:
    """Processes of this run still alive: in the inner process group, or naming this run's folder (LibreOffice's
    dedicated profile path) on their command line."""
    r = subprocess.run(["/bin/ps", "-A", "-o", "pid=,pgid=,command="], capture_output=True, text=True, check=False)
    found = []
    for ln in r.stdout.splitlines():
        parts = ln.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and int(parts[0]) != os.getpid():
            pid, grp, cmd = int(parts[0]), parts[1], parts[2]
            if grp == str(pgid) or (str(run_dir) in cmd and "/bin/ps" not in cmd):
                found.append(pid)
    return found


def denials(start: str, end: str, inner_pid: int) -> dict[str, Any]:
    r = subprocess.run(["/usr/bin/log", "show", "--start", start, "--end", end, "--style", "compact", "--predicate",
                        'eventMessage CONTAINS "deny(1) network"'], capture_output=True, text=True, timeout=300, check=False)
    probes, run = [], []
    for x in r.stdout.splitlines():
        m = re.search(r"deny\(1\) (network-\S+) (\S+)", x)
        if not m:
            continue
        target = m.group(2)
        if f"({inner_pid})" in x and target in PROBE_TARGETS:
            probes.append(target)
        elif f"({inner_pid})" in x or re.search(r"\b(soffice|node)\(\d+\)", x):
            run.append(f"{m.group(1)} {target}")
    return {"query_exit": r.returncode, "probes_logged": len(probes), "log_complete": len(probes) == len(PROBE_TARGETS),
            "by_this_run": len(run), "targets": sorted(set(run))}


def after_run(ctx: dict[str, Any], data: dict[str, Any]) -> None:
    run_dir, dr = ctx["run_dir"], ctx["dr"]
    data["v2"]["sha256_after"] = {f: _sha_file(ctx["v2_dir"] / f) if (ctx["v2_dir"] / f).is_file() else None for f in V2_FILES}
    data["v2"]["unchanged"] = data["v2"]["sha256_after"] == ctx["want_sha"]
    info: dict[str, Any] = {"run_folder_created": run_dir.is_dir()}
    if run_dir.is_dir():
        files = sorted(p.relative_to(run_dir).as_posix() for p in run_dir.rglob("*") if p.is_file())
        cv = [f for f in files if f.startswith("cv/")]
        info.update(files=len([f for f in files if not f.startswith("lo-profile/")]),
                    lo_profile_files=sum(1 for f in files if f.startswith("lo-profile/")),
                    outbox_eml=sum(1 for f in files if f.startswith("outbox/") and f.endswith(".eml")),
                    temp_files=sum(1 for f in files if Path(f).name.startswith(".state_")),
                    cv_files={"pdf": sum(f.endswith(".pdf") for f in cv), "docx": sum(f.endswith(".docx") for f in cv),
                              "record": sum(f.endswith(".record.json") for f in cv),
                              "other": sum(not f.endswith((".pdf", ".docx", ".record.json")) for f in cv)},
                    cv_sha256=sorted(_sha_file(run_dir / f) for f in cv if f.endswith((".pdf", ".docx"))))
        checks = []
        for f in cv:
            if f.endswith(".record.json"):
                rec = json.loads((run_dir / f).read_text(encoding="utf-8"))
                checks.append({"cv_sha256": str(rec.get("cv_sha256"))[:12], "version": rec.get("version"),
                               "qa_status": rec.get("qa_status"),
                               "checks": {c["id"]: bool(c["ok"]) for c in (rec.get("qa_report") or {}).get("checks", [])}})
        info["cv_checks"] = sorted(checks, key=lambda c: c["cv_sha256"])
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
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--inner"]:
        return inner_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, help="repository folder whose private/ holds the inputs")
    ap.add_argument("--export", required=True, help="the reviewed export (agents/src and packages/cv-builder)")
    ap.add_argument("--expect-digest", required=True, help="the export digest named in report 54")
    ap.add_argument("--sandbox-profile", required=True, help="the deny-network profile (build/p52-item4/t2/c2-offline.sb)")
    ap.add_argument("--expect-sandbox-sha", required=True, help="its SHA-256 named in report 54")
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
    data: dict[str, Any] = {"trace_version": 2, "stamp": stamp, "checks": [],
                            "helper_sha256": _sha_file(Path(__file__).resolve())}
    trace.line(f"C2 v2 supervised daily run (report 54), trace c2-daily_{stamp}")
    trace.line(f"helper sha256 {data['helper_sha256']}")
    verdict, why, ctx, proc = "", "", None, None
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
        inner_env = {**os.environ, "SOFFICE_BIN": f"{SOFFICE} -env:UserInstallation=file://{run_dir}/lo-profile"}
        cmd = [SANDBOX_EXEC, "-f", str(ctx["sb"]), sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--inner",
               "--root", str(root), "--export", str(ctx["export"]), "--profile", str(ctx["profile"]),
               "--postings", str(ctx["postings"]), "--state-dir", str(run_dir), "--max-cv", str(a.max_cv)]
        data["daily_run_options"] = ["--postings", "--profile", "--registry", "--history", "--state-dir", f"--max-cv {a.max_cv}"]
        start_local = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        started = time.monotonic()
        data["started_at"] = _now()
        trace.line(f"START {data['started_at']}: the daily run inside the sandbox, local only, at most {a.max_cv} CVs, "
                   f"{a.max_seconds} s limit; Ctrl-C stops it")
        proc = subprocess.Popen(cmd, env=inner_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                start_new_session=True)
        signalled = 0
        try:
            out, err = proc.communicate(timeout=a.max_seconds)
        except subprocess.TimeoutExpired:
            verdict, why = "STOPPED", f"time limit of {a.max_seconds} s reached"
            signalled = end_group(proc)
            out, err = proc.communicate()
        except KeyboardInterrupt:
            verdict, why = "STOPPED", "Ctrl-C by the owner"
            signalled = end_group(proc)
            out, err = proc.communicate()
        data["ended_at"], data["seconds"] = _now(), round(time.monotonic() - started, 1)
        rest = leftovers(run_dir, proc.pid)
        for pid in rest:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGTERM)
        time.sleep(GRACE if rest else 0)
        still = leftovers(run_dir, proc.pid)
        for pid in still:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)
        data["processes"] = {"group_signalled": signalled, "leftovers_found": len(rest), "leftovers_killed": len(still)}
        time.sleep(2)
        end_local = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        inner, lines, early = {}, [], {}
        for ln in (out or "").splitlines():
            if ln.startswith("INNER "):
                with contextlib.suppress(ValueError):
                    inner = json.loads(ln[6:])
            elif ln.startswith("PROBES "):
                with contextlib.suppress(ValueError):
                    early = json.loads(ln[7:])
            elif ln.startswith("| "):
                lines.append(trace.red(ln[2:]))
        if early and not inner.get("probes"):
            inner["probes"] = early
        data["inner"] = inner
        data["inner_pid"] = proc.pid
        data["daily_run_output"] = lines
        data["stderr_lines"] = len((err or "").splitlines())
        trace.line(f"END {data['ended_at']} after {data['seconds']} s; inner exit code {proc.returncode}; "
                   f"sandbox probes {inner.get('probes') or 'not reached'}")
        for ln in lines:
            trace.line("  | " + ln)
        if not verdict:
            iv = inner.get("verdict")
            if iv in ("COMPLETED", "STOPPED", "REFUSED"):
                verdict, why = iv, inner.get("reason") or "no stop rule fired"
            else:
                verdict, why = "FAILED", inner.get("reason") or f"the inner part exited with {proc.returncode}"
        den = denials(start_local, end_local, proc.pid)
        data["network_denials"] = den
        after_run(ctx, data)
        if not data["v2"]["unchanged"]:
            verdict, why = "FAILED", "V2's run folder changed during the run"
        o = data["outputs"]
        trace.line(f"network: tripwire attempts {inner.get('tripwire_attempts', 0)}; sandbox probes "
                   f"{inner.get('probes') or 'not reached'}; denials logged for this run {den['by_this_run']} (targets "
                   f"{', '.join(den['targets']) or 'none'}); macOS's log is best-effort: the 2 probe denials were logged "
                   f"{den['probes_logged']} of 2 (log query exit {den['query_exit']})")
        trace.line(f"processes: group signalled {signalled}; leftovers found {len(rest)}, killed {len(still)}")
        trace.line(f"V2 folder unchanged: {data['v2']['unchanged']} (3 files compared with V2's trace)")
        trace.line(f"run folder created: {o['run_folder_created']}")
        for key in ("store", "run_report"):
            if key in o:
                trace.line(f"{key}: " + json.dumps(o[key], sort_keys=True))
        if o.get("run_folder_created"):
            trace.line(f"files {o['files']} (plus {o['lo_profile_files']} in LibreOffice's dedicated profile); outbox messages "
                       f"{o['outbox_eml']} (written, not sent); CV files {o['cv_files']}; temporary files {o['temp_files']}")
            for c in o["cv_checks"]:
                failed = sorted(k for k, v in c["checks"].items() if not v)
                trace.line(f"CV {c['cv_sha256']} v{c['version']}: QA {c['qa_status']}; {len(c['checks'])} checks; "
                           f"failed: {', '.join(failed) or 'none'}")
            for f, h in o["sha256"].items():
                trace.line(f"sha256 {f} {h}")
            for h in o["cv_sha256"]:
                trace.line(f"sha256 cv file {h}")
        trace.line(f"database: driver loaded {data['database']['driver_loaded'] or 'none'}")
        return {"COMPLETED": 0, "STOPPED": 3, "REFUSED": 2}.get(verdict, 1)
    except KeyboardInterrupt:
        verdict, why = "STOPPED", "Ctrl-C by the owner"
        if proc is not None:
            end_group(proc)
        return 3
    except Exception as e:  # noqa: BLE001  (recorded, not hidden)
        verdict, why = "FAILED", f"{type(e).__name__}: {trace.red(str(e))[:200]}"
        if proc is not None:
            end_group(proc)
        return 1
    finally:
        data["verdict"], data["reason"] = verdict, why
        trace.line(f"RESULT: {verdict}: {why}")
        body = json.dumps(data, indent=1, sort_keys=True, default=str)
        with open(evidence / f"c2-daily_{stamp}.json", "x", encoding="utf-8") as f:
            f.write(trace.red(body))
        trace.line(f"trace files: private/internpilot2/live_evidence/c2-daily_{stamp}.txt and .json")
        trace.close()


if __name__ == "__main__":
    sys.exit(main())
```

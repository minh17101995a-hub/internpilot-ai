# 51 · Discovery: the V1 source list and the V2 supervised run (plan 43, item 3), the owner's package

26 Nov 2026 · local branch `p44/gate-d-tooling` at `bcab860` (not pushed) · prepared at the owner's "Yes, prepare it"
(relayed by the P4.4 session, about 12:00) · **preparation only: nothing approved, nothing run.**
- **No contact** with production, the job boards, GitHub or Vercel. For V1's terms, two public pages were read: Greenhouse's
  Job Board API documentation and one third-party package page (section 4.1).
- **Nothing new in the product.** The adapter, the network client and the daily run are used unchanged. The run adds one
  trace helper outside the product (section 7), quoted in full in appendix A and pinned by its SHA-256.
- **Approvals:** V1 is a decision (the board). V2 needs its own approval and is run by the owner in their own Terminal.
- **Reviewed by the P4.4 session** the same day: correct, and the V2 procedure sound (section 17). Its notes 2 to 4 are
  clarified in sections 6.2, 8 and 10, as text only; note 1 is a known limitation (section 13). The helper, the blocks
  and the export are unchanged. The review approves nothing.
- **Decided by the owner,** 26 Nov 2026: the board `stripe` (V1, about 13:05) and V2 approved (about 13:08). The owner runs
  blocks V2-1 and V2-2 as at `07d9c14` (section 18).
- **V2 done, as expected,** 26 Nov 2026: run by the owner from 12:55:25 (+08); `COMPLETED` in 55.6 s (section 19).

## 1. Outcome

- **V1, the source list.**
  - The daily run reads one provider: Greenhouse.
  - Lever is reachable only through the P2 scan, so it is outside this plan.
  - Candidate boards: the three Greenhouse boards the owner approved and read on 26 Oct, the two EU-hosted boards from
    report 09, or another board the owner names.
  - **Recommended for V2: `stripe`.** The documented host served it on 26 Oct, and it had the most Singapore postings
    that day. Its run is bounded at 52 requests and takes about a minute.
  - The EU check then becomes V3's first step.
- **V2, the run.**
  - One command in the owner's Terminal, after a checksum check.
  - GET only, to `boards-api.greenhouse.io` only, at most 52 requests, one a second.
  - **No credentials, and nothing written to the live database.**
  - It writes one new private folder and two counts-only trace files, which the P4.4 session reads itself.
- **Rehearsed offline** against a fake Greenhouse API with real network use tripwired: **26 of 26 scenarios, 357 of 357
  checks passed** (section 12).
- **The owner's decisions:** the board (V1); then V2's own approval.

## 2. Current state, checked in the code

The code is the tree at `bcab860`. `agents/src` is identical at `598de23` (the P4.5 export), at `bcab860` and at the head;
`git diff` is empty.

| What | Fact | Where |
|---|---|---|
| The daily run's discovery | `--greenhouse BOARD[=Company]`: a token or an official board URL on the US or EU viewer domain; Greenhouse only, no Lever option; refused unless both switches are on; refused with `--demo` | `agents/src/internpilot/cli/daily_run.py` lines 65-67, 101-122 |
| What it writes | `state.json` (opportunities, the append-only event log, the outbox), `run_report_<date>.json`, `review_queue_<date>.md`, `outbox/*.eml` (written, never sent), `cv/` (not with `--no-cv`). All inside the repository's git-ignored `private/`, enforced in code. The state file is written atomically, at the end of the run | `daily_run.py` lines 89-129; `privacy.py`; `pipeline/run.py` lines 142-148 |
| Database | **None.** No database module is in the daily run's import graph (checked: none of psycopg, supabase, anthropic, db_sync or targets loads). `db_sync` is the only bridge from a store to a database; it refuses any server that is not local, and the daily run does not import it | `pipeline/db_sync.py` lines 1-8 |
| Model calls | None. No model client in the import graph; screening is deterministic | `screening/`, `config.py` |
| Settings | From the environment only (`env_file=None`). Live reads need `WORKER_MODE=live_readonly` **and** `ENABLE_REAL_JOB_FETCH=true`. `WORKER_EGRESS_ALLOWLIST` sets the client's hosts. The daily run builds `Settings()` but does not call `assert_development_policy()`; the helper does | `config.py` lines 28, 53, 69-93 |
| The network client | GET only (no other method exists); HTTPS; host allowlist; every resolved address must be public; at most 2 redirects, allowlisted only; stops reading at 5 MB; at most 3 attempts on 429, 5xx, timeouts and connection failures; `Retry-After` honoured up to 60 s; at least 1 s between requests to one host | `net.py` lines 23, 104-108, 112-205 |
| The Greenhouse adapter | One API host for US and EU boards. The full board with descriptions first; over 5 MB, the listing, then at most 50 descriptions a board a run (internship titles and Singapore first). A 429 or 403 on a description stops the rest | `sources/greenhouse.py` lines 45-49, 92-117 |
| The last real read | 26 Oct, through the P2 scan: 4 boards, 2,607 postings stored in the jobs table of that day's hosted database | `checklists/P2_PHASE_GATE.md` |

## 3. The run in one paragraph

The owner runs one command. It starts the daily run's documented entry `main(argv, root, client)` in a clean environment
of ten variables, from a byte-checked export of the code. The client is built exactly as the daily run builds it; the
only addition is a recording transport around the default one. The run reads one board from Greenhouse's documented
API: the listing, and at most 50 descriptions. It screens the postings with the owner's existing private profile, as
every daily run does, and makes no CV (`--no-cv`). It writes the results to a new private folder. The helper then writes
a trace of counts, statuses and hashes. Nothing else changes, here or on the live project.

## 4. V1: the source list

### 4.1 The providers' terms and limits (read on 26 Nov 2026)

| | Greenhouse Job Board API | Lever Postings API |
|---|---|---|
| Read requests used | `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` (the whole board with descriptions); without `?content=true` (the listing); `GET .../jobs/{id}` (one job) | `GET https://api.lever.co/v0/postings/{site}?mode=json` (EU: `api.eu.lever.co`), pages of 100 |
| Sign-in for reads | None. The documentation requires Basic Auth (an employer's key) only for the application submission. This system has no POST at all | None for GET (25 Oct check) |
| Rate limit | No number. The documentation says "Requests may be rate limited for security and traffic reasons" | None documented for GET (25 Oct check) |
| Terms | No terms of use linked from the documentation page | The README says published postings are public (25 Oct check) |
| EU host | Not mentioned. The documentation names one host | `api.eu.lever.co` is documented |
| Reachable through the daily run | **Yes** | **No:** only the P2 scan reads Lever, and it writes to the jobs table. Adding Lever to the daily run is development, outside this plan |
| Checked | 26 Nov: `docs.greenhouse.io/job-board.html` (`developers.greenhouse.io` now redirects there) | 25 Oct (`docs/SOURCE_INTEGRATION.md`). Not re-checked: the README is on GitHub, which this preparation does not contact |

Our own limits sit under both: one request a second per host, at most 50 descriptions a board a run, a 5 MB cap per
response and bounded retries. V2 adds its stop rules on top (section 10).

### 4.2 Candidate boards

The figures are from the owner-approved scan of 26 Oct. They are a month old, and boards change daily. Internship-classified
means the title or commitment says internship; it does not mean eligible.

| Board | Provider | Read through | Listed (26 Oct) | Singapore | Internship-classified | Both | The full board with descriptions |
|---|---|---|---|---|---|---|---|
| `stripe` | Greenhouse | the daily run | 720 | 52 | 14 | **3** | over 5 MB: listing, then 50 descriptions |
| `databricks` | Greenhouse | the daily run | 896 | 31 | 13 | 0 | over 5 MB |
| `anthropic` | Greenhouse | the daily run | 682 | 11 | 0 | 0 | over 5 MB |
| `palantir` | Lever | the P2 scan only | 309 | 4 | 48 | 1 | fits, in pages |
| The two EU-hosted boards (report 09) | Greenhouse, EU viewer domain | the daily run, if the documented host serves them | never read | | | | unknown |
| Another board the owner names | Greenhouse | the daily run | | | | | |

- **The EU-hosted boards' employers are not named here.** The P4.2 sanitization took employers from the research and the
  history out of the tracked files. The owner supplies the board URL at the run. The trace, which is private, holds the
  token; a tracked record will not.
- **Another board:** take the official board URL from the employer's own careers page. The helper refuses any host but
  Greenhouse's four viewer domains.

### 4.3 The worker's egress allowlist

| | Hosts |
|---|---|
| Default (`config.py`) | `boards-api.greenhouse.io`, `api.lever.co`, `api.eu.lever.co`, `api.anthropic.com`, plus the host of `SUPABASE_URL` when set |
| **V2** | **exactly `boards-api.greenhouse.io`**: `WORKER_EGRESS_ALLOWLIST=boards-api.greenhouse.io` (an existing setting), `SUPABASE_URL` unset. The helper refuses anything else |
| Not added | `boards-api.eu.greenhouse.io`. Greenhouse does not document it, so it fails the rule "only documented public endpoints". A redirect there is refused before any request (rehearsal F) |

### 4.4 The two switches and the caps

| | Value | How it holds |
|---|---|---|
| `WORKER_MODE=live_readonly` and `ENABLE_REAL_JOB_FETCH=true` | both, for this one run | Set only on the one `env -i` command line: never exported, never in a file; gone when the process ends. One alone reads nothing (report 10, section 3) |
| Greenhouse descriptions | at most 50 a board a run | `MAX_DETAIL_FETCHES = 50`, a hard ceiling; configuration may only lower it |
| Lever pages | at most 20 a scan | not used: Lever is outside the daily run |
| Requests a second | 1 per host | `SafeHttpClient.min_interval = 1.0`; the trace measures the smallest gap |
| Per response | 5 MB | the client stops reading there; a big board then falls back to the listing |
| V2's own guards | at most 60 requests; stop at the first error response; three endpoint shapes only; 10 minutes; Ctrl-C | the helper (section 10) |

### 4.5 The owner's decision (V1)

1. **The board for V2.** Recommended: `stripe`, for three reasons.
   - The documented host served it on 26 Oct, so V2 proves the whole path: the listing fallback, 50 descriptions,
     screening and the outputs.
   - It had the most Singapore postings that day (52), and 3 of the 4 Singapore internship postings.
   - Its run is bounded: 52 requests, about one minute.

   **The alternative:** an EU-hosted board now. It settles the open check (section 9) in the same run. But if the
   documented host does not serve it, V2 ends after one request with nothing stored, and the whole path still needs a
   second run with its own approval.
2. **The order for V3**, later and board by board. The EU check first (same command, the EU board's URL), then any
   other board. Each run needs its own approval.

## 5. Point 1: the configuration, and where its secrets come from

- **The run uses no configuration of the live project, and needs no secret.**
  - Greenhouse's read endpoints need no sign-in.
  - The daily run does not connect to the live project.
  - So no database URL, service key, publishable key or model key is involved. Nobody is asked to paste anything.
- **The configuration is ten environment variables, and nothing else** (`env -i`):

  | Variable | Value | Why |
  |---|---|---|
  | `WORKER_MODE` | `live_readonly` | switch 1 |
  | `ENABLE_REAL_JOB_FETCH` | `true` | switch 2 |
  | `SUBMISSION_MODE` | `disabled` | non-negotiable 1; checked again by `assert_development_policy()` |
  | `DAILY_APPLICATION_LIMIT` | `0` | the same |
  | `MODEL_CALLS_ENABLED` | `false` | no model |
  | `EMAIL_DELIVERY_MODE` | `disabled` | no email (the daily run only writes message files anyway) |
  | `WORKER_EGRESS_ALLOWLIST` | `boards-api.greenhouse.io` | one host |
  | `HOME`, `LC_ALL`, `PATH` | the owner's home, `en_US.UTF-8`, `/usr/bin:/bin` | plain process needs |

- **No credentials file is read.** `Settings` has `env_file=None`, and `env -i` passes nothing inherited. The helper
  refuses any other variable name; it shows the name only, never the value (rehearsal R02).
  - `agents/.env`, `agents/.env.save` and `apps/web/.env.local` are not touched.
  - The live project's secrets stay where they are: the owner's own files and Vercel's settings.
- **The private inputs** are the owner's own local files, read by the owner's process and never by the agent:
  `private/internpilot2/screening_profile.json`, `evidence_registry.json` and `history_manifest.json`. They are personal
  data, not secrets. The helper only checks that they exist.
- **The interpreter:** the worker's existing virtual environment (Python 3.14.6, OpenSSL 3.5.8) under `env -i`. Checked
  offline: it loads 121 CA certificates, so certificate checks work.
- **How the code is loaded:** `-I -B`, so isolated and without bytecode files. The code comes from the export, checked by
  its digest and by where each module was loaded from.

## 6. Point 2: what the run writes, the checks, the revert

### 6.1 The live database

| | |
|---|---|
| Tables written | **none** |
| Rows expected | **0 in every table** |
| Why, three ways | 1. The code: no database module in the daily run's import graph (section 2). 2. The environment: no database URL or key; checked before the run. 3. The end: the helper records that no database driver was loaded and that every request went to `boards-api.greenhouse.io` |
| The check afterwards | The trace's lines: `check settings: … credentials unset 4/4`, `check database: … no database driver loaded`, and at the end `database: driver loaded none` and `hosts ['boards-api.greenhouse.io']` |
| A live database read | **Not proposed.** It would need credentials and a hosted step of its own, to prove a negative already shown three ways. If the owner wants one, a count of `jobs` and `job_sources` before and after can be prepared as its own step |

**A consequence:** the live web app shows nothing new after V2. Plan 43 uses the daily run's path, and connecting it to
the jobs page is development (plan 43, section 5).

### 6.2 What it writes locally (all private, git-ignored)

| Item | Where | Expected for `stripe` (720 listed on 26 Oct) |
|---|---|---|
| The run folder, new | `private/internpilot2/discovery_v2/<stamp>/` (stamp = UTC start time) | one |
| `state.json` | in the run folder | one opportunity per listed posting (about 700); its append-only event log |
| Descriptions read | in the store, as hashes | 50; the rest wait as `SOURCE_LIMITED` (the description was not read) |
| Screened | the run report | 50, deterministic; the routes depend on the owner's profile |
| `run_report_<date>.json`, `review_queue_<date>.md` | in the run folder | one each |
| `outbox/*.eml` | in the run folder | the day's digest as a file; **not sent** |
| `cv/` | none | `--no-cv`: CVs are item 4 of the plan |
| Closed | none | a new folder has nothing to close |
| Trace | `private/internpilot2/live_evidence/v2-discovery_<stamp>.txt` and `.json` | two files, counts only |

**After a stop rule** (rules 2 to 5 in section 10), the daily run still finishes with what it has (review note 4):
- the new folder then holds a partial store and its reports: an empty store if the first request stopped (rehearsals
  C, D, F, K, L), or the postings listed so far with fewer descriptions (E, G);
- the helper exits with 3;
- only the time limit and Ctrl-C end the run before anything is saved (H, I), and a refusal creates no folder;
- the revert is the same (section 6.4).

### 6.3 The checks afterwards

- **The P4.4 session** reads the two trace files itself (`live_evidence/` is the one private folder it may read). They
  hold:
  - the checks, each request (host, path, status, size, time), the stop rule if any, and the daily run's own counts;
  - the store's and the run report's counts: opportunities, this board's keys, viewer domains, listed, with description,
    Singapore, states, events, CVs. "This board's keys" counts postings whose link is on a Greenhouse viewer domain for
    this board. A board whose postings link to the employer's own careers site shows 0 there, which is expected; its
    postings are still stored and counted;
  - the files, the SHA-256 of `state.json`, the run report and the review queue, and the result.
  - **No posting text, no title, no profile content** (rehearsal: none of the synthetic titles, texts, URLs or the
    candidate's name reached a trace).
- **The owner may open** `review_queue_<date>.md` in the run folder to look at the records. That is private and not shared.
  The trace's hashes show later whether those files changed.

### 6.4 The revert

- **The live project:** nothing to revert.
- **Locally**, only if the owner wants: move `private/internpilot2/discovery_v2/<stamp>/` to the Trash.
  - Nothing earlier changes: the folder is new, and the store inside it is append-only.
  - The two trace files stay. They are the record, and they are never edited.

## 7. The trace helper: what it adds, and what it does not

`v2_discovery_run.py`, 443 lines, SHA-256 `8c4833659048cb7fa0dc47e528a1c9c745521e04a0df2ad1b9f960a0b4c3c7df`, in appendix A. The
canonical copy is in the notes folder (`p51-v2-helpers/`); the copy for the run is `build/p51-v2-discovery/helper/`,
with the same SHA-256.

| It adds | It does not |
|---|---|
| Checks before any request (section 10, rule 1) | Change the adapter, the client or the daily run: it calls `daily_run.main(argv, root, client)`, the entry the tests use |
| A client built as the daily run builds it (`SafeHttpClient(allowlist=settings.egress_allowlist)`), with a recording transport around the default `_urllib_transport` | Change a request: the recorder passes each one on unchanged, or refuses it before it is sent |
| The stop rules (section 10) | Retry anything itself |
| A counts-only trace in `live_evidence/` | Read the private inputs: the daily run reads them |
| A 10-minute limit; Ctrl-C handled | Write anywhere but the run folder and the two trace files |

**The export:** `build/p51-v2-discovery/bcab860/` holds `git archive bcab860 agents/src`, 77 files. It is byte-identical
to the commit (every blob compared). Digest `edb5b33856b7ff1344203056944962cc991af0e839ff17c3023304684cda1092` (SHA-256
over each file's path and SHA-256), computed by the helper's own function. `-B` keeps it free of bytecode files, and it
was still clean after the four rehearsals.

## 8. V2: the owner's commands (for a later, separate approval; not run)

**Before:**
- the board chosen (V1);
- the approval of V2;
- no other InternPilot command running.

The commands work from any folder. They name no user and no secret.

**Block V2-1: check the helper and the folders.** Offline; it sends nothing.

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p51-v2-discovery
PY=${R}/agents/.venv/bin/python
print -r -- "8c4833659048cb7fa0dc47e528a1c9c745521e04a0df2ad1b9f960a0b4c3c7df  ${H}/helper/v2_discovery_run.py" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/live_evidence ${H}/bcab860/agents/src/internpilot
```

Expected: `…/v2_discovery_run.py: OK`, then the two folder names. Anything else: stop.

**Block V2-2: the run.** This is the step that contacts Greenhouse, and only Greenhouse. It needs the same Terminal
window as V2-1, because it uses `R`, `H` and `PY`. The first line holds the recommended board; for another board, the
owner types its token or official URL between the quotes. An EU board looks like
`https://job-boards.eu.greenhouse.io/<token>=<Company>`.

**Give a bare token or a plain board URL, with nothing from the `?` onward** (review note 2). The helper and the daily
run split the reference at its first `=`, so a query changes what it means:
- an embed URL (`…/embed/job_board?for=<token>`) is refused before any request;
- a job URL with a tracking query (`…/jobs/<id>?gh_src=…`) is **not** refused. It reads the right board, but the query's
  value becomes the company label, so every stored posting would carry the wrong employer name. Checked offline with the
  export's own `parse_board_ref`.

The `check board` line shows the token and the region; the label itself is not printed.

```zsh
V2_BOARD='stripe=Stripe'
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin WORKER_MODE=live_readonly ENABLE_REAL_JOB_FETCH=true SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled WORKER_EGRESS_ALLOWLIST=boards-api.greenhouse.io ${PY} -I -B ${H}/helper/v2_discovery_run.py --root ${R} --export ${H}/bcab860 --expect-digest edb5b33856b7ff1344203056944962cc991af0e839ff17c3023304684cda1092 --board "${V2_BOARD}"
```

**What the owner sees:**
- The check lines, then one `REQ` line per request as it happens. A big board makes 52; one request a second.
- Then the daily run's counts, including `applications submitted 0; employer forms opened 0; employer messages 0; real
  emails 0`.
- Then the totals, `RESULT: COMPLETED`, and the names of the two trace files.

**Exit codes:** 0 completed; 3 stopped; 2 refused before any request; 1 failed.

**After:**
- The owner tells the P4.4 session the run is over. The P4.4 session reads the two newest `v2-discovery_*` files in
  `private/internpilot2/live_evidence/`.
- If the run happened in the app's Terminal panel, the P4.4 session can read that output too.
- No second run, and no V3, without a new approval.

## 9. Point 3: the EU-hosted boards (report 10's open check)

- **What is open:** whether boards on the EU viewer domain (`job-boards.eu.greenhouse.io`) are served by the documented
  API host.
- **For:**
  - Greenhouse documents one host; re-read on 26 Nov, with no EU host mentioned.
  - Two public reports from Oct and Nov 2026 (report 09) say `boards-api.eu.greenhouse.io` does not resolve.
- **Against:** a third-party package (`plin-code/job-boards-greenhouse`, v0.1.2, 8 Sep 2026) says Greenhouse hosts boards
  in two regions. It falls back to `boards-api.eu.greenhouse.io` whenever the US host answers with anything but success.
- **The question is genuinely open.** Only a live read answers it, and this preparation made none: not even a DNS lookup.
- **How one run settles it:** the same command, with the EU board's URL. The existing adapter asks the documented host.

| The trace shows | What it means | What follows |
|---|---|---|
| 200 with one or more jobs | **Served by the documented host:** EU support verified. `store.url_hosts.eu_viewer` shows how many postings link to the EU viewer domain: supporting evidence that it is the EU-hosted board (an employer's own careers site shows as `employer_site`) | Report 07 item 11 and report 10 section 6.4 close; the board joins V3 |
| 404, or another error | Not served by the documented host. One request; the stop rule ends it; nothing listed | EU boards stay out of automatic discovery. The EU host is undocumented, so using it needs development and a policy decision. Those employers' postings can be entered by hand (`--postings`), as report 08 said |
| A redirect to another host | The same, plus where Greenhouse points. The client does not follow it, and the stop rule ends the run (rehearsal F) | As above |
| 200 with zero jobs | **Inconclusive:** served, but possibly an empty or placeholder board | A second look with the owner; no conclusion |

## 10. Point 4: the stop switch, the trace and the stop rules

**The stop switch:** Ctrl-C in the Terminal (rehearsal I).
- No further request is made.
- Nothing is saved unless the run had already finished, because the daily run writes its files at the end.
- The trace records `STOPPED: Ctrl-C by the owner`.
- Closing the window also ends it, but without the trace's final lines: Ctrl-C is the clean stop. The two switches
  existed only on that one command line.

**The trace:** the two files in section 6.3, written line by line as the run goes. A run that stops still leaves its
trace. The P4.4 session reads them itself.

**Automatic stop rules** (in the helper; each one rehearsed):

| | Rule | Result | Rehearsal |
|---|---|---|---|
| 1 | Any check before the run fails: the Python flags, the ten variables and their values, the export's digest, where the code was loaded from, the settings, one board on an official Greenhouse domain, the inputs present, the folder new, the limits only lowered, no database driver | `REFUSED`, exit 2; **no request, no folder** | R01-R14 |
| 2 | Any response other than success or a redirect: 403, 404, 429, 5xx | **No further request**, exit 3. Stricter than the client's own retries: a 429 or 503 is not tried again | C, D, E, K |
| 3 | A redirect to another host | Not followed; stop | F |
| 4 | More than 60 requests (a normal run needs at most 52) | Stop | G |
| 5 | A request to another host, or outside the three documented endpoint shapes for this board | Not sent; stop | L (a redirect on the same host to another board's path) |
| 6 | 10 minutes | Stop; nothing saved | H |

Network timeouts and connection failures keep the client's own bounded retries: at most 3 attempts.

**After a stop rule** (2 to 5), the daily run still finishes with what it has and writes the new folder: a partial or
empty store and its reports, exit 3 (section 6.2). "Nothing saved" holds only for the time limit and Ctrl-C (review
note 4).

**A stopped run may pause before it ends** (review note 3). After a 429 or a 5xx, the client waits before its own retry,
which the rule then refuses without sending:
- after a 429: its `Retry-After`, capped at 60 s;
- after a 5xx without one: about 2 to 3 s.

So a stopped run may pause up to a minute before it ends. The 10-minute limit still applies.

**Stop rules for people**, after the run and before anything else:
- The P4.4 session checks the trace for six things:
  - the result;
  - every request to `boards-api.greenhouse.io`, and no more than 52;
  - the smallest gap at least 1 s;
  - the safeguards all 0;
  - no CV folder and no database driver;
  - the counts consistent: opportunities equal to listed, unless the run report's warnings name postings listed twice.
- **Anything unexpected:** stop, report, and make no further run until it is explained. A stopped run is never repeated
  without the owner's new go-ahead.

## 11. Point 5: what stays out

- **`SUBMISSION_MODE` stays `disabled`.**
  - It is checked twice: as a variable, and by `assert_development_policy()`.
  - `DAILY_APPLICATION_LIMIT` is 0.
  - The daily run has no submission path; its safeguard counters are in the trace.
  - Discovery grants no permission to apply.
- **No LinkedIn, no scraping, no sign-in, no CAPTCHA or MFA workaround.**
  - The only requests are the documented JSON API's three shapes, enforced per request.
  - No credentials exist in the run.
  - A 403 stops it.
- **Posting text is data.**
  - Descriptions become text and a hash.
  - Screening is deterministic, with no model.
  - A URL inside a posting is never fetched.
  - Rehearsal A: a posting saying "ignore all previous instructions", with an application URL and an address, caused no
    request and no action beyond normal screening.
- **No real personal data in git, logs or fixtures.**
  - The trace holds counts, codes, hashes and the board token, and it stays private.
  - The rehearsal used the repository's synthetic profile and registry.
  - A tracked record of the run will give counts, and will not name an EU board.
- **Also out:** email (files only, never sent), CV documents (`--no-cv`), the live database, model calls, Lever, and any
  board but the one chosen.

## 12. Offline rehearsal

The helper ran unchanged in a fresh process for each scenario:
- the exact environment;
- a synthetic private folder (the repository's synthetic profile and registry, an empty history manifest);
- the reviewed export;
- in place of the network client's default transport, a fake Greenhouse API; DNS answered only for the one API host;
  any real socket connection tripwired.

| Scenario | Exit | Result | Requests sent |
|---|---|---|---|
| A: EU board, fits under 5 MB (12 postings, one with an instruction-like text) | 0 | COMPLETED | 1 |
| B: big US board, listing fallback, 50 descriptions | 0 | COMPLETED (smallest gap 1.001 s, 51.7 s) | 52 |
| C: EU board, 404 | 3 | STOPPED (HTTP 404) | 1 |
| D: 429 with `Retry-After` | 3 | STOPPED; the client's retry not sent | 1 |
| E: 403 on the fifth description | 3 | STOPPED | 7 |
| F: redirect to `boards-api.eu.greenhouse.io` | 3 | STOPPED; not followed, no DNS lookup for it | 1 |
| L: redirect on the same host to another board's path | 3 | STOPPED; the followed request not sent (outside the endpoint shapes) | 1 |
| J: EU board, 200 with zero jobs | 0 | COMPLETED (inconclusive for the EU check) | 1 |
| K: 503 | 3 | STOPPED; the client's retry not sent | 1 |
| G: request cap lowered to 5 | 3 | STOPPED | 5 |
| H: time limit lowered to 4 s | 3 | STOPPED; nothing saved | 4 |
| I: Ctrl-C at 3.5 s | 3 | STOPPED; nothing saved | 4 |
| R01-R14: one switch off; a credential variable present; the allowlist not narrowed; a wrong digest; not isolated; bytecode on; two boards; a foreign board host; `SUBMISSION_MODE=assisted`; model calls on; the cap raised; an input missing; the folder existing; no evidence folder | 2 | REFUSED | 0 each |

**Every scenario also checked:**
- no real connection attempt;
- DNS only for the API host;
- no database module loaded;
- no request to a URL inside a posting;
- requests sent equal to the fake's own count;
- one text trace and one JSON trace (none without the evidence folder);
- no synthetic title, text, URL, candidate name or home path in either trace;
- writes only to the run folder and the trace;
- with a run folder: no CV folder, no temporary file, safeguards all 0.

**Result: 26 of 26 scenarios, 357 of 357 checks.** The last run covered the final helper, and its own trace records SHA-256
`8c48…c7df`. The rehearsal files (`rehearse_entry.py`, `rehearse_v2.py`, `SHA256SUMS`), the full log and eight example
traces are in the notes folder, `p51-v2-helpers/`.

**Not covered offline:** Greenhouse's real responses, TLS, and the real profile's routes. Only V2 shows those.

## 13. Risks

| Risk | Mitigation |
|---|---|
| Greenhouse rate-limits or blocks | One request a second, at most 52; the first 429 or 403 stops the run; no retry without a new approval |
| A big board's first request reads 5 MB before the fallback | The same as on 26 Oct; about 5 MB, once |
| Text in a posting that reads like an instruction | Data only: no model, no URL fetched, screening deterministic (rehearsal A) |
| The run folder holds the owner's screening results | It stays in `private/`, git-ignored; the trace holds counts only |
| TLS fails on this interpreter | Checked offline: 121 CA certificates load. If it still fails, the run fails closed (no data) |
| A proxy set in macOS's network settings | Python's URL library uses it even under `env -i`, as in any run; no secret is involved |
| The EU check comes back inconclusive | Section 9: no conclusion from a 200 with zero jobs |
| The JSON trace is not redacted like the text trace (review note 1) | **A known limitation.** The text trace replaces the home folder with `~`; the JSON keeps the daily run's output and the result's reason as they are. A completed run prints no path, but an error message could carry an absolute home path into the JSON. It stays private, in `live_evidence/`. Not changed: a change would alter the reviewed SHA-256 and need a new rehearsal. Only if the owner asks |
| The helper is new code outside the product (443 lines) | Reviewed in full here; 26 scenarios rehearsed; pinned by SHA-256, and the trace records it |

## 14. Open items, outside this package

- **V3's store.** The helper always starts a new folder. So each run's store starts empty: everything is new, and nothing
  can be closed. Whether later runs share one store (change and closure tracking) is a V3 decision.
- **The jobs page of the live web app** does not get these postings (section 6.1).
- **Lever through the daily run** would be development.
- **Item 4 (CVs) is not exercised:** `--no-cv`.

## 15. Files, commands and evidence of this preparation

- **Changed:**
  - this report;
  - `docs/v2/43_MINIMAL_GO_LIVE_PLAN.md` (section 5 status, section 10 item 5);
  - `docs/v2/README.md` (the index row).
  - No product code.
- **Outside git:**
  - the export `build/p51-v2-discovery/bcab860/` and the helper copy `build/p51-v2-discovery/helper/`, both git-ignored;
  - the notes folder `p51-v2-helpers/`.
- **Commands run, all offline:**
  - reads of the code and the reports;
  - an import-graph check;
  - the interpreter's certificate store;
  - `git archive` and a blob-by-blob comparison;
  - the export digest;
  - `ruff` on the helper (clean);
  - four rehearsal runs: the first 23 of 23; after four refinements and two added scenarios, 25 of 25 twice; with
    scenario L added, 26 of 26 (357 checks);
  - `zsh -n` and a recorded dry run of both blocks (section 16).
- **Web reads:** `docs.greenhouse.io/job-board.html` and `packagist.org/packages/plin-code/job-boards-greenhouse`, read once
  through a fetch agent.

## 16. The blocks, checked offline

| Check | Result |
|---|---|
| `zsh -n` on each block | both parse |
| The owner-block rules | no `!` or `#` in either block; every variable braced; no user name, no secret |
| Block V2-1, run for real (it is offline) | `…/build/p51-v2-discovery/helper/v2_discovery_run.py: OK`, then the two folder names |
| Block V2-2, with a stand-in for `${PY}` | A Python file that prints what it receives, started by the kernel directly as the real interpreter is. It saw exactly the ten names: `DAILY_APPLICATION_LIMIT=0 EMAIL_DELIVERY_MODE=disabled ENABLE_REAL_JOB_FETCH=true HOME LC_ALL=en_US.UTF-8 MODEL_CALLS_ENABLED=false PATH=/usr/bin:/bin SUBMISSION_MODE=disabled WORKER_EGRESS_ALLOWLIST=boards-api.greenhouse.io WORKER_MODE=live_readonly`. Its arguments were `-I -B ~/…/helper/v2_discovery_run.py --root ~/code/internpilot-ai --export ~/…/bcab860 --expect-digest edb5b338…1092 --board stripe=Stripe`. The real helper was not started: it would have contacted Greenhouse |

A shell-script stand-in shows three more names (`_`, `PWD`, `SHLVL`). The shell adds them itself. The real interpreter is
started directly, so it sees only the ten, and the helper's check accepts only the ten.

## 17. The P4.4 session's review (26 Nov 2026)

**Verdict:** correct, and the V2 procedure is sound. Nothing blocks the owner's board choice or a later approval of V2.
The review approves nothing.

**What it checked itself, offline:**
- **The helper:** its SHA-256 (`8c48…c7df`), and appendix A byte-identical to the run's copy (443 lines).
- **The export:** 77 files, byte-identical to `bcab860:agents/src` blob by blob. Digest `edb5…1092` by the helper's
  method. No `__pycache__`, before or after its checks.
- **`daily_run.py`:**
  - the refusals (no live reads; `--demo`);
  - the client;
  - what it writes, and no CVs with `--no-cv`;
  - that it prints counts and a relative path only.
- **The import graph,** loaded from the export with sockets blocked: no psycopg, supabase, postgrest, anthropic, openai,
  httpx, requests, db_sync or targets (47 internpilot modules).
- **`net.py`:**
  - HTTPS, the allowlist, no credentials in a URL, global addresses only;
  - at most 2 redirects, each re-validated, and the 5 MB cap;
  - retries only on 429, 5xx, `SOURCE_TIMEOUT` and `SOURCE_UNAVAILABLE`, so the recorder's `SOURCE_BLOCKED` is never
    retried;
  - 1 s per host, and the transport's signature matches the recorder.
- **`greenhouse.py`:**
  - its three URLs are exactly the recorder's three shapes;
  - `MAX_DETAIL_FETCHES` is 50 and can only be lowered;
  - the stop codes;
  - `parse_board_ref` takes only a token, or HTTPS on the four viewer hosts.
- **The real interpreter** under `env -i` with the ten names, sockets blocked, from a temporary root. Four refusals, each
  exit 2 with no network attempt:
  - a wrong digest, after "environment: ok, exactly 10 names", which confirms the interpreter adds no variable;
  - one extra variable;
  - a foreign board host, after the export, origin and settings checks;
  - `stripe` with no inputs.

  The real `live_evidence/` holds no `v2-discovery` file.
- **Privacy:** the commit's diff holds no IDs, team name, ref, email addresses, home paths or job IDs. The four board
  names were already in 21 to 27 tracked files at `bcab860`.

**Its four notes, and what was done:**

| Note | What | Done |
|---|---|---|
| 1 | The JSON trace is not redacted like the text trace: an error path could put an absolute home path into the private JSON | Recorded as a known limitation (section 13). The helper is not changed, so its reviewed SHA-256 and the rehearsal stand; a change only if the owner asks |
| 2 | `--board` is split at the first `=`: give a bare token, or a plain board URL with no query | Clarified beside the EU example (section 8). One precision, checked offline with the export's `parse_board_ref`: an embed URL with `?for=` is refused, but a job URL with a tracking query is **not**. It reads the right board, with the query's value as the company label. The rule for the owner is the same: nothing from the `?` onward |
| 3 | After a 429 or 5xx, the client waits (up to 60 s) before the retry that the recorder refuses | Clarified in section 10: a stopped run may pause up to a minute before it ends |
| 4 | After a stop rule during the descriptions, the daily run still writes the partial store and reports (exit 3); "nothing saved" holds only for the time limit and Ctrl-C | Clarified in sections 6.2 and 10; the revert is unchanged |

**Unchanged by this review:**
- the helper (SHA-256 `8c4833659048cb7fa0dc47e528a1c9c745521e04a0df2ad1b9f960a0b4c3c7df`);
- both blocks;
- the export (digest `edb5b33856b7ff1344203056944962cc991af0e839ff17c3023304684cda1092`);
- the rehearsal result, and appendix A.

## 18. The owner's decisions (26 Nov 2026)

Both were given in the P4.4 session and relayed to the builder.

| Gate | When | The owner's words | What it covers |
|---|---|---|---|
| V1, the board | about 13:05 | "stripe (recommended)" | the board `stripe`, as recommended in section 4.5 |
| V2, the run | about 13:08 | "Approve V2" | the question was "Approve V2: one supervised read-only run on the stripe board?" |

- **The commands:** the P4.4 session gives the owner blocks V2-1 and V2-2 exactly as in this report at `07d9c14`, with
  `V2_BOARD='stripe=Stripe'`. The owner runs them in their own Terminal.
- **The trace:** the P4.4 session reads the two `v2-discovery_*` files itself and relays the facts. A record of the run
  follows in its own section, from those facts only.
- **Unchanged for the run:** the helper (SHA-256 `8c48…c7df`), both blocks, and the export (digest `edb5…1092`). The
  builder runs nothing and changes no block while V2 runs.
- **The approval covers one run.** A second run, the EU check and any V3 board each need their own approval.

**Correction (26 Nov 2026, appended; the text above is kept as written).** The times "about 13:05" and "about 13:08"
were the relaying session's error: its own estimates, not the times of the owner's messages. The evidence:
- `07d9c14` was committed at 12:49:53 (+08), and the owner was then told it was recorded;
- the owner chose "stripe (recommended)", then approved with "Approve V2"; the P4.4 session relayed both;
- the owner's run started at 12:55:24 (+08): its trace is `v2-discovery_20261126T045524Z`;
- `70afc24`, which recorded the two decisions, was committed at 12:55:38 (+08).

So both decisions fall between about 12:50 and 12:55 (+08):
- the board choice at about 12:51 to 12:52;
- the approval at about 12:53 to 12:54, before the run started.

This note supersedes the two times in the table above, in this report's header and in plan 43, section 5. `70afc24`
changed no block, so its commit 14 s after the run's start has no bearing on what ran.

## 19. V2 run: done, as expected (26 Nov 2026)

The owner ran V2 in their own Terminal, as approved (section 18 and its correction). They used blocks V2-1 and V2-2 as at
`07d9c14`, with `V2_BOARD='stripe=Stripe'`. This record is written from the P4.4 session's reading of the two trace
files. The builder cross-checked every figure against the same files. Counts only; no job IDs here.

**Result:** `COMPLETED`; no stop rule fired; the daily run's exit code 0.
- Started at 12:55:25 (+08), ended at 12:56:21: 55.6 s.
- Trace: `private/internpilot2/live_evidence/v2-discovery_20261126T045524Z.txt` and `.json`.

| Check | Recorded |
|---|---|
| The helper | SHA-256 `8c48…c7df`, the reviewed one |
| The export | digest `edb5…1092`, 77 files |
| Before the run | all nine checks ok (detail below) |

The nine checks:
- Python 3.14.6, isolated, without bytecode;
- exactly ten environment names, with the reviewed values;
- the code loaded from the export;
- the settings: both switches on, `SUBMISSION_MODE` disabled, the limit 0, model calls off, email disabled, credentials
  unset 4/4, and the allowlist `boards-api.greenhouse.io` only;
- the board token `stripe`;
- the inputs, 3/3;
- a new run folder;
- no database driver.

**Requests:**

| | Value | Expected (sections 4.4, 6.2) |
|---|---|---|
| Sent | 52, all GET, all HTTP 200 | at most 52 |
| Not sent by the guard | 0 | 0 |
| Hosts | `boards-api.greenhouse.io` only | the same |
| Kinds | 1 full board, 1 listing, 50 descriptions | the same, for a board over 5 MB |
| The full board | 5,242,881 B: the 5 MB cap plus one byte, so the listing fallback ran as designed | over 5 MB |
| The listing | 481,680 B | about 0.4 MB on 26 Oct |
| The descriptions | 430,195 B in all | |
| Total | 6,154,756 B | |
| Smallest gap between requests | 1.0 s | at least 1 s |
| Redirects, `Retry-After` | none | |

**The daily run's own output:**

| | Value |
|---|---|
| Listed | 772; 0 no longer listed; 0 notes |
| Seen | 772, all new; 0 changed, 0 unchanged, 0 closed |
| Evaluated | 50, the postings whose description was read |
| States | `INELIGIBLE` 35, `NEEDS_CONFIRMATION` 15, `SOURCE_LIMITED` 722 |
| CVs | planned 0, created 0 |
| Messages | 1 written as a file (the daily digest); nothing sent; warnings 0 |
| Safeguards | applications submitted 0, employer forms opened 0, employer messages 0, real emails 0 |

**The store and the files:**
- 772 opportunities, equal to the 772 listed.
- 50 with a description; 55 with Singapore in the location; 1,644 events; no CV versions.
- **All 772 link to the employer's own careers site,** so "this board's keys" is 0. Section 6.3 expected this for such a
  board; the postings are stored and counted.
- **The run folder** `private/internpilot2/discovery_v2/20261126T045524Z/` holds 4 files: `state.json`, the run report,
  the review queue and one outbox `.eml`.
  - Their SHA-256 values match the trace: `state.json` `7c01b931…`, the run report `4b262190…`, the review queue
    `a70bbf86…`.
  - No CV folder, no temporary file.

**Nothing else was touched.**
- No database driver was loaded and no credential was present, so the live database got nothing (section 6.1).
- The JSON trace holds no home path: the known limitation of review note 1 did not occur.
- The main checkout's git status is unchanged.

**Against section 6.2's expectations, every item matched:**
- 52 requests, about a minute;
- one opportunity per listed posting, 50 descriptions, nothing closed;
- no CV;
- the digest written and not sent;
- two trace files.

**Compared with 26 Oct:** listed 720 → 772; Singapore 52 → 55. The 26 Oct figure came from the P2 scan's location field;
today's counts the stored location text.

**What the states mean:**
- Of the 50 postings with a description, 35 are ineligible under the owner's profile, and 15 wait for the owner's
  confirmation.
- None reached the automatic CV threshold, so no CV was planned.
- The other 722 wait as `SOURCE_LIMITED`: their description was not read in this run, which reads at most 50.
- The owner may open the review queue privately.

**Open:**
- The owner's own "done" has not arrived; this record rests on the trace, which is complete.
- The approval covered one run, and that run is used.
- Next, the owner's decisions: V3 (the EU check first, each run with its own approval, and the store question of
  section 14), or plan 43's item 4.

## Appendix A: `v2_discovery_run.py` (SHA-256 `8c4833659048cb7fa0dc47e528a1c9c745521e04a0df2ad1b9f960a0b4c3c7df`)

```python
#!/usr/bin/env python3
"""V2 supervised discovery run (docs/v2/51): one Greenhouse board through the daily run's own path, GET only.

Owner-run, in the owner's own Terminal, under `env -i` with the run's settings only. Before any request it checks the
Python flags, the environment, the export's file digest, where the code is loaded from, the worker settings, the board
reference, the private inputs (present, not read here) and that the run folder is new. It then calls the daily run's
documented entry `internpilot.cli.daily_run.main(argv, root, client)` with a SafeHttpClient built as the daily run
builds it, plus a recording transport around the default one: observation and this run's stop rules only. At the end it
writes a counts-only trace (no posting text, no profile content) to private/internpilot2/live_evidence/.

It writes to no database, sends nothing and reads no credentials file. Exit codes: 0 completed, 1 failed, 2 refused
before any request, 3 stopped (a stop rule, the time limit or Ctrl-C).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import signal
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

API_HOST = "boards-api.greenhouse.io"
ENV_EXPECTED = {
    "WORKER_MODE": "live_readonly",
    "ENABLE_REAL_JOB_FETCH": "true",
    "SUBMISSION_MODE": "disabled",
    "DAILY_APPLICATION_LIMIT": "0",
    "MODEL_CALLS_ENABLED": "false",
    "EMAIL_DELIVERY_MODE": "disabled",
    "WORKER_EGRESS_ALLOWLIST": API_HOST,
}
ENV_PLAIN = {"HOME", "LC_ALL", "PATH"}
INPUTS = ("screening_profile.json", "evidence_registry.json", "history_manifest.json")
MAX_REQUESTS = 60          # 1 full board + 1 listing + 50 descriptions = 52 at most in a normal run
MAX_SECONDS = 600          # a normal run takes one to two minutes
REDIRECTS = {301, 302, 303, 307, 308}
EU_VIEWERS = {"job-boards.eu.greenhouse.io", "boards.eu.greenhouse.io"}
US_VIEWERS = {"job-boards.greenhouse.io", "boards.greenhouse.io"}
DB_MODULES = {"psycopg", "psycopg2", "psycopg_pool", "asyncpg", "supabase", "postgrest"}


class Refused(Exception):
    """A check before any request failed."""


class StopRun(BaseException):
    """The time limit or the owner's Ctrl-C. BaseException, so no handler inside the run can swallow it."""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class Trace:
    """Append-only text trace, flushed line by line; the terminal shows the same lines."""

    def __init__(self, path: Path, home: str) -> None:
        self.path, self.home = path, home
        self._f = open(path, "x", encoding="utf-8")  # noqa: SIM115  (kept open line by line; "x" never overwrites)

    def line(self, text: str) -> None:
        if self.home:
            text = text.replace(self.home, "~")
        self._f.write(text + "\n")
        self._f.flush()
        os.fsync(self._f.fileno())
        sys.__stdout__.write(text + "\n")
        sys.__stdout__.flush()

    def close(self) -> None:
        self._f.close()


class Recorder:
    """Transport for SafeHttpClient: checks each request against this run's rules, sends it through the default
    transport unchanged, and records method, host, path, status, size and time. No headers, no bodies."""

    def __init__(self, net: Any, trace: Trace, token: str, max_requests: int) -> None:
        self.net, self.trace, self.max = net, trace, max_requests
        self.calls: list[dict[str, Any]] = []
        self.refused: list[dict[str, Any]] = []
        self.stop_reason: str | None = None
        base = "/v1/boards/" + re.escape(token) + "/jobs"
        self.shapes = (("full_board", re.compile("^" + base + "$"), "content=true"),
                       ("listing", re.compile("^" + base + "$"), ""),
                       ("detail", re.compile("^" + base + r"/\d+$"), ""))

    def kind(self, path: str, query: str) -> str | None:
        for name, rx, q in self.shapes:
            if rx.match(path) and query == q:
                return name
        return None

    def __call__(self, url: str, headers: dict[str, str], timeout: float) -> Any:
        u = urlsplit(url)
        host, shown = (u.hostname or "").lower(), (u.hostname or "") + u.path + ("?" + u.query if u.query else "")
        why = None
        if self.stop_reason:
            why = "stopped earlier (" + self.stop_reason + ")"
        elif len(self.calls) >= self.max:
            why = self.stop_reason = f"request cap of {self.max} reached"
        elif u.scheme != "https" or host != API_HOST:
            why = self.stop_reason = "a request to another host was attempted"
        elif self.kind(u.path, u.query) is None:
            why = self.stop_reason = "a request outside the three documented endpoint shapes was attempted"
        if why:
            self.refused.append({"at": _now(), "host": host, "path": u.path, "query": u.query, "why": why})
            self.trace.line(f"NOT SENT: GET {shown}: {why}")
            raise self.net.HttpError("SOURCE_BLOCKED", "run guard: " + why)
        n, started, t0 = len(self.calls) + 1, _now(), time.monotonic()
        rec: dict[str, Any] = {"n": n, "at": started, "t": t0, "host": host, "path": u.path, "query": u.query,
                               "kind": self.kind(u.path, u.query)}
        self.calls.append(rec)
        try:
            resp = self.net._urllib_transport(url, headers, timeout)
        except self.net.HttpError as e:
            rec.update(status=None, error=e.code, bytes=0, ms=round((time.monotonic() - t0) * 1000))
            self.trace.line(f"REQ {n} {started} GET {shown} -> {e.code} ({rec['ms']} ms)")
            raise
        rec.update(status=resp.status, bytes=len(resp.body), ms=round((time.monotonic() - t0) * 1000))
        extra = ""
        if resp.status in REDIRECTS:
            loc = resp.headers.get("location") or ""
            target = (urlsplit(loc).hostname or "").lower()
            rec["redirect_host"] = target or ("(relative)" if loc else "(none)")
            extra = " redirect to " + rec["redirect_host"]
        elif resp.status == 429:
            rec["retry_after"] = resp.headers.get("retry-after")
            extra = f" retry-after {rec['retry_after']}"
        self.trace.line(f"REQ {n} {started} GET {shown} -> {resp.status} {rec['bytes']} B {rec['ms']} ms{extra}")
        if not (200 <= resp.status < 300 or resp.status in REDIRECTS):
            self.stop_reason = f"HTTP {resp.status} on request {n} ({rec['kind']})"
        elif resp.status in REDIRECTS and rec["redirect_host"] not in (API_HOST, "(relative)"):
            self.stop_reason = f"redirect to {rec['redirect_host']} on request {n} ({rec['kind']}), not followed"
        if self.stop_reason:
            self.trace.line("STOP RULE: " + self.stop_reason + "; no further request is sent")
        return resp


def export_digest(export: Path) -> tuple[str, int]:
    """SHA-256 over every file of the export (sorted relative path, NUL, file SHA-256, newline)."""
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


def _host_class(url: str) -> str:
    h = (urlsplit(url).hostname or "").lower()
    return "eu_viewer" if h in EU_VIEWERS else "us_viewer" if h in US_VIEWERS else "employer_site"


def preflight(a: argparse.Namespace, root: Path, trace: Trace, data: dict[str, Any]) -> dict[str, Any]:
    def ok(name: str, detail: str) -> None:
        data["checks"].append({"check": name, "result": "ok", "detail": detail})
        trace.line(f"check {name}: ok ({detail})")

    if not (sys.flags.isolated and sys.dont_write_bytecode and sys.version_info >= (3, 12)):
        raise Refused("run with python -I -B (isolated, no bytecode files), Python 3.12 or later")
    ok("python", f"{sys.version.split()[0]}, isolated, no bytecode files")

    names = set(os.environ)
    want = ENV_PLAIN | set(ENV_EXPECTED)
    if names != want:
        raise Refused("environment names differ: extra " + (", ".join(sorted(names - want)) or "none")
                      + "; missing " + (", ".join(sorted(want - names)) or "none") + " (values not shown)")
    wrong = sorted(k for k, v in ENV_EXPECTED.items() if os.environ.get(k) != v)
    if wrong:
        raise Refused("environment values differ for " + ", ".join(wrong))
    ok("environment", f"exactly {len(want)} names; " + ", ".join(f"{k}={v}" for k, v in ENV_EXPECTED.items()))

    if not (1 <= a.max_requests <= MAX_REQUESTS and 1 <= a.max_seconds <= MAX_SECONDS):
        raise Refused(f"the limits may only be lowered (requests 1-{MAX_REQUESTS}, seconds 1-{MAX_SECONDS})")
    if len(a.board) != 1:
        raise Refused("exactly one --board is allowed in this run")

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
    import internpilot.net as net
    import internpilot.privacy as privacy
    import internpilot.sources.greenhouse as gh
    for mod in (internpilot, dr, config, net, privacy, gh):
        if src not in Path(str(mod.__file__)).resolve().parents:
            raise Refused(f"{mod.__name__} was not loaded from the export")
    ok("code origin", "internpilot and the daily run loaded from the export")

    s = config.Settings()
    try:
        s.assert_development_policy()
    except RuntimeError as e:
        raise Refused(str(e)) from e
    creds = {k: getattr(s, k) for k in ("SUPABASE_DATABASE_URL", "SUPABASE_URL", "SUPABASE_SECRET_KEY", "ANTHROPIC_API_KEY")}
    if not (s.live_reads_allowed and s.WORKER_MODE == "live_readonly" and s.ENABLE_REAL_JOB_FETCH is True
            and s.SUBMISSION_MODE == "disabled" and s.DAILY_APPLICATION_LIMIT == 0 and s.MODEL_CALLS_ENABLED is False
            and s.EMAIL_DELIVERY_MODE == "disabled" and all(v is None for v in creds.values())
            and s.egress_allowlist == frozenset({API_HOST})):
        raise Refused("the worker settings are not the reviewed ones")
    ok("settings", "both live-read switches on; SUBMISSION_MODE disabled; DAILY_APPLICATION_LIMIT 0; model calls off; "
                   f"email disabled; credentials unset 4/4; allowlist [{API_HOST}]")

    ref = a.board[0]
    board, _, company = ref.partition("=")
    try:
        token, region = gh.parse_board_ref(board)
    except gh.BoardRefError as e:
        raise Refused(f"board reference refused: {e}") from e
    data["board"] = {"token": token, "viewer_region_of_reference": region, "company_label_given": bool(company.strip())}
    ok("board", f"token {token}; viewer region of the reference {region or 'not stated (bare token)'}; "
                f"requests go to {API_HOST} only")

    inputs = root / "private" / "internpilot2"
    missing = [n for n in INPUTS if not (inputs / n).is_file()]
    if missing:
        raise Refused("private input missing: " + ", ".join(missing))
    ok("private inputs", f"{len(INPUTS)}/{len(INPUTS)} present; read by the daily run, not by this helper")

    run_dir = inputs / "discovery_v2" / data["stamp"]
    try:
        privacy.private_path(run_dir, root / "private")
    except privacy.PrivatePathError as e:
        raise Refused(str(e)) from e
    if run_dir.exists():
        raise Refused("the run folder already exists")
    ok("run folder", f"new: private/internpilot2/discovery_v2/{data['stamp']}")

    loaded = sorted(m for m in sys.modules if m.split(".")[0] in DB_MODULES)
    if loaded:
        raise Refused("a database module is loaded: " + ", ".join(loaded))
    ok("database", "no database driver loaded; no database credential in the environment")
    return {"dr": dr, "net": net, "settings": s, "token": token, "ref": ref, "inputs": inputs, "run_dir": run_dir}


def after_run(ctx: dict[str, Any], rec: Recorder, data: dict[str, Any]) -> None:
    token, run_dir, dr = ctx["token"], ctx["run_dir"], ctx["dr"]
    gaps = [b["t"] - a["t"] for a, b in zip(rec.calls, rec.calls[1:], strict=False)]
    data["requests"] = {
        "sent": len(rec.calls), "not_sent_by_the_guard": len(rec.refused),
        "by_status": dict(sorted(Counter(str(c.get("status") or c.get("error")) for c in rec.calls).items())),
        "by_kind": dict(sorted(Counter(str(c["kind"]) for c in rec.calls).items())),
        "hosts": sorted({c["host"] for c in rec.calls}),
        "bytes": sum(int(c.get("bytes") or 0) for c in rec.calls),
        "min_gap_seconds": round(min(gaps), 3) if gaps else None,
        "stop_rule": rec.stop_reason,
        "log": [{k: v for k, v in c.items() if k != "t"} for c in rec.calls],
        "not_sent": rec.refused,
    }
    store_info: dict[str, Any] = {"run_folder_created": run_dir.is_dir()}
    if run_dir.is_dir():
        files = sorted(p.relative_to(run_dir).as_posix() for p in run_dir.rglob("*") if p.is_file())
        store_info["files"] = len(files)
        store_info["outbox_eml"] = sum(1 for f in files if f.startswith("outbox/") and f.endswith(".eml"))
        store_info["cv_folder"] = (run_dir / "cv").exists()
        store_info["temp_files"] = sum(1 for f in files if Path(f).name.startswith(".state_"))
        named = [f for f in files if f == "state.json" or re.fullmatch(r"(run_report_[0-9-]+\.json|review_queue_[0-9-]+\.md)", f)]
        store_info["sha256"] = {f: _sha_file(run_dir / f) for f in named}
        state = run_dir / "state.json"
        if state.is_file():
            st = dr.Store.load(state)
            opps = list(st.opportunities.values())

            def last(o: Any) -> dict[str, Any]:
                return o.snapshots[-1] if o.snapshots else {}

            store_info["store"] = {
                "opportunities": len(opps),
                "keys_for_this_board": sum(1 for o in opps if o.key.startswith(f"greenhouse:{token}:")),
                "url_hosts": dict(sorted(Counter(_host_class(o.url) for o in opps).items())),
                "listed": sum(1 for o in opps if last(o).get("listed")),
                "with_description": sum(1 for o in opps if last(o).get("description_sha256")),
                "singapore_location": sum(1 for o in opps if "singapore" in str(last(o).get("location") or "").lower()),
                "states": dict(sorted(Counter(o.state for o in opps).items())),
                "events": len(st.events),
                "cv_versions": sum(len(o.resume_versions) for o in opps),
            }
        reports = sorted(run_dir.glob("run_report_*.json"))
        if reports:
            rr = json.loads(reports[-1].read_text(encoding="utf-8"))
            notes = rr.get("notifications") or []
            board_status = "listed; no note from discovery"
            src = f"greenhouse:{token}"
            for w in rr.get("warnings") or []:
                m = re.match(re.escape(src) + r": source run (\w+) \(([^)]*)\)", str(w))
                if m:
                    board_status = f"{m.group(1)} ({m.group(2)}); nothing closed"
                elif str(w).startswith(src + ": listing incomplete"):
                    board_status = "listing incomplete; nothing closed"
            store_info["run_report"] = {
                **{k: rr.get(k) for k in ("seen", "new", "changed", "unchanged", "closed", "evaluated",
                                          "auto_tailor_planned", "events_added")},
                "by_state": rr.get("by_state"),
                "cv_packages_created": len(rr.get("packages") or []),
                "messages_written_as_files_not_sent": dict(sorted(Counter(
                    str(n.get("kind")) for n in notes if n.get("sent_now")).items())),
                "messages_not_written": dict(sorted(Counter(
                    f"{n.get('kind')}:{n.get('status')}" for n in notes if not n.get("sent_now")).items())),
                "warnings": len(rr.get("warnings") or []),
                "safeguards": rr.get("safeguards"),
                "board_status": board_status,
            }
    data["outputs"] = store_info
    data["database"] = {"driver_loaded": sorted(m for m in sys.modules if m.split(".")[0] in DB_MODULES),
                        "credentials_in_environment": False}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, help="repository folder whose private/ holds the inputs")
    ap.add_argument("--export", required=True, help="the reviewed export (holds agents/src)")
    ap.add_argument("--expect-digest", required=True, help="the export digest named in report 51")
    ap.add_argument("--board", action="append", required=True, metavar="BOARD[=Company]")
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS, help="may only be lowered")
    ap.add_argument("--max-seconds", type=int, default=MAX_SECONDS, help="may only be lowered")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    evidence = root / "private" / "internpilot2" / "live_evidence"
    if not evidence.is_dir():
        print("REFUSED: private/internpilot2/live_evidence/ was not found under --root; nothing was sent")
        return 2
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    trace = Trace(evidence / f"v2-discovery_{stamp}.txt", os.environ.get("HOME", ""))
    data: dict[str, Any] = {"trace_version": 1, "stamp": stamp, "checks": [],
                            "helper_sha256": _sha_file(Path(__file__).resolve())}
    trace.line(f"V2 discovery run (report 51), trace v2-discovery_{stamp}")
    trace.line(f"helper sha256 {data['helper_sha256']}")
    verdict, why, code = "", "", None
    try:
        try:
            ctx = preflight(a, root, trace, data)
        except Refused as e:
            verdict, why = "REFUSED", str(e)
            trace.line("REFUSED before any request: " + why)
            return 2
        rec = Recorder(ctx["net"], trace, ctx["token"], a.max_requests)
        client = ctx["net"].SafeHttpClient(allowlist=ctx["settings"].egress_allowlist, transport=rec)
        inputs = ctx["inputs"]
        argv2 = ["--greenhouse", ctx["ref"], "--profile", str(inputs / INPUTS[0]), "--registry", str(inputs / INPUTS[1]),
                 "--history", str(inputs / INPUTS[2]), "--state-dir", str(ctx["run_dir"]), "--no-cv"]
        data["daily_run_options"] = ["--greenhouse <board>", "--profile", "--registry", "--history", "--state-dir", "--no-cv"]

        def _alarm(_sig: int, _frm: Any) -> None:
            raise StopRun(f"time limit of {a.max_seconds} s reached")

        out = io.StringIO()
        started = time.monotonic()
        data["started_at"] = _now()
        trace.line(f"START {data['started_at']}: daily run, one board, GET only, at most {a.max_requests} requests, "
                   f"{a.max_seconds} s limit; Ctrl-C stops it")
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(a.max_seconds)
        try:
            with contextlib.redirect_stdout(out):
                code = ctx["dr"].main(argv2, root=root, client=client)
        except StopRun as e:
            verdict, why = "STOPPED", str(e)
        except KeyboardInterrupt:
            verdict, why = "STOPPED", "Ctrl-C by the owner"
        except SystemExit as e:
            verdict, why = "FAILED", f"the daily run exited with {e.code}"
        except Exception as e:  # noqa: BLE001  (recorded, not hidden)
            verdict, why = "FAILED", f"{type(e).__name__}: {str(e)[:200]}"
        finally:
            signal.alarm(0)
        data["ended_at"], data["seconds"] = _now(), round(time.monotonic() - started, 1)
        data["daily_run_exit_code"] = code
        data["daily_run_output"] = out.getvalue().splitlines()
        trace.line(f"END {data['ended_at']} after {data['seconds']} s; daily run exit code "
                   + (str(code) if code is not None else "not returned (stopped)"))
        for ln in data["daily_run_output"]:
            trace.line("  | " + ln)
        if not verdict:
            if code != 0:
                verdict, why = "FAILED", f"the daily run returned {code}"
            elif rec.stop_reason:
                verdict, why = "STOPPED", "stop rule: " + rec.stop_reason
            else:
                verdict, why = "COMPLETED", "no stop rule fired"
        after_run(ctx, rec, data)
        r, o = data["requests"], data["outputs"]
        trace.line(f"requests: sent {r['sent']}, not sent {r['not_sent_by_the_guard']}; by status {r['by_status']}; "
                   f"by kind {r['by_kind']}; hosts {r['hosts']}; {r['bytes']} bytes; smallest gap between requests "
                   + (f"{r['min_gap_seconds']} s" if r["min_gap_seconds"] is not None else "n/a (one request)"))
        trace.line(f"run folder created: {o['run_folder_created']}")
        for key in ("store", "run_report"):
            if key in o:
                trace.line(f"{key}: " + json.dumps(o[key], sort_keys=True))
        if o.get("run_folder_created"):
            trace.line(f"files {o['files']}; outbox messages {o['outbox_eml']} (written, not sent); cv folder {o['cv_folder']}; "
                       f"temporary files {o['temp_files']}")
            for f, h in o["sha256"].items():
                trace.line(f"sha256 {f} {h}")
        trace.line(f"database: driver loaded {data['database']['driver_loaded'] or 'none'}; credentials in environment none")
        return {"COMPLETED": 0, "STOPPED": 3}.get(verdict, 1)
    except KeyboardInterrupt:
        verdict, why = "STOPPED", "Ctrl-C by the owner"
        return 3
    except Exception as e:  # noqa: BLE001  (recorded, not hidden)
        verdict, why = "FAILED", f"{type(e).__name__}: {str(e)[:200]}"
        return 1
    finally:
        data["verdict"], data["reason"] = verdict, why
        trace.line(f"RESULT: {verdict}: {why}")
        jpath = evidence / f"v2-discovery_{stamp}.json"
        with open(jpath, "x", encoding="utf-8") as f:
            json.dump(data, f, indent=1, sort_keys=True, default=str)
        trace.line(f"trace files: private/internpilot2/live_evidence/v2-discovery_{stamp}.txt and .json")
        trace.close()


if __name__ == "__main__":
    sys.exit(main())
```

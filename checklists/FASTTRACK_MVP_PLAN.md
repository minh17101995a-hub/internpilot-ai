# Fast-Track MVP — Browse → Shortlist → Dry-run Apply (plan for owner approval; NOT implemented)

| | |
|---|---|
| Date | 2026-11-01 |
| Owner decision | GO for a bounded plan; no real submission |
| Status | F1 BUILT and **LOCALLY VALIDATED on macOS** (`b009272`, `evidence/f1_macos2_20261101.txt`: isolated F1 tests pass, ruff/mypy clean, full suite 517 progress dots 0 F/E, synthetic demo OK, unsafe `--out` refused). GO-F1 RUN NOT authorised (`F1_RUN_CHECKPOINT.md` rev 2). F2/F3 not started. No hosted reads or writes, no fetches, no models |

## 0. Outstanding E5 check
There is no sign that the G-1 Save was attempted:

- no `private/c5_g1_after.json`;
- no comparison or post-save preflight files;
- the working tree is clean at `681c7da`.

So no post-save integrity check is outstanding, and E5 availability is **not recorded** in the hosted profile (latest v4). If a Save *was* pressed, the read-only after-snapshot and comparison from `P3C_G1_STAGE_B.md` §5 must run first, before anything else.

## 1. What already works
| Capability | Where | Fast-track use |
|---|---|---|
| Job store | `jobs` (2,619 rows: 2,607 real from Greenhouse/Lever boards, 12 synthetic); last listing scan 2026-10-26 | Browse source |
| Jobs page and job detail | `/jobs` (filters: text, status, internship type, source); `/jobs/[id]` (verbatim JD, original URL, provenance, prior-application match) | Hands-on browsing now |
| Eligibility and fit engine | `p3b-0.5.0`: G1–G9, fit, cohort, owner-exclusion `possible_match`, skill levels, no-private-text outputs | Per-job eligibility and fit |
| Read-only hosted adapter | `scripts/p3b_hosted_readonly_uat.py` (profile, facts and history loaders; internship classifier; ≤ 20 jobs; read-only asserted; nothing persisted) | Basis for the shortlist |
| Local fixture evaluator | `scripts/p3b_dry_evaluate.py` (JSON in → evaluations out, no database) | Owner-pasted postings |
| Prior-application matching | `prior_opportunities` (46) plus `matchJobToHistory` | Duplicate prevention |
| Evidence | 45 facts (mostly *reported*, few accepted), 1 CV document, checklist E1–E11 | Application evidence |
| Schema for applications | `applications`, `application_packages`, `approvals` tables (0 rows) | Not used yet; no hosted writes in F1/F2 |

## 2. What is missing (honest gaps)
1. **Too few Singapore internships in the database.**
   - Of 98 Singapore-signal real rows, only **4** are clear internships: Stripe ×3 and Palantir ×1, seen 2026-10-26. A further 32 are ambiguous.
   - **A 10–20 shortlist is not reachable from the current database alone.**
   - The 24 Oct research (`internship-research-sg-jan2027.md`) lists about 28 Jan/H1-2027 roles ([employer], [employer], [employer], [employer], [employer], [employer], …). Most use ATSs the scanner can't read (Workday and others). Only Greenhouse and Lever are supported.
2. **No live availability.** Stored `open` and `last_seen` are listing-scan facts from 2026-10-26, never employer confirmation. Every shortlisted posting needs a manual check of its source page.
3. **No shortlist view and no in-app eligibility panel.** The job detail page still says "Eligibility and fit score arrive in P3". The engine is Python; the web app is TypeScript.
4. **No application-package builder.** Nothing maps a job's requirements to evidence or produces a "what would be submitted" package.
5. **Evidence is mostly unreviewed,** so the fit is low-confidence. A dry-run will show which facts must be reviewed before they can back an answer.
6. **No deadline parsing.** Application deadlines are not extracted, so they show as "unknown" unless the owner records them.
7. **No form questions.** The employer's application-form questions (e.g. Greenhouse custom questions) are not stored. Fetching them would be a live fetch.

## 3. Shortest path (reuse first)
**F1 Shortlist = two read-only inputs, one report.**

- **(a) Database jobs.**
  - **New script:** a local script `scripts/f1_shortlist.py` reuses the adapter's loaders and the role classifier.
  - **Rows covered:** all real Singapore-signal internship *and* ambiguous rows, run through the engine.
  - **Ranking:** preferred-domain title match (Business AI, analytics, fintech, growth, strategy, product); SWE/backend shown as `possible_match`, never excluded; the fit score is shown but not used to rank.
- **(b) Owner-entered postings.**
  - **Input file:** `private/manual_postings.json`, a template you fill from the research list. Fields: employer, title, URL, location, JD text you copy, and the deadline if shown.
  - **Evaluation:** through the same engine, labelled **"owner-entered, unverified"**.
  - **Why:** no fetch, no hosted write, and it covers the Workday-type roles.
- **Report:** `private/f1_shortlist_<date>.md` (≤ 20 rows) showing:
  - company, role, location, source URL;
  - posting-stated dates, duration and deadline, or **"not stated"**;
  - G1–G9 with candidate-side vs job-side gaps;
  - owner-exclusion flag;
  - fit with its confidence;
  - "verify on source" status.

  A sanitised summary (counts, no JD text) goes to evidence.
- **Availability.** Your intended window (2027-01-01..06-30) is shown as a separate **"window check vs intended availability (not recorded in profile)"**. G4 itself stays candidate-unknown until E5 is saved (G-1 Stage B is ready if you choose to run it).

**F2 Dry-run = one local package for one job.**

- **Script:** `scripts/f2_dry_run.py --job <id> | --manual <n>`, read-only, writing `private/f2_dryrun_<job>.md`.
- **Requirements:** posting requirements (skill levels with excerpts, G9 families, cohort and degree statements).
- **Evidence matrix:** fact, its tier, its review state. Unreviewed facts are marked "review before use".
- **Gaps:** missing evidence, and eligibility blockers with the exact owner actions.
- **CV:** the existing uploaded CV document, referenced as-is (no tailoring).
- **Answer skeletons:** built **only** from facts, each line citing its fact id and tier. Nothing about work authorisation, school approval, graduation confirmation, experience or skills is stated beyond the evidence.
- **"Exactly what would be submitted":** destination URL, files, field-by-field answers, external data transfers.
- **Duplicate check:** against `prior_opportunities`.
- **Simulated flow:** a step list mirroring the employer's form. You paste the form's questions into the manual file. Nothing is sent.

**F3 Readiness:** a one-page approval checkpoint per job, built from the F2 package. It covers the official destination, eligibility issues, final documents and answers, data transfers and the duplicate check, followed by an explicit owner GO. There is no automation; you submit by hand on the employer's site.

## 4. Minimum code changes
| Change | Size | Hosted impact |
|---|---|---|
| `scripts/f1_shortlist.py` (reuses adapter loaders, classifier, engine; adds domain-relevance ranking, posting-facts extraction incl. a conservative deadline regex, manual-postings input, report writer) | ~250 lines + harness tests | one owner-run **read-only** query (separate GO) |
| `private/manual_postings.example.json` template + schema check | small | none |
| `scripts/f2_dry_run.py` (requirements × evidence matrix, gaps, answer skeletons, submission preview, duplicate check) | ~250 lines + tests | one owner-run **read-only** query (separate GO) |
| `checklists/F3_SUBMISSION_CHECKPOINT_TEMPLATE.md` | doc | none |
| Web app | **none for the MVP**. An in-app shortlist or eligibility panel can follow once the flow is proven | — |

**Model calls:** none in the tools (`MODEL_CALLS_ENABLED=false` stays). If you want polished prose answers, that would be a separate decision. You could ask me in-session to draft from the F2 matrix, which would mean sharing your fact text in this chat.

## 5. First hands-on UAT steps
1. **Now, read-only in the app.** Open `/jobs?internship_type=internship`. Look at the Stripe Financial Data Analyst, Integration Reliability and SWE intern rows and the Palantir row, plus their JD, original URL and prior-application badge. Note any that are no longer listed on the employer's site.
2. **Fill the manual template** with 8–15 roles from the research list (copy the JD text; note the deadline and URL). This file stays in `private/`.
3. **GO-F1 build:** I implement F1 locally with tests; you validate on macOS.
4. **GO-F1 run:** one read-only run produces the shortlist report; you review it and pick **one** job.
5. **GO-F2:** build and run the dry-run for that job; review the package and walk the simulated form by hand.
6. **F3 checkpoint:** a separate approval before any real submission. You submit manually; nothing is automated.

**Deferred** (per decision): C5 G-2/G-3/G-4, P3-D, R-1/R-2, profile recovery, broader Matching Engine. G-1 Stage B is ready but is not required by this plan.

**Unchanged:** P3-B FINAL PASS, profile history, audit records, all safeguards. No hosted writes, migrations, fetches, models, submissions or push without separate authorisation.

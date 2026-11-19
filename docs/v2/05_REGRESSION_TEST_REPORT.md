# InternPilot AI 2.0 — Regression test report

Date: 18 Nov 2026. Branch `p4/internpilot-2.0`. Environment: isolated Linux workspace, Python 3.13.17,
PostgreSQL 16.15 (throwaway cluster), Node 22.23.4 with `docx` 9.8.1, LibreOffice for PDF conversion.
No test used a real employer application, a real posting, the hosted database, a network connection or a real email.
The suites have **not** been run on the owner's Mac for this branch.

## Totals after P4.1 (18 Nov 2026, final branch)

| Suite | Command | Result |
|---|---|---|
| Worker, whole suite (incl. 201 database tests, as an unprivileged user) | `cd agents && python -m pytest` | 748 tests: 747 passed, 1 skipped (`private` marker: needs the owner's private data); final pre-merge run |
| Private real-posting test | same, with `INTERNPILOT_PRIVATE_DIR` set | 7 passed |
| Types | `mypy src` (strict) | clean, 56 files |
| Lint | `ruff check src` | clean |
| Web (Next.js 16.4.6) | `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` | clean, clean, 83 passed, build completes |

The DNS-dependent failure below is fixed: the test guard now blocks name lookups as well as connections, so the result
is the same with or without a resolver. Details of P4.1 are in [08_PRE_MERGE_REPORT.md](08_PRE_MERGE_REPORT.md).

## Totals at the first 2.0 delivery

| Suite | Command | Result |
|---|---|---|
| Worker, whole suite | `cd agents && python -m pytest` | 672 tests: 671 passed, 1 failed |
| The one failure | `tests/test_config.py::test_network_guard_blocks_outbound` | Same as at `5e93a44`: the sandbox has no DNS. Not caused by this branch |
| Existing tests (503) | part of the above | 502 passed, the same 1 failure: no regression |
| New tests (169) | part of the above | 169 passed |
| Types | `mypy src` (strict) | clean, 54 files |
| Lint | `ruff check src` | clean |
| Web | `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` | clean, clean, 83 passed (76 existing, 7 new), build completes |

New worker tests by area: screening 60, pipeline 37, CV engine 33, notifications 8, history 5, regression cases 13,
command line 4, database (proposal 007, history import, schedule) 9.

## The ten historical cases

Each case is reproduced by a synthetic posting from a fictional employer and a fictional candidate
(`agents/tests/regression/cases.json`). The real records are checked by the private regression below.

| # | Case | Expected | Result |
|---|---|---|---|
| 1 | Product internship, good fit, no intake dates | Clear; shortlisted; CV prepared; "dates not stated" carried as a condition | PASS (score 85.9) |
| 2 | Remote-first affiliate business development, strong direct experience | Clear; shortlisted; CV prepared; remote and work-authorisation conditions carried | PASS (87.8) |
| 3 | Business management, Python essential and not on record | Needs the owner's decision; gap named; no CV | PASS (82.8, blocked) |
| 4 | Sales internship, duties partly supported | Clear; review band; no automatic CV | PASS (71.9) |
| 5 | Digital marketing, end date after availability | Needs the owner's decision; no CV | PASS (81.2, blocked) |
| 6 | Advisory internship, Bachelor's wording only | Needs the owner's decision; no CV | PASS (82.2, blocked) |
| 7 | Product data analyst, mandatory Mandarin and SQL | Excluded; no override reaches the shortlist; SQL gap also named | PASS (62.0, excluded) |
| 8 | Role already on record as submitted | Duplicate; not evaluated, not in the digest, no CV | PASS |
| 9 | Official JD could not be read | Never verified, never scored, never tailored; bounded retries | PASS |
| 10 | Role with an existing CV | Original files unchanged; rewriting version 1 refused; a change is version 2 | PASS |

Scores are those of the fictional candidate; cases 3, 5, 6 and 7 show that a high score does not open a blocked role.

## Quality gates

| Gate | Test evidence |
|---|---|
| No unsupported claims | QA rejects a bullet that is not a registry statement, a pending entry, an unknown number, forbidden wording, a changed header, education or date line (`tests/cv`) |
| No mandatory-Mandarin role passes | 28 language-gate tests; case 7; `HARD_ELIGIBILITY_CONFLICT` in the worker and the database |
| No incorrect employment dates | QA compares every date line with the registry; "Present" only where the registry allows it |
| No fake statuses | A submitted status needs the owner's confirmation; the import writes `unknown`; an apply-link click is an event |
| No duplicate emails | Same-day rerun sends nothing; next-day run with nothing new sends nothing; alert key includes version and hash |
| No public access to private CVs | Path guard; no file link in any message; RLS and browser-role tests on the new tables |
| No submission calls | The run has no submit path; `execute_application` count stays 0; socket blocked in the end-to-end test |
| DOCX/PDF consistency, readability, page count | QA checks B1–B8 on real renders: equal text, one A4 page, margins, fonts, no overlap |
| Timestamps and provenance | Every event carries its time, actor, evidence and idempotency key; each CV records template, registry and JD hashes |
| Stale and closed jobs | Changed, closed and reopened postings; stale postings block automation |
| Bounded automation | Cap per local date (same-day rerun creates nothing); an owed CV is made on a later day only while the posting is listed; two failed builds, then the owner decides |
| No inferred skills | ChatGPT, Gemini, Claude and Copilot are separate entries; LLM development is not implied by using AI tools |

## Private regression on the real records (not in git)

Run on 18 Nov 2026 against the private history manifest, evidence registry and screening profile. Result: PASS.

- 103 files listed in the manifest; all 103 are byte-identical between the Mac and the copies delivered earlier.
- 16 owner-reported submissions: 13 match exactly and become DUPLICATE; 3 have no posting link in the manifest and wait
  for the owner. No CV was created and no digest item was produced for any of them.
- 8 roles carry "language requirement not met" and map to INELIGIBLE; 13 prepared packages map to
  READY_FOR_OWNER_REVIEW; no row is marked submitted by the import.
- The real evidence registry and profile ran through the pipeline on the synthetic postings: 3 CVs, all passed QA.

Not covered: reading the real postings again. Their text was not stored during the earlier research.

## Not tested

Browser behaviour of the new pages; the pages against a database with proposal 007; the worker on macOS; LibreOffice
on macOS; real delivery of an email; a scheduled run; any hosted read or write.

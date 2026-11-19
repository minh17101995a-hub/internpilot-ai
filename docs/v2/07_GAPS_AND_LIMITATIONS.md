# InternPilot AI 2.0 — Status, gaps and limitations

Date: 18 Nov 2026. Status words: IMPLEMENTED (code exists), TESTED (automated tests pass in the isolated workspace),
PARTIAL, BLOCKED (waits for an owner decision), NOT STARTED. Nothing here was deployed, and no email was delivered.

## Component status

| Component | Status | Detail |
|---|---|---|
| Discovery: Greenhouse and Lever read-only adapters, queue, stale detection | TESTED (existing) | 503 existing tests; one real listing scan recorded on 26 Oct, not repeated |
| Job identity, canonical link, snapshots, change detection (new, changed, reopened, closed) | TESTED | Library and daily run. Stored in the run's private state file; database tables are in proposal 007 |
| Connection from the discovery tables to the daily run | NOT STARTED | The daily run reads a postings file. An adapter from `jobs` rows is not written |
| Mandatory-language gate G10 | TESTED | 28 cases |
| Requirement checks: period, degree, technical skills, work authorisation, school, cohort, clearance, role, location | TESTED | Synthetic postings only |
| Relevance score, five dimensions | TESTED | Weights and themes are provisional; not calibrated on real postings |
| Composed screening decision and automation policy | TESTED | Thresholds 80 / 65, cap 3, bounded retries |
| State machine with evidence, owner-only decisions, overrides, idempotency | TESTED | Worker and database (proposal 007 on a local PostgreSQL) |
| CV engine: registry, tailoring, DOCX and PDF, QA, versioning | TESTED | Real renders in the workspace; reproduces the four delivered Group C CVs exactly (private check) |
| Role-specific summaries | PARTIAL | Chosen from approved summaries. Nothing is written by a model |
| CV storage in `resume_versions` and private buckets, signed download links for CVs | NOT STARTED | Files stay in the private run folder. The existing signed-download route covers uploaded documents only |
| Email templates, idempotency, attempt tracking, dry-run sender | TESTED | |
| Real email delivery | NOT STARTED | By design; needs a provider and the owner's review |
| Daily run end to end (dry run) | TESTED | Command line and library; not run on the Mac |
| 09:00 Asia/Singapore schedule | PARTIAL | Gate implemented and tested; not enabled; the queue does not run the 2.0 steps |
| History manifest, duplicate protection, import plan | TESTED | Private manifest built: 50 records, baseline of 16 submitted, 8 Group B and 4 Group C packages matches |
| History import into the hosted database | BLOCKED | Owner-run step; the owner must also confirm the reported submissions with their dates |
| Proposal 007 | TESTED locally, BLOCKED for hosted | Not applied; validator phases not written |
| Review dashboard: review queue, role page with owner decisions, tracker, posting link | PARTIAL | Compiles, 7 unit tests, build passes. Not opened in a browser; needs proposal 007; no CV preview or download |
| Evidence registry page | PARTIAL | The Profile page shows `evidence_facts` (existing). The CV registry is a private file and is not linked to those facts |
| Runs and audit log | PARTIAL | Existing Dashboard and Activity pages; 2.0 events are shown per role once 007 is applied |
| Regression suite for the ten cases | TESTED | Synthetic fixtures; private check on the real records passed |
| Deployment | NOT STARTED | No hosting configuration exists |

## Limitations to know before relying on it

1. **Real wording was checked on seven postings (P4.1).** Nine reading errors were found and fixed (see 08). Other
   employers will word things differently; unrecognised wording should land in "needs your decision".
2. **The screening rules are pattern-based.** They read English postings, section headings and common phrasings. A
   requirement worded unusually can be missed or read as unclear.
3. **"Clear" is not legal eligibility.** It means no conflict and no open point on the checks performed. Work
   authorisation, school approval and employer declarations are always left to the owner.
4. **The score is provisional.** Track weights and adjacent industries were set from the tracks named in the project kit,
   not confirmed by the owner. The theme vocabulary is small.
5. **The evidence registry is partial.** Entries are approved only when they appear in a CV the owner submitted. Text
   from the 13 prepared, unsubmitted CVs is held as pending and is not used automatically. The CVs of the 15 Nov batch
   and one earlier single application are not in the registry yet.
6. **Three submitted roles have no posting link on record.** They are protected by an employer-and-title match that
   holds the role for the owner instead of marking it a duplicate.
7. **The submission dates of the 16 reported applications are unknown.** The database needs a date and none was invented.
8. **Two handoff files were not found** (`InternPilot_AI_Handoff_2026-11-16.md`, `InternPilot_AI_Seed_Data_2026-11-16.json`).
   Nothing was reconstructed from memory.
9. **Tests ran in an isolated Linux workspace.** macOS, LibreOffice on macOS and the owner's Python environment were not
   exercised for this branch. (The DNS-dependent test failure is fixed.)
10. **Document layout depends on LibreOffice.** Word may wrap lines differently; the PDF is the reference copy.
11. **Greenhouse EU-hosted boards: live check pending.** EU boards are read through the documented API host (the only
    one Greenhouse documents); this was not verified live against the two employers' boards (see 09).
14. **Live-read rule unified (P4.2).** Every discovery entry point needs `WORKER_MODE=live_readonly` and
    `ENABLE_REAL_JOB_FETCH=true`; see 10.
15. **Earlier-phase commits contain private evidence.** The sanitized integration branch (10) carries none; the original
    branches and two inherited `main` commits still do.
12. **Development tooling advisories.** eslint, vite and vitest pull picomatch ≤4.0.7 (no patched release yet); not
    shipped to production. Next.js is on 16.4.6.
13. **Privileged database sessions.** Proposal 007 limits the worker role and re-checks owner-only moves, but a
    table-owner session can still make system transitions directly or set JWT claims; erasure of tracked history needs
    a deliberate maintenance step.

## Open decisions for the owner

- Review and merge `p4/internpilot-2.0`, or ask for changes. Nothing was pushed.
- Confirm or change the track weights and adjacent industries in the screening profile.
- Decide whether prepared-CV wording should be approved for automatic use.
- Supply posting links for the three submitted roles without one.
- Decide on proposal 007, on real discovery, on a schedule and on an email provider, in that order.
- Next.js upgraded to 16.4.6 on the branch (security release of 3 Nov 2026); nothing further needed.
- Experience floor, programme record and relevance weights confirmed on 18 Nov 2026 (see 09); per-family track weights
  remain provisional.

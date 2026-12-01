## What this is

The record commits and the code made after pull request #1 (`44fc212`), on `p44/gate-d-tooling`, for `internpilot-v2`:
plan 43's items 2 to 4 and the go-live readiness work. Local commits only until this push; every commit was scanned
before it was made.

## What it contains

- **Deployment records (D1 to D4):** the web app behind its sign-in, deployed by the owner's command with no Git
  connection. Records only; pushing this branch deploys nothing.
- **Discovery (V1, V2):** the source list and the record of one supervised, read-only discovery run.
- **The CV pipeline (C1 to C3):**
  - the screening profile's confirmation, the document tools, and the first supervised daily runs inside a
    deny-network sandbox;
  - CV bands at 80, 65 and 50 with a cap of 10 a day; owner-confirmed skills evidence; parser fixes; owner
    resolutions; reuse, revise or new for every CV version.
- **Career positioning and the revised A7:** four career families, tags read from the posting and from each evidence
  entry, core and optional achievements with recorded omissions, and an exact-text owner approval path for summaries
  and statements. Relevance scoring is unchanged.
- **Readiness (report 56):**
  - the run helper ignores Finder metadata in a seed folder;
  - **proposal 010**, the daily CV cap in the database, with the run's database mode. **A proposal only: it is
    applied nowhere**;
  - prepared, not executed: the controlled discovery blocks, the notification test plan and the daily scheduler entry.

## What it does not contain

- No CV, evidence registry, profile, posting, trace or run folder: they stay in the git-ignored `private/` tree.
- No secret, token or connection string.
- No automatic submission: `SUBMISSION_MODE` stays `disabled`, and there is no live email sender.
- No change to the applied migrations 001 to 009. Proposal 010 is listed as planned in `db/release/sequence.json`.

## Checks

- The worker suite, `mypy --strict` and `ruff`: the counts are in report 56, section 2.
- The database tests on the four grant pictures and on PostgreSQL 16.
- Offline rehearsals of every helper, with synthetic data.
- Two privacy scans of the exact push range and of every file in the final tree (report 56, section 5): the reviewed
  scanner with both owner addresses, and a term scan against the private lists (employers, CV phrases, e-mail
  addresses, home paths, registry ids).

## Merge

As pull request #1: a merge commit, with `--match-head-commit` on the scanned head, so every commit keeps its SHA.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

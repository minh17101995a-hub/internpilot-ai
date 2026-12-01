## What this is

The record commits and the code made after pull request #1 (`44fc212`), on `p44/gate-d-tooling`, for `internpilot-v2`:
plan 43's items 2 to 4 and the go-live readiness work. Local commits only until this push. Before the push, the exact
range and every file of the final tree were scanned (see "Checks").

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
  - prepared, not executed: the controlled discovery blocks, the notification test plan and the daily scheduler entry;
  - a privacy fix: the posting texts of two screening tests are new synthetic wording (`5d53812`).

## What it does not contain

- No CV file, evidence registry, profile file, postings file, trace or run folder: they stay in the git-ignored
  `private/` tree.
- No secret, token or connection string, other than synthetic fixtures in tests.
- No automatic submission: `SUBMISSION_MODE` stays `disabled`, and there is no live email sender.
- No change to the applied migrations 001 to 009. Proposal 010 is listed as planned in `db/release/sequence.json`.

## Two things to know

- **Two fragments of public posting sentences stay in the history.** Two earlier commits each hold one fragment of
  a public posting sentence in a test, with no employer named. Both lines were replaced with synthetic wording in
  `5d53812`, so the final tree holds neither. The owner accepted the two fragments in the history on 1 Dec 2026
  (report 56, section 11).
- **The reports quote the owner's approvals word for word.** Those quotes state a few non-identifying facts: an
  availability window, a term end, a credit-bearing status and an office-tools level.

## Checks

- The worker suite, `mypy --strict` and `ruff`: the counts are in report 56, sections 2 and 10.
- The database tests on the four grant pictures and on PostgreSQL 16.
- Offline rehearsals of every helper, with synthetic data.
- Three privacy scans of the exact push range (each commit's message and added lines) and of every file in the
  final tree (report 56, sections 5, 10 and 11):
  - the reviewed scanner, with both of the owner's addresses: direct identifiers, the terms removed by the earlier
    sanitization, secret patterns, private paths and file types, local paths, project-ref-shaped tokens and binary
    files;
  - a term scan against the private lists: the organisations and the name in the candidate's record, seven-word
    runs of its CV text, the employers, titles and job ids of the owner's postings file, e-mail addresses, home
    paths and masked registry ids;
  - a supplementary scan: secret-shaped strings, documents and other binary files, identity variants, and
    eight-word runs of posting descriptions.
- **What they found:**
  - no identifier in any file or message, no secret and no CV text. The commits carry the owner's own git
    identity, as in pull request #1;
  - no document, archive, image or key file added in the range. The tree's five binary files are older
    screenshots, on GitHub already;
  - none of the organisations in the candidate's record, apart from this product's own name;
  - none of the employers, titles or job ids of the postings file, apart from Stripe's public board;
  - no posting text added in the range, apart from the two fragments above. Older fixtures hold text from Stripe's
    public board, which is on GitHub already;
  - eight reviewed locations judged harmless: generic wording in a synthetic fixture and a test, a list of city
    names, and a synthetic sign-in address (report 56, sections 10.4 and 11).
- **Their limit:** they look for what is listed here, and for nothing else.

## Merge

As pull request #1: a merge commit, with `--match-head-commit` on the scanned head, so every commit keeps its SHA.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## What this branch adds

On top of `internpilot-v2` (`9f35ce5`), the work of P4.4 and P4.5, unchanged since it was reviewed:

- **P4.4, gates A to F:** the staging tooling, and its validation on a disposable Supabase project, since deleted.
  Reports 11 to 30.
- **P4.5, gates L1 to L9:** the live rollout tooling, and the reports of each gate. Migrations 009, 007 and 008
  were applied to the live project on 25 Nov 2026 by the owner, each through its own gate; the release record says
  so. Reports 31 to 41.
- **After P4.5:** the project's status (42), a minimal go-live plan (43), the pre-push scan (44) and the push
  package (45).

## Safety

- `SUBMISSION_MODE` stays `disabled`. Nothing in this branch submits an application, contacts an employer, sends
  email, schedules a run or deploys.
- The pre-push scan (report 44), re-run at push time over exactly these commits: no credential, no private file, no
  evidence, and no reference to the live project's ref.
- Tests: the worker suite 1170 passed and 35 skipped on PostgreSQL 17 (25 Nov); the web tests 102 passed (23 Nov).

## Review

- **Not to be merged** before the owner's own approval (plan 43, gate S4). This pull request is opened as a draft.
- The number of commits should equal the count of the pre-push scan run at push time.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

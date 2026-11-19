# F1 macOS validation failure — diagnosis and fix (2026-11-01, local only)

## Observed (owner, `f7a9c3b`)
RUFF_EXIT=0, MYPY_EXIT=0, **PYTEST_EXIT=1**, PIPELINE_EXIT=1. Failing test:
`tests/eligibility/test_f1_shortlist.py::test_cli_fixture_mode_refuses_unsafe_out_and_prints_template` line 192 — expected
the CLI to refuse `--out <tmp_path>/x.md`, got exit 0.

## Root cause — CLI path validation (not the test expectation, not an environment fluke)
The check was `if "private" not in out.parts: refuse`. On macOS, pytest's `tmp_path` lives under `/private/var/folders/…`,
so the path contained a segment named `private` and the check passed. The intent was "inside the repository's git-ignored
`private/` directory"; the implementation only looked for a segment called `private` anywhere in the path.
The cloud run passed because its tmp dir is `/tmp/pytest-of-…` (no such segment) — the test was correct, the guard was wrong.

## Was a file written outside the repo's private/?
Yes, once, by the failed test: `<pytest tmp>/test_cli_fixture_mode_refuses_0/x.md` under `/private/var/folders/…/pytest-of-<owner>/`.
It contains the **synthetic fixture** shortlist only (fixture employers, example.test URLs); no hosted data, no profile text.
pytest rotates these directories (keeps the last 3 runs). Nothing was written inside the repository outside `private/`.
The check also ran only AFTER evaluation (after hosted reads in hosted mode) — fixed to run before any work.

## Fix (smallest, fail-closed; `scripts/f1_shortlist.py`)
`safe_out_path()`:
- resolves the target's parent with symlinks followed and requires it to be `<repo>/private` or a descendant — a segment
  named `private` elsewhere, a relative path outside, `..` traversal and symlink escapes are refused;
- the parent directory must exist; the file name must be plain `[A-Za-z0-9._-]+.md|.txt` and not a symlink;
- validated immediately after argument parsing, BEFORE the fixture or the hosted session is opened.
Applies identically in fixture and hosted modes (one code path).

## Regression coverage (`test_f1_shortlist.py`, 12 → 14 tests)
Refused with exit 1, nothing written, no evaluation run: absolute path outside the repo; absolute path with a `private`
segment outside the repo (the macOS case); relative path inside the repo but outside `private/`; `..` traversal out of
`private/`; symlink inside `private/` pointing outside; wrong extension; missing directory. Accepted: relative and absolute
paths inside `<repo>/private/`. Tests use a scratch sub-directory of the repo's own git-ignored `private/`, removed afterwards.

## Cloud validation after the fix
- failing test in isolation → now passes; `tests/eligibility/test_f1_shortlist.py`: 14 passed
- full `agents/tests`: 503 collected → 500 passed + 3 known cloud-only failures
- ruff: All checks passed; mypy --strict: engine 12 files Success, `f1_shortlist.py` Success
- manual check: `--out /tmp/private/x.md` → `REFUSED … (resolved target is outside it)`, exit 1
Semantics unchanged: read-only, privacy, provenance, ranking, eligibility untouched.

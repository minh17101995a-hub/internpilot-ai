# P3-B re-review Step 1 — Ruff EXE001 diagnosis and fix (2026-10-30)

Owner-run Step 1 on `13742e6` (`p3b_rereview_local_20261030.txt`): RUFF_EXIT=1, MYPY_EXIT=0, PYTEST_EXIT=0. No hosted access.

## Diagnosis
- Rule: **EXE001** "Shebang is present but file is not executable" (flake8-executable), 2 errors:
  - `scripts/p3b_hosted_readonly_review.py:1:1`
  - `scripts/p3b_hosted_readonly_uat.py:1:1`
- Root cause: the Git file mode was lost when the files were copied to the Mac through the session's file-transfer step, which writes files without the executable bit:
  - review script: 100755 at `bfc45e4`, changed to 100644 in `70a612f`;
  - UAT script: 100755 at `8000311`, changed to 100644 in `bfc45e4`. The same loss happened once before (`fdc5119`), and `8000311` restored it.
- The cloud workspace kept the executable bit, so the cloud Ruff run passed. Removing the bit there reproduces EXE001 exactly.
- File contents are unchanged. The md5 values are identical in the cloud and on the Mac: review `8330311716a6e1e05807732d0bafd5b6`, UAT `597486bdd7f3a849fc0e53655c932ccd`.

## Fix (smallest correct change)
- `chmod +x` on the two scripts, which restores Git mode 100755. This is a mode-only change: no content, logic or lint configuration changed, and nothing is suppressed.
- Process note: after future transfers of these scripts, check `git diff --summary` for mode changes before committing.

## Cloud verification after the fix (same file contents)
- Ruff on the Step 1 file set: `All checks passed!` (RUFF_EXIT=0).
- Reproduction with the executable bit removed: 1 × EXE001 (REPRO_EXIT=1). The bit was restored afterwards.
- `mypy --strict src/internpilot/eligibility`: Success, 10 files (MYPY_EXIT=0).
- pytest (review tool + adapter + eligibility): 165 passed (PYTEST_EXIT=0).

## Still required
- macOS re-run of Step 1, which is authoritative.
- The hosted re-review stays on **HOLD** until RUFF_EXIT, MYPY_EXIT and PYTEST_EXIT are all 0 on the Mac.
- Not in scope: other scripts that have a shebang but are not executable (e.g. `p2_hosted_validate.py`). They were outside the Step 1 Ruff file set and are unchanged.

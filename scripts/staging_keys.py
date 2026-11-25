#!/usr/bin/env python3
"""P4.4 G-E: put the staging project's two Supabase API keys into the staging env file, with hidden input
(docs/v2/26, section 11). Offline: no network connection of any kind.

    python scripts/staging_keys.py --repo-root ~/code/internpilot-ai --expect-ref <staging ref>                # asks for both keys
    python scripts/staging_keys.py --repo-root ~/code/internpilot-ai --expect-ref <staging ref> --check-only   # writes nothing

- Only the current formats: STAGING_PUBLISHABLE_KEY must start sb_publishable_ and STAGING_SECRET_KEY sb_secret_. A
  legacy JWT key, a swapped pair or two identical values are refused, and nothing is written.
- Input is hidden and read from a terminal only, so a key never reaches the shell history, a pipe or a log.
- Before writing, the existing configuration must still resolve: database URL, CA certificate, the owner's approval,
  the production denylist, the password filled in.
- Only the two key lines change. The new file is checked before it replaces the old one (every other line and setting
  identical), replaces it atomically with mode 600, and the approval, CA certificate and denylist files are verified
  byte for byte unchanged afterwards.
- No key is printed: only its kind and length.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import os
import secrets
import stat
import sys
import warnings
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot.api_keys import api_key_checks, api_url_check, key_kind, pair_problems
from internpilot.targets import (
    APPROVAL_FILE,
    DENYLIST_FILE,
    StagingTarget,
    TargetRefused,
    checked_repo_root,
    read_env_file,
    resolve_staging,
)

KEYS = ("STAGING_PUBLISHABLE_KEY", "STAGING_SECRET_KEY")
ENV_FILE = Path("private") / "internpilot2" / "staging" / "staging.env"


class Refused(Exception):
    """Nothing was written."""


def _name(line: str) -> str | None:
    s = line.strip()
    return s.split("=", 1)[0].strip() if s and not s.startswith("#") and "=" in s else None


def updated_text(text: str, values: dict[str, str]) -> str:
    """The file with exactly the lines of `values` set: replaced in place (a trailing ' #' comment kept), or appended at
    the end. Every other line, comment and blank line stays as it was. Two live lines for one name are refused."""
    lines = text.splitlines(keepends=True)
    seen = dict.fromkeys(values, 0)
    out = []
    for line in lines:
        name = _name(line)
        if name in values:
            seen[name] += 1
            rest = line.strip().split("=", 1)[1]
            comment = ("  #" + rest.split(" #", 1)[1]) if " #" in rest else ""
            out.append(f"{name}={values[name]}{comment}\n")
        else:
            out.append(line)
    twice = [k for k, n in seen.items() if n > 1]
    if twice:
        raise Refused("the staging env file has more than one line for " + ", ".join(twice) + "; fix it by hand first")
    if out and not out[-1].endswith("\n"):
        out[-1] += "\n"
    out += [f"{k}={values[k]}\n" for k, n in seen.items() if n == 0]
    return "".join(out)


def other_lines(text: str) -> list[str]:
    return [line.rstrip("\n") for line in text.splitlines() if _name(line) not in KEYS]


def sha256_file(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def guarded_files(root: Path, target: StagingTarget) -> dict[str, str | None]:
    """What must not change: the owner's approval, the CA certificate the approval binds, the production denylist."""
    return {"approval": sha256_file(root / APPROVAL_FILE), "CA certificate": sha256_file(Path(str(target.ca_file))),
            "production denylist": sha256_file(root / DENYLIST_FILE)}


def write_keys(env_path: Path, root: Path, ref: str, publishable: str, secret: str, *, replace: bool = False) -> list[str]:
    """Validate, write atomically, verify. Returns the lines to print (never a key). Raises Refused before any write."""
    if env_path.is_symlink() or not env_path.is_file():
        raise Refused("the staging env file must be a regular file, not a link")
    if env_path.stat().st_uid != os.getuid():
        raise Refused("the staging env file belongs to another user")
    problems = pair_problems(publishable, secret)
    if problems:
        raise Refused("; ".join(problems))
    try:
        target = resolve_staging(env_path, root, expect_ref=ref)          # the existing configuration still resolves
    except TargetRefused as e:
        raise Refused(f"the existing staging configuration does not resolve: {e}") from e
    before = guarded_files(root, target)
    old_text = env_path.read_text(encoding="utf-8")
    old_env = read_env_file(env_path)
    present = [k for k in KEYS if old_env.get(k)]
    if present and not replace:
        raise Refused("already set: " + ", ".join(present) + " (answer yes to replace, or pass --replace)")
    new_text = updated_text(old_text, dict(zip(KEYS, (publishable, secret), strict=True)))
    tmp = env_path.with_name(f".{env_path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(new_text)
            f.flush()
            os.fsync(f.fileno())
        new_env = read_env_file(tmp)
        if {k: v for k, v in new_env.items() if k not in KEYS} != {k: v for k, v in old_env.items() if k not in KEYS}:
            raise Refused("the rewritten file would change another setting; nothing was written")
        if (new_env.get(KEYS[0]), new_env.get(KEYS[1])) != (publishable, secret) or other_lines(new_text) != other_lines(old_text):
            raise Refused("the rewritten file did not read back as intended; nothing was written")
        os.replace(tmp, env_path)
    finally:
        if tmp.exists():
            tmp.unlink()
    os.chmod(env_path, 0o600)
    after = resolve_staging(env_path, root, expect_ref=ref, need_api=True)
    out = [f"{KEYS[0]} written: {key_kind(publishable)} key, {len(publishable)} characters",
           f"{KEYS[1]} written: {key_kind(secret)} key, {len(secret)} characters",
           (f"every other line is unchanged ({len(other_lines(new_text))} lines); file mode "
            f"{oct(stat.S_IMODE(env_path.stat().st_mode))}")]
    changed = [k for k, v in guarded_files(root, after).items() if v != before[k]]
    if changed:
        raise Refused("changed unexpectedly: " + ", ".join(changed))      # cannot happen: those files are never opened for writing
    return [*out, "the approval, the CA certificate and the production denylist are byte for byte unchanged"]


def check(env_path: Path, root: Path, ref: str) -> tuple[bool, list[str]]:
    """Offline configuration checks only; nothing is written and nothing is contacted."""
    try:
        target = resolve_staging(env_path, root, expect_ref=ref, need_api=True)
    except TargetRefused as e:
        return False, [f"REFUSED: {e}"]
    rows = [api_url_check(target), *api_key_checks(target),
            ("the staging env file has mode 600", stat.S_IMODE(env_path.stat().st_mode) == 0o600, oct(stat.S_IMODE(env_path.stat().st_mode))),
            ("the two keys are different values", target.publishable_key != target.secret_key, ""),
            ("the database URL, CA certificate, approval and production denylist resolve as approved", True, target.label())]
    lines = [f"[{'PASS' if ok else 'FAIL'}] {n}" + (f" — {d}" if d else "") for n, ok, d in rows]
    lines += [f"  {KEYS[0]}: {key_kind(target.publishable_key or '')}, {len(target.publishable_key or '')} characters",
              f"  {KEYS[1]}: {key_kind(target.secret_key or '')}, {len(target.secret_key or '')} characters"]
    return all(ok for _, ok, _ in rows), lines


def main(argv: list[str] | None = None, *, ask: Callable[[str], str] | None = None, confirm: Callable[[str], str] = input,
         interactive: bool | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo-root", required=True, help="the checkout whose private/ folder holds staging.env")
    ap.add_argument("--expect-ref", required=True, help="the staging project ref, typed for this command")
    ap.add_argument("--check-only", action="store_true", help="offline checks of the current file; write nothing")
    ap.add_argument("--replace", action="store_true", help="replace keys that are already set")
    a = ap.parse_args(argv)
    try:
        root = checked_repo_root(a.repo_root)
    except TargetRefused as e:
        print(f"REFUSED: {e}")
        return 2
    env_path = root / ENV_FILE
    if a.check_only:
        ok, lines = check(env_path, root, a.expect_ref)
        print("\n".join(lines))
        print("offline checks passed; nothing was written" if ok else "offline checks failed; nothing was written")
        return 0 if ok else 1
    tty = sys.stdin.isatty() if interactive is None else interactive
    if not tty:
        print("REFUSED: run this in a terminal; keys are never read from a pipe or a file")
        return 2
    if ask is None:
        warnings.simplefilter("error", getpass.GetPassWarning)           # never fall back to echoed input

        def ask(prompt: str) -> str:
            return getpass.getpass(prompt)
    try:
        replace = a.replace
        present = [k for k in KEYS if read_env_file(env_path).get(k)] if env_path.is_file() else []
        if present and not replace:                                    # asked before any key is typed
            replace = confirm(f"Already set: {', '.join(present)}. Type yes to replace: ").strip().lower() == "yes"
            if not replace:
                raise Refused("the existing keys were kept")
        print(f"Staging project {a.expect_ref[:4]}… only. Paste each key from that project's dashboard; nothing you type is shown.")
        publishable = ask("Publishable key (sb_publishable_...): ").strip()
        secret = ask("Secret key (sb_secret_...): ").strip()
        lines = write_keys(env_path, root, a.expect_ref, publishable, secret, replace=replace)
    except (Refused, TargetRefused, getpass.GetPassWarning, EOFError, KeyboardInterrupt) as e:
        print(f"REFUSED: {e or type(e).__name__}; nothing was written")
        return 2
    print("\n".join(lines))
    ok, more = check(env_path, root, a.expect_ref)
    print("\n".join(more))
    print("done: both keys are in the staging env file; nothing was contacted" if ok else "written, but a check above failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

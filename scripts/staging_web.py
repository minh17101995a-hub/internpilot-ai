#!/usr/bin/env python3
"""P4.4 G-E: start the web app on this Mac against the staging project, for the owner's browser part (docs/v2/25, W1).

    python scripts/staging_web.py --repo-root <repo> --staging-env <file> --expect-ref <ref> \\
        --owner-login <repo>/private/internpilot2/staging/ge_owner_login_<tag>.json [--port 3000] [--check-only]

Run it from an export of the G-E code commit (build/p44-staging-validator/<commit>), after `npm ci` in that export. It
refuses, before starting anything: a tree that is a git checkout rather than an export; any .env* file in the app folder
(Next.js would load it, and the main checkout's holds the live project's settings); a missing or different Next.js
install; a staging target that does not resolve (approval, production denylist, the API URL of exactly this project);
an owner login file outside private/, not mode 600, or not a synthetic example.test user; and API keys that are not
the kind their names say (sb_ formats only), so the secret key can never reach the browser.

The app gets only: the staging API URL, the publishable key, OWNER_USER_ID from the login file, APP_BASE_URL on
127.0.0.1, SUBMISSION_MODE=disabled and NEXT_TELEMETRY_DISABLED=1. It listens on 127.0.0.1 only and is never deployed.
No key or password is printed; the owner reads the synthetic password from the login file.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from internpilot.api_keys import api_key_checks, api_url_check, key_kind
from internpilot.targets import StagingTarget, TargetRefused, checked_repo_root, resolve_staging

WEB = ROOT / "apps" / "web"
PASSED_ON = ("NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "OWNER_USER_ID", "APP_BASE_URL",
             "SUBMISSION_MODE", "NEXT_TELEMETRY_DISABLED")


def tree_checks(tree: Path) -> list[tuple[str, bool, str]]:
    """The code tree itself: an export with the pinned Next.js installed and no env file the app would load."""
    web = tree / "apps" / "web"
    env_files = sorted(p.name for p in web.iterdir() if p.name.startswith(".env")) if web.is_dir() else []
    pinned = json.loads((web / "package.json").read_text(encoding="utf-8"))["dependencies"]["next"] if (web / "package.json").exists() else "?"
    installed = "missing"
    for nm in (web / "node_modules", tree / "node_modules"):
        pkg = nm / "next" / "package.json"
        if pkg.exists():
            installed = json.loads(pkg.read_text(encoding="utf-8")).get("version", "?")
            break
    return [
        ("this tree is an export, not a git checkout (no .git)", not (tree / ".git").exists(), str(tree.name)),
        ("the app folder holds no .env* file for Next.js to load", web.is_dir() and not env_files, ", ".join(env_files) or "none"),
        (f"Next.js {pinned} is installed in this tree (npm ci)", installed == pinned, f"installed: {installed}"),
    ]


def login_checks(login: Path, root: Path) -> tuple[list[tuple[str, bool, str]], str | None]:
    """The synthetic owner written by ge-run: inside private/, mode 600, an example.test user. Only its id is used."""
    private = (root / "private").resolve()
    data: dict[str, Any] = {}
    try:
        data = json.loads(login.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    uid = str(data.get("user_id") or "")
    try:
        uuid.UUID(uid)
        valid = True
    except ValueError:
        valid = False
    checks = [
        ("the owner login file is inside private/ and has mode 600", login.is_file() and private in login.resolve().parents
         and (login.stat().st_mode & 0o777) == 0o600, login.name),
        ("it names a synthetic G-E user (example.test) with a user id", valid and str(data.get("email", "")).endswith("@example.test"), ""),
    ]
    return checks, uid if valid else None


def web_env(target: StagingTarget, owner_id: str, port: int) -> dict[str, str]:
    """Everything the app process gets: nothing inherited apart from PATH and HOME."""
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "en_US.UTF-8",
            "NEXT_PUBLIC_SUPABASE_URL": str(target.api_url), "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": str(target.publishable_key),
            "OWNER_USER_ID": owner_id, "APP_BASE_URL": f"http://127.0.0.1:{port}", "SUBMISSION_MODE": "disabled",
            "NEXT_TELEMETRY_DISABLED": "1"}


def env_checks(env: dict[str, str], target: StagingTarget) -> list[tuple[str, bool, str]]:
    """The secret key stays server-side: it is not among the values the app process gets, and no NEXT_PUBLIC_ value
    (the only kind Next.js puts into the browser bundle) is a secret key."""
    public = {k: v for k, v in env.items() if k.startswith("NEXT_PUBLIC_")}
    return [("the secret key is not among the values the app process gets", bool(target.secret_key)
             and target.secret_key not in env.values(), f"{len(env)} variables"),
            ("no NEXT_PUBLIC_ value is a secret key (only these reach the browser bundle)",
             all(key_kind(v) != "secret" for v in public.values()), ", ".join(sorted(public)))]


def main(argv: list[str] | None = None, tree: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo-root", required=True, help="the checkout whose private/ folder holds the staging files")
    ap.add_argument("--staging-env", required=True)
    ap.add_argument("--expect-ref", required=True)
    ap.add_argument("--owner-login", required=True, help="the ge_owner_login_<tag>.json file that ge-run wrote")
    ap.add_argument("--port", type=int, default=3000)
    ap.add_argument("--check-only", action="store_true", help="run every check and print the command, start nothing")
    a = ap.parse_args(argv)
    try:
        root = checked_repo_root(a.repo_root)
        target = resolve_staging(a.staging_env, root, expect_ref=a.expect_ref, need_api=True)
    except TargetRefused as e:
        print(f"REFUSED: {e}")
        return 2
    checks = tree_checks(tree) + [api_url_check(target), *api_key_checks(target)]
    more, owner_id = login_checks(Path(a.owner_login).expanduser(), root)
    checks += more
    checks.append(("the port is a user port", 1024 < a.port < 65536, str(a.port)))
    checks += env_checks(web_env(target, owner_id or "", a.port), target)
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not all(ok for _, ok, _ in checks) or owner_id is None:
        print("REFUSED: a check above failed; nothing was started")
        return 2
    env = web_env(target, owner_id, a.port)
    nxt = next(p for p in (tree / "apps" / "web" / "node_modules" / ".bin" / "next", tree / "node_modules" / ".bin" / "next") if p.exists())
    cmd = [str(nxt), "dev", "--hostname", "127.0.0.1", "--port", str(a.port)]
    print("the app gets only: " + ", ".join(PASSED_ON) + " (values not shown)")
    print(f"open http://127.0.0.1:{a.port}/login and sign in with the email and password in {Path(a.owner_login).name}")
    if a.check_only:
        print("check only: nothing was started")
        return 0
    return subprocess.run(cmd, cwd=tree / "apps" / "web", env=env, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())

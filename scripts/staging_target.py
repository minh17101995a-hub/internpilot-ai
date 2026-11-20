#!/usr/bin/env python3
"""Owner commands for the P4.4 staging target (docs/v2/11 and 12). Nothing here connects to a database.

    python3 scripts/staging_target.py init-denylist
        Create private/internpilot2/targets/production_targets.json from the production env files (agents/.env,
        apps/web/.env.local): the live project's ref and hosts, never its credentials. Never overwrites the file.
    python3 scripts/staging_target.py check --staging-env private/internpilot2/staging/staging.env [--need-api]
        Check the staging configuration and whether it is approved. Prints a redacted summary only.
    python3 scripts/staging_target.py approve --staging-env <file> --confirm-ref <project ref> [--replace]
        OWNER ONLY: approve exactly this disposable project as the staging target. The approval records the project's
        identity; every staging command refuses to run if the configuration later points anywhere else.

Every subcommand takes --repo-root <checkout> when the tools run from an exported copy of the branch: private files
(denylist, staging settings, approval) are then read from and written to that checkout's git-ignored private/ folder.
"""

from __future__ import annotations

import argparse
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from psycopg.conninfo import conninfo_to_dict

from internpilot.targets import (
    APPROVAL_FILE,
    TargetRefused,
    check_approval,
    checked_repo_root,
    load_staging,
    password_state,
    production_denylist,
    write_approval,
    write_denylist_from_env,
)


def short(ref: str) -> str:
    return ref[:4] + "…"


def summary(target, root: Path) -> list[str]:
    """Redacted description of the staging configuration: no password, no key, project ref shortened."""
    ident = target.identity
    sslmode = str(conninfo_to_dict(target.dsn).get("sslmode") or "")
    api_host = (urllib.parse.urlsplit(target.api_url).hostname or "") if target.api_url else ""
    rel = target.env_file.relative_to(root) if target.env_file.is_relative_to(root) else target.env_file
    ca = target.ca_file
    ca_rel = (ca.relative_to(root) if ca and ca.is_relative_to(root) else ca) or "(not set)"
    return [
        f"  staging env file:   {rel}",
        f"  project ref:        {short(target.project_ref)}",
        f"  database endpoint:  {ident.label()}",
        f"  connection type:    {'Supabase session pooler' if ident.pooler else 'direct connection'}, sslmode={sslmode}",
        f"  CA certificate:     {ca_rel} ({target.ca_state}"
        + (f", sha256 {target.ca_sha256[:16]}…, {target.ca_certs} certificate(s)" if target.ca_sha256 else "") + ")",
        f"  database password:  {password_state(target.dsn)} (never shown)",
        f"  API host:           {api_host.replace(target.project_ref, short(target.project_ref)) if api_host else '(not set)'}",
        f"  API keys present:   publishable={'yes' if target.publishable_key else 'no'}, secret={'yes' if target.secret_key else 'no'}",
        "  production names, files and identifiers in the staging configuration: none (checked)",
    ]


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo-root", help="the InternPilot checkout whose private/ folder holds the staging files")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-denylist", parents=[common])
    c = sub.add_parser("check", parents=[common])
    c.add_argument("--staging-env", required=True)
    c.add_argument("--need-api", action="store_true")
    a = sub.add_parser("approve", parents=[common])
    a.add_argument("--staging-env", required=True)
    a.add_argument("--confirm-ref", required=True, help="type the staging project ref again; it must match the file")
    a.add_argument("--replace", action="store_true", help="replace an approval for a different project")
    args = ap.parse_args(argv)
    try:
        if args.repo_root:
            root = checked_repo_root(args.repo_root)
        if args.cmd == "init-denylist":
            path, n = write_denylist_from_env(root)
            dl = production_denylist(root)
            print(f"created {path.relative_to(root)} with {n} production project ref(s) and {len(dl.hosts)} host(s) "
                  "(values not shown)")
            return 0
        if args.cmd == "check":
            dl = production_denylist(root)
            print(f"production denylist: {len(dl.refs)} ref(s), {len(dl.hosts)} host(s), "
                  f"{len(dl.identities)} production connection identit{'y' if len(dl.identities) == 1 else 'ies'} "
                  f"from {', '.join(dl.sources)}")
            target = load_staging(args.staging_env, root, need_api=args.need_api)
            print(f"staging configuration OK: {target.label()}")
            for line in summary(target, root):
                print(line)
            ready = True
            try:
                check_approval(target, root)
                print(f"approved: yes ({APPROVAL_FILE})")
            except TargetRefused as e:
                print(f"approved: NO: {e}")
                ready = False
            if target.ca_state != "ok":
                print("ready to connect: NO (the owner saves the staging project's CA certificate at STAGING_SSLROOTCERT)")
                ready = False
            if password_state(target.dsn) != "set":
                print("ready to connect: NO (the owner fills in the database password in the staging env file)")
                ready = False
            return 0 if ready else 3
        if args.cmd == "approve":
            target = load_staging(args.staging_env, root, need_api=False)
            path = write_approval(target, root, confirm_ref=args.confirm_ref, replace=args.replace)
            print(f"approved {target.label()}; recorded in {path.relative_to(root)}")
            return 0
    except TargetRefused as e:
        print(f"REFUSED: {e}")
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())

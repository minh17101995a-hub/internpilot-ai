#!/usr/bin/env python3
"""Owner commands for the P4.4 staging target (docs/v2/11_P44_GATE_A_REPORT.md). Nothing here connects to a database.

    python3 scripts/staging_target.py init-denylist
        Create private/internpilot2/targets/production_targets.json from the production env files (agents/.env,
        apps/web/.env.local): the live project's ref and hosts, never its credentials. Never overwrites the file.
    python3 scripts/staging_target.py check --staging-env private/internpilot2/staging/staging.env [--need-api]
        Check the staging configuration and whether it is approved. Prints a redacted description only.
    python3 scripts/staging_target.py approve --staging-env <file> --confirm-ref <project ref> [--replace]
        OWNER ONLY: approve exactly this disposable project as the staging target. The approval records the project's
        identity; every staging write refuses to run if the configuration later points anywhere else.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot.targets import (
    APPROVAL_FILE,
    TargetRefused,
    check_approval,
    load_staging,
    production_denylist,
    write_approval,
    write_denylist_from_env,
)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-denylist")
    c = sub.add_parser("check")
    c.add_argument("--staging-env", required=True)
    c.add_argument("--need-api", action="store_true")
    a = sub.add_parser("approve")
    a.add_argument("--staging-env", required=True)
    a.add_argument("--confirm-ref", required=True, help="type the staging project ref again; it must match the file")
    a.add_argument("--replace", action="store_true", help="replace an approval for a different project")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "init-denylist":
            path, n = write_denylist_from_env(root)
            print(f"created {path.relative_to(root)} with {n} production project ref(s) (values not shown)")
            return 0
        if args.cmd == "check":
            dl = production_denylist(root)
            print(f"production denylist: {len(dl.refs)} ref(s), {len(dl.hosts)} host(s) from {', '.join(dl.sources)}")
            target = load_staging(args.staging_env, root, need_api=args.need_api)
            print(f"staging configuration OK: {target.label()}")
            try:
                check_approval(target, root)
                print(f"approved: yes ({APPROVAL_FILE})")
            except TargetRefused as e:
                print(f"approved: NO: {e}")
                return 3
            return 0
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


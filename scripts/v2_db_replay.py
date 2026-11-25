#!/usr/bin/env python3
"""Replay an InternPilot 2.0 daily-run state folder into a database that has proposal 007 (P4.4).

    python3 scripts/v2_db_replay.py --state-dir <folder with state.json> --local-dsn "host=127.0.0.1 port=... dbname=..."
    python3 scripts/v2_db_replay.py --state-dir <synthetic folder> --staging-env private/internpilot2/staging/staging.env --expect-ref <ref>

Every state change goes through pipeline_transition(), so the database re-checks it. Re-running writes nothing new.
Targets (internpilot.targets): a database on this machine, or the owner-approved disposable staging project carrying
its marker. The live database is never a target. A state folder inside private/ holds real data and is refused for
staging: staging receives synthetic data only (the --demo inputs). Output is counts only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

import psycopg

from internpilot.pipeline.db_sync import sync_store
from internpilot.pipeline.run import Store
from internpilot.targets import (
    TargetRefused,
    checked_repo_root,
    resolve_local,
    resolve_staging,
    verify_write_target,
)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--local-dsn")
    ap.add_argument("--staging-env")
    ap.add_argument("--expect-ref", help="the approved staging project ref (required with --staging-env)")
    ap.add_argument("--repo-root", help="the checkout whose private/ folder holds the staging files")
    a = ap.parse_args(argv)
    state = Path(a.state_dir).expanduser().resolve()
    if not (state / "state.json").is_file():
        print("REFUSED: the state folder has no state.json")
        return 2
    try:
        if a.repo_root:
            root = checked_repo_root(a.repo_root)
        if bool(a.local_dsn) == bool(a.staging_env):
            raise TargetRefused("give exactly one target: --local-dsn (this machine) or --staging-env (approved staging)")
        if a.staging_env:
            private = (root / "private").resolve()
            if state == private or private in state.parents:
                raise TargetRefused("a state folder inside private/ holds real data; staging receives synthetic data only")
            target = resolve_staging(a.staging_env, root, expect_ref=a.expect_ref)
        else:
            target = resolve_local(a.local_dsn)
        store = Store.load(state / "state.json")
        with psycopg.connect(target.dsn, autocommit=False, application_name="internpilot-v2-replay", connect_timeout=15) as conn:
            verify_write_target(conn, target)
            report = sync_store(conn, store, target=target)
            conn.commit()
    except TargetRefused as e:
        print(f"REFUSED: {e}")
        return 2
    print(f"replayed into {target.label()}: " + json.dumps(report.__dict__))
    return 0


if __name__ == "__main__":
    sys.exit(main())

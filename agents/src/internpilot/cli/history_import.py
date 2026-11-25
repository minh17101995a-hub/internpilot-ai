"""InternPilot 2.0: check and plan the import of earlier application work (Groups A, B, C and the submitted baseline).

    python3 scripts/v2_history_import.py --manifest private/internpilot2/history_manifest.json            # check only
    python3 scripts/v2_history_import.py --manifest ... --plan-out private/internpilot2/history_import_plan.json
    python3 scripts/v2_history_import.py --manifest ... --apply-local --dsn "host=127.0.0.1 port=... dbname=..."

Reads the private manifest, verifies every listed file against its recorded hash, compares the counts with the expected
baseline and reports files that are missing. It never creates, repairs or rewrites a file, never infers a submission
from a CV, and never writes a submission to a database. `--apply-local` accepts a local database only; a hosted import
follows the owner-authorised runbook (docs/v2/06_OPERATIONS.md). Output is counts and record ids: no employer, role or
personal detail is printed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from internpilot.history.manifest import (
    HistoryError,
    apply_plan,
    import_plan,
    load_manifest,
    verify_files,
)
from internpilot.privacy import PrivatePathError, private_path
from internpilot.targets import TargetRefused, assert_local_connection, resolve_local

REPO = Path(__file__).resolve().parents[4]


def is_local_dsn(dsn: str) -> bool:
    """True only when libpq would connect to this machine (host, hostaddr, PGHOST and multi-host forms considered).
    The open connection is checked again before any write (`assert_local_connection`)."""
    try:
        return resolve_local(dsn).identity.kind == "local"
    except TargetRefused:
        return False


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    repo = root or REPO
    private_dir = repo / "private"
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--root", default=None, help="folder the manifest's file paths are relative to (default: private/)")
    ap.add_argument("--plan-out")
    ap.add_argument("--apply-local", action="store_true")
    ap.add_argument("--dsn")
    a = ap.parse_args(argv)
    try:
        manifest_path = private_path(a.manifest, private_dir, must_exist=True)
        files_root = private_path(a.root or private_dir, private_dir, must_exist=True)
        plan_out = private_path(a.plan_out, private_dir) if a.plan_out else None
        manifest = load_manifest(manifest_path)
    except (PrivatePathError, HistoryError) as e:
        print(str(e))
        return 2
    problems = verify_files(manifest, files_root)
    baseline = manifest.baseline_problems()
    print(f"history manifest {manifest.manifest_version}: {len(manifest.records)} records, sha256 {manifest.sha256()[:16]}…")
    print("by status: " + ", ".join(f"{k}={v}" for k, v in manifest.counts().items()))
    print("by group:  " + ", ".join(f"{k}={v}" for k, v in manifest.group_counts().items()))
    print("baseline:  " + ("matches the expected counts" if not baseline else "; ".join(baseline)))
    files = sum(len(r.files) for r in manifest.records)
    print(f"files:     {files - len(problems)} of {files} present with the recorded hash")
    for p in problems:
        print(f"  {p.problem}: record {p.record_id}")
    for m in manifest.missing_files:
        print(f"  not available (nothing was synthesised): {m.name}")
    plan = import_plan(manifest)
    print(f"plan:      {plan['counts']['rows']} rows for prior_opportunities; submission_state is 'unknown' on every row; "
          f"{len(plan['owner_reported_submitted'])} owner-reported submissions await the owner's dated confirmation in the app")
    if plan_out:
        plan_out.parent.mkdir(parents=True, exist_ok=True)
        plan_out.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"plan written to private/{plan_out.relative_to(private_dir.resolve())} (private, not for commit)")
    if a.apply_local:
        if not a.dsn or not is_local_dsn(a.dsn):
            print("REFUSED: --apply-local needs a local database (host 127.0.0.1 or localhost). A hosted import is an owner-run step.")
            return 2
        if problems:
            print("REFUSED: fix or explain the file problems above before importing")
            return 2
        import psycopg

        with psycopg.connect(a.dsn) as conn:
            try:
                assert_local_connection(conn)      # the server's own answer, not only the connection string
            except TargetRefused as e:
                print(f"REFUSED: {e}")
                return 2
            owner = conn.execute("select owner_id from public.app_owner limit 1").fetchone()
            if owner is None:
                print("REFUSED: app_owner is empty")
                return 2
            print("applied:   " + json.dumps(apply_plan(conn, owner[0], plan)))
    return 1 if (problems or baseline) else 0

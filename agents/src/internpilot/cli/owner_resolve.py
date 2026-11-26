"""Record one owner decision on an opportunity in the private owner-resolutions file (report 55, finding 5).

    python -m internpilot.cli.owner_resolve --state private/internpilot2/c2_run/<stamp>/state.json \\
        --resolutions private/internpilot2/owner_resolutions.json --key <job key> --kind resolve \\
        --checks R-DEGREE --basis employer_confirmation --reason "<why, in your words>" --decided-on 2026-11-27 --write

Run from a frozen export, add --root <repository folder> so that paths are checked against that repository's private/.

It checks the decision against the latest evaluation in the state file, prints the entry, and appends it only with
--write (an atomic replace that keeps the chain). It never changes the state file, the profile or the registry; the
next daily run reads the decision and routes the posting.

Kinds:
- resolve: a held role (NEEDS_CONFIRMATION or ARCHIVED). Every blocking check of its latest evaluation must be named,
  and each must be resolvable with the basis given. A hard failure or a mandatory skill gap can never be resolved.
- reject: a role you do not want; it moves to REJECTED_BY_OWNER on the next run.
- redraft_cv: a CV waiting for your review; the next run makes a new version only if its content would change.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from internpilot.pipeline.resolutions import (
    NEVER_RESOLVABLE,
    RESOLVABLE,
    ResolutionError,
    ResolutionSet,
)
from internpilot.pipeline.run import Opportunity, Store
from internpilot.pipeline.state import TRANSITIONS, State
from internpilot.privacy import PrivatePathError, private_path

REPO = Path(__file__).resolve().parents[4]
HELD = ("NEEDS_CONFIRMATION", "ARCHIVED")
REVIEW = ("READY_FOR_OWNER_REVIEW", "OWNER_REVIEWED")


def problems(opp: Opportunity, kind: str, checks: tuple[str, ...]) -> list[str]:
    """Why this decision cannot be recorded against the latest evaluation (empty when it can)."""
    out: list[str] = []
    if kind == "resolve":
        if opp.state == "INELIGIBLE" or opp.hard_conflict:
            return ["a hard eligibility failure can never be resolved"]
        if opp.state not in HELD:
            return [f"a resolve decision is for a held role ({' or '.join(HELD)}); this role is {opp.state}"]
        if not opp.blocking_checks:
            return [("the latest evaluation records no blocking check ids (it predates this version, or nothing blocks); "
                     "run the daily run with this version first")]
        never = [c for c in opp.blocking_checks if c not in RESOLVABLE]
        if never:
            out.append(f"{', '.join(never)} cannot be resolved by the owner (never: {', '.join(NEVER_RESOLVABLE)}); the role stays held")
        unnamed = [c for c in opp.blocking_checks if c in RESOLVABLE and c not in checks]
        if unnamed:
            out.append(f"every blocking check must be named; not named: {', '.join(unnamed)}")
        extra = [c for c in checks if c not in opp.blocking_checks]
        if extra:
            out.append(f"not a blocking check of the latest evaluation: {', '.join(extra)}")
    elif kind == "reject":
        if State.REJECTED_BY_OWNER not in TRANSITIONS[State(opp.state)]:
            out.append(f"a role in {opp.state} cannot be rejected")
    elif kind == "redraft_cv":
        if opp.state not in REVIEW or not opp.resume_versions:
            out.append(f"a redraft is for a CV waiting for your review ({' or '.join(REVIEW)}); this role is {opp.state}")
    return out


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    repo = root or REPO
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", help="the repository folder whose private/ holds the files (default: this checkout); "
                                   "needed when the tool runs from a frozen export")
    ap.add_argument("--state", required=True, help="the latest run's state.json, inside private/")
    ap.add_argument("--resolutions", required=True, help="the owner-resolutions file, inside private/ (created if missing)")
    ap.add_argument("--key", required=True, help="the job key, as the review queue shows it")
    ap.add_argument("--kind", required=True, choices=("resolve", "reject", "redraft_cv"))
    ap.add_argument("--checks", default="", help="resolve: the blocking check ids, comma-separated")
    ap.add_argument("--basis", choices=("employer_confirmation", "owner_fact", "owner_accepts_gap"))
    ap.add_argument("--reason", required=True, help="why, in your own words")
    ap.add_argument("--owner", default="owner")
    ap.add_argument("--decided-on", required=True, help="YYYY-MM-DD")
    ap.add_argument("--write", action="store_true", help="append the entry (otherwise it is only shown)")
    a = ap.parse_args(argv)
    if a.root:
        repo = Path(a.root).resolve()
    try:
        state_path = private_path(a.state, repo / "private", must_exist=True)
        res_path = private_path(a.resolutions, repo / "private")
        store = Store.load(state_path)
        current = ResolutionSet.load(res_path) if res_path.exists() else ResolutionSet()
        opp = store.opportunities.get(a.key)
        if opp is None:
            raise ResolutionError("the key is not in the latest state")
        latest = opp.snapshots[-1].get("description_sha256") if opp.snapshots else None
        if not opp.jd_sha256 or latest != opp.jd_sha256:
            raise ResolutionError("the posting changed after its last evaluation; run the daily run again first")
        checks = tuple(dict.fromkeys(x.strip() for x in a.checks.split(",") if x.strip()))
        found = problems(opp, a.kind, checks)
        if found:
            raise ResolutionError("; ".join(found))
        updated, entry = current.appended(kind=a.kind, posting_key=a.key, snapshot_sha256=opp.jd_sha256,
                                          check_ids=checks, basis=a.basis, reason=a.reason, owner=a.owner,
                                          decided_on=a.decided_on)
    except (PrivatePathError, ResolutionError, ValueError) as e:
        msg = str(e)
        print(msg if msg.startswith("REFUSED") else f"REFUSED: {msg}")
        return 2
    print(json.dumps({"entry": entry.model_dump(mode="json"), "file_version": updated.file_version,
                      "written": bool(a.write)}, indent=1, ensure_ascii=False))
    if a.write:
        updated.save(res_path)
    else:
        print("not written: pass --write to append this entry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

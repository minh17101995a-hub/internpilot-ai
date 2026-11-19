#!/usr/bin/env python3
"""P3-C evidence readiness plan — LOCAL ONLY (synthetic / fixture JSON). No database, no network, no model, no writes.

Usage:
  python3 scripts/p3c_evidence_plan.py [fixture.json] [--summary]   # plan for the fixture profile (+ its jobs, evaluated in memory)
  python3 scripts/p3c_evidence_plan.py --guidance                    # the web checklist guidance contract (C3) as JSON
The fixture format is the one used by scripts/p3b_dry_evaluate.py.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot.eligibility import DEFAULT_WEIGHTS, evaluate
from internpilot.eligibility.evidence_plan import evidence_guidance, evidence_plan

DEFAULT = ROOT / "agents" / "src" / "internpilot" / "data" / "eligibility_fixtures" / "sample.json"


def _loader():  # reuse the dry-evaluate fixture loader (single fixture format)
    spec = importlib.util.spec_from_file_location("p3b_dry_evaluate", ROOT / "scripts" / "p3b_dry_evaluate.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)  # type: ignore[union-attr]
    return m.load


def summary(plan: dict) -> str:
    lines = [f"P3-C evidence plan (local) — {plan['library_version']} — profile v{plan['profile_version']}", plan["disclaimer"], ""]
    for g in plan["gates"]:
        lines.append(f"{g['gate']} {g['name']}: candidate side {g['candidate_side']}")
        for c in g["candidate_conditions"]:
            lines.append(f"   [{'x' if c['met'] else ' '}] {c['condition']} — {c['state']}")
        for j in g["job_side_conditions"]:
            lines.append(f"   (job-side, unknown until checked) {j['condition']}")
    lines.append("\nRanked owner actions (necessary, not sufficient):")
    for a in plan["actions"]:
        lines.append(f" {a['rank']}. {a['title']} [{a['gate']}; now {a['current_state']}] — {a['effect']}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if "--guidance" in argv:
        print(json.dumps(evidence_guidance(), indent=2, ensure_ascii=False, sort_keys=True))
        return 0
    args = [a for a in argv if not a.startswith("--")]
    now, profile, facts, history, jobs = _loader()(Path(args[0]) if args else DEFAULT)
    evs = [evaluate(j, profile, facts, history, DEFAULT_WEIGHTS, now) for j in jobs]
    plan = evidence_plan(profile, evs)
    print(summary(plan) if "--summary" in argv else json.dumps(plan, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

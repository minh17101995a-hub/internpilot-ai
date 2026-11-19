#!/usr/bin/env python3
"""P3-B dry evaluation — LOCAL ONLY. Evaluates jobs from a JSON fixture file against a fixture profile and prints the
job_evaluation contract output. No database, no network, no model: this script imports nothing that can connect.

Usage:  python3 scripts/p3b_dry_evaluate.py [fixture.json] [--summary]
Default fixture: agents/src/internpilot/data/eligibility_fixtures/sample.json
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot.eligibility import (
    DEFAULT_WEIGHTS,
    Fact,
    Job,
    PriorHistoryFlag,
    ProfileSnapshot,
    evaluate,
)
from internpilot.eligibility.checklist import checklist_from_stored
from internpilot.eligibility.evaluate import to_json


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def load(path: Path) -> tuple[datetime, ProfileSnapshot, list[Fact], list[PriorHistoryFlag], list[Job]]:
    raw = json.loads(path.read_text())
    p = raw["profile"]
    profile = ProfileSnapshot(
        p["profile_id"], p["profile_version"], p.get("work_auth_status", "unknown"), p.get("school_eligibility_status", "unknown"),
        _d(p.get("availability_start")), _d(p.get("availability_end")),
        checklist_from_stored(p.get("checklist", {}), keep_notes=True),
        tuple(p.get("tracks", [])), tuple(p.get("excluded_tracks", [])), tuple(p.get("preferred_companies", [])), tuple(p.get("excluded_companies", [])),
        p.get("target_start"), p.get("target_duration_months"), dict(p.get("reported_context", {})),
    )
    facts = [Fact(f["id"], f["category"], f["claim"], f.get("trust", "unverified"), bool(f.get("verified_by_owner")), f.get("review_state", "pending"), f.get("corroboration", "none"), bool(f.get("quantified"))) for f in raw.get("facts", [])]
    history = [PriorHistoryFlag(h["source_ref"], h["match_level"], h["submission_state"], h["research_stage"]) for h in raw.get("history", [])]
    jobs = [Job(j["id"], j["employer"], j["title"], j.get("status", "unverified"), j.get("internship_type", "unknown"), j.get("location"), j.get("location_signal", "unknown"),
                j.get("description_text"), _dt(j.get("last_seen_at")), _dt(j.get("last_verified_at")), _d(j.get("posting_start")), _d(j.get("posting_end")), j.get("posting_duration_months")) for j in raw["jobs"]]
    return datetime.fromisoformat(raw["now"]), profile, facts, history, jobs


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    summary = "--summary" in argv
    path = Path(args[0]) if args else ROOT / "agents" / "src" / "internpilot" / "data" / "eligibility_fixtures" / "sample.json"
    now, profile, facts, history, jobs = load(path)
    for job in jobs:
        ev = evaluate(job, profile, facts, history, DEFAULT_WEIGHTS, now)
        if summary:
            gates = " ".join(f"{g['gate']}={g['result'][0]}" for g in ev["eligibility_reasons"])
            print(f"{job.id:10} {ev['eligibility']:12} avail={ev['posting_available']:9} excluded={ev['owner_excluded']!s:5} score={ev['score']!s:6} conf={ev['evidence_confidence']:6} {gates}")
            print(f"           → {ev['recommendation'][:150]}")
        else:
            print(to_json(ev))
    print(f"# {len(jobs)} evaluation(s); local fixtures only; no writes, no model calls", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

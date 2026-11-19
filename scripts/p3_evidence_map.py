#!/usr/bin/env python3
"""Source-to-field evidence map for the staged candidate import (offline; reads the staged plan, writes a private CSV).

    python3 -I scripts/p3_evidence_map.py --staged private/candidate_package_2026-10/staged

For every staged evidence fact: target field, evidence class, current trust, what is required before the owner may
verify it, and which owner-checklist item covers it. Prints counts only (no claim text) to stdout.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

NUMERIC = re.compile(r"\d")


def requirement(f: dict) -> tuple[str, str, str]:
    """-> (confirmation_required, rationale, checklist_item)"""
    cat = f["category"]
    trust = f.get("trust_override") or f["trust"]
    if cat == "education":
        return ("document_required", "enrolment letter / transcript (T1); CV mention is not enough for degree and dates", "E8")
    if cat == "experience":
        return ("owner_confirmation_against_master_cv", "titles, employers and month ranges checked against the uploaded master CV (T1); resolve employer spelling", "E9")
    if cat == "achievement":
        if NUMERIC.search(f["claim"]):
            return ("owner_confirmation_plus_stronger_source_recommended", "quantified metric from the CV; owner confirms exact figure, period and scope; employer letter/dashboard export recommended before use in an exported CV", "E9")
        return ("owner_confirmation_against_master_cv", "non-numeric award/ranking; confirm against master CV", "E9")
    if cat == "project":
        return ("owner_confirmation_against_master_cv", "professional project from the CV; results are CV claims", "E9")
    if cat == "skill":
        ctx = f.get("context", "")
        if ctx == "PROFESSIONAL" and trust == "cv_reported":
            return ("owner_confirmation_against_master_cv", "professional skill asserted from CV roles; confirm scope (tool proficiency 'level not measured' stays as caveat)", "E9")
        if ctx in ("ACADEMIC", "LEARNING", "ACADEMIC_EXPOSURE"):
            return ("owner_confirmation_per_item_with_scope", "academic/learning skill; owner states what was completed independently vs course exercise; never 'production' without evidence", "E10")
        return ("leave_unverified", "no reliable evidence in the package; stays unverified until a source exists", "E10")
    return ("owner_confirmation", "", "E9")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--staged", required=True)
    a = ap.parse_args()
    staged = Path(a.staged)
    plan = json.loads((staged / "staged_import_plan.json").read_text())
    rows = []
    for i, f in enumerate(plan["evidence_facts"], 1):
        req, why, item = requirement(f)
        rows.append({
            "fact_no": i, "category": f["category"], "target": "evidence_facts.claim",
            "source_file": {"experience": "data/employment_history.csv", "achievement": "data/achievements.csv", "skill": "data/skills_inventory.csv",
                            "project": "data/projects_registry.json", "education": "data/candidate_profile.json#education"}[f["category"]],
            "evidence_class": f["source_ref"].split(":")[0], "trust_on_import": f.get("trust_override") or f["trust"],
            "package_status": f["package_status"], "verified_on_import": "false",
            "confirmation_required": req, "rationale": why, "checklist_item": item,
            "claim": f["claim"][:160],
        })
    # profile-level fields
    prof = plan["candidate_profiles"][0]
    profile_rows = [
        ("candidate_profiles.work_auth_status", "unknown", "owner attestation via Profile → Eligibility (set_profile_eligibility, attestation text required)", "E1–E3"),
        ("candidate_profiles.school_eligibility_status", "unknown", "university confirmation (T1) or attestation", "E4"),
        ("candidate_profiles.availability_start/end", "null", "owner attestation with timetable", "E5"),
        ("career_brief.targeting", "owner_reported", "owner approves track order, allow/block lists, caps, paid minimum", "E7, E11"),
        ("career_brief.education", "cv_reported", "same as education facts", "E8"),
        ("career_brief.work_auth.citizenship", "unknown", "owner attestation", "E1"),
    ]
    with (staged / "evidence_map.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    with (staged / "evidence_map_profile.csv").open("w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["target", "value_on_import", "to_change_it", "checklist_item"]); w.writerows(profile_rows)
    print(f"evidence map: {len(rows)} facts → {staged / 'evidence_map.csv'}")
    print("by confirmation_required:", dict(Counter(r["confirmation_required"] for r in rows)))
    print("by category × requirement:", dict(Counter((r["category"], r["confirmation_required"]) for r in rows)))
    print(f"profile fields: {len(profile_rows)} → evidence_map_profile.csv; work_auth={prof['work_auth_status']} school={prof['school_eligibility_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

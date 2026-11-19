"""P3-C (C1) evidence readiness plan — deterministic, read-only, model-free.

Given the profile snapshot (and optionally evaluations of specific jobs), lists for gates G1–G4 which CANDIDATE-side
conditions are met and which are missing, keeps JOB-side conditions separate (they stay unknown until a posting states
them or the owner checks them per job), and ranks owner actions by how many open candidate-side conditions they
address. It never promises a pass: every action is "necessary, not sufficient", and the gate rules are the P3-B rules
(`gates.py`) — a test checks the plan against `run_gates` so the two cannot drift.

Privacy: no notes, source text, rule wording or claim text — only states, evidence types and presence flags.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import dataclass
from typing import Any

from internpilot.eligibility.checklist import MAX_RULE_WEEKS
from internpilot.eligibility.evaluate import LIBRARY_VERSION
from internpilot.eligibility.gates import _anticipated
from internpilot.eligibility.posting import parse_graduation
from internpilot.eligibility.tiers import item_state, item_tier
from internpilot.eligibility.types import ChecklistItem, ProfileSnapshot

PLAN_CONTRACT = "evidence_plan-1.0"
DISCLAIMER = ("Completing checklist items never guarantees eligibility. Each action is necessary, not sufficient: gates also depend on what "
              "each posting states and on job-specific checks. Owner attestation is recorded as owner-attested and never as confirmed; a "
              "reference alone confirms nothing until you confirm the item; nothing is verified or interpreted automatically.")
GATE_NAMES = {"G1": "Work authorisation", "G2": "School internship eligibility", "G3": "Enrolment / graduation timing", "G4": "Availability window"}
JOB_SIDE: dict[str, list[str]] = {
    "G1": ["any posting statement on citizenship, residency, right to work or sponsorship needs a job-specific owner check (planned for P3-D)"],
    "G2": ["the posting must state its internship duration, and that duration must lie inside the recorded academic rule"],
    "G3": ["the posting must state its internship end month, before your graduation month", "a posting's graduation-cohort condition is checked separately (G9) and is never an end date"],
    "G4": ["the posting must state its internship window, inside your availability dates"],
}


@dataclass(frozen=True)
class Condition:
    gate: str
    key: str  # stable id of the owner action that satisfies it
    text: str
    met: bool
    state: str


def _hard(status: str) -> str:
    return "owner_attested" if status == "owner_confirmed" else "missing"


def _rule_state(e4: ChecklistItem) -> str:
    rule = e4.allowed_min_weeks is not None or e4.allowed_max_weeks is not None
    if not rule:
        return "missing"
    return "confirmed" if item_tier(e4) == "confirmed" else ("owner_attested" if item_tier(e4) == "owner_attested" else "documented")


def candidate_conditions(p: ProfileSnapshot) -> list[Condition]:
    """The candidate-side conditions of G1–G4 exactly as `gates.py` applies them."""
    e = {i: p.item(i) for i in ("E1", "E2", "E3", "E4", "E5", "E8")}
    grad = parse_graduation(e["E8"].note, e["E8"].expected_graduation)
    rule_ok = item_tier(e["E4"]) == "confirmed" and (e["E4"].allowed_min_weeks is not None or e["E4"].allowed_max_weeks is not None)
    return [
        Condition("G1", "work_auth_status", "work-authorisation hard status set to owner_confirmed with attestation", p.work_auth_status == "owner_confirmed", _hard(p.work_auth_status)),
        Condition("G1", "E1", "E1 residency basis confirmed with a referenced document or official source", item_tier(e["E1"]) == "confirmed", item_state(e["E1"])),
        Condition("G1", "E2", "E2 pass validity / permission confirmed with a referenced document or official source", item_tier(e["E2"]) == "confirmed", item_state(e["E2"])),
        Condition("G2", "school_eligibility_status", "school-eligibility hard status set to owner_confirmed with attestation", p.school_eligibility_status == "owner_confirmed", _hard(p.school_eligibility_status)),
        Condition("G2", "E3", "E3 full-time internship permission confirmed with a referenced document or official source", item_tier(e["E3"]) == "confirmed", item_state(e["E3"])),
        Condition("G2", "E4", "E4 university approval / registration confirmed with a referenced document or official source", item_tier(e["E4"]) == "confirmed", item_state(e["E4"])),
        Condition("G2", "E4_rule", f"E4 academic duration rule (min/max weeks, ≤ {MAX_RULE_WEEKS:g}) recorded on the confirmed E4 item", rule_ok, _rule_state(e["E4"])),
        Condition("G3", "E8", "E8 enrolment recorded as owner_confirmed (attestation suffices for your own enrolment)", item_tier(e["E8"]) != "unknown", item_state(e["E8"])),
        Condition("G3", "E8_month", "expected graduation month recorded (structured YYYY-MM, or 'Month YYYY' in E8)", grad is not None, "owner_reported" if grad else "missing"),
        Condition("G4", "availability", "availability start and end dates set", p.availability_start is not None and p.availability_end is not None,
                  "owner_reported" if p.availability_start and p.availability_end else "missing"),
    ]


ACTIONS: dict[str, dict[str, str]] = {
    "E1": {"title": "Record E1 — residency / pass basis (type only, no document numbers)", "counts": "owner_confirmed + document (linked or referenced) or official source with a reference"},
    "E2": {"title": "Record E2 — pass validity end date and whether it allows this full-time internship", "counts": "owner_confirmed + document (linked or referenced) or official source with a reference"},
    "work_auth_status": {"title": "Set the work-authorisation hard status (with attestation) once E1 and E2 are confirmed", "counts": "owner_confirmed with attestation text (the status is an attestation; it never confirms E1/E2)"},
    "E3": {"title": "Record E3 — whether a full-time internship of this length is permitted (MOM / university basis)", "counts": "owner_confirmed + official source with a reference, or a referenced document"},
    "E4": {"title": "Record E4 — university approval / credit-bearing registration", "counts": "owner_confirmed + official source with a reference, or a referenced document"},
    "E4_rule": {"title": "Record the E4 academic duration rule (min/max, in the unit the official source uses)", "counts": "only on a confirmed E4 item; career-brief preferences are never an academic rule"},
    "school_eligibility_status": {"title": "Set the school-eligibility hard status (with attestation) once E3/E4 are confirmed", "counts": "owner_confirmed with attestation text (never confirms E3/E4)"},
    "E8": {"title": "Record E8 — enrolment", "counts": "owner attestation suffices for G3; a referenced university document is needed for 'university-confirmed'"},
    "E8_month": {"title": "Record the expected graduation month (YYYY-MM) and its provenance", "counts": "anticipated unless confirmed by a referenced university document and marked university_confirmed"},
    "availability": {"title": "Set availability start and end dates (E5 hours per week optional)", "counts": "owner-reported dates (your own plan); hours per week are context only"},
}
ORDER = list(ACTIONS)


def _job_side(evaluations: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    out = []
    for ev in sorted(evaluations or [], key=lambda e: e["job_id"]):
        for g in ev["evidence_gaps"]:
            if g.get("side") == "job" and g.get("gate"):
                out.append({"job_id": ev["job_id"], "gate": g["gate"], "state": "job_specific_unknown", "kind": g["kind"], "missing": g["missing"][:200]})
    return out


def _open_counts(evaluations: list[dict[str, Any]] | None) -> dict[str, int]:
    """Per gate: how many evaluated jobs have a candidate-side gap on it (1 each when no evaluations are given)."""
    if not evaluations:
        return dict.fromkeys(GATE_NAMES, 1)
    return {g: sum(1 for ev in evaluations if any(x.get("gate") == g and x.get("side") == "candidate" for x in ev["evidence_gaps"])) for g in GATE_NAMES}


def evidence_plan(p: ProfileSnapshot, evaluations: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    conds = candidate_conditions(p)
    open_by_gate = _open_counts(evaluations)
    gates = []
    for gid, name in GATE_NAMES.items():
        cs = [c for c in conds if c.gate == gid]
        complete = all(c.met for c in cs)
        gates.append({
            "gate": gid, "name": name,
            "candidate_side": "complete" if complete else "incomplete",
            "candidate_conditions": [{"action": c.key, "condition": c.text, "met": c.met, "state": c.state} for c in cs],
            "job_side_conditions": [{"condition": t, "state": "job_specific_unknown"} for t in JOB_SIDE[gid]],
            "outlook": ("candidate-side conditions are recorded; the gate still depends on the job-side conditions listed, so it can remain unknown or fail"
                        if complete else "unknown on the candidate side until the unmet conditions are recorded — and even then it depends on the job-side conditions"),
        })
    unmet = [c for c in conds if not c.met]
    actions: list[dict[str, Any]] = []
    for key in ORDER:
        mine = [c for c in unmet if c.key == key]
        if not mine:
            continue
        g = mine[0].gate
        others = [c for c in unmet if c.gate == g and c.key != key]
        completes = not others
        actions.append({
            "id": key, "title": ACTIONS[key]["title"], "gate": g, "current_state": mine[0].state, "evidence_that_counts": ACTIONS[key]["counts"],
            "completes_candidate_side": completes,
            "remaining_candidate_conditions_after": [c.text for c in others],
            "job_side_still_required": JOB_SIDE[g],
            "open_conditions_addressed": open_by_gate[g],
            "effect": ((f"would complete the candidate side of {g}; the gate still depends on the job-side conditions" if completes
                        else f"necessary for {g}, not sufficient: {len(others)} other candidate condition(s) remain") + " — never a guaranteed pass"),
        })
    # rank: completes a gate's candidate side first, then the most open (job, gate) conditions, then fewest remaining, then fixed order
    actions.sort(key=lambda a: (not a["completes_candidate_side"], -a["open_conditions_addressed"], len(a["remaining_candidate_conditions_after"]), ORDER.index(a["id"])))
    for i, a in enumerate(actions, 1):
        a["rank"] = i
    e8 = p.item("E8")
    grad = parse_graduation(e8.note, e8.expected_graduation)
    out: dict[str, Any] = {
        "contract_version": PLAN_CONTRACT, "library_version": LIBRARY_VERSION, "profile_id": p.profile_id, "profile_version": p.profile_version,
        "disclaimer": DISCLAIMER,
        "items": {
            **{i: {"state": item_state(p.item(i)), "evidence_type": p.item(i).evidence_type, "status": p.item(i).status,
                   "reference": "present" if (p.item(i).has_source or p.item(i).has_document) else "absent",
                   "note": "present (not shown)" if (p.item(i).note or "").strip() else "none"} for i in ("E1", "E2", "E3", "E4", "E5", "E8")},
            "work_auth_status": {"state": _hard(p.work_auth_status), "status": p.work_auth_status},
            "school_eligibility_status": {"state": _hard(p.school_eligibility_status), "status": p.school_eligibility_status},
            "availability": {"state": "owner_reported" if p.availability_start and p.availability_end else "missing"},
        },
        "e4_rule": {"state": _rule_state(p.item("E4")), "weeks": [p.item("E4").allowed_min_weeks, p.item("E4").allowed_max_weeks],
                    "source_unit": p.item("E4").rule_source_unit},
        "e5_hours_per_week": {"value": p.item("E5").hours_per_week, "state": "owner_reported" if p.item("E5").hours_per_week else "missing", "use": "context only"},
        "e8_graduation": {"month": f"{grad[0]}-{grad[1]:02d}" if grad else None,
                          "provenance": "anticipated" if _anticipated(e8) else "university_confirmed"},
        "gates": gates,
        "actions": actions,
        "job_side_unknowns": _job_side(evaluations),
        "safeguards": {"writes": "none", "model_calls": "none", "hosted": False, "verification": "none — owner-led"},
    }
    out["evidence_plan_sha256"] = hashlib.sha256(json.dumps(out, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()
    return out


# ---- C3: guidance contract shared with the web checklist (generated; the web copy is checked by a test) ----------

GUIDANCE: dict[str, dict[str, Any]] = {
    "E1": {"gates": ["G1"], "clarifies": "Which residency or pass basis you would work under (type only).",
           "cannot": "Does not by itself establish that you may take this internship; G1 also needs E2, the hard status and a posting without restrictions."},
    "E2": {"gates": ["G1"], "clarifies": "Whether your pass stays valid through the internship and permits full-time work, as your source states it.",
           "cannot": "The app records what your source says; it does not interpret immigration rules."},
    "E3": {"gates": ["G2"], "clarifies": "Whether a full-time internship of this length is permitted for your programme.",
           "cannot": "Does not establish school eligibility alone; G2 also needs E4, its duration rule and the posting's stated duration."},
    "E4": {"gates": ["G2"], "clarifies": "university approval / credit-bearing registration and the official allowed duration (min/max).",
           "cannot": "A rule only counts on a confirmed E4 with a referenced official source or document; postings without a stated duration stay unknown."},
    "E5": {"gates": ["G4"], "clarifies": "Your availability; hours per week are recorded as context.",
           "cannot": "G4 compares your dates with the posting's stated window; an unstated window stays unknown."},
    "E8": {"gates": ["G3", "G9"], "clarifies": "Enrolment and expected graduation month, with its provenance.",
           "cannot": "An expected month stays 'anticipated' until a referenced university document confirms it; graduation-cohort conditions in postings remain your decision."},
}
STATE_LABELS = {
    "confirmed": "Confirmed — owner-confirmed with a referenced document or official source",
    "not_applicable": "Not applicable — waived by you",
    "owner_attested": "Owner-attested — your statement; not enough for G1/G2",
    "documented": "Reference recorded — not yet confirmed by you; counts for nothing",
    "missing": "Missing",
}


def evidence_guidance() -> dict[str, Any]:
    """Deterministic guidance + state vectors for the web checklist (C3). Every combination of status, evidence type
    and reference flags is listed with its state so the TypeScript mirror is tested against the engine."""
    vectors = []
    for st, ev, doc, src in itertools.product(("needs_review", "owner_confirmed", "not_applicable"), ("none", "owner_attestation", "document", "official_source"), (False, True), (False, True)):
        it = ChecklistItem(st, ev, has_document=doc, has_source=src)  # type: ignore[arg-type]
        vectors.append({"status": st, "evidence_type": ev, "has_document": doc, "has_source": src, "state": item_state(it), "tier": item_tier(it)})
    return {"contract_version": "evidence_guidance-1.0", "library_version": LIBRARY_VERSION, "disclaimer": DISCLAIMER,
            "items": GUIDANCE, "state_labels": STATE_LABELS, "state_vectors": vectors, "max_rule_weeks": MAX_RULE_WEEKS}

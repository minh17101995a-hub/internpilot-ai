"""P3-C (C1–C4) — evidence readiness plan, structured E4/E5/E8 fields, trust boundaries. Synthetic data only."""

from __future__ import annotations

import itertools
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from internpilot.eligibility import DEFAULT_WEIGHTS, ChecklistItem, evaluate
from internpilot.eligibility.checklist import (
    checklist_from_stored,
    item_from_stored,
    rule_problems,
    weeks_from,
)
from internpilot.eligibility.evidence_plan import DISCLAIMER, evidence_guidance, evidence_plan
from internpilot.eligibility.gates import run_gates
from internpilot.eligibility.tiers import item_state, item_tier

from . import four_job_fixtures as fx
from .fixtures import NOW, facts, job_sg_internship, profile_confirmed, profile_unknown

REPO = Path(__file__).resolve().parents[3]
REF = {"has_source": True}


def gate(ev: dict, gid: str) -> dict:
    return next(g for g in ev["eligibility_reasons"] if g["gate"] == gid)


def with_items(p, **items):
    return replace(p, checklist={**p.checklist, **items})


# ---- trust boundaries -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("item", "tier", "state"), [
    (ChecklistItem("owner_confirmed", "owner_attestation"), "owner_attested", "owner_attested"),
    (ChecklistItem("owner_confirmed", "official_source"), "owner_attested", "owner_attested"),  # no reference → no promotion
    (ChecklistItem("owner_confirmed", "official_source", has_source=True), "confirmed", "confirmed"),
    (ChecklistItem("owner_confirmed", "document"), "owner_attested", "owner_attested"),
    (ChecklistItem("owner_confirmed", "document", has_document=True), "confirmed", "confirmed"),
    (ChecklistItem("owner_confirmed", "document", has_source=True), "confirmed", "confirmed"),  # referenced, not uploaded
    (ChecklistItem("needs_review", "official_source", has_source=True), "unknown", "documented"),  # reference alone counts for nothing
    (ChecklistItem("needs_review", "owner_attestation"), "unknown", "missing"),
    (ChecklistItem(), "unknown", "missing"),
    (ChecklistItem("not_applicable"), "confirmed", "not_applicable"),
])
def test_tiers_and_states(item, tier, state):
    assert item_tier(item) == tier and item_state(item) == state


def test_attested_e1_e2_never_make_g1_pass():
    p = with_items(replace(profile_confirmed(), work_auth_status="owner_confirmed"),
                   E1=ChecklistItem("owner_confirmed", "owner_attestation", "2026-10-31"), E2=ChecklistItem("owner_confirmed", "owner_attestation", "2026-10-31"))
    g1 = gate(evaluate(job_sg_internship(), p, facts(), [], DEFAULT_WEIGHTS, NOW), "G1")
    assert g1["result"] == "unknown" and "attestation alone does not establish" in g1["reason"]
    unref = with_items(p, E1=ChecklistItem("owner_confirmed", "official_source", "2026-10-31"), E2=ChecklistItem("owner_confirmed", "official_source", "2026-10-31"))
    assert gate(evaluate(job_sg_internship(), unref, facts(), [], DEFAULT_WEIGHTS, NOW), "G1")["result"] == "unknown"  # no reference


def test_job_specific_restriction_stays_independent_of_complete_evidence():
    job = job_sg_internship(description_text="Singapore citizens only. You will build funnel dashboards with SQL.")
    g1 = gate(evaluate(job, profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW), "G1")
    assert g1["result"] == "unknown" and "posting requirement" in g1["action"]
    assert g1["inputs"]["work_auth_status"] == "owner_confirmed"  # complete candidate evidence does not settle a posting restriction


def test_imported_context_never_becomes_verified():
    p = replace(profile_unknown(), reported_context={"work_auth": "Employment pass holder, eligible", "school_rules": "6 months allowed"})
    ev = evaluate(job_sg_internship(), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    assert gate(ev, "G1")["result"] == "unknown" and gate(ev, "G2")["result"] == "unknown"
    plan = evidence_plan(p)
    assert all(g["candidate_side"] == "incomplete" for g in plan["gates"] if g["gate"] in ("G1", "G2"))
    assert "Employment pass" not in json.dumps(plan) and "6 months allowed" not in json.dumps(plan)


# ---- C2: structured fields ------------------------------------------------------------------------------------------

def test_e4_rule_units_and_boundaries():
    assert weeks_from("weeks", 12) == 12.0 and weeks_from("months", 6) == 26.0 and weeks_from("months", 3) == 13.0
    assert rule_problems("months", 3, 6) == [] and rule_problems("weeks", 26, 12) == ["minimum must not exceed maximum"]
    assert "values must be positive" in rule_problems("weeks", 0, 10) and "rule exceeds 104 weeks" in rule_problems("months", 1, 25)
    assert rule_problems("days", 1, 2) == ["unit must be weeks or months"]
    e4 = item_from_stored("E4", {"status": "owner_confirmed", "evidence_type": "official_source", "source": "university policy page",
                                 "rule_source_unit": "months", "rule_source_min": 3, "rule_source_max": 6, "rule_wording": "PRIVATE-WORDING"})
    assert (e4.allowed_min_weeks, e4.allowed_max_weeks, e4.rule_source_unit) == (13.0, 26.0, "months")
    bad = item_from_stored("E4", {"status": "owner_confirmed", "evidence_type": "official_source", "source": "x", "rule_source_unit": "weeks",
                                  "rule_source_min": 30, "rule_source_max": 12, "allowed_min_weeks": 12, "allowed_max_weeks": 26})
    assert bad.allowed_min_weeks is None and bad.allowed_max_weeks is None  # an invalid rule is ignored entirely


@pytest.mark.parametrize(("lo", "hi", "posting_months", "result"), [
    (12, 26, 6, "pass"),      # 26.0 weeks, upper boundary inclusive
    (13, 26, 3, "pass"),      # 13.0 weeks, lower boundary inclusive
    (14, 26, 3, "fail"),      # 13.0 < 14
    (12, 25.9, 6, "fail"),    # 26.0 > 25.9
])
def test_g2_rule_boundaries(lo, hi, posting_months, result):
    e4 = ChecklistItem("owner_confirmed", "official_source", "2026-10-31", has_source=True, allowed_min_weeks=lo, allowed_max_weeks=hi)
    ev = evaluate(job_sg_internship(posting_duration_months=posting_months), with_items(profile_confirmed(), E4=e4), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert gate(ev, "G2")["result"] == result


def test_rule_on_attested_e4_is_not_used():
    e4 = ChecklistItem("owner_confirmed", "owner_attestation", "2026-10-31", allowed_min_weeks=12, allowed_max_weeks=26)
    g2 = gate(evaluate(job_sg_internship(), with_items(profile_confirmed(), E4=e4), facts(), [], DEFAULT_WEIGHTS, NOW), "G2")
    assert g2["result"] == "unknown" and "not established" in g2["reason"]


def test_e5_hours_are_optional_context_only():
    base = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    p = with_items(profile_confirmed(), E5=item_from_stored("E5", {"status": "owner_confirmed", "evidence_type": "owner_attestation", "hours_per_week": 40}))
    ev = evaluate(job_sg_internship(), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    assert gate(ev, "G4")["inputs"]["hours per week (E5, owner-reported, context only)"] == "40"
    assert gate(base, "G4")["inputs"]["hours per week (E5, owner-reported, context only)"] == "not recorded"
    assert gate(ev, "G4")["result"] == gate(base, "G4")["result"]
    assert item_from_stored("E5", {"hours_per_week": 90}).hours_per_week is None and item_from_stored("E5", {}).hours_per_week is None


@pytest.mark.parametrize(("e8", "anticipated"), [
    ({"status": "owner_confirmed", "evidence_type": "owner_attestation", "expected_graduation": "2027-07", "graduation_provenance": "university_confirmed"}, True),
    ({"status": "owner_confirmed", "evidence_type": "document", "expected_graduation": "2027-07"}, True),  # no provenance
    ({"status": "owner_confirmed", "evidence_type": "document", "expected_graduation": "2027-07", "graduation_provenance": "university_confirmed"}, True),  # no reference
    ({"status": "owner_confirmed", "evidence_type": "document", "source": "registrar letter", "expected_graduation": "2027-07", "graduation_provenance": "university_confirmed"}, False),
    ({"status": "owner_confirmed", "evidence_type": "document", "source": "registrar letter", "expected_graduation": "2027-07", "graduation_provenance": "university_confirmed",
      "note": "anticipated, subject to confirmation"}, True),
])
def test_e8_provenance(e8, anticipated):
    job = job_sg_internship(description_text="Open to students graduating in 2027. You will build funnel dashboards with SQL.")
    ev = evaluate(job, with_items(profile_confirmed(), E8=item_from_stored("E8", e8)), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ("anticipated" in gate(ev, "G9")["inputs"]["expected graduation (E8)"]) is anticipated
    assert gate(ev, "G9")["result"] == "unknown"  # a cohort condition is never decided automatically
    assert gate(ev, "G3")["inputs"]["E8 note"] in ("none", "present (not shown)")


def test_legacy_stored_checklist_loads_unchanged_and_privately():
    legacy = {"E1": {"status": "needs_review", "evidence_type": "none", "source": "", "document_id": "", "confirmed_on": "", "note": "PRIVATE-E1"},
              "E8": {"status": "owner_confirmed", "evidence_type": "owner_attestation", "confirmed_on": "2026-10-28", "note": "Expected graduation: July 2027 (anticipated)."}}
    cl = checklist_from_stored(legacy)
    assert cl["E1"] == ChecklistItem("needs_review", "none", None, "<note present>")
    assert cl["E8"].note and cl["E8"].expected_graduation is None and cl["E8"].graduation_provenance is None
    assert checklist_from_stored(legacy, keep_notes=True)["E1"].note == "PRIVATE-E1"


# ---- C1: evidence plan ------------------------------------------------------------------------------------------------

def test_plan_separates_candidate_and_job_side_and_never_promises():
    evs = [evaluate(j, fx.PROFILE, fx.FACTS, [], DEFAULT_WEIGHTS, fx.NOW) for j in fx.JOBS.values()]
    plan = evidence_plan(fx.PROFILE, evs)
    text = json.dumps(plan)
    assert plan["disclaimer"] == DISCLAIMER and "never guarantees" in plan["disclaimer"]
    for word in ("will pass", "guarantees a pass", "makes you eligible", "verified automatically"):
        assert word not in text.lower()
    by = {g["gate"]: g for g in plan["gates"]}
    assert by["G1"]["candidate_side"] == by["G2"]["candidate_side"] == by["G4"]["candidate_side"] == "incomplete"
    assert by["G3"]["candidate_side"] == "complete" and plan["e8_graduation"] == {"month": "2027-07", "provenance": "anticipated"}
    assert all(j["state"] == "job_specific_unknown" for g in plan["gates"] for j in g["job_side_conditions"])
    assert {u["gate"] for u in plan["job_side_unknowns"]} >= {"G3", "G9"} and all(u["state"] == "job_specific_unknown" for u in plan["job_side_unknowns"])
    assert all(a["effect"].endswith("never a guaranteed pass") for a in plan["actions"])
    assert [a["id"] for a in plan["actions"]] == ["availability", "E1", "E2", "work_auth_status", "E3", "E4", "E4_rule", "school_eligibility_status"]
    assert plan["actions"][0]["completes_candidate_side"] and plan["actions"][0]["open_conditions_addressed"] == 4
    assert [a["rank"] for a in plan["actions"]] == list(range(1, 9))


def test_plan_is_deterministic_and_private():
    p = with_items(fx.PROFILE, E1=item_from_stored("E1", {"status": "needs_review", "evidence_type": "official_source", "source": "PRIVATE-SOURCE-TEXT", "note": "PRIVATE-NOTE"}),
                   E4=item_from_stored("E4", {"status": "owner_confirmed", "evidence_type": "official_source", "source": "PRIVATE-SOURCE-TEXT",
                                              "rule_source_unit": "months", "rule_source_min": 3, "rule_source_max": 6, "rule_wording": "PRIVATE-WORDING"}))
    a, b = evidence_plan(p), evidence_plan(p)
    assert a == b and len(a["evidence_plan_sha256"]) == 64
    text = json.dumps(a)
    for secret in ("PRIVATE-SOURCE-TEXT", "PRIVATE-NOTE", "PRIVATE-WORDING", "subject to university confirmation"):
        assert secret not in text
    assert a["items"]["E1"]["state"] == "documented" and a["items"]["E1"]["reference"] == "present"  # recorded, not confirmed
    assert a["e4_rule"] == {"state": "confirmed", "weeks": [13.0, 26.0], "source_unit": "months"}


def _grid_profiles():
    base = profile_confirmed()
    items = [ChecklistItem(), ChecklistItem("owner_confirmed", "owner_attestation", "2026-10-31"), ChecklistItem("owner_confirmed", "official_source", "2026-10-31"),
             ChecklistItem("owner_confirmed", "official_source", "2026-10-31", has_source=True), ChecklistItem("needs_review", "document", has_document=True)]
    for wa, e1, e2 in itertools.product(("unknown", "owner_confirmed"), items, items):
        yield "G1", with_items(replace(base, work_auth_status=wa), E1=e1, E2=e2)
    for se, e3, e4, rule in itertools.product(("unknown", "owner_confirmed"), items, items, (False, True)):
        e4r = replace(e4, allowed_min_weeks=12, allowed_max_weeks=26) if rule else e4
        yield "G2", with_items(replace(base, school_eligibility_status=se), E3=e3, E4=e4r)
    for e8, grad in itertools.product(items, (None, "2027-07")):
        yield "G3", with_items(base, E8=replace(e8, note=None, expected_graduation=grad))
    for a0, a1 in itertools.product((None, date(2027, 1, 4)), (None, date(2027, 7, 2))):
        yield "G4", replace(base, availability_start=a0, availability_end=a1)


def test_plan_matches_the_gates_exhaustively():
    """Candidate side complete in the plan ⇔ the gate passes for a posting that states everything and restricts nothing."""
    job = job_sg_internship()
    n = 0
    for gid, p in _grid_profiles():
        g = next(x for x in run_gates(job, p, NOW, DEFAULT_WEIGHTS) if x.id == gid)
        complete = next(x for x in evidence_plan(p)["gates"] if x["gate"] == gid)["candidate_side"] == "complete"
        assert complete == (g.result == "pass"), (gid, g.reason)
        n += 1
    assert n == 50 + 100 + 10 + 4


# ---- C3: guidance contract (shared with the web checklist) ------------------------------------------------------------

def test_guidance_is_deterministic_and_never_promises():
    g = evidence_guidance()
    assert g == evidence_guidance() and len(g["state_vectors"]) == 48
    assert {v["state"] for v in g["state_vectors"]} == {"missing", "documented", "owner_attested", "confirmed", "not_applicable"}
    text = json.dumps(g).lower()
    assert "guarantee" in text and "will pass" not in text and "confirmed" not in g["items"]["E1"]["clarifies"].lower()


def test_web_guidance_copy_matches_the_engine():
    web = REPO / "apps" / "web" / "src" / "lib" / "profile" / "evidence-guidance.json"
    if not web.exists():
        pytest.skip("web app not present in this checkout")
    assert json.loads(web.read_text()) == json.loads(json.dumps(evidence_guidance(), sort_keys=True))

"""Regression tests for design-review fixes R1–R8 (owner GO 2026-10-30). Synthetic fixtures only; every case reproduced
in P3B_DESIGN_REVIEW_20261030.md §6 is covered, plus the cross-cutting safety properties."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import jsonschema
import pytest

from internpilot.eligibility import DEFAULT_WEIGHTS, evaluate
from internpilot.eligibility.evaluate import to_json
from internpilot.eligibility.location import assess_location
from internpilot.eligibility.posting import parse_duration, parse_graduation, parse_window
from internpilot.eligibility.roles import classify_role
from internpilot.eligibility.types import ChecklistItem

from .fixtures import (
    ITEM_ATT,
    ITEM_SRC,
    NOW,
    facts,
    job_sg_internship,
    profile_confirmed,
    profile_unknown,
)

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "src" / "internpilot" / "schemas" / "job_evaluation.schema.json").read_text())
NO_DATES = {"posting_start": None, "posting_end": None, "posting_duration_months": None}


def gate(ev: dict, gid: str) -> dict:
    return next(g for g in ev["eligibility_reasons"] if g["gate"] == gid)


def ev_(job_over: dict | None = None, profile=None):
    return evaluate(job_sg_internship(**(job_over or {})), profile or profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)


# ---- R1 parser ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "status", "lo", "hi"), [
    ("This is a 6-month internship.", "stated", 26.0, 26.0),
    ("The internship runs for 10-12 weeks.", "stated", 10.0, 12.0),
    ("Minimum of 24 weeks required.", "stated", 24.0, None),
    ("A six month placement in finance.", "stated", 26.0, 26.0),
    ("Duration: 3 months", "stated", 13.0, 13.0),
    ("We want 2-3 months of experience with SQL.", "not_specified", None, None),   # experience, not duration
    ("Requires 6 months of relevant experience.", "not_specified", None, None),
    ("A 3-month internship, extendable; minimum 6 months preferred.", "conflicting", None, None),
    ("Join our team!", "not_specified", None, None),
])
def test_duration_parser_is_explicit_only(text, status, lo, hi):
    d = parse_duration(text)
    assert (d.status, d.min_weeks, d.max_weeks) == (status, lo, hi), d


@pytest.mark.parametrize(("text", "status", "start", "end"), [
    ("The internship runs from January 2027 to June 2027.", "stated", (2027, 1), (2027, 6)),
    ("Period: Nov – Feb 2027", "stated", (2026, 11), (2027, 2)),
    ("Starting in March 2027.", "stated", (2027, 3), None),
    ("Summer 2027 internship from June to August.", "vague", None, None),       # no year on the months → not explicit; season is vague
    ("Q1 2027 start.", "vague", None, None),
    ("Starts January 2027. Starts March 2027.", "conflicting", None, None),
    ("Flexible start.", "not_specified", None, None),
])
def test_window_parser_never_invents_dates(text, status, start, end):
    w = parse_window(text)
    assert (w.status, w.start, w.end) == (status, start, end), w


def test_start_plus_exact_duration_gives_month_level_window_only_when_both_explicit():
    ev = ev_({**NO_DATES, "description_text": "This 6-month internship starts in February 2027. You will run growth experiments."})
    assert "2027-02..2027-07" in gate(ev, "G4")["inputs"]["posting window"]


def test_summer_reproduction_is_no_longer_eligible():
    """Design review §6: 'Summer 2027 internship from June to August' with a confirmed profile was eligible."""
    ev = ev_({**NO_DATES, "description_text": "Summer 2027 internship from June to August. You will run growth experiments."})
    for g in ("G2", "G3", "G4"):
        assert gate(ev, g)["result"] == "unknown" and gate(ev, g)["assessment"] == "not_specified", g
        assert gate(ev, g)["action"]
    assert ev["eligibility"] == "needs_review" and "not specified by the posting" in ev["eligibility_basis"]
    assert any(x["kind"] == "not_specified" and x["side"] == "job" for x in ev["evidence_gaps"])


def test_structured_or_explicit_dates_still_allow_a_confirmed_pass():
    ev = ev_()  # structured 2027-01-11..2027-06-30, 6 months
    assert all(gate(ev, g)["assessment"] == "confirmed_pass" for g in ("G2", "G3", "G4"))
    assert ev["eligibility"] == "eligible"
    ev2 = ev_({**NO_DATES, "description_text": "The internship runs from February 2027 to June 2027 (a 4-month internship). You will run growth experiments."})
    assert {gate(ev2, g)["assessment"] for g in ("G2", "G3", "G4")} == {"confirmed_pass"}


def test_partial_and_boundary_windows_stay_unknown():
    ev = ev_({**NO_DATES, "description_text": "The internship runs from January 2027 to May 2027 (a 4-month internship)."})  # availability starts 4 Jan 2027
    assert gate(ev, "G4")["result"] == "unknown" and "boundary month" in gate(ev, "G4")["reason"]
    ev = ev_({"posting_start": __import__("datetime").date(2026, 12, 1)})
    assert gate(ev, "G4")["result"] == "unknown" and "partly" in gate(ev, "G4")["reason"]


# ---- R2 academic duration rule ---------------------------------------------------------------------------------------

def test_career_preference_is_never_an_academic_limit():
    p = replace(profile_confirmed(), target_duration_months=6)
    ev = ev_({"posting_duration_months": 12, "posting_start": None, "posting_end": None}, p)  # 52 weeks vs rule 12–26
    g2 = gate(ev, "G2")
    assert g2["result"] == "fail" and "verified academic rule" in g2["reason"] and "preference" not in g2["reason"]
    wide = replace(p, checklist={**p.checklist, "E4": replace(p.checklist["E4"], allowed_max_weeks=60)})
    assert gate(ev_({"posting_duration_months": 12}, wide), "G2")["result"] == "pass"  # preference 6 months irrelevant


def test_no_verified_rule_means_unknown_not_pass():
    p = profile_confirmed()
    no_rule = replace(p, checklist={**p.checklist, "E4": ITEM_SRC})
    g2 = gate(ev_(None, no_rule), "G2")
    assert g2["result"] == "unknown" and "no verified academic duration rule" in g2["reason"] and "preference, not a rule" in g2["action"]
    attested_rule = replace(p, checklist={**p.checklist, "E4": replace(ITEM_ATT, allowed_min_weeks=12, allowed_max_weeks=26)})
    assert gate(ev_(None, attested_rule), "G2")["result"] == "unknown"  # E4 owner-attested only → not verified


def test_open_ended_minimum_is_unknown_against_a_maximum():
    g2 = gate(ev_({**NO_DATES, "description_text": "Minimum of 20 weeks. You will run growth experiments."}), "G2")
    assert g2["result"] == "unknown" and "partly inside" in g2["reason"]


# ---- R3 work authorisation -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("phrase", [
    "Only candidates with the right to work in Singapore will be considered.",
    "You must be authorised to work in Singapore.",
    "Applicants must be legally eligible to work in Singapore.",
    "We are unable to provide visa sponsorship for this role.",
    "This company does not offer sponsorship.",
    "Open to local candidates only.",
    "Singapore-based candidates only.",
    "You must reside in Singapore.",
    "Singaporean/PR only.",
])
def test_work_authorisation_phrasings_require_a_job_specific_check(phrase):
    ev = ev_({"description_text": "You will run growth experiments. " + phrase})
    assert gate(ev, "G1")["result"] == "unknown" and "has not been checked against it" in gate(ev, "G1")["reason"]
    assert gate(ev, "G9")["result"] == "unknown" and "citizenship_or_residency" in gate(ev, "G9")["reason"]
    assert ev["eligibility"] == "needs_review"
    assert gate(ev, "G1")["result"] != "fail"  # never inferred ineligible from an unverified statement


def test_restriction_with_unconfirmed_candidate_mentions_both():
    g1 = gate(ev_({"description_text": "Only candidates with the right to work in Singapore."}, profile_unknown()), "G1")
    assert g1["result"] == "unknown" and "work authorisation not established" in g1["reason"] and "job-specific check" in g1["reason"]


def test_g1_without_posting_text_says_restrictions_not_checked():
    ev = ev_({"description_text": None})
    assert "posting-side restrictions are not checked here" in gate(ev, "G1")["reason"] and gate(ev, "G9")["assessment"] == "not_specified"


# ---- R4 location ----------------------------------------------------------------------------------------------------

def test_market_coverage_is_not_a_workplace():
    a = assess_location("Singapore", "singapore", "Account Executive (China)", "You will manage accounts covering the China market and clients based in Shanghai.")
    assert a.kind == "singapore" and any("china" in c for c in a.coverage_context)
    ev = ev_({"title": "Growth Intern (China)", "description_text": "You will support clients across Greater China."})
    assert gate(ev, "G6")["result"] == "pass" and "market/territory context (not workplace)" in gate(ev, "G6")["inputs"]


def test_multi_location_and_conflicting_workplace_are_unknown_never_fail():
    ev = ev_({"location": "Singapore; Beijing", "title": "Growth Intern (China)"})
    g6 = gate(ev, "G6")
    assert g6["result"] == "unknown" and "beijing" in g6["reason"] and g6["posting_excerpt"] and ev["eligibility"] == "needs_review"
    ev = ev_({"description_text": "This role is based in our Shanghai office. You will run growth experiments."})
    g6 = gate(ev, "G6")
    assert g6["result"] == "unknown" and "shanghai" in g6["reason"] and "based in our Shanghai" in g6["posting_excerpt"]
    assert gate(ev_({"location": "Sydney, Australia", "location_signal": "elsewhere"}), "G6")["result"] == "fail"  # structured field names no Singapore
    assert gate(ev_({"description_text": "This role is based in Singapore."}), "G6")["result"] == "pass"


# ---- R5 graduation timing -------------------------------------------------------------------------------------------

def test_graduation_month_comparison():
    assert parse_graduation("Expected graduation: July 2027 (anticipated)", None) == (2027, 7)
    assert parse_graduation(None, "2027-05") == (2027, 5)
    d = __import__("datetime").date
    assert gate(ev_({"posting_end": d(2027, 6, 30)}), "G3")["result"] == "pass"
    for end in (d(2027, 7, 31), d(2027, 8, 31)):  # same month or later in the same year → unknown, never pass
        g3 = gate(ev_({"posting_end": end}), "G3")
        assert g3["result"] == "unknown" and "in or after the expected graduation" in g3["reason"]
    p = profile_confirmed()
    no_month = replace(p, checklist={**p.checklist, "E8": replace(ITEM_ATT, note="Enrolled in 2027 cohort")})
    assert "graduation month not stated" in gate(ev_(None, no_month), "G3")["reason"]


# ---- R6 academic criteria -------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("phrase", "family"), [
    ("Minimum GPA of 3.5 required.", "academic_criteria"),
    ("Candidates should hold a second upper honours.", "academic_criteria"),
    ("Pursuing a Bachelor's degree in Computer Science.", "academic_criteria"),
    ("Open to students graduating in 2027.", "enrolment_or_year_of_study"),
    ("Class of 2028 only.", "enrolment_or_year_of_study"),
])
def test_academic_requirements_keep_g9_unknown(phrase, family):
    g9 = gate(ev_({"description_text": "You will run growth experiments. " + phrase}), "G9")
    assert g9["result"] == "unknown" and family in g9["reason"]


# ---- R7 exclusions --------------------------------------------------------------------------------------------------

def test_exclusions_match_exact_names_and_approved_aliases_only():
    p = replace(profile_confirmed(), excluded_companies=("Meta",), excluded_tracks=("sales",))
    assert evaluate(job_sg_internship(employer="Metabase Pte Ltd"), p, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_excluded"] is False
    assert evaluate(job_sg_internship(employer="Meta Platforms, Inc."), p, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_excluded"] is False  # not the same name
    assert evaluate(job_sg_internship(employer="Meta Pte. Ltd."), p, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_excluded"] is True
    assert evaluate(job_sg_internship(title="Salesforce Admin Intern"), p, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_excluded"] is False
    assert evaluate(job_sg_internship(title="Sales Intern"), p, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_excluded"] is True
    aliased = replace(p, excluded_companies=("ByteDance",), employer_aliases={"bytedance": ("TikTok",)})
    ev = evaluate(job_sg_internship(employer="TikTok Pte Ltd"), aliased, facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ev["owner_excluded"] is True and "owner-approved alias" in gate(ev, "G8")["reason"] and ev["eligibility"] != "ineligible"


# ---- R8 permanent-position contradictions ---------------------------------------------------------------------------

@pytest.mark.parametrize(("title", "desc", "kind"), [
    ("Marketing Intern", "This is a permanent full-time position with our team.", "ambiguous"),
    ("Marketing Intern", "The role is permanent.", "ambiguous"),
    ("Marketing Intern", "This is a permanent full-time position.", "ambiguous"),
    ("Marketing Intern", "This is a full-time permanent role.", "ambiguous"),
    ("Marketing Intern", "Strong performers may convert to a permanent role after graduation.", "internship"),
    ("Marketing Intern", "There is a potential conversion to a permanent position.", "internship"),
    ("Full-time Marketing Intern (6 months)", "This full-time internship runs for 6 months.", "internship"),
])
def test_permanent_position_veto(title, desc, kind):
    assert classify_role(title, desc, "unknown").kind == kind


# ---- cross-cutting --------------------------------------------------------------------------------------------------

REPRO_JOBS = [
    {"description_text": "Only candidates with the right to work in Singapore will be considered. You will run growth experiments."},
    {**NO_DATES, "description_text": "Summer 2027 internship from June to August. You will run growth experiments."},
    {"location": "Singapore; Beijing", "title": "Growth Intern (China)"},
    {"employer": "Metabase Pte Ltd"},
    {"posting_duration_months": 12},
    {"description_text": None},
]


def test_unknown_hard_statuses_never_become_eligible_and_every_gap_is_traceable():
    for over in REPRO_JOBS:
        for prof in (profile_unknown(), profile_confirmed()):
            ev = evaluate(job_sg_internship(**over), prof, facts(), [], DEFAULT_WEIGHTS, NOW)
            jsonschema.validate(ev, SCHEMA)
            if prof.work_auth_status == "unknown":
                assert ev["eligibility"] != "eligible" and gate(ev, "G1")["result"] == "unknown"
            for g in ev["eligibility_reasons"]:
                if g["result"] != "pass":
                    assert g["reason"] and g["action"], (over, g["gate"])
                assert g["assessment"] in ("confirmed_pass", "not_specified", "unknown", "fail")
                assert (g["result"] == "pass") == (g["assessment"] == "confirmed_pass")
            assert to_json(ev) == to_json(evaluate(job_sg_internship(**over), prof, facts(), [], DEFAULT_WEIGHTS, NOW))  # deterministic
            # eligibility vs availability vs owner exclusion stay separate fields
            assert ev["posting_available"] in ("listed_open", "unknown", "closed") and isinstance(ev["owner_excluded"], bool)


def test_no_preference_feeds_a_legal_or_school_gate():
    base = profile_confirmed()
    for pref in ({"target_duration_months": 1}, {"target_duration_months": 24}, {"target_start": "2030-01"}, {"preferred_companies": ("Other",)}):
        a, b = ev_(None, base), ev_(None, replace(base, **pref))
        assert [(g["gate"], g["result"]) for g in a["eligibility_reasons"] if g["category"] in ("legal_eligibility", "academic_eligibility", "timing")] == \
               [(g["gate"], g["result"]) for g in b["eligibility_reasons"] if g["category"] in ("legal_eligibility", "academic_eligibility", "timing")]


def test_checklist_item_rule_fields_default_to_none():
    it = ChecklistItem()
    assert it.allowed_min_weeks is None and it.allowed_max_weeks is None and it.expected_graduation is None

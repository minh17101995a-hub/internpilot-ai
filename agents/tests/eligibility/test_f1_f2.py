"""Regression tests for post-validation findings F1 (non-internship date ranges read as the internship window) and F2
(workplace phrasings outside the statement list). Owner decision 2026-10-30: fix before hosted UAT round 2. Synthetic only."""

from __future__ import annotations

import pytest

from internpilot.eligibility import DEFAULT_WEIGHTS, evaluate
from internpilot.eligibility.location import assess_location
from internpilot.eligibility.posting import parse_duration, parse_window

from .fixtures import NOW, facts, job_sg_internship, profile_confirmed

ND = {"posting_start": None, "posting_end": None, "posting_duration_months": None}


def gate(ev: dict, gid: str) -> dict:
    return next(g for g in ev["eligibility_reasons"] if g["gate"] == gid)


# ---- F1 ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "status", "start", "end"), [
    ("Interviews run from March to April 2027.", "not_specified", None, None),
    ("Applications are open from October to November 2026.", "not_specified", None, None),
    ("Shortlisted candidates will be contacted between January and February 2027.", "not_specified", None, None),
    ("Application deadline: start of March 2027.", "not_specified", None, None),
    ("Apply by March 2027 for our internship from June to August 2027.", "not_specified", None, None),   # mixed sentence → ambiguous
    ("Applications are open from October to November 2026. This internship runs from February to June 2027.", "stated", (2027, 2), (2027, 6)),
    ("The internship runs June to August 2027.", "stated", (2027, 6), (2027, 8)),
    ("June – August 2027", "not_specified", None, None),   # bare range without internship context
])
def test_window_only_from_internship_sentences(text, status, start, end):
    w = parse_window(text)
    assert (w.status, w.start, w.end) == (status, start, end), w


@pytest.mark.parametrize(("text", "status"), [
    ("The application process takes 4-6 weeks.", "not_specified"),
    ("Interviews are spread over 2-3 weeks.", "not_specified"),
    ("Permanent hires serve a 3-6 month probation.", "not_specified"),
    ("This is a 6-month internship. The application process takes 4-6 weeks.", "stated"),
])
def test_duration_ignores_hiring_process_sentences(text, status):
    assert parse_duration(text).status == status


def test_interview_dates_no_longer_confirm_timing():
    ev = evaluate(job_sg_internship(**ND, description_text="Interviews run from March to April 2027. You will run growth experiments."),
                  profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    for g in ("G3", "G4"):
        assert gate(ev, g)["result"] == "unknown" and gate(ev, g)["assessment"] == "not_specified", g
    assert ev["eligibility"] == "needs_review"


def test_application_window_no_longer_fails_availability():
    ev = evaluate(job_sg_internship(**ND, description_text="Applications are open from October to November 2026. This 4-month internship starts in February 2027."),
                  profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    g4 = gate(ev, "G4")
    assert g4["result"] == "pass" and "2027-02..2027-05" in g4["inputs"]["posting window"]  # internship start + duration only
    assert ev["eligibility"] == "eligible"


# ---- F2 ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("desc", "kind"), [
    ("You will join our Jakarta team and run growth experiments.", "conflict"),
    ("This is a Sydney-based role in growth.", "conflict"),
    ("You will sit in our Tokyo office.", "conflict"),
    ("You will work at our London hub.", "conflict"),
    ("You will join our Singapore team.", "singapore"),
    ("You will join our China sales team covering the region.", "singapore"),   # market/function team, not a workplace
    ("You will support clients in our Jakarta office network across Indonesia.", "singapore"),  # coverage cue before the phrase
])
def test_additional_workplace_phrasings(desc, kind):
    a = assess_location("Singapore", "singapore", "Growth Intern", desc)
    assert a.kind == kind, a


def test_jakarta_team_reproduction_is_unknown_not_fail():
    ev = evaluate(job_sg_internship(description_text="You will join our Jakarta team and run growth experiments."), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    g6 = gate(ev, "G6")
    assert g6["result"] == "unknown" and "jakarta" in g6["reason"] and "Jakarta team" in g6["posting_excerpt"]
    assert ev["eligibility"] == "needs_review"

"""Patterns found in real postings during P4.1 validation (18 Nov 2026), reproduced with invented wording.

Each test names the behaviour that was wrong before the fix: exact-day date ranges were not read, a period stated only
in the title was ignored, plural or question-style headings were not recognised, company boilerplate was read as role
requirements, "X or a willingness to learn" was read as X being mandatory, a posting listing Singapore among several
locations was blocked, an internship programme named only in the title was not recognised, a stated experience range
("0-2 years") was not compared with the owner's recorded experience, and CV file names repeated the employer.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from internpilot.pipeline.run import _title_part
from internpilot.screening.language import language_gate
from internpilot.screening.profile import InternshipProgramme, ScreeningProfile
from internpilot.screening.relevance import CandidateEvidence, EvidenceItem, score_relevance
from internpilot.screening.requirements import (
    CandidateConstraints,
    Programme,
    experience_check,
    location_check,
    period_check,
    role_check,
    skill_check,
    technical_needs,
)
from internpilot.screening.statements import heading_section, iter_statements

C = CandidateConstraints(
    availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master",
    degrees_held=frozenset({"bachelor"}), verified_languages=frozenset({"english"}), verified_skills=frozenset({"Excel"}),
    skill_levels={"Excel": "intermediate"}, not_held_skills=frozenset({"SQL", "Python"}), remote_ok=True,
    internship_programmes=(Programme("Acme", "Acme Launchpad", "https://example.com/jobs/1",
                                     "The Acme Launchpad is a six-month internship programme for students"),))


# ---- dates -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "outcome", "needle"), [
    ("The internship is a 6-month full-time programme (5 January 2027 - 10 July 2027).", "unknown", "TIMING CONFLICT: the stated period (Jan 2027 to Jul 2027) ends after"),
    ("The internship runs from 4 January 2027 to 25 June 2027.", "pass", "lies inside"),
    ("Our internship runs January 4, 2027 – June 25, 2027.", "pass", "lies inside"),
    ("The internship runs 7th July 2027 to 20th December 2027.", "fail", "TIMING CONFLICT: the stated period (Jul 2027 to Dec 2027) does not overlap"),
])
def test_exact_day_ranges_are_read(text: str, outcome: str, needle: str) -> None:
    c = period_check(text, C)
    assert c.outcome == outcome and needle in c.reason


def test_a_period_stated_only_in_the_title_is_used() -> None:
    no_dates = "Responsibilities\n- Prepare weekly reports.\nRequirements\n- Clear written English."
    assert "intake unknown" in period_check(no_dates, C).reason
    c = period_check(no_dates, C, title="Intern, Business Operations (Jan - Jun 2027)")
    assert (c.outcome, c.blocking) == ("pass", False) and "lies inside" in c.reason
    later = period_check(no_dates, C, title="Intern, Operations (Mar - Aug 2027)")
    assert later.blocking and later.reason.startswith("TIMING CONFLICT: ")


def test_half_year_wording_is_vague_not_a_date() -> None:
    c = period_check("This is our 1H2027 internship intake.", C)
    assert (c.outcome, c.blocking) == ("unknown", True) and "vague" in c.reason


# ---- headings and boilerplate ----------------------------------------------------------------------------------

@pytest.mark.parametrize(("line", "section"), [
    ("Nice to Haves:", "preferred"), ("Good to haves", "preferred"), ("Who are we looking for?", "required"),
    ("Skills And Abilities", "required"), ("Knowledge", "required"), ("Who May Apply", "required"),
    ("What will you do?", "responsibility"), ("As our Analytics Intern, you will", "responsibility"),
    ("About the Role:", "responsibility"), ("About Acme Launchpad", "about"), ("Why Acme", "about"),
    ("What You Will Gain:", "about"), ("Benefits", "about"), ("What is the selection process?", "about"),
    ("About you", "required"), ("Description", None),
])
def test_heading_sections(line: str, section: str | None) -> None:
    assert heading_section(line) == section


def test_tools_under_nice_to_haves_are_preferred_and_languages_too() -> None:
    text = "What We’re Looking For:\n- Working knowledge of Excel.\nNice to Haves:\n- Tableau dashboards.\n- Proficiency in Mandarin"
    needs = {n.skill: n.strength for n in technical_needs("Intern", text, C)}
    assert needs == {"Excel": "mandatory", "Tableau": "preferred"}
    gate = language_gate("Intern", text, ("english",))
    assert gate.result != "fail" and gate.preferred_not_held == ("chinese",)


def test_question_style_requirement_heading_makes_a_tool_mandatory() -> None:
    text = "Who are we looking for?\n- Strong in PowerPoint and Excel."
    needs = {n.skill: n for n in technical_needs("Intern", text, C)}
    assert needs["PowerPoint"].strength == "mandatory" and not needs["PowerPoint"].met
    assert skill_check(tuple(needs.values())).blocking


def test_or_willingness_to_learn_is_not_mandatory() -> None:
    text = "What We’re Looking For:\n- Working proficiency with spreadsheets; basic SQL or a clear willingness to learn quickly."
    needs = {n.skill: n.strength for n in technical_needs("Intern", text, C)}
    assert needs == {"Excel": "mandatory", "SQL": "preferred"}
    assert skill_check(technical_needs("Intern", text, C)).outcome == "pass"


def test_company_boilerplate_is_neither_a_requirement_nor_a_work_theme() -> None:
    text = ("Acme is the world's leading trading platform, trusted by 5 million traders. We build our tools in Python.\n"
            "About Acme Launchpad\nThe programme offers mentoring and partner events.\n"
            "Responsibilities\n- Prepare weekly KPI reports for the growth team.\n"
            "Why Acme\n- Remote-first, work-from-home arrangement.\n- Competitive salary.")
    sections = [(s.text[:24], s.section) for s in iter_statements(text, "Acme")]
    assert all(sec == "about" for t, sec in sections if "Prepare" not in t) and ("Prepare weekly KPI repor", "responsibility") in sections   # list markers are stripped (report 55)
    assert technical_needs("Intern", text, C, "Acme") == ()                       # Python in the blurb is not asked for
    ev = CandidateEvidence((EvidenceItem("S1", "Built weekly KPI dashboards", ("kpi",)),), {"general": 0.5})
    themes = [d["theme"] for d in score_relevance(employer="Acme", title="Intern", description=text, evidence=ev).dimensions[0].details]
    assert "data analysis and reporting" in themes                                 # from the role's own duty
    assert not {"trading, treasury and risk", "community and events", "partnerships and business development"} & set(themes)


# ---- location --------------------------------------------------------------------------------------------------

def test_singapore_among_several_locations_is_a_condition_not_a_block() -> None:
    c = location_check("Singapore; United Arab Emirates", "singapore", "Intern", "Responsibilities\n- Reports.", C)
    assert (c.outcome, c.blocking) == ("unknown", False) and "Singapore is one of the listed locations" in c.reason


def test_employer_remote_boilerplate_does_not_bring_a_role_abroad_to_singapore() -> None:
    text = "Responsibilities\n- Reports.\nWhy Acme\n- Remote-first, work-from-home arrangement."
    assert location_check("Dubai", "elsewhere", "Intern", text, C, "Acme").outcome == "fail"
    role_remote = "Requirements\n- Based in the UAE or able to work effectively on a UAE-aligned schedule (remote)."
    c = location_check("Dubai", "elsewhere", "Intern", role_remote, C, "Acme")
    assert (c.outcome, c.blocking) == ("unknown", False) and "working hours tied to another location" in c.reason


def test_working_hours_tied_to_another_place_is_carried_as_a_condition() -> None:
    text = "Requirements\n- Based in the UAE or able to work effectively on a UAE-aligned schedule (remote)."
    c = location_check("Hong Kong; Singapore", "singapore", "Intern", text, C, "Acme")
    assert (c.outcome, c.blocking) == ("unknown", False)
    assert "the role is described as remote" in c.reason and "UAE-aligned schedule" in c.reason


# ---- internship programmes -------------------------------------------------------------------------------------

def test_a_recorded_internship_programme_in_the_title_settles_the_role_type() -> None:
    desc = "Responsibilities\n- Grow the partner network.\nRequirements\n- Clear written English."
    assert role_check("Acme Launchpad - Partnerships", desc, "unknown").blocking            # without the record
    c = role_check("Acme Launchpad - Partnerships", desc, "unknown", "Acme", C)
    assert (c.outcome, c.blocking) == ("pass", False) and "https://example.com/jobs/1" in c.reason
    assert role_check("Acme Launchpad - Partnerships", desc, "unknown", "Other Co", C).blocking  # another employer
    full_time = role_check("Senior Manager, Acme Launchpad", desc, "unknown", "Acme", C)
    assert full_time.outcome == "fail"                                                      # an explicit title still wins


def test_programme_records_need_an_https_source_and_a_quote() -> None:
    ok = InternshipProgramme(employer="Acme", title_contains="Acme Launchpad", source_url="https://example.com/j/1",
                             source_quote="The Acme Launchpad is a six-month internship programme")
    assert ok.title_contains == "Acme Launchpad"
    for bad in ({"source_url": "http://example.com"}, {"source_quote": "short"}, {"title_contains": "Ac"}):
        with pytest.raises(ValidationError):
            InternshipProgramme(**{**ok.model_dump(), **bad})


# ---- experience range ------------------------------------------------------------------------------------------

LOOKING = "What We're Looking For:\n"


def test_an_explicit_range_the_record_exceeds_is_a_mismatch_that_waits_for_the_owner() -> None:
    jd = LOOKING + "0–2 years of experience (internships count) in operations, growth or a related function.\nStrong attention to detail."
    chk = experience_check(jd, replace(C, experience_years=6), "Acme")
    assert chk is not None and chk.id == "R-EXPERIENCE" and chk.outcome == "unknown" and chk.blocking
    assert chk.reason.startswith("EXPERIENCE RANGE MISMATCH: the posting asks for 0–2 years") and "at least 6 years" in chk.reason
    assert "never shortens or hides" in (chk.action or "")
    up_to = experience_check("Requirements:\nUp to 2 years of work experience in analytics.", replace(C, experience_years=6))
    assert up_to is not None and up_to.blocking and "0–2 years" in up_to.reason


@pytest.mark.parametrize(("text", "outcome", "blocking"), [
    ("Requirements:\nAt least 8 years of professional experience in sales.", "unknown", True),     # below a minimum
    ("Requirements:\n1-3 years of relevant experience.", "unknown", True),                         # above a maximum
    ("Requirements:\n8+ years of experience in sales is preferred.", "unknown", False),            # a preference: open point
    ("Requirements:\nIdeally 0-2 years of experience.", "unknown", False),
    ("Requirements:\n2+ years of experience in growth or operations.", "pass", False),
    ("Requirements:\n3-8 years of experience.", "pass", False),
])
def test_stated_ranges_and_preferred_wording(text: str, outcome: str, blocking: bool) -> None:
    chk = experience_check(text, replace(C, experience_years=6))
    assert chk is not None and (chk.outcome, chk.blocking) == (outcome, blocking)


def test_the_employers_own_words_can_support_another_reading_of_the_range() -> None:
    jd = (LOOKING + "0-2 years of experience in operations.\n"
          "Candidates with more experience are also welcome to apply.")
    chk = experience_check(jd, replace(C, experience_years=6), "Acme")
    assert chk is not None and chk.outcome == "unknown" and not chk.blocking and "the employer states" in chk.reason


def test_company_history_duties_and_nice_to_haves_are_not_experience_requirements() -> None:
    jd = ("Acme has more than 10 years of experience in payments across Asia.\n"
          "What you'll do:\n- Support clients with 5+ years of trading experience.\n"
          "Nice to haves:\n- 3+ years of experience in fintech.")
    assert experience_check(jd, replace(C, experience_years=1), "Acme") is None


def test_an_unrecorded_experience_waits_for_the_owner_and_older_profiles_keep_their_fingerprint() -> None:
    chk = experience_check(LOOKING + "0-1 years of experience.", C)
    assert chk is not None and chk.outcome == "unknown" and chk.blocking and chk.reason.startswith("EXPERIENCE NOT RECORDED")
    data = json.loads((Path(__file__).resolve().parents[1] / "fixtures_v2" / "profile_synthetic.json").read_text())
    data.pop("experience_years", None)
    before = ScreeningProfile(**data)
    assert before.sha256() == ScreeningProfile(**data, experience_years=None).sha256()
    assert ScreeningProfile(**data, experience_years=3).sha256() != before.sha256()
    assert ScreeningProfile(**data, experience_years=3).constraints().experience_years == 3


def test_a_high_score_never_overrides_an_explicit_experience_requirement(v2_profile, v2_evidence, v2_cases) -> None:
    from datetime import UTC, datetime

    from internpilot.pipeline.policy import decide
    from internpilot.screening.decision import Posting, screen

    case = v2_cases["affiliate_bd_remote_first"]["posting"]
    desc = case["description"] + "\nWhat we're looking for:\n0-2 years of experience in growth or partnerships."
    p = Posting(key="k1", employer=case["employer"], title=case["title"], description=desc, location=case["location"],
                location_signal=case["location_signal"], internship_type="internship", status="open", jd_verified=True,
                jd_snapshot_sha256="a" * 64, source_url=case["url"])
    prof = v2_profile.model_copy(update={"experience_years": 6})
    s = screen(p, prof, v2_evidence, datetime(2026, 11, 19, 1, 0, tzinfo=UTC))
    d = decide(s.to_candidate())
    assert (s.relevance.score or 0) >= 80 and s.eligibility == "needs_confirmation"            # the score stays high ...
    assert d.state.value == "NEEDS_CONFIRMATION" and not d.auto_tailor                         # ... and changes nothing
    assert any(b.startswith("EXPERIENCE RANGE MISMATCH") for b in s.blocking)


@pytest.mark.parametrize(("employer", "title", "expected"), [
    ("Acme", "Acme Launchpad - Growth Operations", "Launchpad - Growth Operations"),
    ("Acme", "Acme: Product Intern", "Product Intern"),
    ("Acme", "Product Intern", "Product Intern"),
    ("Acme Pay", "Acme Payroll Intern", "Acme Payroll Intern"),          # not the employer name followed by a separator
])
def test_file_names_do_not_repeat_the_employer(employer: str, title: str, expected: str) -> None:
    assert _title_part(employer, title) == expected

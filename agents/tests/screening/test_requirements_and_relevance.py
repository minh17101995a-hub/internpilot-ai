"""Requirement checks, relevance scoring and the composed screening decision. Fictional candidate and postings."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime

import pytest

from internpilot.pipeline.policy import decide
from internpilot.pipeline.state import State
from internpilot.screening.decision import Posting, screen
from internpilot.screening.relevance import (
    WEIGHTS,
    CandidateEvidence,
    EvidenceItem,
    classify_family,
    classify_industry,
    score_relevance,
    terms_for_cv,
)
from internpilot.screening.requirements import (
    CandidateConstraints,
    degree_check,
    location_check,
    period_check,
    role_check,
    skill_check,
    statement_checks,
    technical_needs,
)

NOW = datetime(2026, 11, 19, 1, 0, tzinfo=UTC)
C = CandidateConstraints(
    availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master",
    degrees_held=frozenset({"bachelor"}), expected_graduation=(2027, 8), verified_languages=frozenset({"english"}),
    verified_skills=frozenset({"Excel", "Generative AI tools"}), skill_levels={"Excel": "intermediate"},
    not_held_skills=frozenset({"SQL", "Python"}), remote_ok=True, school_approval="owner_reported")


def posting(description: str | None, **kw: object) -> Posting:
    base: dict[str, object] = {
        "key": "greenhouse:acme:1", "employer": "Acme Pay", "title": "Product Intern", "description": description,
        "location": "Singapore", "location_signal": "singapore", "status": "open", "jd_verified": description is not None,
        "jd_snapshot_sha256": hashlib.sha256(description.encode()).hexdigest() if description else None}
    base.update(kw)
    return Posting(**base)  # type: ignore[arg-type]


# ---- period ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "outcome", "blocking", "needle"), [
    ("The internship runs from January 2027 to June 2027.", "pass", False, "lies inside"),
    ("The internship runs from February 2027 to May 2027.", "pass", False, "lies inside"),
    ("The internship runs from January 2027 to July 2027.", "unknown", True, "ends after"),
    ("The internship runs from December 2026 to May 2027.", "unknown", True, "starts before"),
    ("The internship runs from July 2027 to December 2027.", "fail", True, "does not overlap"),
    ("This is a 12-month internship programme.", "unknown", True, "at least 52 weeks"),
    ("We are hiring a product intern to join the team.", "unknown", False, "intake unknown"),
])
def test_period_check(text: str, outcome: str, blocking: bool, needle: str) -> None:
    c = period_check(text, C)
    assert (c.outcome, c.blocking) == (outcome, blocking) and needle in c.reason


def test_period_boundary_month_needs_whole_month_availability() -> None:
    partial = CandidateConstraints(availability_start=date(2027, 1, 15), availability_end=date(2027, 6, 30), degree_level="master")
    c = period_check("The internship runs from January 2027 to June 2027.", partial)
    assert (c.outcome, c.blocking) == ("unknown", True) and "partly available" in c.reason
    assert period_check(None, C).outcome == "unknown" and period_check(None, C).blocking


# ---- degree ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "outcome", "needle"), [
    ("Currently pursuing a Bachelor's or Master's degree in Business.", "pass", "names master's-level students"),
    ("Open to undergraduate and postgraduate students.", "pass", "names master's-level students"),
    ("Currently pursuing a Bachelor's degree in Business or Finance.", "unknown", "does not say whether master's students"),
    ("You are a penultimate-year student.", "unknown", "does not say whether master's students"),
    ("This programme is for undergraduates only.", "fail", "restricted to bachelor students only"),
    ("This role is not open to postgraduate students.", "fail", "not open to master's-level students"),
    ("Bachelor's degree in Business, Economics or a related field.", "pass", "which you hold"),
    ("A PhD in Computer Science is required.", "unknown", "not on your record as completed"),
    ("Students of all levels are welcome to apply.", "pass", "all levels"),
    ("We value curiosity and ownership.", "pass", "no degree-level restriction"),
])
def test_degree_check(text: str, outcome: str, needle: str) -> None:
    c = degree_check("Product Intern", text, C)
    assert c.outcome == outcome and needle in c.reason
    assert c.blocking is (outcome != "pass")


# ---- technical skills -----------------------------------------------------------------------------------------

def test_mandatory_skill_not_on_record_blocks_and_is_named() -> None:
    needs = technical_needs("Intern", "Requirements\n- Python is essential for this role.\n- Strong Excel skills.", C)
    by = {n.skill: n for n in needs}
    assert by["Python"].strength == "mandatory" and not by["Python"].met and by["Python"].recorded_not_held
    assert by["Excel"].strength == "mandatory" and by["Excel"].met
    c = skill_check(needs)
    assert (c.outcome, c.blocking) == ("unknown", True) and "Python (recorded as not held)" in c.reason and "Excel" not in c.reason


def test_preferred_example_and_context_mentions_never_block() -> None:
    text = ("Responsibilities\n- Build reports in Tableau.\n\nNice to have\n- SQL is a plus.\n\n"
            "Requirements\n- Experience with a data tool such as Power BI or Looker.\n- Comfortable with Excel.")
    needs = {n.skill: n for n in technical_needs("Intern", text, C)}
    assert needs["SQL"].strength == "preferred" and needs["Tableau"].strength == "expected"
    assert needs["Power BI"].strength == "example" and needs["Excel"].strength == "mandatory"
    assert skill_check(tuple(needs.values())).outcome == "pass"
    assert technical_needs("Intern", "Python is not required for this role.", C) == ()
    assert skill_check(()).reason == "the posting names no mandatory tool or technical skill"


def test_a_skill_is_never_inferred_and_level_matters() -> None:
    # a verified tool family does not cover its neighbours: Databricks is not Spark, Excel is not VBA
    c2 = CandidateConstraints(availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master",
                              verified_skills=frozenset({"Databricks", "Excel"}), skill_levels={"Excel": "intermediate"})
    needs = {n.skill: n for n in technical_needs("Intern", "Requirements\n- Spark is required.\n- Advanced Excel is required.", c2)}
    assert not needs["Spark"].met and not needs["Excel"].met and "advanced" in needs["Excel"].note
    with pytest.raises(ValueError, match="unknown skill keys"):
        CandidateConstraints(availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master",
                             verified_skills=frozenset({"Telepathy"}))
    with pytest.raises(ValueError, match="both verified and recorded as not held"):
        CandidateConstraints(availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master",
                             verified_skills=frozenset({"SQL"}), not_held_skills=frozenset({"SQL"}))


def test_using_some_ai_tools_never_implies_other_ai_skills() -> None:
    text = ("Requirements\n- Experience with Microsoft Copilot is required.\n- Experience fine-tuning LLMs is required.\n"
            "- Familiarity with generative AI tools is required.")
    needs = {n.skill: n for n in technical_needs("Intern", text, C)}
    assert needs["Generative AI tools"].met                                   # on the record (C verifies the category)
    assert not needs["Microsoft Copilot"].met and not needs["LLM development / prompt engineering"].met
    gaps = skill_check(tuple(needs.values()))
    assert gaps.blocking and "Microsoft Copilot" in gaps.reason and "LLM development" in gaps.reason


# ---- statements the owner must review -------------------------------------------------------------------------

def test_work_authorisation_is_never_answered_by_the_system() -> None:
    plain = {c.id: c for c in statement_checks("We build payment products.", C)}
    assert plain["R-AUTH"].outcome == "unknown" and plain["R-AUTH"].blocking is False
    assert plain["R-SCHOOL"].outcome == "unknown" and "reported by you, not as a document" in plain["R-SCHOOL"].reason
    stated = {c.id: c for c in statement_checks("Open only to Singapore Citizens and Permanent Residents.", C)}
    assert stated["R-AUTH"].outcome == "unknown" and stated["R-AUTH"].blocking is True
    assert all(c.outcome != "pass" for c in (plain["R-AUTH"], plain["R-SCHOOL"], stated["R-AUTH"]))


def test_school_academic_cohort_and_clearance_statements_block() -> None:
    text = ("The internship must be credit-bearing. Minimum CGPA of 3.5. Graduating between December 2027 and June 2028. "
            "A security clearance is required.")
    got = {c.id: c for c in statement_checks(text, C)}
    assert {k for k, c in got.items() if c.blocking} == {"R-SCHOOL", "R-ACADEMIC", "R-COHORT", "R-CLEARANCE"}
    assert "outside the stated cohort" in got["R-COHORT"].reason
    inside = {c.id: c for c in statement_checks("Graduating between June 2027 and December 2027.", C)}
    assert inside["R-COHORT"].outcome == "pass"


def test_role_and_location() -> None:
    assert role_check("Product Intern", "An internship in the product team.").outcome == "pass"
    assert role_check("Senior Product Manager", "A full-time permanent role.").outcome == "fail"
    assert location_check("Singapore", "singapore", "Intern", "Based in Singapore.", C).outcome == "pass"
    remote = location_check("Remote - Asia", "remote_unspecified", "Intern", "Remote-first.", C)
    assert (remote.outcome, remote.blocking) == ("unknown", False) and "hiring entity" in remote.reason
    no_remote = CandidateConstraints(availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master")
    assert location_check("Remote - Asia", "remote_unspecified", "Intern", "Remote-first.", no_remote).blocking is True
    assert location_check("Jakarta", "elsewhere", "Intern", "Based in Jakarta.", C).outcome == "fail"


# ---- relevance ------------------------------------------------------------------------------------------------

EV = CandidateEvidence(
    statements=(EvidenceItem("S1", "Defined product requirements and acceptance criteria", ("product", "requirements")),
                EvidenceItem("S2", "Launched two onboarding features", ("launch", "product")),
                EvidenceItem("S3", "Scaled a partner referral program", ("partnerships",))),
    track_weights={"product": 1.0, "sales": 0.5}, industries={"fintech and payments": ("E1",)},
    adjacent_industries=("digital assets",))


def test_weights_sum_to_100_and_families_are_classified() -> None:
    assert sum(WEIGHTS.values()) == 100
    assert classify_family("Product Data Analyst Intern") == "analytics_ai"
    assert classify_family("Affiliate Business Development Intern") == "bd_partnerships"
    assert classify_family("Business Management Intern") == "strategy_ops"
    assert classify_family("Digital Marketing Intern") == "marketing_growth"
    assert classify_family("Sales Intern") == "sales" and classify_family("Product Intern") == "product"
    assert classify_family("Intern") == "general"
    assert classify_industry("Acme Pay", "Intern", "A payments fintech.")[0] == "fintech and payments"
    assert classify_industry("Acme", "Intern", "We do things.")[0] is None


def test_score_is_explained_and_only_uses_supplied_evidence() -> None:
    jd = "Responsibilities\n- Write product requirements for new features.\n- Support product launches.\n- Prospect new sales leads."
    r = score_relevance(employer="Acme Pay", title="Product Intern", description=jd + "\nAcme is a payments fintech.", evidence=EV)
    by = {d.id: d for d in r.dimensions}
    assert r.score is not None and 0 <= r.score <= 100 and r.family == "product" and r.industry == "fintech and payments"
    assert by["career_alignment"].raw == 100.0 and by["industry_advantage"].raw == 100.0
    assert "no approved evidence for: sales and account work" in by["evidence_match"].reason
    assert set(by["evidence_match"].evidence) <= {"S1", "S2", "S3"}
    assert "not a chance of an interview or an offer" in r.note
    assert round(sum(d.weighted or 0 for d in r.dimensions), 1) == r.score
    none = score_relevance(employer="Acme Pay", title="Product Intern", description=jd,
                           evidence=CandidateEvidence((), {"product": 1.0}))
    assert {d.id: d for d in none.dimensions}["evidence_match"].raw == 0.0          # no evidence, no credit
    tags = terms_for_cv(r)
    assert tags["requirements"] > 0 and tags["launch"] > 0 and all(isinstance(v, float) for v in tags.values())


def test_title_only_score_is_capped_and_deterministic() -> None:
    a = score_relevance(employer="Acme Pay", title="Product Launch Intern", description=None, evidence=EV)
    b = score_relevance(employer="Acme Pay", title="Product Launch Intern", description=None, evidence=EV)
    assert a == b and a.title_only and a.capped and a.score == 60.0
    # a title that names no work theme cannot be scored at all: no number is made up
    assert score_relevance(employer="Acme Pay", title="Intern", description=None, evidence=EV).score is None
    with pytest.raises(ValueError, match="unknown role families"):
        CandidateEvidence((), {"astronaut": 1.0})


# ---- composed decision ----------------------------------------------------------------------------------------

def test_unknown_is_never_eligible(v2_profile, v2_evidence) -> None:
    s = screen(posting(None), v2_profile, v2_evidence, NOW)
    assert s.eligibility == "source_limited" and not s.jd_verified
    assert decide(s.to_candidate()).state == State.SOURCE_LIMITED
    # a description without a snapshot hash is not a verified JD either
    s2 = screen(posting("An internship in the product team.", jd_snapshot_sha256=None), v2_profile, v2_evidence, NOW)
    assert s2.eligibility == "source_limited"
    unclear = screen(posting("An internship. You will support our Mandarin-speaking clients."), v2_profile, v2_evidence, NOW)
    assert unclear.eligibility in ("needs_confirmation", "ineligible") and unclear.eligibility != "clear"


def test_hard_conflict_overrides_a_high_score(v2_profile, v2_evidence, v2_cases) -> None:
    p = v2_cases["product_data_analyst_mandarin_sql"]["posting"]
    s = screen(posting(p["description"], title=p["title"], employer=p["employer"]), v2_profile, v2_evidence, NOW)
    cand = s.to_candidate()
    assert s.eligibility == "ineligible" and "Mandarin/Chinese" in s.hard_conflicts[0]
    high = type(cand)(**{**cand.__dict__, "score": 99.0})
    assert decide(high).state == State.INELIGIBLE and decide(high).auto_tailor is False


def test_owner_exclusion_is_a_preference_not_ineligibility(v2_profile, v2_evidence) -> None:
    jd = "An internship in the product team.\nRequirements\n- Clear written English."
    s = screen(posting(jd, employer="Zeta Clips"), v2_profile, v2_evidence, NOW)
    assert s.owner_excluded and s.eligibility != "ineligible" and not s.hard_conflicts
    d = decide(s.to_candidate())
    assert d.state == State.ARCHIVED and "not an eligibility finding" in d.reasons[0]


def test_screening_is_reproducible_and_carries_no_private_text(v2_profile, v2_evidence, v2_registry, v2_cases) -> None:
    p = v2_cases["product_intern_intake_unknown"]["posting"]
    a = screen(posting(p["description"], employer=p["employer"]), v2_profile, v2_evidence, NOW)
    b = screen(posting(p["description"], employer=p["employer"]), v2_profile, v2_evidence, NOW)
    assert a.sha256() == b.sha256() and a.as_dict() == b.as_dict()
    blob = str(a.as_dict())
    assert v2_registry.header.contact not in blob and v2_registry.header.name not in blob
    assert all(s.text not in blob for s in v2_registry.statements)          # evidence is referenced by id only
    with pytest.raises(ValueError, match="timezone-aware"):
        screen(posting(p["description"]), v2_profile, v2_evidence, datetime(2026, 11, 19))

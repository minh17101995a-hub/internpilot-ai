"""Requirement parsing (report 55, findings 3 and 4): list markers, duties versus qualifications, the noun "needs",
a "Skills for Success" heading, LLM tool use versus LLM development, and OR groups versus AND lists.

All posting wording here is synthetic and paraphrased; no real posting text.
"""

from __future__ import annotations

from datetime import date

import pytest

from internpilot.eligibility.skills import mention_level
from internpilot.screening.requirements import CandidateConstraints, skill_check, technical_needs
from internpilot.screening.statements import heading_section, iter_statements

C = CandidateConstraints(
    availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master",
    verified_skills=frozenset({"Excel", "Generative AI tools"}), skill_levels={"Excel": "intermediate"},
    not_held_skills=frozenset({"SQL", "Python"}))
NONE_VERIFIED = CandidateConstraints(availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30),
                                     degree_level="master")

DUTY = "- Drive quick experiments that build internal helpers with LLMs for business needs."
POSTING5_LIKE = ("About the team\nOur team builds AI products for enterprise clients.\n\n"
                 "What you'll do\n" + DUTY + "\n- Run demos for stakeholders.\n\n"
                 "Skills for Success:\n- Practical, hands-on use of AI tools and LLMs in daily work.\n- Clear written communication.")


def needs(text: str, c: CandidateConstraints = C) -> dict[str, tuple[str, bool, str]]:
    return {n.skill: (n.strength, n.met, n.group) for n in technical_needs("Intern", text, c, "Acme")}


@pytest.mark.parametrize("marker", ["- ", "• ", "* ", "– ", "· "])
def test_a_responsibility_bullet_is_a_duty_whatever_its_list_marker(marker: str) -> None:
    text = "What you'll do\n" + marker + DUTY[2:]
    got = needs(text)
    assert got["LLM development / prompt engineering"][0] == "expected"       # building with models: development, a duty
    assert skill_check(technical_needs("Intern", text, C, "Acme")).blocking is False
    st = next(iter_statements(text, "Acme"))
    assert st.text.startswith("Drive") and st.section == "responsibility"


def test_an_imperative_bullet_outside_any_section_is_a_duty_too() -> None:
    got = needs("- Analyse campaign data in SQL for the regional team.")
    assert got["SQL"][0] == "expected"


@pytest.mark.parametrize(("text", "level"), [
    ("Analyse spreadsheets in Excel to meet business needs", "responsibility"),
    ("Work with Excel to support customer needs", "responsibility"),
    ("You need SQL for daily reporting", "required"),
    ("You'll need SQL from day one", "required"),
    ("Candidates need SQL", "required"),
    ("SQL is needed for this role", "required"),
    ("The intern needs to know SQL", "required"),
])
def test_the_noun_needs_is_not_a_requirement_cue(text: str, level: str) -> None:
    m = text.lower().find("sql") if "sql" in text.lower() else text.lower().find("excel")
    assert mention_level(text, m)[0] == level


@pytest.mark.parametrize("heading", ["Skills for Success", "Skills for Success:", "Key skills for success",
                                     "- Skills needed for success:", "Skills required for success"])
def test_skills_for_success_is_a_qualifications_heading(heading: str) -> None:
    assert heading_section(heading.lstrip("- ")) == "required"
    sections = [s.section for s in iter_statements(heading + "\n- Proficiency in Excel.", "Acme")]
    assert sections == ["required"]


def test_hands_on_use_of_llms_is_tool_use_met_by_verified_ai_tools() -> None:
    text = "Skills for Success:\n- Practical, hands-on use of AI tools and LLMs in daily work."
    got = needs(text)
    assert got["Generative AI tools"] == ("mandatory", True, "")
    assert "LLM development / prompt engineering" not in got
    assert skill_check(technical_needs("Intern", text, C, "Acme")).outcome == "pass"
    assert needs("Requirements\n- Familiarity with large language models.")["Generative AI tools"][:2] == ("mandatory", True)


@pytest.mark.parametrize("text", ["Requirements\n- Experience building and fine-tuning LLMs.",
                                  "Requirements\n- Prompt engineering for LLM products.",
                                  "Requirements\n- Experience training LLMs on domain data.",
                                  "Requirements\n- Knowledge of LLMs."])
def test_llm_development_stays_a_development_requirement(text: str) -> None:
    got = needs(text)
    assert got["LLM development / prompt engineering"][:2] == ("mandatory", False)
    assert skill_check(technical_needs("Intern", text, C, "Acme")).blocking is True


def test_the_qualifications_section_of_a_posting_5_like_role_is_evaluated_not_skipped() -> None:
    got = needs(POSTING5_LIKE)
    assert got["Generative AI tools"] == ("mandatory", True, "")             # read from Skills for Success
    assert got["LLM development / prompt engineering"][0] == "expected"     # the duty bullet, not a qualification
    assert skill_check(technical_needs("Intern", POSTING5_LIKE, C, "Acme")).outcome == "pass"
    gap = POSTING5_LIKE + "\n- Proficiency in SQL."                          # a genuine mandatory item stays mandatory
    chk = skill_check(technical_needs("Intern", gap, C, "Acme"))
    assert chk.blocking is True and "SQL (recorded as not held)" in chk.reason


def test_an_or_group_is_met_by_one_verified_member() -> None:
    text = "Requirements\n- Familiarity with one or more of the following: Excel, SQL, Python, Power BI or AI tools."
    got = needs(text)
    group = "one of: SQL, Python, Excel, Power BI, Generative AI tools"
    assert got["Excel"] == ("mandatory", True, group) and got["Generative AI tools"] == ("mandatory", True, group)
    assert {got[k] for k in ("SQL", "Python", "Power BI")} == {("example", False, group)}
    chk = skill_check(technical_needs("Intern", text, C, "Acme"))
    assert (chk.outcome, chk.blocking) == ("pass", False)


@pytest.mark.parametrize("text", ["Requirements\n- Familiarity with one or more of: SQL, Python, Tableau.",
                                  "Requirements\n- Experience with at least one of SQL or Python.",
                                  "Requirements\n- Proficiency in any of SQL, Python or Tableau.",
                                  "Requirements\n- Proficiency in either SQL or Python."])
def test_an_or_group_with_no_verified_member_is_one_blocking_item(text: str) -> None:
    chk = skill_check(technical_needs("Intern", text, NONE_VERIFIED, "Acme"))
    assert chk.blocking is True
    assert chk.reason.count("none on your record") == 1 and "one of: SQL" in chk.reason


def test_and_lists_examples_and_standalone_requirements_are_unchanged() -> None:
    both = skill_check(technical_needs("Intern", "Requirements\n- Proficiency in SQL and Python.", C, "Acme"))
    assert both.blocking and "SQL (recorded as not held)" in both.reason and "Python (recorded as not held)" in both.reason
    examples = needs("Requirements\n- Experience with BI tools such as Tableau or Power BI.")
    assert {examples[k][0] for k in ("Tableau", "Power BI")} == {"example"}
    mixed = ("Requirements\n- Familiarity with one or more of: Excel, SQL.\n- Proficiency in SQL is required.")
    chk = skill_check(technical_needs("Intern", mixed, C, "Acme"))
    assert chk.blocking is True and "SQL" in chk.reason                       # the separate SQL requirement still counts
    assert needs(mixed)["SQL"][2] == ""


def test_a_group_member_met_elsewhere_keeps_the_group_met() -> None:
    text = "Requirements\n- Either Python or Excel at a working level."
    got = needs(text)
    assert got["Excel"][1] is True and got["Python"][0] == "example"
    assert skill_check(technical_needs("Intern", text, C, "Acme")).outcome == "pass"

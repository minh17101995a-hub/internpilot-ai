"""G10 language gate: mandatory language outside the verified record excludes; preferred never does; unclear stays unknown."""

from __future__ import annotations

import pytest

from internpilot.screening.language import find_language_requirements, language_gate

HELD = ["Vietnamese (native)", "English (professional)"]

MANDATORY = [
    "Bilingual English/Mandarin is required; digital marketing experience in tech or e-commerce.",
    "Proficiency in English and Chinese to communicate with English and Chinese-speaking clients.",
    "Professional written and verbal communication in English and Chinese.",
    "Fluent in both English and Mandarin.",
    "Strong bilingual communication in English and Mandarin.",
    "Bilingual English/Mandarin; Excel (Pivot, Vlookup) or Google Sheets.",
    "Proficiency in Mandarin is required to liaise with Chinese-speaking counterparts.",
    "Must be able to speak Mandarin.",
    "Requirements\n- Degree in Business\n- English and Mandarin are both required",
]


@pytest.mark.parametrize("text", MANDATORY)
def test_mandatory_chinese_outside_the_record_fails(text: str) -> None:
    g = language_gate("Operations Intern", text, HELD)
    assert g.result == "fail", g
    assert "chinese" in g.unmet_mandatory
    assert g.reason.startswith("LANGUAGE REQUIREMENT NOT MET")
    assert all(len(f.excerpt) <= 180 for f in g.findings)


PASSES = [
    # an affiliate business-development wording: English mandatory and held, other languages an advantage only
    (
        "Fluency in English is required to be able to coordinate with overseas partners and stakeholders. "
        "Additional languages would be an advantage"
    ),
    "English is required, Mandarin is a plus.",
    "Mandarin would be an advantage.",
    "Knowledge of Mandarin is preferred but not required.",
    "No Mandarin required.",
    "Familiarity with the Chinese market and Greater China consumer trends.",
    "Bilingual candidates preferred.",
    "Experience in the Chinese market is required.",
    "Excellent verbal and written communication skills.",
    "Nice to have\n- Conversational Mandarin\n- Experience with CRM tools",
]


@pytest.mark.parametrize("text", PASSES)
def test_preferred_or_absent_language_never_excludes(text: str) -> None:
    g = language_gate("Business Development Intern", text, HELD)
    assert g.result == "pass", g
    assert not g.unmet_mandatory


def test_preferred_language_not_held_is_reported() -> None:
    g = language_gate("Intern", "Mandarin would be an advantage.", HELD)
    assert g.preferred_not_held == ("chinese",)
    assert "preferred only" in g.reason


@pytest.mark.parametrize("text", ["Support our Chinese-speaking clients across the region.", "Must be bilingual."])
def test_unclear_statement_is_unknown_not_pass_and_not_fail(text: str) -> None:
    g = language_gate("Intern", text, HELD)
    assert g.result == "unknown", g
    assert g.action


def test_title_naming_a_speaking_requirement_is_mandatory() -> None:
    g = language_gate("Customer Success Intern (Mandarin Speaking)", "Help customers with onboarding.", HELD)
    assert g.result == "fail" and g.findings[0].where == "title"


def test_missing_description_is_unknown() -> None:
    assert language_gate("Product Intern", None, HELD).result == "unknown"
    assert language_gate("Product Intern", "   ", HELD).description_available is False


def test_candidate_who_holds_the_language_passes() -> None:
    g = language_gate("Intern", "Fluent in both English and Mandarin.", [*HELD, "Mandarin (business)"])
    assert g.result == "pass"


def test_mandatory_english_is_met_by_the_record() -> None:
    f = find_language_requirements("Intern", "Fluency in English is required.")
    assert [(x.family, x.strength) for x in f] == [("english", "mandatory")]
    assert language_gate("Intern", "Fluency in English is required.", HELD).result == "pass"


def test_mandatory_wins_over_preferred_for_the_same_language() -> None:
    text = "Mandarin is a plus for some teams.\nFluency in Mandarin is required for this role."
    assert language_gate("Intern", text, HELD).result == "fail"


def test_output_is_deterministic_and_serialisable() -> None:
    text = MANDATORY[1] + "\nJapanese is a plus."
    a, b = language_gate("Intern", text, HELD).as_dict(), language_gate("Intern", text, HELD).as_dict()
    assert a == b and a["gate"] == "G10"
    assert [f["family"] for f in a["findings"]] == sorted(f["family"] for f in a["findings"])  # type: ignore[index, union-attr]

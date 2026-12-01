"""Credit-bearing status (report 55, finding 1): an optional, structured profile fact that settles a credit-only school
condition. Endorsement letters and leaves of absence still wait for the owner; duration stays a separate check.
Fictional candidate and paraphrased, synthetic posting wording only.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from internpilot.screening.profile import ScreeningProfile, load_profile
from internpilot.screening.requirements import CandidateConstraints, period_check, statement_checks

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures_v2" / "profile_synthetic.json"
# the synthetic profile's fingerprint computed by the reviewed export bcab860 (report 54, rehearsal trace A):
# the new optional field must not change it
SYNTHETIC_FINGERPRINT_BEFORE = "fed8c277dc0c218b227761a3a656f2f94f4f6721b9cee422a689bfec951e77a7"

C = CandidateConstraints(availability_start=date(2027, 1, 1), availability_end=date(2027, 6, 30), degree_level="master",
                         school_approval="owner_reported")
CREDIT_ONLY = "Requirements\n- Applicants must be enrolled in a credit-bearing internship programme with their university."
FOR_CREDIT = "Requirements\n- The internship is offered for academic credit only."
ENDORSE = "Requirements\n- A school endorsement letter is required before the start date."
LEAVE = "Requirements\n- Students on a leave of absence from their studies are welcome to apply."
BOTH = "Requirements\n- A credit-bearing internship with a letter of support from your university."
DURATION = "Programme\n- The placement is credit-bearing, lasts 10 to 12 weeks and opens in March 2027."
DURATION_TITLE = "Intern (Mar - May 2027)"


def school(description: str, c: CandidateConstraints = C):
    return next(x for x in statement_checks(description, c) if x.id == "R-SCHOOL")


def test_the_synthetic_profile_keeps_its_fingerprint() -> None:
    p = load_profile(FIXTURE)
    assert p.credit_bearing == "unknown"
    assert p.sha256() == SYNTHETIC_FINGERPRINT_BEFORE


def test_unknown_is_left_out_of_the_fingerprint_and_a_recorded_status_is_not(tmp_path: Path) -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    explicit = ScreeningProfile.model_validate({**data, "credit_bearing": "unknown"})
    assert explicit.sha256() == SYNTHETIC_FINGERPRINT_BEFORE
    confirmed = ScreeningProfile.model_validate({**data, "credit_bearing": "owner_confirmed"})
    documented = ScreeningProfile.model_validate({**data, "credit_bearing": "documented"})
    assert len({SYNTHETIC_FINGERPRINT_BEFORE, confirmed.sha256(), documented.sha256()}) == 3
    assert confirmed.constraints().credit_bearing == "owner_confirmed"
    with pytest.raises(ValueError):
        ScreeningProfile.model_validate({**data, "credit_bearing": "assumed"})


def test_a_credit_only_condition_blocks_while_the_status_is_unknown() -> None:
    for text in (CREDIT_ONLY, FOR_CREDIT):
        chk = school(text)
        assert (chk.outcome, chk.blocking) == ("unknown", True)
        assert "credit-bearing status is not recorded" in chk.reason


@pytest.mark.parametrize(("status", "words"), [("owner_confirmed", "confirmed by you"), ("documented", "with a document")])
def test_a_recorded_status_turns_a_credit_only_condition_into_a_non_blocking_note(status: str, words: str) -> None:
    c = replace(C, credit_bearing=status)  # type: ignore[arg-type]
    for text in (CREDIT_ONLY, FOR_CREDIT):
        chk = school(text, c)
        assert (chk.outcome, chk.blocking) == ("unknown", False)       # never a "pass": it stays visible to the owner
        assert words in chk.reason and "duration is checked separately" in chk.reason


@pytest.mark.parametrize("text", [ENDORSE, LEAVE, BOTH])
def test_endorsement_letters_and_leave_of_absence_block_even_when_credit_is_confirmed(text: str) -> None:
    for status in ("unknown", "owner_confirmed", "documented"):
        chk = school(text, replace(C, credit_bearing=status))  # type: ignore[arg-type]
        assert (chk.outcome, chk.blocking) == ("unknown", True), (status, text)
        assert "endorsement or a leave of absence" in chk.reason


def test_without_a_school_condition_nothing_changes() -> None:
    plain = "Requirements\n- Clear written English."
    for status in ("unknown", "owner_confirmed"):
        chk = school(plain, replace(C, credit_bearing=status))  # type: ignore[arg-type]
        assert (chk.outcome, chk.blocking) == ("unknown", False) and "approval is recorded as reported by you" in chk.reason
    assert school(plain, replace(C, school_approval="unknown")).blocking is True


def test_duration_is_never_inferred_from_credit_bearing_status() -> None:
    before = period_check(DURATION, C, DURATION_TITLE)
    after = period_check(DURATION, replace(C, credit_bearing="owner_confirmed"), DURATION_TITLE)
    assert before == after                                                   # R-PERIOD does not read the status
    assert "six" not in school(DURATION, replace(C, credit_bearing="owner_confirmed")).reason.lower()

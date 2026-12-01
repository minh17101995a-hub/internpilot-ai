"""The owner's CV policy of 26 Nov 2026 (report 55): score bands, the per-run cap of ten, score-first priority.

Bands apply only to postings whose eligibility and JD are clear. Weights are not part of the policy (unchanged).
"""

from __future__ import annotations

import pytest

from internpilot.pipeline.policy import DEFAULT_POLICY, Candidate, Policy, decide, plan_run
from internpilot.pipeline.state import State


def c(key: str, score: float | None, elig: str = "eligible", **kw: object) -> Candidate:
    return Candidate(key=key, score=score, eligibility=elig, jd_verified=True, **kw)  # type: ignore[arg-type]


@pytest.mark.parametrize(("score", "state", "cv", "band"), [
    (49.9, State.ARCHIVED, False, "archive"),
    (50.0, State.SHORTLISTED, True, "exploratory"),
    (64.9, State.SHORTLISTED, True, "exploratory"),
    (65.0, State.SHORTLISTED, True, "medium"),
    (79.9, State.SHORTLISTED, True, "medium"),
    (80.0, State.SHORTLISTED, True, "high"),
])
def test_score_boundaries(score: float, state: State, cv: bool, band: str) -> None:
    d = decide(c("k", score))
    assert (d.state, d.auto_tailor, d.band) == (state, cv, band)
    if cv:
        assert {"high": "high priority", "medium": "medium priority", "exploratory": "exploratory"}[band] in d.reasons[0]


def test_bands_are_configurable_and_validated() -> None:
    p = Policy(high_min=85, medium_min=70, exploratory_min=55)
    assert [p.band(s) for s in (84.9, 85, 69.9, 70, 54.9, 55)] == ["medium", "high", "exploratory", "medium", "archive", "exploratory"]
    for bad in ({"exploratory_min": 66}, {"medium_min": 81}, {"high_min": 101}, {"exploratory_min": -1}):
        with pytest.raises(ValueError):
            Policy(**bad)
    assert DEFAULT_POLICY.max_cv_packages_per_run == 10


def test_held_postings_wait_for_the_owner_whatever_the_score() -> None:
    for score in (50.0, 65.0, 95.0):
        d = decide(c("k", score, "needs_review", open_conditions=("R-DEGREE: wording names another level",)))
        assert (d.state, d.auto_tailor) == (State.NEEDS_CONFIRMATION, False)
        assert d.reasons == ("R-DEGREE: wording names another level",)
    assert decide(c("k", 49.9, "needs_review")).state == State.ARCHIVED


def test_high_scoring_ineligible_postings_never_get_a_cv() -> None:
    for score in (80.0, 92.2, 100.0):
        d = decide(c("k", score, "ineligible", hard_conflicts=("R-LOCATION: outside Singapore",)))
        assert (d.state, d.auto_tailor) == (State.INELIGIBLE, False)
        assert d.reasons[-1] == "a mandatory conflict overrides the score"
    # an owner exclusion, a duplicate of a submitted role, an unverified or closed posting: never a CV either
    for x in (c("k", 95, owner_excluded=True), c("k", 95, duplicate_of="prior:APP-1"), c("k", 95, closed=True),
              Candidate(key="k", score=95, eligibility="eligible", jd_verified=False)):
        assert not decide(x).auto_tailor


def test_cap_of_ten_takes_the_highest_scores_first_across_bands() -> None:
    scores = [55, 92, 61, 70, 88, 50, 79.9, 65, 80, 99, 64.9, 73]          # 12 clear postings, all at 50 or more
    cands = [c(f"k{i:02d}", s, first_seen="2026-11-26") for i, s in enumerate(scores)]
    out = {d.key: d for d in plan_run(cands)}
    made = sorted((d for d in out.values() if d.auto_tailor), key=lambda d: d.key)
    assert len(made) == 10
    waiting = {d.key for d in out.values() if not d.auto_tailor}
    assert waiting == {"k05", "k00"}                                         # 50 and 55: the two lowest scores
    for key in waiting:
        assert out[key].state == State.SHORTLISTED and "CV cap of 10 per run" in out[key].reasons[-1]
        assert out[key].band == "exploratory"
    # ties: first seen, then key
    tied = [c("b", 70, first_seen="2"), c("a", 70, first_seen="2"), c("c", 70, first_seen="1")]
    assert [d.key for d in plan_run(tied, Policy(max_cv_packages_per_run=2)) if d.auto_tailor] == ["a", "c"]


def test_cap_counts_cvs_already_made_today() -> None:
    cands = [c(f"k{i}", 90 - i) for i in range(5)]
    assert sum(d.auto_tailor for d in plan_run(cands, already_tailored_this_run=8)) == 2
    assert sum(d.auto_tailor for d in plan_run(cands, already_tailored_this_run=10)) == 0

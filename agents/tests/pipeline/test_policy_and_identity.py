"""Automation policy (thresholds, CV cap, bounded retries) and job identity / change detection."""

from __future__ import annotations

import pytest

from internpilot.pipeline.identity import (
    Snapshot,
    ats_identity,
    canonical_url,
    detect_change,
    job_identity,
)
from internpilot.pipeline.policy import Candidate, Policy, decide, may_retry, plan_run
from internpilot.pipeline.state import State


def c(key: str, score: float | None, elig: str = "eligible", jd: bool = True, **kw: object) -> Candidate:
    return Candidate(key=key, score=score, eligibility=elig, jd_verified=jd, **kw)  # type: ignore[arg-type]


def test_thresholds_follow_the_owner_bands_of_26_november() -> None:
    # 80+ high, 65-79.9 medium, 50-64.9 exploratory: all CV; below 50 archive (report 55)
    for score, band in ((80, "high"), (79.9, "medium"), (65, "medium"), (64.9, "exploratory"), (50, "exploratory")):
        d = decide(c("a", score))
        assert (d.state, d.auto_tailor, d.band) == (State.SHORTLISTED, True, band), score
    d = decide(c("a", 49.9))
    assert (d.state, d.auto_tailor, d.band) == (State.ARCHIVED, False, "archive")


def test_mandatory_conflict_overrides_any_score() -> None:
    d = decide(c("a", 97, "ineligible", hard_conflicts=("G10 language requirement not met: chinese",)))
    assert d.state == State.INELIGIBLE and not d.auto_tailor and "overrides the score" in d.reasons[-1]
    assert decide(c("a", 97, "eligible", hard_conflicts=("G10",))).state == State.INELIGIBLE


def test_unknown_eligibility_is_never_auto_tailored() -> None:
    d = decide(c("a", 92, "needs_review", open_conditions=("work authorisation: owner review",)))
    assert d.state == State.NEEDS_CONFIRMATION and not d.auto_tailor
    assert decide(c("a", 40, "needs_review")).state == State.ARCHIVED
    assert decide(c("a", None)).state == State.NEEDS_CONFIRMATION


def test_unverified_jd_closed_and_duplicate_come_first() -> None:
    assert decide(c("a", 95, jd=False)).state == State.SOURCE_LIMITED
    assert decide(c("a", 95, duplicate_of="prior:APP-017")).state == State.DUPLICATE
    assert decide(c("a", 95, closed=True)).state == State.CLOSED
    assert not any(decide(x).auto_tailor for x in (c("a", 95, jd=False), c("a", 95, duplicate_of="x"), c("a", 95, closed=True)))


def test_cv_cap_is_deterministic_and_highest_scores_go_first() -> None:
    cands = [c(k, s, first_seen=f) for k, s, f in (("e", 81, "2"), ("a", 95, "1"), ("b", 90, "1"), ("d", 81, "1"), ("c", 88, "1"), ("f", 70, "1"))]
    three = Policy(max_cv_packages_per_run=3)
    out = {d.key: d for d in plan_run(cands, three)}
    assert [k for k, d in out.items() if d.auto_tailor] == ["a", "b", "c"]
    assert out["d"].state == State.SHORTLISTED and "cap of 3" in out["d"].reasons[-1] and not out["f"].auto_tailor
    assert [d.key for d in plan_run(cands, three)] == [x.key for x in cands]
    assert sum(d.auto_tailor for d in plan_run(cands, three, already_tailored_this_run=2)) == 1
    assert sum(d.auto_tailor for d in plan_run(cands, Policy(max_cv_packages_per_run=0))) == 0
    assert Policy().max_cv_packages_per_run == 10 and sum(d.auto_tailor for d in plan_run(cands)) == 6


def test_retries_are_bounded_and_policy_is_validated() -> None:
    assert [may_retry("jd_read", n) for n in range(4)] == [True, True, True, False]
    assert [may_retry("document", n) for n in range(3)] == [True, True, False]
    with pytest.raises(ValueError):
        Policy(high_min=60, medium_min=65)
    with pytest.raises(ValueError):
        Policy(exploratory_min=70, medium_min=65)


def test_canonical_url_and_ats_identity() -> None:
    u = "HTTPS://Job-Boards.EU.greenhouse.io/lumenx/jobs/5002000101/?gh_src=abc&utm_source=x#app"
    assert canonical_url(u) == "https://job-boards.eu.greenhouse.io/lumenx/jobs/5002000101"
    assert ats_identity(u) == ("greenhouse", "lumenx", "5002000101")
    assert ats_identity("https://jobs.lever.co/examplecorp-2/A1B2C3D4-0000-4000-8000-00000000ABCD/apply") == ("lever", "examplecorp-2", "a1b2c3d4-0000-4000-8000-00000000abcd")
    assert ats_identity("https://apply.workable.com/quanta-capital/j/ABCDEF1234/") == ("workable", "quanta-capital", "ABCDEF1234")
    assert canonical_url("https://careers.example-shop.test/job-detail/J00000001/1?channel=10001") == "https://careers.example-shop.test/job-detail/J00000001/1"
    with pytest.raises(ValueError):
        canonical_url("http://example.com/job")


def test_identity_matches_the_same_posting_across_spellings() -> None:
    a = job_identity("Quanta", "ABCDEF1234", "Singapore", "https://apply.workable.com/quanta-capital/j/ABCDEF1234/")
    b = job_identity("Quanta ", None, "singapore", "https://apply.workable.com/quanta-capital/j/ABCDEF1234?utm_source=li")
    assert a.canonical_key == b.canonical_key == "workable:quanta-capital:ABCDEF1234" and a.same_posting(b)
    k1 = job_identity("Northgate in Singapore", "70000111", "Singapore", "https://careers.northgate.example/job/x/70000111/")
    k2 = job_identity("Northgate in Singapore", "70000111", "Singapore", "https://careers.northgate.example/job/y/70000111/")
    k3 = job_identity("Northgate in Singapore", "70000222", "Singapore", "https://careers.northgate.example/job/z/70000222/")
    assert k1.basis == "requisition" and k1.same_posting(k2) and not k1.same_posting(k3)
    assert k1.identity_sha256 != k2.identity_sha256  # the full identity still records the different address
    assert job_identity("Acme", None, None, "https://acme.example/careers/42").basis == "url"


def test_change_detection() -> None:
    k = "greenhouse:acme:1"
    s1 = Snapshot(k, "2026-11-17T01:00:00+00:00", "https://x.example/1", True, "Product Intern", "Singapore", "a" * 64)
    assert detect_change(None, s1).kind == "new"
    assert detect_change(s1, Snapshot(k, "2026-11-18T01:00:00+00:00", s1.source_url, True, "Product  intern", "SINGAPORE", "a" * 64)).kind == "unchanged"
    ch = detect_change(s1, Snapshot(k, "2026-11-18T01:00:00+00:00", s1.source_url, True, "Product Intern", "Singapore", "b" * 64))
    assert (ch.kind, ch.fields) == ("changed", ("description",))
    gone = Snapshot(k, "2026-11-19T01:00:00+00:00", s1.source_url, False)
    assert detect_change(s1, gone).kind == "closed" and detect_change(gone, s1).kind == "reopened"
    with pytest.raises(ValueError):
        detect_change(s1, Snapshot("greenhouse:acme:2", "t", "https://x.example/2", True))

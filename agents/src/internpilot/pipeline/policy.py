"""Automation policy for the daily run: what happens to an evaluated opportunity, and how much the run may do.

Initial owner settings (brief of 18 Nov 2026): 80-100 auto-tailor only when eligibility and the JD are clear; 65-79
review queue without a CV; below 65 archive. A mandatory eligibility conflict always overrides the score. At most
three CV packages per run. Failed JD reads and failed document builds are retried a bounded number of times.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from internpilot.pipeline.state import State

Eligibility = Literal["eligible", "ineligible", "needs_review"]


@dataclass(frozen=True)
class Policy:
    auto_tailor_min: float = 80.0
    review_min: float = 65.0
    max_cv_packages_per_run: int = 3
    max_jd_read_attempts: int = 3
    max_document_attempts: int = 2
    schedule_local_time: str = "09:00"
    schedule_timezone: str = "Asia/Singapore"

    def __post_init__(self) -> None:
        if not (0 <= self.review_min <= self.auto_tailor_min <= 100):
            raise ValueError("thresholds must satisfy 0 <= review_min <= auto_tailor_min <= 100")
        if self.max_cv_packages_per_run < 0 or self.max_jd_read_attempts < 1 or self.max_document_attempts < 1:
            raise ValueError("limits must be positive (the CV cap may be 0)")


DEFAULT_POLICY = Policy()


@dataclass(frozen=True)
class Candidate:
    """One evaluated opportunity, as the policy sees it."""

    key: str
    score: float | None
    eligibility: Eligibility
    jd_verified: bool
    hard_conflicts: tuple[str, ...] = ()
    open_conditions: tuple[str, ...] = ()
    duplicate_of: str | None = None
    closed: bool = False
    first_seen: str = ""
    owner_excluded: bool = False


@dataclass(frozen=True)
class Decision:
    key: str
    state: State
    auto_tailor: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)


def decide(c: Candidate, policy: Policy = DEFAULT_POLICY) -> Decision:
    """Deterministic routing of one opportunity. UNKNOWN eligibility is never treated as eligible."""
    if c.closed:
        return Decision(c.key, State.CLOSED, False, ("posting closed or no longer listed",))
    if c.duplicate_of:
        return Decision(c.key, State.DUPLICATE, False, (f"already on record: {c.duplicate_of}",))
    if not c.jd_verified:
        return Decision(c.key, State.SOURCE_LIMITED, False, ("official job description not verified",))
    if c.owner_excluded:
        # a preference, never an eligibility finding
        return Decision(c.key, State.ARCHIVED, False, ("on your own exclusion list; not an eligibility finding",))
    if c.eligibility == "ineligible" or c.hard_conflicts:
        why = c.hard_conflicts or ("eligibility failure",)
        return Decision(c.key, State.INELIGIBLE, False, tuple(why) + ("a mandatory conflict overrides the score",))
    if c.score is None:
        return Decision(c.key, State.NEEDS_CONFIRMATION, False, ("relevance could not be scored",))
    if c.eligibility == "needs_review":
        if c.score < policy.review_min:
            return Decision(c.key, State.ARCHIVED, False, (f"score {c.score:g} below {policy.review_min:g}",))
        return Decision(c.key, State.NEEDS_CONFIRMATION, False,
                        c.open_conditions or ("eligibility has open conditions; no CV is created automatically",))
    if c.score >= policy.auto_tailor_min:
        msg = f"score {c.score:g} at or above {policy.auto_tailor_min:g}; eligibility and JD clear"
        return Decision(c.key, State.SHORTLISTED, True, (msg,))
    if c.score >= policy.review_min:
        return Decision(c.key, State.SHORTLISTED, False, (f"score {c.score:g} in the review band; no automatic CV",))
    return Decision(c.key, State.ARCHIVED, False, (f"score {c.score:g} below {policy.review_min:g}",))


def plan_run(candidates: list[Candidate], policy: Policy = DEFAULT_POLICY,
             already_tailored_this_run: int = 0) -> list[Decision]:
    """Route every candidate and apply the per-run CV cap. Order of the cap: score, then first seen, then key."""
    decisions = {c.key: decide(c, policy) for c in candidates}
    wants = sorted((c for c in candidates if decisions[c.key].auto_tailor),
                   key=lambda c: (-(c.score or 0.0), c.first_seen, c.key))
    budget = max(0, policy.max_cv_packages_per_run - already_tailored_this_run)
    for c in wants[budget:]:
        d = decisions[c.key]
        capped = (f"CV cap of {policy.max_cv_packages_per_run} per run reached; the CV is prepared in a later daily "
                  "run while the posting is still listed")
        decisions[c.key] = Decision(d.key, d.state, False, (*d.reasons, capped))
    return [decisions[c.key] for c in candidates]


def may_retry(kind: Literal["jd_read", "document"], attempts_made: int, policy: Policy = DEFAULT_POLICY) -> bool:
    """Bounded retries: after the limit the opportunity goes to SOURCE_LIMITED or QA_FAILED and waits for the owner."""
    limit = policy.max_jd_read_attempts if kind == "jd_read" else policy.max_document_attempts
    return attempts_made < limit

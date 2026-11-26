"""Automation policy for the daily run: what happens to an evaluated opportunity, and how much the run may do.

Owner policy of 26 Nov 2026 (report 55), replacing the brief of 18 Nov 2026 (80+ CV, 65-79 review without a CV, below
65 archive, at most three CVs). Every band below is for postings whose eligibility and JD are clear:
- 80 and above: high priority, CV;
- 65 to below 80: medium priority, CV;
- 50 to below 65: exploratory, CV;
- below 50: archive.
A mandatory eligibility conflict always overrides the score, and a posting with open blocking points waits for the owner
whatever its score (held below 50: archived). At most ten CV packages per run by default (configurable); when the cap is
reached, higher scores go first. Relevance weights are not part of the policy and are unchanged. Failed JD reads and
failed document builds are retried a bounded number of times.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from internpilot.pipeline.state import State

Eligibility = Literal["eligible", "ineligible", "needs_review"]
Band = Literal["high", "medium", "exploratory", "archive"]


@dataclass(frozen=True)
class Policy:
    high_min: float = 80.0
    medium_min: float = 65.0
    exploratory_min: float = 50.0          # the lowest score that gets a CV; below it, archive
    max_cv_packages_per_run: int = 10
    max_jd_read_attempts: int = 3
    max_document_attempts: int = 2
    schedule_local_time: str = "09:00"
    schedule_timezone: str = "Asia/Singapore"

    def __post_init__(self) -> None:
        if not (0 <= self.exploratory_min <= self.medium_min <= self.high_min <= 100):
            raise ValueError("thresholds must satisfy 0 <= exploratory_min <= medium_min <= high_min <= 100")
        if self.max_cv_packages_per_run < 0 or self.max_jd_read_attempts < 1 or self.max_document_attempts < 1:
            raise ValueError("limits must be positive (the CV cap may be 0)")


    def band(self, score: float) -> Band:
        """The priority band of a score. Bands rank work; they are not a chance of an offer."""
        if score >= self.high_min:
            return "high"
        if score >= self.medium_min:
            return "medium"
        if score >= self.exploratory_min:
            return "exploratory"
        return "archive"


DEFAULT_POLICY = Policy()
_BAND_WORDS = {"high": "high priority", "medium": "medium priority", "exploratory": "exploratory"}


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
    band: Band | None = None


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
    band = policy.band(c.score)
    if band == "archive":
        return Decision(c.key, State.ARCHIVED, False, (f"score {c.score:g} below {policy.exploratory_min:g}",), band)
    if c.eligibility == "needs_review":
        return Decision(c.key, State.NEEDS_CONFIRMATION, False,
                        c.open_conditions or ("eligibility has open conditions; no CV is created automatically",), band)
    msg = f"score {c.score:g}: {_BAND_WORDS[band]} (band from {_band_floor(band, policy):g}); eligibility and JD clear"
    return Decision(c.key, State.SHORTLISTED, True, (msg,), band)


def _band_floor(band: Band, policy: Policy) -> float:
    return {"high": policy.high_min, "medium": policy.medium_min, "exploratory": policy.exploratory_min}.get(band, 0.0)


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
        decisions[c.key] = Decision(d.key, d.state, False, (*d.reasons, capped), d.band)
    return [decisions[c.key] for c in candidates]


def may_retry(kind: Literal["jd_read", "document"], attempts_made: int, policy: Policy = DEFAULT_POLICY) -> bool:
    """Bounded retries: after the limit the opportunity goes to SOURCE_LIMITED or QA_FAILED and waits for the owner."""
    limit = policy.max_jd_read_attempts if kind == "jd_read" else policy.max_document_attempts
    return attempts_made < limit

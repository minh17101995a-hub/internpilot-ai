"""One screening result per posting: hard conflicts, points only the owner can settle, conditions, and relevance.

Composition of the mandatory-language gate (G10), the requirement checks, the owner's exclusion list (the P3-B G8
rule, reused unchanged) and the relevance score. The result says whether a CV may be prepared automatically. It
never says the candidate is legally eligible: work authorisation and employer declarations stay with the owner.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from internpilot.eligibility.gates import g8_owner_exclusions
from internpilot.eligibility.types import Job, ProfileSnapshot
from internpilot.pipeline.policy import Candidate
from internpilot.pipeline.resolutions import Resolution, apply_resolutions
from internpilot.screening.language import LanguageGate, language_gate
from internpilot.screening.profile import ScreeningProfile
from internpilot.screening.relevance import CandidateEvidence, Relevance, score_relevance
from internpilot.screening.requirements import Check, SkillNeed, run_checks

ENGINE_VERSION = "screening-2.0.0"
Eligibility = Literal["clear", "needs_confirmation", "ineligible", "source_limited"]
PostingStatus = Literal["open", "unverified", "stale", "closed"]


@dataclass(frozen=True)
class Posting:
    key: str
    employer: str
    title: str
    description: str | None
    location: str | None = None
    location_signal: str = "unknown"
    internship_type: str = "unknown"
    status: PostingStatus = "unverified"
    jd_verified: bool = False            # the official posting text was read from its source and snapshotted
    jd_snapshot_sha256: str | None = None
    source_url: str | None = None
    first_seen: str = ""


@dataclass(frozen=True)
class Screening:
    posting_key: str
    eligibility: Eligibility
    hard_conflicts: tuple[str, ...]
    blocking: tuple[str, ...]
    conditions: tuple[str, ...]
    actions: tuple[str, ...]
    owner_excluded: bool
    exclusion_reason: str | None
    closed: bool
    checks: tuple[Check, ...]
    needs: tuple[SkillNeed, ...]
    language: LanguageGate
    relevance: Relevance
    jd_verified: bool
    jd_snapshot_sha256: str | None
    profile_sha256: str
    evaluated_at: str
    first_seen: str = ""
    resolutions_applied: tuple[str, ...] = ()     # owner resolutions that settled blocking checks (report 55)

    def as_dict(self) -> dict[str, Any]:
        out = {
            "engine_version": ENGINE_VERSION, "posting_key": self.posting_key, "evaluated_at": self.evaluated_at,
            "eligibility": self.eligibility, "hard_conflicts": list(self.hard_conflicts), "blocking": list(self.blocking),
            "conditions": list(self.conditions), "actions": list(self.actions), "owner_excluded": self.owner_excluded,
            "exclusion_reason": self.exclusion_reason, "closed": self.closed, "jd_verified": self.jd_verified,
            "jd_snapshot_sha256": self.jd_snapshot_sha256, "profile_sha256": self.profile_sha256,
            "language": self.language.as_dict(), "checks": [c.as_dict() for c in self.checks],
            "technical_needs": [n.as_dict() for n in self.needs], "relevance": self.relevance.as_dict(),
            "note": "clear means no conflict and no open point on the checks performed; it is not a statement of "
                    "legal eligibility. Unknown is never treated as eligible.",
        }
        if self.resolutions_applied:
            out["resolutions_applied"] = list(self.resolutions_applied)
        return out

    def sha256(self) -> str:
        body = json.dumps(self.as_dict(), sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()

    def to_candidate(self, duplicate_of: str | None = None) -> Candidate:
        """The policy's view. `eligible` there means clear for automatic CV preparation, nothing more."""
        elig: Literal["eligible", "ineligible", "needs_review"] = (
            "ineligible" if self.eligibility == "ineligible" else "eligible" if self.eligibility == "clear" else "needs_review")
        return Candidate(key=self.posting_key, score=self.relevance.score, eligibility=elig, jd_verified=self.jd_verified,
                         hard_conflicts=self.hard_conflicts, open_conditions=self.blocking, duplicate_of=duplicate_of,
                         closed=self.closed, first_seen=self.first_seen, owner_excluded=self.owner_excluded)


def screen(posting: Posting, profile: ScreeningProfile, evidence: CandidateEvidence, now: datetime,
           resolutions: tuple[Resolution, ...] = ()) -> Screening:
    """Pure and deterministic. `now` is recorded, never read from the clock. `resolutions` are the owner's `resolve`
    entries; only those for this posting and exactly this JD snapshot are applied, to the checks they name."""
    if now.tzinfo is None:
        raise ValueError("pass a timezone-aware time")
    c = profile.constraints()
    desc = posting.description if (posting.description or "").strip() else None
    verified = posting.jd_verified and desc is not None and bool(posting.jd_snapshot_sha256)
    lang = language_gate(posting.title, desc, tuple(sorted(c.verified_languages)))
    checks, needs = run_checks(title=posting.title, description=desc, location=posting.location,
                               location_signal=posting.location_signal, stored_type=posting.internship_type, c=c,
                               employer=posting.employer)
    mine = tuple(r for r in resolutions if r.kind == "resolve" and r.posting_key == posting.key
                 and posting.jd_snapshot_sha256 is not None and r.snapshot_sha256 == posting.jd_snapshot_sha256)
    checks, applied = apply_resolutions(checks, mine)
    job = Job(id=posting.key, employer=posting.employer, title=posting.title, description_text=desc)
    g8 = g8_owner_exclusions(job, ProfileSnapshot(profile_id="screening", profile_version=0,
                                                  excluded_companies=tuple(profile.excluded_employers),
                                                  employer_aliases=dict(profile.employer_aliases)))
    hard = [c_.reason for c_ in checks if c_.outcome == "fail"]
    blocking = [c_.reason for c_ in checks if c_.outcome == "unknown" and c_.blocking]
    conditions = [c_.reason for c_ in checks if c_.outcome == "unknown" and not c_.blocking]
    actions = [c_.action for c_ in checks if c_.outcome != "pass" and c_.action]
    if lang.result == "fail":
        hard.insert(0, lang.reason)
    elif lang.result == "unknown" and desc is not None:
        blocking.insert(0, lang.reason)
    if lang.action and lang.result != "pass":
        actions.insert(0, lang.action)
    if lang.preferred_not_held:
        conditions.append("preferred, not required, and not on your record: " + ", ".join(lang.preferred_not_held))
    if g8.result == "unknown":
        blocking.append(f"possible match with your exclusion list ({g8.reason})")
    if posting.status == "stale":
        blocking.append("the posting has not been seen in recent scans; re-verify that it is still open")
    role = next(c_ for c_ in checks if c_.id == "R-ROLE")
    rel = score_relevance(employer=posting.employer, title=posting.title, description=desc, evidence=evidence, needs=needs, role=role)
    eligibility: Eligibility = ("source_limited" if not verified else "ineligible" if hard
                                else "needs_confirmation" if blocking else "clear")
    return Screening(
        posting_key=posting.key, eligibility=eligibility, hard_conflicts=tuple(hard), blocking=tuple(blocking),
        conditions=tuple(conditions), actions=tuple(dict.fromkeys(a for a in actions if a)), owner_excluded=g8.result == "fail",
        exclusion_reason=g8.reason if g8.result != "pass" else None, closed=posting.status == "closed", checks=checks,
        needs=needs, language=lang, relevance=rel, jd_verified=verified, jd_snapshot_sha256=posting.jd_snapshot_sha256,
        profile_sha256=profile.sha256(), evaluated_at=now.isoformat(), first_seen=posting.first_seen,
        resolutions_applied=applied)

"""Input and configuration types for the eligibility engine. Plain dataclasses; no database shapes leak in here.

Adapters (not part of P3-B) will build these from `jobs`, `candidate_profiles`, `evidence_facts` and
`prior_opportunities` rows. Every field that can be unknown is Optional and defaults to unknown.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

EligibilityStatus = Literal["unknown", "owner_confirmed", "needs_review"]
ItemStatus = Literal["needs_review", "owner_confirmed", "not_applicable"]
ItemEvidence = Literal["none", "owner_attestation", "document", "official_source"]
Trust = Literal["unverified", "cv_reported", "self_reported", "owner_reported", "owner_attested", "document_backed"]
ReviewState = Literal["pending", "accepted", "rejected", "left_unverified"]
Corroboration = Literal["none", "cv_match", "supporting_document", "partial", "independent"]
InternshipType = Literal["internship", "non_internship", "unknown"]
JobStatus = Literal["open", "unverified", "stale", "closed"]
LocationSignal = Literal["singapore", "remote_unspecified", "regional", "elsewhere", "unknown"]

GraduationProvenance = Literal["anticipated", "university_confirmed"]
RuleUnit = Literal["weeks", "months"]

CHECKLIST_IDS = tuple(f"E{i}" for i in range(1, 12))


@dataclass(frozen=True)
class ChecklistItem:
    status: ItemStatus = "needs_review"
    evidence_type: ItemEvidence = "none"
    confirmed_on: str | None = None  # YYYY-MM-DD
    note: str | None = None
    has_document: bool = False
    has_source: bool = False
    # R2: an academic duration rule, only meaningful on E4 when confirmed with a document or official source
    allowed_min_weeks: float | None = None
    allowed_max_weeks: float | None = None
    # R5: structured expected graduation 'YYYY-MM' (E8); otherwise an explicit 'Month YYYY' in the note is used
    expected_graduation: str | None = None
    # P3-C (C2) provenance metadata — never trust by itself; see tiers.item_tier and gates._anticipated
    graduation_provenance: GraduationProvenance | None = None  # E8: anticipated unless university-confirmed AND confirmed tier
    rule_source_unit: RuleUnit | None = None  # E4: unit the official rule is stated in; allowed_*_weeks are the normalised values
    rule_source_min: float | None = None
    rule_source_max: float | None = None
    hours_per_week: int | None = None  # E5: optional, owner-reported; context only, never a gate condition


@dataclass(frozen=True)
class ProfileSnapshot:
    """The exact profile version being evaluated. Hard statuses are the attestation-gated columns."""

    profile_id: str
    profile_version: int
    work_auth_status: EligibilityStatus = "unknown"
    school_eligibility_status: EligibilityStatus = "unknown"
    availability_start: date | None = None
    availability_end: date | None = None
    checklist: dict[str, ChecklistItem] = field(default_factory=dict)  # E1..E11
    tracks: tuple[str, ...] = ()
    excluded_tracks: tuple[str, ...] = ()
    preferred_companies: tuple[str, ...] = ()
    excluded_companies: tuple[str, ...] = ()
    target_start: str | None = None  # YYYY-MM
    target_duration_months: int | None = None
    # imported context (reported, never used to satisfy a gate); shown in explanations only
    reported_context: dict[str, str] = field(default_factory=dict)
    # R7: owner-approved employer aliases for exclusions, e.g. {"bytedance": ("tiktok",)}; no built-in aliases
    employer_aliases: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def item(self, item_id: str) -> ChecklistItem:
        return self.checklist.get(item_id, ChecklistItem())


@dataclass(frozen=True)
class Fact:
    id: str
    category: str  # skill | experience | project | achievement | education | other
    claim: str
    trust: Trust = "unverified"
    verified_by_owner: bool = False
    review_state: ReviewState = "pending"
    corroboration: Corroboration = "none"
    quantified: bool = False  # the seven quantified achievements need `independent` to count as confirmed


@dataclass(frozen=True)
class Job:
    id: str
    employer: str
    title: str
    status: JobStatus = "unverified"
    internship_type: InternshipType = "unknown"
    location: str | None = None
    location_signal: LocationSignal = "unknown"
    description_text: str | None = None
    last_seen_at: datetime | None = None
    last_verified_at: datetime | None = None
    posting_start: date | None = None  # stated internship window, when the posting gives one
    posting_end: date | None = None
    posting_duration_months: int | None = None


@dataclass(frozen=True)
class PriorHistoryFlag:
    """Informational only: a history row that may be the same opportunity. Never a gate or score input."""

    source_ref: str
    match_level: Literal["exact", "probable"]
    submission_state: Literal["unknown", "submitted", "not_submitted"]
    research_stage: str  # e.g. cv_drafted / researched — never read as a submission


@dataclass(frozen=True)
class Weights:
    skills: float = 0.35
    track: float = 0.25
    experience: float = 0.20
    preferences: float = 0.15
    completeness: float = 0.05
    title_only_cap: float = 60.0
    freshness_days: int = 30
    # evidence-tier multipliers for fit dimensions (gates never use these)
    tier_confirmed: float = 1.0
    tier_owner_attested: float = 0.7
    tier_reported: float = 0.4
    tier_unknown: float = 0.0

    def validate(self) -> None:
        total = self.skills + self.track + self.experience + self.preferences + self.completeness
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"fit weights must sum to 1.0, got {total}")
        if not 0 <= self.title_only_cap <= 100 or self.freshness_days <= 0:
            raise ValueError("invalid cap or freshness window")


DEFAULT_WEIGHTS = Weights()

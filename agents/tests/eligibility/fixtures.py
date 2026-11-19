"""Synthetic fixtures for the P3-B eligibility engine. No hosted data, no real names beyond invented ones."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from internpilot.eligibility.types import (
    ChecklistItem,
    Fact,
    Job,
    PriorHistoryFlag,
    ProfileSnapshot,
)

NOW = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)
ITEM_DOC = ChecklistItem("owner_confirmed", "document", "2026-10-28", "doc on file", has_document=True)
ITEM_SRC = ChecklistItem("owner_confirmed", "official_source", "2026-10-28", "policy page", has_source=True)
# E4 with a verified academic duration rule (synthetic: 12–26 weeks), recorded with the official source
ITEM_E4_RULE = ChecklistItem("owner_confirmed", "official_source", "2026-10-28", "programme internship policy", has_source=True, allowed_min_weeks=12, allowed_max_weeks=26)
ITEM_ATT = ChecklistItem("owner_confirmed", "owner_attestation", "2026-10-28", "Currently enrolled. Expected graduation: July 2027 (anticipated; subject to university confirmation).")
ITEM_NR = ChecklistItem()


def profile_unknown() -> ProfileSnapshot:
    return ProfileSnapshot("p-unknown", 1, tracks=("growth", "product"), excluded_companies=("Blocked Co",), excluded_tracks=("sales",),
                           target_start="2027-01", target_duration_months=6,
                           reported_context={"work_auth": "student pass claimed (reported)", "school_rules": "status unknown (reported)"})


def profile_attested_only() -> ProfileSnapshot:
    """Hard statuses confirmed but E-items only owner-attested: must NOT establish G1/G2."""
    p = profile_unknown()
    return ProfileSnapshot(p.profile_id, 2, "owner_confirmed", "owner_confirmed", date(2027, 1, 4), date(2027, 7, 2),
                           {"E1": ITEM_ATT, "E2": ITEM_ATT, "E3": ITEM_ATT, "E4": ITEM_ATT, "E5": ITEM_ATT, "E8": ITEM_ATT},
                           p.tracks, p.excluded_tracks, p.preferred_companies, p.excluded_companies, p.target_start, p.target_duration_months, {})


def profile_confirmed() -> ProfileSnapshot:
    p = profile_unknown()
    return ProfileSnapshot("p-confirmed", 3, "owner_confirmed", "owner_confirmed", date(2027, 1, 4), date(2027, 7, 2),
                           {"E1": ITEM_DOC, "E2": ITEM_DOC, "E3": ITEM_SRC, "E4": ITEM_E4_RULE, "E5": ITEM_ATT, "E8": ITEM_ATT},
                           p.tracks, p.excluded_tracks, ("Acme",), p.excluded_companies, p.target_start, p.target_duration_months, {})


def facts() -> list[Fact]:
    return [
        Fact("f-skill-conf", "skill", "Growth Strategy [PROFESSIONAL] — growth experiments and funnel analytics", "document_backed", True, "accepted", "cv_match"),
        Fact("f-skill-att", "skill", "Product Analytics [PROFESSIONAL] — dashboards and SQL", "owner_attested", True, "accepted", "none"),
        Fact("f-skill-rep", "skill", "Experimentation and A/B testing [PROFESSIONAL]", "self_reported", False, "pending", "none"),
        Fact("f-skill-rej", "skill", "Growth hacking playbooks and funnel analytics", "cv_reported", False, "rejected", "none"),
        Fact("f-exp-conf", "experience", "Head of Growth at Acme (2024–2025): growth experiments, funnel analytics", "document_backed", True, "accepted", "cv_match"),
        Fact("f-ach-quant", "achievement", "Acme: Users 1000+ growth (2024)", "document_backed", True, "accepted", "cv_match", quantified=True),
        Fact("f-edu", "education", "MSc Business AI, university", "cv_reported", False, "pending", "none"),
    ]


def job_sg_internship(**over: object) -> Job:
    base = {"id": "job-sg", "employer": "Acme Pte Ltd", "title": "Growth Product Intern", "status": "open", "internship_type": "internship", "location": "Singapore",
                "location_signal": "singapore", "description_text": "Join our growth team to run growth experiments, build funnel analytics dashboards with SQL and support product launches.",
                "last_seen_at": NOW - timedelta(days=3), "last_verified_at": NOW - timedelta(days=3), "posting_start": date(2027, 1, 11), "posting_end": date(2027, 6, 30), "posting_duration_months": 6}
    base.update(over)
    return Job(**base)  # type: ignore[arg-type]


def history_cv_drafted() -> list[PriorHistoryFlag]:
    return [PriorHistoryFlag("APP-900", "probable", "unknown", "cv_drafted")]

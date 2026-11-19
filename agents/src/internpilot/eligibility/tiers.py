"""Evidence tiers. The only place that maps stored trust / review / corroboration values to the four tiers the engine
uses: confirmed > owner_attested > reported > unknown. Gates accept `confirmed` only; fit dimensions weight by tier."""

from __future__ import annotations

from typing import Literal

from internpilot.eligibility.types import ChecklistItem, Fact

Tier = Literal["confirmed", "owner_attested", "reported", "unknown"]
TIER_ORDER: dict[Tier, int] = {"confirmed": 3, "owner_attested": 2, "reported": 1, "unknown": 0}


def fact_tier(f: Fact) -> Tier:
    """Rejected and left-unverified facts are never positive evidence. A quantified achievement is confirmed only when
    independently corroborated (a CV match merely repeats the claim)."""
    if f.review_state in ("rejected", "left_unverified"):
        return "unknown"
    if f.verified_by_owner and f.trust == "document_backed":
        if f.quantified:
            return "confirmed" if f.corroboration == "independent" else "owner_attested"
        if f.corroboration in ("cv_match", "supporting_document", "independent"):
            return "confirmed"
        return "owner_attested"
    if f.verified_by_owner and f.trust == "owner_attested":
        return "owner_attested"
    if f.trust in ("cv_reported", "self_reported", "owner_reported"):
        return "reported"
    return "unknown"


def item_tier(it: ChecklistItem) -> Tier:
    """Checklist items: confirmed only when the owner confirmed the item with a document (linked upload or recorded
    reference) or an official source WITH a recorded reference; the evidence type alone is never enough (P3-C: a
    document/official-source claim without any reference is owner-attested). Attestation is owner-attested. Anything not
    owner-confirmed is unknown, whatever evidence metadata it carries."""
    if it.status == "not_applicable":
        return "confirmed"  # the owner has waived the item explicitly; reported as 'not applicable' by the gate text
    if it.status != "owner_confirmed":
        return "unknown"
    if it.evidence_type == "document" and (it.has_document or it.has_source):
        return "confirmed"
    if it.evidence_type == "official_source" and it.has_source:
        return "confirmed"
    if it.evidence_type in ("owner_attestation", "document", "official_source"):
        return "owner_attested"
    return "unknown"


def item_state(it: ChecklistItem) -> str:
    """Owner-facing evidence state (P3-C), strongest first:
    confirmed       owner-confirmed with a referenced document / official source (the only state gates accept)
    not_applicable  explicitly waived by the owner
    owner_attested  owner-confirmed by attestation (or a document/source claim with no reference) — never enough for G1/G2
    documented      a document / source reference is recorded but the owner has NOT confirmed the item — counts for nothing
    missing         nothing usable recorded"""
    if it.status == "not_applicable":
        return "not_applicable"
    t = item_tier(it)
    if t == "confirmed":
        return "confirmed"
    if t == "owner_attested":
        return "owner_attested"
    if it.evidence_type in ("document", "official_source") and (it.has_document or it.has_source):
        return "documented"
    return "missing"

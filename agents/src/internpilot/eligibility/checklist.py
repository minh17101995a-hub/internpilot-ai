"""Storage contract for the E1–E11 checklist (P3-C, C2) and the single mapping from stored JSON to `ChecklistItem`.

Stored in `candidate_profiles.career_brief.eligibility_checklist.<E1..E11>` (jsonb; no database constraint on its keys,
so no migration). Every key below is OPTIONAL; versions saved before P3-C load unchanged.

    status            needs_review | owner_confirmed | not_applicable   (existing)
    evidence_type     none | owner_attestation | document | official_source   (existing)
    source            reference text ≤ 200 chars, no personal identifiers (existing; only its PRESENCE is read here)
    document_id       uuid of a linked upload (existing; presence only — P3-C adds no uploads)
    confirmed_on      YYYY-MM-DD (existing)
    note              ≤ 300 chars (existing; read only for E8's legacy 'Month YYYY' and only when allowed)
    E4 only:  rule_source_unit weeks|months, rule_source_min, rule_source_max (as stated by the official source),
              rule_wording ≤ 200 chars (owner's quote of the rule; stored, never read by the engine or printed),
              allowed_min_weeks / allowed_max_weeks (normalised weeks, written by the app from the source values)
    E5 only:  hours_per_week  integer 1–60, optional, owner-reported (context; never a gate condition)
    E8 only:  expected_graduation YYYY-MM, graduation_provenance anticipated|university_confirmed

Metadata never promotes trust by itself: `tiers.item_tier` decides, and only an owner-confirmed item with a referenced
document / official source is `confirmed`.
"""

from __future__ import annotations

import re
from typing import Any

from internpilot.eligibility.types import ChecklistItem

MAX_RULE_WEEKS = 104.0  # two years; anything longer is rejected as a data-entry error
MONTH_WEEKS = 52 / 12  # same conversion the posting parser uses


def weeks_from(unit: str | None, value: float | None) -> float | None:
    """Normalise an official rule value to weeks (1 decimal). Months use 52/12 weeks per month."""
    if value is None:
        return None
    return round(float(value) * MONTH_WEEKS, 1) if unit == "months" else round(float(value), 1)


def rule_problems(unit: str | None, lo: float | None, hi: float | None) -> list[str]:
    """Validation shared with the web form (mirrored there): positive values, min ≤ max, ≤ 104 weeks after conversion."""
    out: list[str] = []
    if lo is None and hi is None:
        return out
    if unit not in ("weeks", "months"):
        out.append("unit must be weeks or months")
        return out
    for v in (lo, hi):
        if v is not None and v <= 0:
            out.append("values must be positive")
    if lo is not None and hi is not None and lo > hi:
        out.append("minimum must not exceed maximum")
    for v in (weeks_from(unit, lo), weeks_from(unit, hi)):
        if v is not None and v > MAX_RULE_WEEKS:
            out.append(f"rule exceeds {MAX_RULE_WEEKS:g} weeks")
    return out


def _num(v: Any) -> float | None:
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def item_from_stored(item_id: str, v: dict[str, Any], *, keep_notes: bool = False) -> ChecklistItem:
    """Stored checklist JSON → ChecklistItem. Notes are kept only for E8 (graduation month) unless `keep_notes`
    (local fixtures); other notes become a presence marker. Rule wording is never loaded."""
    note = v.get("note") or None
    if note and not keep_notes and item_id != "E8":
        note = "<note present>"
    unit = v.get("rule_source_unit") if v.get("rule_source_unit") in ("weeks", "months") else None
    src_lo, src_hi = _num(v.get("rule_source_min")), _num(v.get("rule_source_max"))
    lo, hi = _num(v.get("allowed_min_weeks")), _num(v.get("allowed_max_weeks"))
    if unit and (src_lo is not None or src_hi is not None):
        # the source values are authoritative; an invalid rule is ignored entirely (never partially trusted)
        lo, hi = (None, None) if rule_problems(unit, src_lo, src_hi) else (weeks_from(unit, src_lo), weeks_from(unit, src_hi))
    elif rule_problems("weeks", lo, hi):
        lo, hi = None, None
    hours = v.get("hours_per_week")
    grad = v.get("expected_graduation")
    prov = v.get("graduation_provenance")
    return ChecklistItem(
        v.get("status", "needs_review"), v.get("evidence_type", "none"), v.get("confirmed_on") or None, note,
        bool(v.get("document_id")), bool((v.get("source") or "").strip()),
        lo if item_id == "E4" else None, hi if item_id == "E4" else None,
        grad if item_id == "E8" and isinstance(grad, str) and re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", grad) else None,
        prov if item_id == "E8" and prov in ("anticipated", "university_confirmed") else None,
        unit if item_id == "E4" else None, src_lo if item_id == "E4" else None, src_hi if item_id == "E4" else None,
        int(hours) if item_id == "E5" and isinstance(hours, (int, float)) and 1 <= hours <= 60 else None,
    )


def checklist_from_stored(raw: dict[str, Any] | None, *, keep_notes: bool = False) -> dict[str, ChecklistItem]:
    return {k: item_from_stored(k, v, keep_notes=keep_notes) for k, v in sorted((raw or {}).items()) if isinstance(v, dict)}

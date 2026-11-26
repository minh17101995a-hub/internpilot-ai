"""Compose skills blocks that state an owner-confirmed tool, for the owner's approval (report 55, finding 2).

Deterministic and read-only: it returns candidate blocks and never writes. Each candidate is an existing approved
block with its first Excel mention (with any level in brackets) replaced by the owner's approved wording, and the
owner-confirmed source added. A candidate starts `pending_review`; it becomes usable only when the owner approves its
exact lines (an approval record with the SHA-256 printed here) and someone adds it to the private registry.

A base block is skipped, with the reason, when it already states Microsoft Office, when it mentions VBA, macros or
advanced Excel (nothing beyond the owner's words is composed), when no line mentions Excel, or when the composed id
is already taken.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from internpilot.cv.registry import NO_INFERENCE, EvidenceRegistry, skill_lines_sha256

DEFAULT_WORDING = "Microsoft Office; Microsoft Excel (Intermediate)"
OFFICE_TAG = "tool:Microsoft Office"
_EXCEL = re.compile(r"\b(?:microsoft\s+|ms\s+)?excel\b(?:\s*\([^)]*\))?", re.IGNORECASE)
_HAS_OFFICE = re.compile(r"\b(?:microsoft|ms)\s+office\b|\boffice\s+365\b", re.IGNORECASE)


@dataclass(frozen=True)
class ComposedBlock:
    id: str
    base_id: str
    lines: tuple[tuple[str, str], ...]
    tags: tuple[str, ...]
    sources: tuple[str, ...]

    @property
    def lines_sha256(self) -> str:
        return skill_lines_sha256(self.lines)

    def as_registry_entry(self) -> dict[str, Any]:
        """The block as it would enter `skill_blocks`: pending review, without an approval."""
        return {"id": self.id, "tags": list(self.tags), "sources": list(self.sources), "status": "pending_review",
                "lines": [list(x) for x in self.lines]}


@dataclass(frozen=True)
class Skipped:
    base_id: str
    reason: str


def compose_office_blocks(registry: EvidenceRegistry, source_id: str,
                          wording: str = DEFAULT_WORDING) -> tuple[tuple[ComposedBlock, ...], tuple[Skipped, ...]]:
    """Candidate blocks from every approved block, in registry order. Raises ValueError on a bad source or wording."""
    src = next((a for a in registry.sources if a.id == source_id), None)
    if src is None or src.kind != "owner_confirmed":
        raise ValueError(f"source {source_id!r} is not an owner-confirmed source in this registry")
    if not wording.strip() or NO_INFERENCE.search(wording) or not _HAS_OFFICE.search(wording):
        raise ValueError("the wording must name Microsoft Office and may not mention VBA, macros or advanced Excel")
    ids = {b.id for b in registry.skill_blocks}
    label_lang = registry.constraints.languages_label
    made: list[ComposedBlock] = []
    skipped: list[Skipped] = []
    for b in registry.skill_blocks:
        if b.status != "approved" or source_id in b.sources:
            continue
        texts = [f"{label} {text}" for label, text in b.lines]
        if any(_HAS_OFFICE.search(x) for x in texts):
            skipped.append(Skipped(b.id, "already states Microsoft Office"))
            continue
        if any(NO_INFERENCE.search(x) for x in texts):
            skipped.append(Skipped(b.id, "mentions VBA, macros or advanced Excel; not composed"))
            continue
        hit = next(((i, m) for i, (label, text) in enumerate(b.lines) if label != label_lang
                    and (m := _EXCEL.search(text))), None)
        if hit is None:
            skipped.append(Skipped(b.id, "no Excel mention to replace"))
            continue
        new_id = f"{b.id}+office"
        if new_id in ids:
            skipped.append(Skipped(b.id, f"{new_id} is already in the registry"))
            continue
        i, m = hit
        label, text = b.lines[i]
        lines = tuple((label, text[: m.start()] + wording + text[m.end():]) if j == i else line
                      for j, line in enumerate(b.lines))
        tags = tuple(b.tags) + (() if OFFICE_TAG in b.tags else (OFFICE_TAG,))
        made.append(ComposedBlock(new_id, b.id, lines, tags, tuple(b.sources) + (source_id,)))
    return tuple(made), tuple(skipped)


def composition_report(registry: EvidenceRegistry, source_id: str, wording: str = DEFAULT_WORDING) -> dict[str, Any]:
    """What the owner reviews: each candidate block, its exact lines and the SHA-256 an approval must name."""
    made, skipped = compose_office_blocks(registry, source_id, wording)
    return {
        "registry_version": registry.registry_version, "registry_sha256": registry.sha256(), "source_id": source_id,
        "wording": wording,
        "candidates": [{"base_id": c.base_id, "block": c.as_registry_entry(), "lines_sha256": c.lines_sha256,
                        "approval_template": {"owner": "<owner>", "approved_on": "<YYYY-MM-DD>",
                                              "lines_sha256": c.lines_sha256}} for c in made],
        "skipped": [{"base_id": s.base_id, "reason": s.reason} for s in skipped],
        "note": "Nothing was written. A candidate is used only after the owner approves its exact lines and it is added "
                "to the private registry with that approval and status approved.",
    }

"""Reuse, revise or new: what a run would do now about one posting's CV, decided without writing anything (report 55).

`cv_action` is pure: it plans the CV the run would make now (approved registry entries only) and compares it with the
latest version that passed QA.
- new: no earlier version passed QA.
- reuse: what the run would make now equals the latest valid version. No new files.
- revise: it differs. A new version is made only through the owner's `redraft_cv` decision, because re-drafting a CV
  that waits for the owner's review is an owner override in the state machine. Every earlier version and its record
  stay; the reasons are recorded.

The comparison:
- a version made by this code records `content_sha256` (the template and the designed content of the base plan), and
  the decision compares it exactly;
- an earlier version (C2's) has no fingerprint, so its private record is compared instead: the template, the JD snapshot,
  the skills block and summary chosen (by id), the section order and headings, every bullet's id and text, and the
  bullets left out (none, for records made before positioning), planned again at the record's own compaction level.

The reasons name what changed, for example "approved Office evidence" when the new choice is an approved block that
cites an owner-confirmed source and states Microsoft Office.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from internpilot.cv.package import cv_content_sha256
from internpilot.cv.registry import EvidenceRegistry
from internpilot.cv.render import template_sha256
from internpilot.cv.tailor import CvPlan, JobTarget, plan_cv

Action = Literal["new", "reuse", "revise"]
_OFFICE = re.compile(r"\b(?:microsoft|ms)\s+office\b", re.IGNORECASE)


@dataclass(frozen=True)
class PreviousCv:
    """One earlier version, as the store and its private record describe it."""

    version: int
    qa_status: str
    content_sha256: str | None = None
    record: Mapping[str, Any] | None = None     # the version's private record (needed for versions without a fingerprint)


@dataclass(frozen=True)
class CvAction:
    action: Action
    reasons: tuple[str, ...]
    content_sha256: str                          # the content the run would make now
    previous_version: int | None
    skill_block_id: str
    details: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"action": self.action, "reasons": list(self.reasons), "content_sha256": self.content_sha256,
                "previous_version": self.previous_version, "skill_block_id": self.skill_block_id}


def latest_valid(previous: Sequence[PreviousCv]) -> PreviousCv | None:
    valid = [p for p in previous if p.qa_status == "passed"]
    return max(valid, key=lambda p: p.version) if valid else None


def _signature(plan: CvPlan, registry: EvidenceRegistry, target: JobTarget) -> dict[str, Any]:
    return {"template_sha256": template_sha256(), "jd_snapshot_sha256": target.jd_snapshot_sha256,
            "skill_block_id": plan.skill_block_id, "summary_id": plan.summary_id,
            "bullets": [[owner, sid, registry.statement(sid).text] for owner, ids in plan.layouts.items() for sid in ids],
            "layout": {"order": [str(x) for x in plan.order], "projects_heading": plan.projects_heading,
                       "project_order": list(plan.project_order), "employer_details": dict(plan.employer_details)},
            "omitted": sorted(o.statement_id for o in plan.omissions)}


def _record_signature(record: Mapping[str, Any]) -> dict[str, Any]:
    plan = record.get("plan") or {}
    return {"template_sha256": record.get("template_sha256"), "jd_snapshot_sha256": record.get("jd_snapshot_sha256"),
            "skill_block_id": plan.get("skill_block_id"), "summary_id": plan.get("summary_id"),
            "bullets": [[b.get("owner"), b.get("statement_id"), b.get("text")] for b in record.get("bullets") or []],
            "layout": {"order": [str(x) for x in plan.get("order") or []], "projects_heading": plan.get("projects_heading"),
                       "project_order": list(plan.get("project_order") or []),
                       "employer_details": dict(plan.get("employer_details") or {})},
            # records made before positioning (C2's and C3's) have no omissions: nothing was left out
            "omitted": sorted(str(o.get("statement_id")) for o in plan.get("omissions") or [])}


def _block_reason(registry: EvidenceRegistry, block_id: str) -> str:
    block = next((b for b in registry.skill_blocks if b.id == block_id), None)
    kinds = {a.id: a.kind for a in registry.sources}
    if block is not None and any(kinds.get(s) == "owner_confirmed" for s in block.sources):
        if any(_OFFICE.search(text) for _, text in block.lines):
            return "approved Office evidence"
        return "approved owner-confirmed evidence"
    return "skills block changed"


def _reasons(old: Mapping[str, Any], new: Mapping[str, Any], registry: EvidenceRegistry) -> list[str]:
    out: list[str] = []
    if old["template_sha256"] != new["template_sha256"]:
        out.append("template changed")
    if old["jd_snapshot_sha256"] != new["jd_snapshot_sha256"]:
        out.append("JD snapshot changed")
    if old["skill_block_id"] != new["skill_block_id"]:
        out.append(_block_reason(registry, str(new["skill_block_id"])))
    if old["summary_id"] != new["summary_id"]:
        out.append("summary changed")
    if old["bullets"] != new["bullets"]:
        out.append("statements changed")
    if old["layout"] != new["layout"]:
        out.append("layout changed")
    if old["omitted"] != new["omitted"]:
        out.append("optional achievements left out (recorded)" if new["omitted"] else "left-out achievements restored")
    return out


def cv_action(registry: EvidenceRegistry, target: JobTarget, previous: Sequence[PreviousCv] = ()) -> CvAction:
    """Reuse, revise or new for one posting, with the reasons. Pure: nothing is written; approved entries only."""
    content = cv_content_sha256(registry, target)
    base = plan_cv(registry, target, 0)
    last = latest_valid(previous)
    if last is None:
        return CvAction("new", ("no earlier CV passed QA",), content, None, base.skill_block_id)
    if last.content_sha256 is not None:
        if last.content_sha256 == content:
            return CvAction("reuse", ("the content would not change",), content, last.version, base.skill_block_id)
        reasons: list[str] = []
        if last.record is not None:
            level = int((last.record.get("plan") or {}).get("compact_level") or 0)
            reasons = _reasons(_record_signature(last.record), _signature(plan_cv(registry, target, level), registry, target),
                               registry)
        return CvAction("revise", tuple(reasons) or ("content changed",), content, last.version, base.skill_block_id)
    if last.record is None:
        return CvAction("revise", ("the earlier version has no fingerprint and its record is not available",), content,
                        last.version, base.skill_block_id)
    level = int((last.record.get("plan") or {}).get("compact_level") or 0)
    found = _reasons(_record_signature(last.record), _signature(plan_cv(registry, target, level), registry, target), registry)
    if not found:
        return CvAction("reuse", ("the content would not change (compared with the earlier version's record)",), content,
                        last.version, base.skill_block_id)
    return CvAction("revise", tuple(found), content, last.version, base.skill_block_id)

"""A side-by-side preview of one posting's current CV and the CV positioning would plan now (report 55, section 29).

Pure and read-only: it plans in memory and never renders or writes. It reports registry ids, counts and tags only,
never CV text: the career family and its basis, the summary and skills block, the strongest evidence, the bullets left
out with their reasons, the JD-to-evidence coverage, the estimated word count, and the reuse / revise / new decision.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from internpilot.cv.positioning import entry_tags
from internpilot.cv.registry import EvidenceRegistry
from internpilot.cv.tailor import JobTarget, _Scorer, plan_cv, positioning_of
from internpilot.cv.versions import PreviousCv, cv_action, latest_valid


def _shown(registry: EvidenceRegistry, summary_id: str | None, skill_block_id: str | None,
           statement_ids: Sequence[str]) -> set[str]:
    """The specific tags a CV shows through its summary, skills block and bullets."""
    tags: set[str] = set()
    for m in registry.summaries:
        if m.id == summary_id:
            tags |= entry_tags(m.text, m.tags)
    for b in registry.skill_blocks:
        if b.id == skill_block_id:
            tags |= entry_tags(" ".join(f"{label} {text}" for label, text in b.lines), b.tags)
    by_id = {s.id: s for s in registry.statements}
    for i in statement_ids:
        if i in by_id:
            tags |= entry_tags(by_id[i].text, by_id[i].tags)
    return tags


def _coverage(jd: Mapping[str, float], top: Sequence[str], shown: set[str]) -> dict[str, Any]:
    return {"jd_top_tags_covered": [t for t in top if t in shown], "jd_top_tags_missing": [t for t in top if t not in shown],
            "jd_tags_covered": sum(1 for t in jd if t in shown), "jd_tags_total": len(jd)}


def preview(registry: EvidenceRegistry, target: JobTarget, previous: Sequence[PreviousCv] = ()) -> dict[str, Any]:
    """The comparison for one posting. `previous` are its earlier versions, with their private records when available."""
    pos = positioning_of(target)
    plan = plan_cv(registry, target)
    sc = _Scorer(target, pos)
    included = [i for ids in plan.layouts.values() for i in ids]
    by_id = {s.id: s for s in registry.statements}
    strongest = sorted(included, key=lambda i: (-sc.score(by_id[i].tags, by_id[i].text), included.index(i)))[:3]
    proposed = {"summary_id": plan.summary_id, "skill_block_id": plan.skill_block_id, "order": list(plan.order),
                "projects_heading": plan.projects_heading, "lead": {o: ids[0] for o, ids in plan.layouts.items() if ids},
                "strongest": strongest, "core": {o: list(v) for o, v in plan.core.items()},
                "omissions": [o.as_dict() for o in plan.omissions], "words": plan.words,
                "coverage": _coverage(pos.jd_tags, pos.top_tags,
                                      _shown(registry, plan.summary_id, plan.skill_block_id, included))}
    current: dict[str, Any] | None = None
    last = latest_valid(previous)
    if last is not None and last.record is not None:
        rp = last.record.get("plan") or {}
        layouts = {str(k): [str(i) for i in v] for k, v in (rp.get("layouts") or {}).items()}
        ids = [i for v in layouts.values() for i in v]
        metrics = (last.record.get("qa_report") or {}).get("metrics") or {}
        current = {"version": last.version, "summary_id": rp.get("summary_id"), "skill_block_id": rp.get("skill_block_id"),
                   "order": rp.get("order"), "lead": {o: v[0] for o, v in layouts.items() if v},
                   "omissions": list(rp.get("omissions") or []), "words": metrics.get("words"),
                   "coverage": _coverage(pos.jd_tags, pos.top_tags,
                                         _shown(registry, rp.get("summary_id"), rp.get("skill_block_id"), ids))}
    elif last is not None:
        current = {"version": last.version, "note": "the version's record is not available"}
    act = cv_action(registry, target, previous)
    return {"career": pos.career, "career_label": pos.label, "basis": list(pos.basis), "jd_tags": dict(pos.jd_tags),
            "jd_top_tags": list(pos.top_tags), "current": current, "proposed": proposed,
            "cv_action": {"action": act.action, "reasons": list(act.reasons), "previous_version": act.previous_version}}

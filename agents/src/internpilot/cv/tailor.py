"""Deterministic selection and ordering of registry entries for one posting.

The plan chooses, for every role and project, one approved layout (a set of bullets that states each achievement
exactly once), orders bullets by relevance to the posting, picks approved skills lines and an approved summary, and
decides which section comes first. `compact_level` trades detail for space: level 0 uses the most detailed layouts and
each further level switches the least relevant role to its next shorter layout. No text is written here: every string
in the result is a registry entry.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from internpilot.cv.registry import EvidenceRegistry

Section = Literal["projects", "experience"]
FAMILIES = ("product", "analytics_ai", "strategy_ops", "bd_partnerships", "marketing_growth", "sales", "consulting",
            "general")


@dataclass(frozen=True)
class JobTarget:
    """What the engine needs to know about the posting. `terms` weights registry tags (from the relevance engine)."""

    job_key: str
    employer: str
    title: str
    family: str
    terms: Mapping[str, float]
    jd_snapshot_sha256: str
    avoid_terms: tuple[str, ...] = ()   # wording to avoid where an approved alternative exists (e.g. sector terms)

    def __post_init__(self) -> None:
        if self.family not in FAMILIES:
            raise ValueError(f"unknown role family {self.family!r}")
        if not re.fullmatch(r"[0-9a-f]{64}", self.jd_snapshot_sha256):
            raise ValueError("a verified JD snapshot hash is required before a CV is tailored")


@dataclass(frozen=True)
class PlanOverrides:
    """Owner- or test-supplied choices. Ids must exist in the registry; the plan is validated like any other."""

    layouts: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    order: tuple[Section, ...] | None = None
    projects_heading: str | None = None
    project_order: tuple[str, ...] | None = None
    skill_block_id: str | None = None
    summary_id: str | None = None
    employer_details: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CvPlan:
    order: tuple[Section, ...]
    projects_heading: str
    project_order: tuple[str, ...]
    layouts: dict[str, tuple[str, ...]]
    skill_block_id: str
    summary_id: str
    employer_details: dict[str, str]
    compact_level: int
    max_compact_level: int
    pending_items: tuple[str, ...]
    trace: tuple[str, ...]


def _score(tags: tuple[str, ...], terms: Mapping[str, float]) -> float:
    return float(sum(terms.get(t, 0.0) for t in tags))


def _avoided(text: str, avoid: tuple[str, ...]) -> bool:
    return any(re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", text, re.IGNORECASE) for a in avoid)


def plan_cv(registry: EvidenceRegistry, target: JobTarget, compact_level: int = 0,
            overrides: PlanOverrides | None = None, include_pending: bool = False) -> CvPlan:
    """Choose registry entries for the posting. Only approved entries are used unless `include_pending` is set
    (an owner decision): entries seen only in prepared CVs are never selected by the automatic pipeline."""
    ov = overrides or PlanOverrides()
    terms = target.terms
    idx = {s.id: i for i, s in enumerate(registry.statements)}
    usable = {s.id for s in registry.statements if include_pending or s.status == "approved"}
    sscore = {s.id: _score(s.tags, terms) - (100.0 if _avoided(s.text, target.avoid_terms) else 0.0)
              for s in registry.statements}
    owners = registry.owner_keys()
    project_keys = {p.key for p in registry.projects}
    trace: list[str] = []

    # alternatives per owner, most detailed first; among equal sizes the more relevant one first
    alts: dict[str, list[tuple[str, ...]]] = {}
    for o in owners:
        options = [a for a in registry.layouts[o] if all(i in usable for i in a)]
        options.sort(key=lambda a: (-len(a), -sum(sscore[i] for i in a), registry.layouts[o].index(a)))
        seen: list[tuple[str, ...]] = []
        for a in options:  # keep one option per size: shorter layouts are the compaction steps
            if not any(len(x) == len(a) for x in seen):
                seen.append(a)
        alts[o] = seen
    owner_rel = {o: max((sscore[i] for a in registry.layouts[o] for i in a), default=0.0) for o in owners}
    # compaction steps: least relevant owner first, later (older) entries before earlier ones on ties
    steps: list[str] = []
    level_of = dict.fromkeys(owners, 0)
    order_for_steps = sorted(owners, key=lambda o: (owner_rel[o], -owners.index(o)))
    remaining = {o: len(alts[o]) - 1 for o in owners}
    while any(remaining.values()):
        for o in order_for_steps:
            if remaining[o]:
                steps.append(o)
                remaining[o] -= 1
    max_level = len(steps)
    if not 0 <= compact_level <= max_level:
        raise ValueError(f"compact_level must be between 0 and {max_level}")
    for o in steps[:compact_level]:
        level_of[o] += 1

    layouts: dict[str, tuple[str, ...]] = {}
    for o in owners:
        if o in ov.layouts:
            chosen = tuple(ov.layouts[o])
            if frozenset(chosen) not in {frozenset(a) for a in registry.layouts[o]} or not set(chosen) <= usable:
                raise ValueError(f"override for {o} is not an available layout (unknown, or pending review)")
            layouts[o] = chosen
            trace.append(f"{o}: owner-specified layout {'+'.join(chosen)}")
        else:
            chosen = alts[o][level_of[o]]
            # roles: most relevant bullet first; projects keep their recorded order (they read as a sequence)
            if o in project_keys:
                layouts[o] = tuple(sorted(chosen, key=lambda i: idx[i]))
            else:
                layouts[o] = tuple(sorted(chosen, key=lambda i: (-sscore[i], idx[i])))
            trace.append(f"{o}: layout {'+'.join(layouts[o])} (level {level_of[o]}, relevance {owner_rel[o]:g})")
    unknown = sorted(set(ov.layouts) - set(owners))
    if unknown:
        raise ValueError(f"override for unknown owner: {', '.join(unknown)}")

    pkeys = [p.key for p in registry.projects]
    if ov.project_order is not None:
        if sorted(ov.project_order) != sorted(pkeys):
            raise ValueError("project_order must list every project once")
        project_order = tuple(ov.project_order)
    else:
        project_order = tuple(sorted(pkeys, key=lambda k: (-owner_rel[k], pkeys.index(k))))
    proj_first = target.family in registry.constraints.projects_first_families and bool(pkeys)
    order: tuple[Section, ...] = ov.order or (("projects", "experience") if proj_first else ("experience", "projects"))
    if not pkeys:
        order = ("experience",)
    elif sorted(order) != ["experience", "projects"]:
        raise ValueError("order must contain projects and experience once each")
    heading = ov.projects_heading or registry.constraints.project_headings.get(
        target.family, registry.constraints.default_project_heading)
    approved_headings = set(registry.constraints.project_headings.values()) | {registry.constraints.default_project_heading}
    if heading not in approved_headings:
        raise ValueError("projects heading is not an approved heading")

    blocks = [b for b in registry.skill_blocks if include_pending or b.status == "approved"]
    if ov.skill_block_id is not None:
        if ov.skill_block_id not in {b.id for b in blocks}:
            raise ValueError("skills block is not available (unknown, or pending review)")
        skill_block_id = ov.skill_block_id
    else:
        def block_text(b: Any) -> str:
            return " ".join(t for _, t in b.lines)
        best_block = max(blocks, key=lambda b: (_score(b.tags, terms) + (1.0 if target.family in b.tags else 0.0)
                                                - (100.0 if _avoided(block_text(b), target.avoid_terms) else 0.0),
                                                -registry.skill_blocks.index(b)))
        skill_block_id = best_block.id
    trace.append(f"skills: {skill_block_id}")

    sums = [m for m in registry.summaries if include_pending or m.status == "approved"]
    if ov.summary_id is not None:
        if ov.summary_id not in {m.id for m in sums}:
            raise ValueError("summary is not available (unknown, or pending review)")
        summary_id = ov.summary_id
    else:
        best_sum = max(sums, key=lambda m: (_score(m.tags, terms) + (1.0 if target.family in m.tags else 0.0)
                                            - (100.0 if _avoided(m.text, target.avoid_terms) else 0.0),
                                            -registry.summaries.index(m)))
        summary_id = best_sum.id

    details: dict[str, str] = {}
    for e in registry.employers:
        options_d = (e.detail, *e.detail_alternatives)
        if e.key in ov.employer_details:
            if ov.employer_details[e.key] not in options_d:
                raise ValueError(f"employer detail for {e.key} is not an approved wording")
            details[e.key] = ov.employer_details[e.key]
        else:
            details[e.key] = next((d for d in options_d if not _avoided(d, target.avoid_terms)), e.detail)
    unknown_e = sorted(set(ov.employer_details) - {e.key for e in registry.employers})
    if unknown_e:
        raise ValueError(f"employer detail for unknown employer: {', '.join(unknown_e)}")

    by_id = {s.id: s for s in registry.statements}
    pending = sorted({i for ids in layouts.values() for i in ids if by_id[i].status != "approved"})
    pending += [f"skills:{b.id}" for b in registry.skill_blocks if b.id == skill_block_id and b.status != "approved"]
    pending += [f"summary:{m.id}" for m in registry.summaries if m.id == summary_id and m.status != "approved"]
    trace.append(f"summary: {summary_id}; order: {'>'.join(order)}; heading: {heading}")
    return CvPlan(order, heading, project_order, layouts, skill_block_id, summary_id, details, compact_level, max_level,
                  tuple(pending), tuple(trace))


def build_content(registry: EvidenceRegistry, plan: CvPlan) -> dict[str, Any]:
    """The JSON consumed by the approved builder (packages/cv-builder/build_cv.js). Registry strings only."""
    text = {s.id: s.text for s in registry.statements}
    block = next(b for b in registry.skill_blocks if b.id == plan.skill_block_id)
    projects = {p.key: p for p in registry.projects}
    return {
        "name": registry.header.name,
        "contact": registry.header.contact,
        "availability": registry.header.availability,
        "summary": next(s.text for s in registry.summaries if s.id == plan.summary_id),
        "education": [e.model_dump() for e in registry.education],
        "projects": [{"org": projects[k].org, "detail": projects[k].detail, "dates": projects[k].dates,
                      "bullets": [text[i] for i in plan.layouts[k]]} for k in plan.project_order],
        "experience": [{"org": e.org, "detail": plan.employer_details[e.key], "dates": e.dates,
                        "roles": [{"title": r.title, "dates": r.dates, "bullets": [text[i] for i in plan.layouts[r.key]]}
                                  for r in e.roles]} for e in registry.employers],
        "skills": [[label, line] for label, line in block.lines],
        "order": list(plan.order),
        "projectsHeading": plan.projects_heading,
    }


def paragraphs(content: Mapping[str, Any]) -> list[str]:
    """The paragraphs the builder writes for this content, in order. QA compares the DOCX against this list."""
    out: list[str] = [content["name"], content["contact"], content["availability"], "SUMMARY", content["summary"], "EDUCATION"]
    for e in content["education"]:
        out += [e["org"] + (e["detail"] or ""), e["line"] + " | " + e["dates"]]

    def projects() -> list[str]:
        o = [content["projectsHeading"]]
        for p in content["projects"]:
            o += [p["org"] + p["detail"] + " " + p["dates"], *p["bullets"]]
        return o

    def experience() -> list[str]:
        o = ["EXPERIENCE"]
        for x in content["experience"]:
            o.append(x["org"] + x["detail"] + " " + x["dates"])
            for r in x["roles"]:
                o += [r["title"] + " " + r["dates"], *r["bullets"]]
        return o

    for k in content["order"]:
        out += projects() if k == "projects" else experience()
    out.append("SKILLS")
    out += [f"{label}: {text}" for label, text in content["skills"]]
    return [re.sub(r"\s+", " ", x).strip() for x in out]

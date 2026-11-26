"""Deterministic selection and ordering of registry entries for one posting.

The plan chooses, for every role and project, one approved layout (a set of bullets that states each achievement
exactly once), orders bullets by relevance to the posting, picks approved skills lines and an approved summary, and
decides which section comes first. `compact_level` trades detail for space: level 0 uses the most detailed layouts and
each further level switches the least relevant role to its next shorter layout. No text is written here: every string
in the result is a registry entry.

Positioning (report 55, section 29): the posting's career family is the initial strategy and its JD-specific tags refine
it (`internpilot.cv.positioning`). An entry's relevance is the family's priority tags it shows, plus the posting's
JD-specific tags it shows, plus the existing planning terms (scaled so that no generic term dominates), divided by the
square root of one plus the number of tags it shows that this posting does not value: a text that lists unrelated
things does not win by breadth, and a text rich in what the posting asks for is not penalised for it. Summaries and
skills blocks are chosen by that relevance; a tie goes to the entry showing more of the posting's specific tags, then
more of the family's tags, then more of the JD's top tags, and only then to registry order, which the trace records.

Achievements are core or optional for this posting (`core_atoms`): the role's most relevant achievement, and any
achievement showing a core tag of the family or one of the JD's top tags, is core. Toward the readability aim (about
450 to 500 words) the least relevant optional bullets may be left out, never a core one, never a role's last bullet,
and every omission is recorded with its reason. Every role and project keeps its title, dates and at least one bullet.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from internpilot.cv.positioning import (
    CAREER_LABELS,
    CAREERS,
    FAMILY_PRIORITY,
    HEADING_FAMILY,
    PROJECTS_FIRST,
    STORED_TO_SPECIFIC,
    Positioning,
    core_tags,
    entry_tags,
    fallback_positioning,
)
from internpilot.cv.registry import EvidenceRegistry, Statement

Section = Literal["projects", "experience"]
FAMILIES = ("product", "analytics_ai", "strategy_ops", "bd_partnerships", "marketing_growth", "sales", "consulting",
            "general")
WORD_TARGET = 500        # the readability aim, about 450 to 500 words; optional bullets are left out only above it
TERMS_SCALE = 2.0        # the strongest existing planning term counts as much as a weight-2 family tag


@dataclass(frozen=True)
class JobTarget:
    """What the engine needs to know about the posting. `terms` weights registry tags (from the relevance engine);
    `positioning` is the career family and JD-specific tags decided at screening (derived from the title when absent)."""

    job_key: str
    employer: str
    title: str
    family: str
    terms: Mapping[str, float]
    jd_snapshot_sha256: str
    avoid_terms: tuple[str, ...] = ()   # wording to avoid where an approved alternative exists (e.g. sector terms)
    positioning: Positioning | None = None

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
class Omission:
    """An optional bullet this CV leaves out: whose it is, the achievements it states, and why."""

    owner: str
    statement_id: str
    atoms: tuple[str, ...]
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {"owner": self.owner, "statement_id": self.statement_id, "atoms": list(self.atoms), "reason": self.reason}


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
    career: str = ""
    jd_top_tags: tuple[str, ...] = ()
    core: dict[str, tuple[str, ...]] = field(default_factory=dict)       # role or project -> its core achievements
    omissions: tuple[Omission, ...] = ()
    owner_relevance: dict[str, float] = field(default_factory=dict)
    words: int = 0


def _avoided(text: str, avoid: tuple[str, ...]) -> bool:
    return any(re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", text, re.IGNORECASE) for a in avoid)


OFFICE_TERMS = ("tool:Microsoft Office", "tool:Excel", "tool:PowerPoint")     # screening's skill names for these tools


def office_signal(target: JobTarget, pos: Positioning) -> bool:
    """The posting asks for Office, Excel or other Microsoft tools: its JD shows the Office tag, or screening found
    such a tool among its needs (a planning term)."""
    return "office" in pos.jd_tags or any(t in target.terms for t in OFFICE_TERMS)


def positioning_of(target: JobTarget) -> Positioning:
    """The target's positioning, or the fallback from its role family, title and planning terms."""
    return target.positioning or fallback_positioning(target.title, target.family, target.terms)


class _Scorer:
    """Relevance of a registry entry for one posting (see the module docstring). Deterministic.

    The weighted matches (family priority and JD-specific strength of each specific tag the entry shows, plus the
    scaled planning terms) are divided by the square root of one plus the number of tags the entry shows that this
    posting gives no weight: unrelated breadth is penalised, relevant richness is not. Tools the posting requires and
    the role-family bonus are added after that, unscaled."""

    def __init__(self, target: JobTarget, pos: Positioning) -> None:
        self.pos, self.family, self.avoid = pos, target.family, target.avoid_terms
        self.terms = dict(target.terms)
        theme = {k: v for k, v in self.terms.items() if not k.startswith("tool:")}
        top = max(theme.values(), default=0.0)
        self.theme = {k: v * TERMS_SCALE / top for k, v in theme.items()} if top > 0 else {}
        self.priority = FAMILY_PRIORITY[pos.career]

    def tags(self, stored: tuple[str, ...], text: str) -> frozenset[str]:
        return entry_tags(text, stored)

    def score(self, stored: tuple[str, ...], text: str, *, family_bonus: bool = False) -> float:
        specific = self.tags(stored, text)
        coarse = {t for t in stored if not t.startswith("tool:") and t not in STORED_TO_SPECIFIC}
        weight = {t: self.priority.get(t, 0.0) + self.pos.jd_tags.get(t, 0.0) + self.theme.get(t, 0.0) for t in specific}
        weight.update({t: self.theme.get(t, 0.0) for t in coarse - specific})
        unvalued = sum(1 for v in weight.values() if v <= 0)               # tags this posting gives no weight
        s = sum(weight.values()) / math.sqrt(1 + unvalued)
        s += sum(self.terms.get(t, 0.0) for t in stored if t.startswith("tool:"))
        s += 1.0 if family_bonus and self.family in stored else 0.0
        s -= 100.0 if _avoided(text, self.avoid) else 0.0
        return round(s, 4)

    def rank(self, stored: tuple[str, ...], text: str, index: int) -> tuple[float, int, int, int, int]:
        """The selection key: relevance, then the posting's specific tags shown, the family's tags shown, the JD's top
        tags shown, and registry order last."""
        specific = self.tags(stored, text)
        return (self.score(stored, text, family_bonus=True), len(specific & set(self.pos.jd_tags)),
                len(specific & set(self.priority)), len(specific & set(self.pos.top_tags)), -index)


def _choose(kind: str, entries: list[tuple[str, tuple[str, ...], str, int]], sc: _Scorer, trace: list[str]) -> str:
    """The best entry by `_Scorer.rank`; records the choice and any tie that only registry order could break."""
    ranked = sorted(entries, key=lambda e: sc.rank(e[1], e[2], e[3]), reverse=True)
    best = ranked[0]
    key = sc.rank(best[1], best[2], best[3])
    line = f"{kind}: {best[0]} (relevance {key[0]:g}; specific tags {key[1]}; family tags {key[2]}; top tags {key[3]})"
    if len(ranked) > 1 and sc.rank(ranked[1][1], ranked[1][2], ranked[1][3])[:4] == key[:4]:
        line += f"; tie with {ranked[1][0]} broken by registry order"
    trace.append(line)
    return best[0]


def core_atoms(registry: EvidenceRegistry, target: JobTarget, include_pending: bool = False) -> dict[str, tuple[str, ...]]:
    """The achievements this posting's CV must state, per role and project (the revised A7's core set).

    An achievement is core when it is its role's most relevant one, or when an approved bullet stating it shows a core
    tag of the career family or one of the JD's top tags. An achievement's own bullets are the ones that state it alone
    (when there are none, every placed bullet that states it). Deterministic; QA recomputes it independently of the
    plan's omissions."""
    pos = positioning_of(target)
    sc = _Scorer(target, pos)
    wanted = core_tags(pos.career) | set(pos.top_tags)
    usable = {s.id for s in registry.statements if include_pending or s.status == "approved"}
    by_id = {s.id: s for s in registry.statements}
    idx = {s.id: i for i, s in enumerate(registry.statements)}
    out: dict[str, tuple[str, ...]] = {}
    for o in registry.owner_keys():
        placed = sorted({i for alt in registry.layouts[o] for i in alt if i in usable}, key=lambda i: idx[i])
        atoms = list(dict.fromkeys(a for i in placed for a in by_id[i].atoms))
        rel: dict[str, float] = {}
        core: set[str] = set()
        for a in atoms:
            own = [by_id[i] for i in placed if by_id[i].atoms == (a,)] or [by_id[i] for i in placed if a in by_id[i].atoms]
            rel[a] = max(sc.score(s.tags, s.text) for s in own)
            if any(sc.tags(s.tags, s.text) & wanted for s in own):
                core.add(a)
        if atoms:
            core.add(max(atoms, key=lambda a: (rel[a], -atoms.index(a))))
        out[o] = tuple(a for a in atoms if a in core)
    return out


def _words(registry: EvidenceRegistry, plan: CvPlan) -> int:
    return len(" ".join(paragraphs(build_content(registry, plan))).split())


def plan_cv(registry: EvidenceRegistry, target: JobTarget, compact_level: int = 0,
            overrides: PlanOverrides | None = None, include_pending: bool = False,
            word_target: int = WORD_TARGET) -> CvPlan:
    """Choose registry entries for the posting. Only approved entries are used unless `include_pending` is set
    (an owner decision): entries seen only in prepared CVs are never selected by the automatic pipeline."""
    ov = overrides or PlanOverrides()
    pos = positioning_of(target)
    sc = _Scorer(target, pos)
    idx = {s.id: i for i, s in enumerate(registry.statements)}
    by_id: dict[str, Statement] = {s.id: s for s in registry.statements}
    usable = {s.id for s in registry.statements if include_pending or s.status == "approved"}
    sscore = {s.id: sc.score(s.tags, s.text) for s in registry.statements}
    owners = registry.owner_keys()
    trace: list[str] = [f"positioning: {pos.career} ({pos.label}); JD top tags: {', '.join(pos.top_tags) or 'none'}",
                        *[f"positioning basis: {b}" for b in pos.basis]]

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
    fixed: set[str] = set()
    for o in owners:
        if o in ov.layouts:
            chosen = tuple(ov.layouts[o])
            if frozenset(chosen) not in {frozenset(a) for a in registry.layouts[o]} or not set(chosen) <= usable:
                raise ValueError(f"override for {o} is not an available layout (unknown, or pending review)")
            layouts[o] = chosen
            fixed.add(o)
            trace.append(f"{o}: owner-specified layout {'+'.join(chosen)}")
        else:
            # every role and project: most relevant bullet first; equal relevance keeps the recorded order
            chosen = alts[o][level_of[o]]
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
    named = [c for c in CAREERS if c in registry.constraints.projects_first_families]
    proj_first = (pos.career in named if named else PROJECTS_FIRST[pos.career]) and bool(pkeys)
    order: tuple[Section, ...] = ov.order or (("projects", "experience") if proj_first else ("experience", "projects"))
    if not pkeys:
        order = ("experience",)
    elif sorted(order) != ["experience", "projects"]:
        raise ValueError("order must contain projects and experience once each")
    headings = registry.constraints.project_headings
    heading = ov.projects_heading or headings.get(pos.career) or headings.get(HEADING_FAMILY[pos.career]) \
        or headings.get(target.family) or registry.constraints.default_project_heading
    approved_headings = set(headings.values()) | {registry.constraints.default_project_heading}
    if heading not in approved_headings:
        raise ValueError("projects heading is not an approved heading")

    blocks = [b for b in registry.skill_blocks if include_pending or b.status == "approved"]
    if ov.skill_block_id is not None:
        if ov.skill_block_id not in {b.id for b in blocks}:
            raise ValueError("skills block is not available (unknown, or pending review)")
        skill_block_id = ov.skill_block_id
        trace.append(f"skills: {skill_block_id} (owner-specified)")
    else:
        skill_block_id = _choose("skills", [(b.id, b.tags, " ".join(f"{lb} {t}" for lb, t in b.lines),
                                             registry.skill_blocks.index(b)) for b in blocks], sc, trace)
        # (g) the chosen block's approved Office variant (the composer names it <id>+office) when the posting signals
        # Office, Excel or other Microsoft tools: it adds only approved evidence to the same block
        variant = f"{skill_block_id}+office"
        if office_signal(target, pos) and variant in {b.id for b in blocks}:
            skill_block_id = variant
            trace.append(f"skills: {variant} (the approved Office variant of the chosen block; the posting asks for Office "
                         "tools)")

    sums = [m for m in registry.summaries if include_pending or m.status == "approved"]
    if ov.summary_id is not None:
        if ov.summary_id not in {m.id for m in sums}:
            raise ValueError("summary is not available (unknown, or pending review)")
        summary_id = ov.summary_id
        trace.append(f"summary: {summary_id} (owner-specified)")
    else:
        summary_id = _choose("summary", [(m.id, m.tags, m.text, registry.summaries.index(m)) for m in sums], sc, trace)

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

    core = core_atoms(registry, target, include_pending)

    def draft(lays: dict[str, tuple[str, ...]]) -> CvPlan:
        return CvPlan(order, heading, project_order, dict(lays), skill_block_id, summary_id, details, compact_level,
                      max_level, (), ())

    # toward the readability aim: leave out the least relevant optional bullet while the CV is above the aim
    omissions: list[Omission] = []
    aim = "about 450 to 500 words" if word_target == WORD_TARGET else f"at most {word_target} words"
    words = _words(registry, draft(layouts))
    while words > word_target:
        cands = [(sscore[i], o, i) for o in owners if o not in fixed and len(layouts[o]) > 1
                 for i in layouts[o] if not set(by_id[i].atoms) & set(core[o])]
        if not cands:
            break
        rel, o, i = min(cands, key=lambda c: (c[0], -owners.index(c[1]), -idx[c[2]]))
        layouts[o] = tuple(x for x in layouts[o] if x != i)
        omissions.append(Omission(o, i, by_id[i].atoms, (
            f"optional for {CAREER_LABELS[pos.career]}: it shows no core tag of the family and none of the JD's top "
            f"tags, and is not its role's most relevant achievement; left out as the least relevant optional bullet "
            f"(relevance {rel:g}) while the CV had {words} words, above the readability aim ({aim})")))
        trace.append(f"{o}: left out {i} (optional, relevance {rel:g}; {words} words)")
        words = _words(registry, draft(layouts))
    trace.append(f"words: {words} (readability aim: {aim}); omitted {len(omissions)}")

    pending = sorted({i for ids in layouts.values() for i in ids if by_id[i].status != "approved"})
    pending += [f"skills:{b.id}" for b in registry.skill_blocks if b.id == skill_block_id and b.status != "approved"]
    pending += [f"summary:{m.id}" for m in registry.summaries if m.id == summary_id and m.status != "approved"]
    trace.append(f"summary: {summary_id}; order: {'>'.join(order)}; heading: {heading}")
    return CvPlan(order, heading, project_order, layouts, skill_block_id, summary_id, details, compact_level, max_level,
                  tuple(pending), tuple(trace), pos.career, pos.top_tags, core, tuple(omissions),
                  {o: round(v, 4) for o, v in owner_rel.items()}, words)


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

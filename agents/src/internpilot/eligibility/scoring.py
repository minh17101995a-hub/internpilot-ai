"""Soft-fit score (0–100) and evidence confidence. Informational only; never affects eligibility.

Deterministic, grounded matching (no model). Skills: curated vocabulary on the job's requirement statements. Experience
(D6): an experience / project / achievement fact counts only when it mentions one of the job's grounded skills or a
curated role phrase found in the title — generic words never earn credit; no such match is reported as insufficient
evidence. Contribution = matches × tier multiplier. Missing description ⇒ title-only, capped."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from internpilot.eligibility.skills import (
    VOCABULARY,
    SkillRequirement,
    _mentions,
    extract_skill_requirements,
)
from internpilot.eligibility.tiers import Tier, fact_tier
from internpilot.eligibility.types import Fact, Job, ProfileSnapshot, Weights

STOP = {"and", "or", "the", "a", "an", "of", "for", "in", "to", "with", "at", "on", "by", "intern", "internship", "role", "team", "we", "you", "our", "your",
        "is", "are", "be", "will", "as", "this", "that", "from", "professional", "academic", "learning", "roles", "work", "experience",
        # generic verbs / qualifiers that are not evidence of a skill, and requirement words (handled by G9, not by fit)
        "build", "run", "join", "support", "help", "drive", "own", "lead", "only", "must", "required", "preferred", "strong", "good", "ability", "able",
        "singaporeans", "singaporean", "singapore", "citizens", "citizen", "residents", "resident", "permanent", "sponsorship", "visa", "pass", "students", "student"}
SCOPE_TAG = re.compile(r"\[(PROFESSIONAL|ACADEMIC|LEARNING)\]", re.IGNORECASE)


def tokens(s: str | None) -> set[str]:
    if not s:
        return set()
    s = SCOPE_TAG.sub(" ", s.lower())
    return {t for t in (x.strip(".,;:!?()") for x in re.findall(r"[a-z][a-z0-9+#.-]{1,}", s)) if t not in STOP and len(t) > 2}


@dataclass(frozen=True)
class FactUse:
    fact_id: str
    tier: Tier
    multiplier: float
    overlap: int
    matched: tuple[str, ...]


@dataclass(frozen=True)
class Dimension:
    id: str
    weight: float
    raw: float | None  # 0..1 or None when it cannot be computed
    weighted: float | None
    reason: str
    facts: tuple[FactUse, ...] = ()


@dataclass(frozen=True)
class FitResult:
    skill_requirements: tuple[SkillRequirement, ...]
    score: float | None
    title_only: bool
    capped: bool
    dimensions: tuple[Dimension, ...]
    evidence_confidence: Literal["high", "medium", "low", "none"]
    confidence_reason: str
    fact_ids: tuple[str, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _mult(t: Tier, w: Weights) -> float:
    return {"confirmed": w.tier_confirmed, "owner_attested": w.tier_owner_attested, "reported": w.tier_reported, "unknown": w.tier_unknown}[t]


# curated role phrases (D6): matched in the job title and in experience facts; deliberately specific
ROLE_PHRASES: dict[str, tuple[str, ...]] = {
    "Software engineering": (r"\bsoftware\s+(?:engineer\w*|develop\w*)", r"\bback[-\s]?end\s+(?:engineer\w*|develop\w*)", r"\bfull[-\s]?stack\b"),
    "Data / business analysis": (r"\b(?:data|business|financial|product|growth|marketing)\s+(?:data\s+)?analy(?:st|sts|tics)\b",),
    "Data science": (r"\bdata\s+scien(?:ce|tist)s?\b",),
    "Machine learning engineering": (r"\b(?:machine\s+learning|ml)\s+engineer\w*",),
    "Product management": (r"\bproduct\s+manag(?:er|ement)\b",),
    "Growth": (r"\bgrowth\s+(?:marketing|analytics|strategy|product|manager|lead|team)\b",),
    "Reliability / technical operations": (r"\breliability\s+engineer\w*", r"\bsite\s+reliability\b", r"\btechnical\s+operations\b"),
    "Strategy / consulting": (r"\bstrategy\s+(?:consult\w*|analyst)\b", r"\bmanagement\s+consult\w*"),
    "Finance": (r"\bfinancial\s+(?:analyst|analysis|planning|reporting)\b", r"\bfp&a\b"),
}


def _grounded_terms(job: Job, reqs: list[SkillRequirement]) -> dict[str, tuple[str, ...]]:
    """The job's grounded terms: its extracted vocabulary skills plus role phrases stated in the title."""
    terms = {r.skill: VOCABULARY[r.skill] for r in reqs}
    for role, aliases in ROLE_PHRASES.items():
        if _mentions(job.title, aliases):
            terms[role] = aliases
    return terms


def _experience(facts: list[Fact], terms: dict[str, tuple[str, ...]], w: Weights) -> tuple[float | None, tuple[FactUse, ...], str]:
    cats = {"experience", "project", "achievement"}
    if not any(f.category in cats for f in facts):
        return None, (), "no experience, project or achievement facts in the profile"
    if not terms:
        return None, (), "not computed — the job states no grounded skill or curated role phrase to compare with (generic words are never used)"
    uses: list[FactUse] = []
    for f in sorted(facts, key=lambda x: x.id):
        if f.category not in cats:
            continue
        t = fact_tier(f)
        if t == "unknown":
            continue  # rejected / left-unverified / unknown-trust facts are never positive evidence (listed under gaps instead)
        hit = tuple(sorted(k for k, al in terms.items() if _mentions(f.claim, al)))
        if hit:
            uses.append(FactUse(f.id, t, _mult(t, w), len(hit), hit))
    if not uses:
        return 0.0, (), f"insufficient evidence: no experience/project/achievement fact mentions the job's grounded terms ({', '.join(sorted(terms))[:160]}) — not a gap in the candidate"
    # saturating: three facts each matching three grounded terms with confirmed evidence ≈ full marks
    raw = min(1.0, sum(u.multiplier * min(u.overlap, 3) / 3 for u in uses) / 3)
    return raw, tuple(uses), f"{len(uses)} fact(s) mention the job's grounded skills / role ({', '.join(sorted(terms))[:160]}), tier-weighted"


def _track(job: Job, p: ProfileSnapshot) -> tuple[float | None, str]:
    if not p.tracks:
        return None, "no tracks set in the career brief"
    tt = tokens(job.title)
    best = 0.0
    for tr in p.tracks:
        trt = tokens(tr)
        if trt:
            best = max(best, len(trt & tt) / len(trt))
    return best, f"title tokens vs tracks {list(p.tracks)}: best overlap {best:.2f}"


def _preferences(job: Job, p: ProfileSnapshot) -> tuple[float | None, str]:
    parts: list[float] = []
    notes: list[str] = []
    if p.preferred_companies:
        hit = any(tokens(c) and tokens(c) <= tokens(job.employer) for c in p.preferred_companies)
        parts.append(1.0 if hit else 0.0); notes.append("preferred employer" if hit else "not a preferred employer")
    if p.target_duration_months and job.posting_duration_months:
        d = abs(p.target_duration_months - job.posting_duration_months)
        parts.append(max(0.0, 1 - d / max(p.target_duration_months, 1))); notes.append(f"duration delta {d} months")
    if p.target_start and job.posting_start:
        y, m = (int(x) for x in p.target_start.split("-"))
        delta = abs((job.posting_start.year - y) * 12 + (job.posting_start.month - m))
        parts.append(max(0.0, 1 - delta / 6)); notes.append(f"start delta {delta} months")
    if not parts:
        return None, "no comparable preferences (no preferred companies, or the posting states no duration/start)"
    return sum(parts) / len(parts), "; ".join(notes)


LEVEL_WEIGHT = {"required": 1.0, "example": 0.6, "responsibility": 0.8, "title": 0.8, "preferred": 0.5}


def _skills_dimension(reqs: list[SkillRequirement], w: Weights, title_only: bool) -> tuple[float | None, tuple[FactUse, ...], str]:
    """Share of the job's grounded skill requirements that the profile evidences, weighted by requirement level and by
    the best evidence tier. No grounded requirement → not computed (never scored from generic words)."""
    if not reqs:
        return None, (), "no grounded skill requirement found (curated vocabulary on requirement/responsibility statements" + (", title only)" if title_only else ")")
    num = den = 0.0
    uses: list[FactUse] = []
    for r in reqs:
        lw = LEVEL_WEIGHT[r.level]
        den += lw
        if r.evidenced:
            num += lw * _mult(r.best_tier, w)
            fid = next(f for f, t in r.evidenced_by if t == r.best_tier)
            uses.append(FactUse(fid, r.best_tier, _mult(r.best_tier, w), 1, (r.skill,)))
    n_ev = sum(1 for r in reqs if r.evidenced)
    return num / den, tuple(uses), f"{n_ev} of {len(reqs)} grounded skill requirements evidenced in the profile, weighted by requirement level and evidence tier" + (" (title-only)" if title_only else "")


def score_fit(job: Job, p: ProfileSnapshot, facts: list[Fact], w: Weights) -> FitResult:
    w.validate()
    title_only = not (job.description_text and job.description_text.strip())
    reqs = extract_skill_requirements(job.title, job.description_text, facts)
    skills_raw, skills_use, skills_note = _skills_dimension(reqs, w, title_only)
    terms = _grounded_terms(job, reqs)
    exp_raw, exp_use, exp_note = _experience(facts, terms, w)
    track_raw, track_note = _track(job, p)
    pref_raw, pref_note = _preferences(job, p)
    used = [*skills_use, *exp_use]
    if used:
        conf_share = sum(1 for u in used if u.tier == "confirmed") / len(used)
        comp_raw: float | None = conf_share
        comp_note = f"{sum(1 for u in used if u.tier == 'confirmed')} of {len(used)} matched facts are confirmed"
    else:
        comp_raw, comp_note, conf_share = None, "no matched facts", 0.0
    dims = [
        Dimension("skills", w.skills, skills_raw, None if skills_raw is None else skills_raw * w.skills * 100, skills_note, skills_use),
        Dimension("track", w.track, track_raw, None if track_raw is None else track_raw * w.track * 100, track_note),
        Dimension("experience", w.experience, exp_raw, None if exp_raw is None else exp_raw * w.experience * 100, exp_note + (" (title-only)" if title_only else ""), exp_use),
        Dimension("preferences", w.preferences, pref_raw, None if pref_raw is None else pref_raw * w.preferences * 100, pref_note),
        Dimension("completeness", w.completeness, comp_raw, None if comp_raw is None else comp_raw * w.completeness * 100, comp_note),
    ]
    computable = [d for d in dims if d.weighted is not None]
    warnings: list[str] = []
    if not computable:
        score: float | None = None
        warnings.append("no fit dimension could be computed")
    else:
        # re-normalise over the computable weights so missing dimensions neither add nor subtract
        wsum = sum(d.weight for d in computable)
        score = round(sum(d.weighted for d in computable if d.weighted is not None) / wsum, 2)
        for d in dims:
            if d.weighted is None:
                warnings.append(f"{d.id}: not computed — {d.reason}")
    capped = False
    if title_only:
        warnings.insert(0, f"job description not available — title-only evaluation, score capped at {w.title_only_cap:g}")
        if score is not None and score > w.title_only_cap:
            score, capped = w.title_only_cap, True
    n_conf = sum(1 for u in used if u.tier == "confirmed")
    if title_only or not used:
        conf, why = ("none", "no matched evidence") if not used else ("low", "title-only evaluation")
    elif conf_share >= 0.6 and n_conf >= 2:
        conf, why = "high", f"{n_conf} confirmed facts matched"
    elif n_conf >= 1 or any(u.tier == "owner_attested" for u in used):
        conf, why = "medium", f"{n_conf} confirmed, {sum(1 for u in used if u.tier == 'owner_attested')} owner-attested facts matched"
    else:
        conf, why = "low", "only reported (unreviewed) facts matched"
    missing = [r.skill for r in reqs if not r.evidenced]
    if missing:
        warnings.append("absence of evidence is not evidence of absence: no profile fact evidences " + ", ".join(missing[:10])
                        + (f" (+{len(missing) - 10} more)" if len(missing) > 10 else "") + " — the fit score measures evidence recorded in the profile, not the candidate's actual abilities")
    if not reqs and not title_only:
        warnings.append("no reliable skill requirements could be extracted from the description with the curated vocabulary — skills not assessed (not a gap in the candidate)")
    if exp_raw == 0.0:
        warnings.append("experience: insufficient grounded evidence — no experience/project/achievement fact mentions the job's skills or role (generic word overlap is not counted; not a gap in the candidate)")
    rejected = [f.id for f in facts if f.review_state in ("rejected", "left_unverified") and any(_mentions(f.claim, al) for al in terms.values())]
    if rejected:
        warnings.append(f"{len(rejected)} matching fact(s) excluded as rejected / left unverified")
    return FitResult(tuple(reqs), score, title_only, capped, tuple(dims), conf, why, tuple(sorted({u.fact_id for u in used})), tuple(warnings))  # type: ignore[arg-type]

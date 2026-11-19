"""Relevance score: five dimensions, weighted to 100, each with the evidence that supports it.

The score ranks work for the owner to review. It is not a probability of an interview or an offer, and it never
makes an ineligible role eligible. Only owner-approved evidence statements are used; nothing is inferred from an
employer name or a degree. Deterministic: the same posting and the same evidence always give the same score.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from internpilot.screening.requirements import Check, SkillNeed, years_asked
from internpilot.screening.statements import clip, is_preferred, iter_statements

# Owner-approved for testing on 18 Nov 2026 (provisional). Eligibility gates never depend on these numbers.
WEIGHTS: dict[str, int] = {"evidence_match": 35, "career_alignment": 25, "industry_advantage": 15,
                           "skill_readiness": 15, "seniority_scope": 10}
TITLE_ONLY_CAP = 60.0
SCORE_NOTE = "The score ranks work to review. It is not a chance of an interview or an offer."

# What a posting asks someone to do, as themes. The same patterns are applied to the posting and to the evidence.
THEMES: dict[str, tuple[str, ...]] = {
    "product requirements and delivery": (r"\bproduct\s+requirements?\b", r"\bprd\b", r"\buser\s+stor(?:y|ies)\b",
                                          r"\bacceptance\s+criteria\b", r"\broadmaps?\b", r"\bbacklog\b",
                                          r"\bfeature(?:s)?\s+(?:spec|definition|prioriti[sz]ation|development)\b",
                                          r"\bproduct\s+(?:management|development|features?|specs?|improvements?)\b"),
    "go-to-market and launches": (r"\bgo[-\s]to[-\s]market\b", r"\bgtm\b", r"\blaunch(?:es|ed|ing)?\b", r"\broll[-\s]?outs?\b"),
    "user acquisition and growth": (r"\buser\s+acquisition\b", r"\bgrowth\b", r"\bactivation\b", r"\bretention\b",
                                    r"\bfunnels?\b", r"\bconversion\b", r"\buser\s+base\b"),
    "campaigns and marketing": (r"\bcampaigns?\b", r"\bmarketing\b", r"\bcontent\b", r"\bsocial\s+media\b", r"\bbrand(?:ing)?\b"),
    "partnerships and business development": (r"\bpartnerships?\b", r"\bpartners?\b", r"\baffiliates?\b",
                                              r"\bbusiness\s+development\b", r"\balliances?\b", r"\bkols?\b",
                                              r"\bambassadors?\b", r"\breferrals?\b", r"\binfluencers?\b"),
    "sales and account work": (r"\bsales\b", r"\blead\s+generation\b", r"\bleads\b", r"\bprospect(?:s|ing)?\b", r"\bpipeline\b",
                               r"\bpitch(?:es|ing)?\b", r"\baccount\s+management\b", r"\bclient\s+acquisition\b",
                               r"\bcold\s+(?:calls?|outreach|emails?)\b", r"\bclos(?:e|ing)\s+deals?\b", r"\bquota\b"),
    "customer lifecycle and CRM": (r"\bcrm\b", r"\blifecycle\b", r"\bsegment(?:s|ation)?\b", r"\bpush\s+notifications?\b",
                                   r"\bemail\s+marketing\b", r"\bre[-\s]?engagement\b", r"\bloyalty\b"),
    "data analysis and reporting": (r"\bdata\s+analy(?:sis|tics)\b", r"\banaly[sz](?:e|ing)\b", r"\binsights?\b",
                                    r"\bdashboards?\b", r"\breport(?:s|ing)\b", r"\bkpis?\b", r"\bmetrics\b", r"\btracking\b"),
    "market and competitor research": (r"\bmarket\s+research\b", r"\bcompetit(?:ive|or)s?\b", r"\blandscape\b",
                                       r"\bbenchmark(?:s|ing)?\b", r"\bmarket\s+(?:sizing|assessment|trends)\b"),
    "AI and automation": (r"\bai\b", r"\bartificial\s+intelligence\b", r"\bgen\s?ai\b", r"\bgenerative\b", r"\bllms?\b",
                          r"\bautomat(?:e|ion|ing)\b", r"\bagents?\b", r"\bprompts?\b"),
    "stakeholders and cross-functional work": (r"\bstakeholders?\b", r"\bcross[-\s]functional\b", r"\bcoordinat(?:e|ion|ing)\b",
                                               r"\bcollaborat(?:e|ion|ing)\b", r"\bwork(?:ing)?\s+closely\s+with\b"),
    "operations and process": (r"\boperations?\b", r"\bprocess(?:es)?\b", r"\bsops?\b", r"\bdocumentation\b",
                               r"\bproject\s+management\b", r"\bworkflows?\b"),
    "community and events": (r"\bcommunit(?:y|ies)\b", r"\bevents?\b", r"\bmeetups?\b"),
    "user research and testing": (r"\buser\s+research\b", r"\bcustomer\s+feedback\b", r"\buser\s+interviews?\b",
                                  r"\busability\b", r"\buat\b", r"\buser\s+acceptance\b", r"\btesting\b"),
    "trading, treasury and risk": (r"\btrading\b", r"\btreasury\b", r"\bliquidity\b", r"\bderivatives?\b", r"\brisk\b",
                                   r"\bportfolio\b", r"\bmarket\s+making\b"),
    "compliance and regulation": (r"\bcompliance\b", r"\bkyc\b", r"\baml\b", r"\bregulat(?:ory|ion|ions|ors?)\b", r"\blicen[cs]ing\b"),
}
# Registry tags that carry each theme. Used to tell the CV planner which approved statements matter for a posting.
THEME_TAGS: dict[str, tuple[str, ...]] = {
    "product requirements and delivery": ("product", "requirements", "acceptance", "prototype"),
    "go-to-market and launches": ("launch", "gtm", "product_marketing", "market_expansion"),
    "user acquisition and growth": ("acquisition", "growth", "adoption", "retention", "experimentation"),
    "campaigns and marketing": ("performance_marketing", "content", "influencer", "growth", "consumer"),
    "partnerships and business development": ("partnerships", "referral", "influencer", "outreach"),
    "sales and account work": ("sales", "outreach", "partnerships", "customer"),
    "customer lifecycle and CRM": ("crm", "segment", "retention", "customer_profiling", "customer"),
    "data analysis and reporting": ("analytics", "data", "dashboard", "reporting", "kpi", "governance"),
    "market and competitor research": ("research", "strategy", "market_expansion"),
    "AI and automation": ("ai", "prototype", "safeguards"),
    "stakeholders and cross-functional work": ("cross_functional", "coordination", "governance"),
    "operations and process": ("governance", "coordination", "safeguards"),
    "community and events": ("community", "influencer", "engagement"),
    "user research and testing": ("testing", "uat", "acceptance", "customer_profiling", "research"),
    "trading, treasury and risk": ("crypto", "fintech"),
    "compliance and regulation": ("safeguards", "governance"),
}
# Role families, in the order they are tested against the title (the first match wins).
FAMILY_RULES: tuple[tuple[str, str], ...] = (
    ("analytics_ai", (r"\bdata\s+(?:analyst|analytics|scien\w+|engineer\w*)\b|\banalytics\b|\bbusiness\s+intelligence\b"
                      r"|\bmachine\s+learning\b|\bai\s+(?:engineer|research|analyst)\w*\b|\binsights\s+analyst\b")),
    ("bd_partnerships", r"\bbusiness\s+development\b|\bpartnerships?\b|\baffiliates?\b|\balliances?\b|\bbd\b"),
    ("sales", r"\bsales\b|\baccount\s+(?:executive|manager|management)\b|\bcommercial\b"),
    ("marketing_growth", r"\bmarketing\b|\bgrowth\b|\bbrand\b|\bcontent\b|\bsocial\s+media\b|\bcrm\b|\bcampaigns?\b|\bcommunity\b"),
    ("product", r"\bproduct\b"),
    ("consulting", r"\bconsult\w*\b|\badvisory\b|\bventures?\b"),
    ("strategy_ops", (r"\bstrateg\w+\b|\boperations?\b|\bbiz\s*ops\b|\bbusiness\s+(?:management|analyst|operations)\b"
                      r"|\bchief\s+of\s+staff\b|\bplanning\b|\btransformation\b|\bprogram(?:me)?\s+management\b")),
)
FAMILIES = tuple(f for f, _ in FAMILY_RULES) + ("general",)
INDUSTRIES: dict[str, tuple[str, ...]] = {
    "digital assets": (r"\bcrypto\w*\b", r"\bdigital\s+assets?\b", r"\bblockchain\b", r"\bweb3\b", r"\bstablecoins?\b",
                       r"\bdefi\b", r"\btokens?\b", r"\bexchange\b"),
    "fintech and payments": (r"\bfintech\b", r"\bpayments?\b", r"\bremittance\b", r"\bwallets?\b", r"\blending\b",
                             r"\bdigital\s+bank\w*\b", r"\bneobank\w*\b"),
    "banking and capital markets": (r"\bbank(?:s|ing)?\b", r"\bcapital\s+markets\b", r"\bsecurities\b", r"\basset\s+management\b",
                                    r"\binvestment\b", r"\binsurance\b"),
    "e-commerce and marketplaces": (r"\be[-\s]?commerce\b", r"\bmarketplace\b", r"\bonline\s+retail\b", r"\bshoppers?\b"),
    "consumer brands": (r"\bbeauty\b", r"\bfmcg\b", r"\bconsumer\s+goods\b", r"\bretail\b", r"\bhospitality\b", r"\bluxury\b"),
    "consulting and professional services": (r"\bconsulting\b", r"\badvisory\b", r"\baudit\b", r"\bprofessional\s+services\b"),
    "technology and software": (r"\bsaas\b", r"\bsoftware\b", r"\bsemiconductors?\b", r"\bcloud\b", r"\bdeveloper\s+tools?\b"),
    "public sector": (r"\bgovernment\b", r"\bstatutory\s+board\b", r"\bpublic\s+(?:service|sector|agency)\b", r"\bministry\b"),
}
_SKILL_WEIGHT = {"mandatory": 1.0, "expected": 0.7, "example": 0.5, "preferred": 0.4}


@dataclass(frozen=True)
class EvidenceItem:
    """One owner-approved evidence statement (a CV bullet from the registry)."""

    id: str
    text: str
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class CandidateEvidence:
    statements: tuple[EvidenceItem, ...]
    track_weights: Mapping[str, float]                      # role family -> 0..1, the owner's own preference
    industries: Mapping[str, tuple[str, ...]] = field(default_factory=dict)   # industry -> evidence ids
    adjacent_industries: tuple[str, ...] = ()               # industries the owner treats as close to their own
    default_track_weight: float = 0.4

    def __post_init__(self) -> None:
        bad = [k for k in self.track_weights if k not in FAMILIES] + [k for k in self.industries if k not in INDUSTRIES]
        bad += [k for k in self.adjacent_industries if k not in INDUSTRIES]
        if bad:
            raise ValueError(f"unknown role families or industries: {sorted(bad)}")
        if any(not 0 <= v <= 1 for v in self.track_weights.values()) or not 0 <= self.default_track_weight <= 1:
            raise ValueError("track weights must be between 0 and 1")


@dataclass(frozen=True)
class Dimension:
    id: str
    weight: int
    raw: float | None            # 0..100, or None when it could not be assessed
    reason: str
    evidence: tuple[str, ...] = ()
    details: tuple[dict[str, object], ...] = ()

    @property
    def weighted(self) -> float | None:
        return None if self.raw is None else round(self.weight * self.raw / 100, 2)

    def as_dict(self) -> dict[str, object]:
        return {"id": self.id, "weight": self.weight, "raw": self.raw, "weighted": self.weighted, "reason": self.reason,
                "evidence": list(self.evidence), "details": [dict(d) for d in self.details]}


@dataclass(frozen=True)
class Relevance:
    score: float | None
    family: str
    industry: str | None
    title_only: bool
    capped: bool
    dimensions: tuple[Dimension, ...]
    note: str = SCORE_NOTE

    def as_dict(self) -> dict[str, object]:
        return {"score": self.score, "family": self.family, "industry": self.industry, "title_only": self.title_only,
                "capped": self.capped, "weights": dict(WEIGHTS), "dimensions": [d.as_dict() for d in self.dimensions],
                "note": self.note}

    def fit_summary(self) -> str:
        """One or two sentences for the review queue and the digest. No CV text."""
        by = {d.id: d for d in self.dimensions}
        return f"{by['evidence_match'].reason}. {by['career_alignment'].reason}."


def _themes_in(text: str) -> list[str]:
    return [t for t, pats in THEMES.items() if any(re.search(p, text, re.IGNORECASE) for p in pats)]


def classify_family(title: str, description: str | None = None) -> str:
    for fam, pat in FAMILY_RULES:
        if re.search(pat, title, re.IGNORECASE):
            return fam
    counts = {fam: len(re.findall(pat, description or "", re.IGNORECASE)) for fam, pat in FAMILY_RULES}
    best = max(counts.values(), default=0)
    return next((f for f, _ in FAMILY_RULES if counts[f] == best), "general") if best >= 3 else "general"


def classify_industry(employer: str, title: str, description: str | None) -> tuple[str | None, int]:
    text = f"{employer}\n{title}\n{description or ''}"
    counts = {ind: sum(len(re.findall(p, text, re.IGNORECASE)) for p in pats) for ind, pats in INDUSTRIES.items()}
    best = max(counts.values(), default=0)
    if best == 0:
        return None, 0
    return next(i for i in INDUSTRIES if counts[i] == best), best


def _evidence_match(title: str, description: str | None, ev: CandidateEvidence, employer: str | None = None) -> Dimension:
    w = WEIGHTS["evidence_match"]
    asked: dict[str, tuple[float, str]] = {}
    # company boilerplate (who the employer is, benefits, notices) is not a requirement of the role
    sources = [(title, 1.0)] if not (description or "").strip() else [
        (s.text, 0.5 if is_preferred(s) else 1.0) for s in iter_statements(description, employer) if s.section != "about"]
    for text, weight in sources:
        for theme in _themes_in(text):
            cur = asked.get(theme)
            asked[theme] = (min(3.0, (cur[0] if cur else 0.0) + weight), cur[1] if cur else clip(text))
    if not asked:
        return Dimension("evidence_match", w, None, "no assessable work themes found in the posting")
    support = {t: [e.id for e in ev.statements if t in _themes_in(e.text + " " + " ".join(e.tags))] for t in asked}
    total = sum(v[0] for v in asked.values())
    got = sum(asked[t][0] * (1.0 if len(ids) >= 2 else 0.6 if ids else 0.0) for t, ids in support.items())
    raw = round(100 * got / total, 1)
    covered = [t for t in asked if support[t]]
    missing = [t for t in asked if not support[t]]
    reason = f"approved evidence supports {len(covered)} of {len(asked)} work themes in the posting"
    if missing:
        reason += " (no approved evidence for: " + ", ".join(missing[:4]) + ")"
    details = tuple({"theme": t, "weight": asked[t][0], "posting_excerpt": asked[t][1], "evidence": support[t][:3]} for t in asked)
    used = tuple(dict.fromkeys(i for t in asked for i in support[t][:3]))
    return Dimension("evidence_match", w, raw, reason, used, details)


def _career(family: str, ev: CandidateEvidence) -> Dimension:
    weight = ev.track_weights.get(family, ev.default_track_weight)
    listed = "on your target list" if family in ev.track_weights else "not on your target list"
    return Dimension("career_alignment", WEIGHTS["career_alignment"], round(100 * weight, 1),
                     f"role family {family.replace('_', ' ')}: {listed} (your weight {weight:g})")


def _industry(industry: str | None, ev: CandidateEvidence) -> Dimension:
    w = WEIGHTS["industry_advantage"]
    if industry is None:
        return Dimension("industry_advantage", w, 50.0, "the posting's industry could not be identified")
    if ev.industries.get(industry):
        return Dimension("industry_advantage", w, 100.0, f"direct experience on record in {industry}", ev.industries[industry][:3])
    if industry in ev.adjacent_industries:
        return Dimension("industry_advantage", w, 65.0, f"{industry} is close to your recorded industries, not the same")
    return Dimension("industry_advantage", w, 35.0, f"no experience on record in {industry}; skills transfer only")


def _skills(needs: tuple[SkillNeed, ...]) -> Dimension:
    """Share of the tools the job needs (mandatory or expected) that are on the verified record. Tools the posting
    only prefers or lists as examples lower the result a little when missing; they never decide it."""
    w = WEIGHTS["skill_readiness"]
    if not needs:
        return Dimension("skill_readiness", w, 75.0, "the posting names no specific tools; not assessed further")
    core = [n for n in needs if n.strength in ("mandatory", "expected")]
    soft_missing = [n.skill for n in needs if n.strength in ("example", "preferred") and not n.met]
    if core:
        total = sum(_SKILL_WEIGHT[n.strength] for n in core)
        raw = 100 * sum(_SKILL_WEIGHT[n.strength] for n in core if n.met) / total
    else:
        raw = 75.0
    raw = max(0.0, raw - min(15.0, 5.0 * len(soft_missing)))
    gaps = [n.skill for n in needs if n.strength == "mandatory" and not n.met]
    if gaps:
        raw = min(raw, 40.0)
    met = [n.skill for n in needs if n.met]
    reason = f"{len(met)} of {len(needs)} named tools are on your verified record"
    if gaps:
        reason += "; mandatory and not met: " + ", ".join(gaps)
    elif soft_missing:
        reason += "; preferred or example tools not on your record: " + ", ".join(soft_missing)
    return Dimension("skill_readiness", w, round(raw, 1), reason, (), tuple(n.as_dict() for n in needs))


def _seniority(role: Check | None, description: str | None) -> Dimension:
    w = WEIGHTS["seniority_scope"]
    base = {"pass": 100.0, "unknown": 50.0, "fail": 0.0}[role.outcome] if role else 50.0
    reason = {100.0: "an internship", 50.0: "the role type is not confirmed as an internship", 0.0: "not an internship"}[base]
    years = years_asked(description)
    if years and years[0] >= 3 and base > 40.0:
        return Dimension("seniority_scope", w, 40.0, f"{reason}, but the posting asks for {years[0]} or more years of experience",
                         (), ({"posting_excerpt": years[1]},))
    return Dimension("seniority_scope", w, base, reason)


def score_relevance(*, employer: str, title: str, description: str | None, evidence: CandidateEvidence,
                    needs: tuple[SkillNeed, ...] = (), role: Check | None = None) -> Relevance:
    title_only = not (description or "").strip()
    family = classify_family(title, description)
    industry, _ = classify_industry(employer, title, description)
    dims = (_evidence_match(title, description, evidence, employer), _career(family, evidence), _industry(industry, evidence),
            _skills(needs), _seniority(role, description))
    usable = [d for d in dims if d.raw is not None]
    if not usable or dims[0].raw is None and title_only:
        return Relevance(None, family, industry, title_only, False, dims)
    weight = sum(d.weight for d in usable)
    score = round(sum(d.weight * (d.raw or 0.0) for d in usable) / weight, 1)
    capped = title_only and score > TITLE_ONLY_CAP
    return Relevance(min(score, TITLE_ONLY_CAP) if title_only else score, family, industry, title_only, capped, dims)


def terms_for_cv(relevance: Relevance) -> dict[str, float]:
    """Tag weights for the CV planner, from the themes the posting asks for. Ordering only: no content is created."""
    out: dict[str, float] = {}
    for d in relevance.dimensions:
        if d.id != "evidence_match":
            continue
        for item in d.details:
            theme, weight = str(item.get("theme")), float(str(item.get("weight", 1.0)))
            for tag in THEME_TAGS.get(theme, ()):
                out[tag] = round(out.get(tag, 0.0) + weight, 2)
    return dict(sorted(out.items()))

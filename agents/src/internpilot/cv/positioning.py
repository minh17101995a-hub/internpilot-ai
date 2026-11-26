"""Career-specific positioning for the CV planner (report 55, section 29). Deterministic; ordering and selection only.

The positioning of one posting is decided in two steps, and neither writes any text:

1. **A career family**, one of four, decided from the posting (title, JD clauses, industry, role family). It is the
   initial strategy: the tags the family values most and the section order. It is not a template.
2. **JD-specific tags**, read from the posting's own clauses with a fixed vocabulary. The same patterns are applied to
   each registry entry's own text and combined with its stored tags, so the private registry needs no manual tagging.

The planner (`internpilot.cv.tailor`) scores entries with the family's priority tags, the JD-specific tags and the
existing planning terms, and decides which achievements are core for this posting. The relevance score is not touched:
this module is used only after screening, to order and select approved registry entries.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from internpilot.screening.statements import is_preferred, iter_statements

CAREERS = ("ai_product", "financial_products", "product_delivery", "growth_marketing")
CAREER_LABELS = {"ai_product": "AI Product & Digital Innovation", "financial_products": "Financial Products & Digital Platforms",
                 "product_delivery": "Product Management & Delivery", "growth_marketing": "Growth & Marketing"}


def _rx(*patterns: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


# The JD-specific vocabulary. One tag per kind of work or domain; the same patterns read the posting and the registry.
SPECIFIC_TAGS: dict[str, tuple[re.Pattern[str], ...]] = {
    "ai_assisted_development": _rx(r"\bai[-\s](?:assisted|powered|enabled|native)\b", r"\bai\s+(?:coding|tools?|assistants?|agents?|models?)\b",
                                   r"\bgen(?:erative)?\s?ai\b", r"\bllms?\b", r"\blarge\s+language\s+models?\b",
                                   r"\bprompt(?:s|ing)?\b", r"\bcopilot\b", r"\bai\s+(?:products?|features?|solutions?)\b"),
    "workflow_automation": _rx(r"\bworkflow\s+automation\b", r"\bautomat(?:e|es|ed|ing|ion)\b", r"\brpa\b", r"\bno[-\s]code\b",
                               r"\blow[-\s]code\b", r"\bworkflows?\b"),
    "digital_innovation": _rx(r"\bdigital\s+(?:innovation|transformation)\b", r"\binnovat(?:e|ion|ions|ive)\b",
                              r"\bemerging\s+technolog(?:y|ies)\b"),
    # (b) improve or improvements, when they describe a process or workflow outcome: an improvement of how work is
    # done, or analysis turned into improvements; "improved user satisfaction" alone is not a process improvement
    "process_improvement": _rx(r"\b(?:process|workflow|operational|operations)\s+(?:improvements?|enhancements?|changes?|"
                               r"optimi[sz]ation|re-?engineering|redesign|efficienc(?:y|ies))\b",
                               r"\bimprov(?:e|es|ed|ing)\s+(?:[\w'-]+\s+){0,3}?(?:process(?:es)?|workflows?|operations?|efficiency|"
                               r"turnaround|throughput|cycle\s+times?|handoffs?|procedures?)\b",
                               r"\bimprovements?\s+(?:to|in|of)\s+(?:the\s+|its\s+|our\s+)?(?:[\w'-]+\s+)?(?:process(?:es)?|workflows?|"
                               r"operations?|procedures?)\b",
                               r"\b(?:findings|insights|analysis|feedback|recommendations?|root[-\s]causes?)\b[^.;:]{0,60}?"
                               r"\binto\b[^.;:]{0,40}?\bimprovements?\b",
                               r"\bstreamlin(?:e|ed|es|ing)\b", r"\bcontinuous\s+improvement\b",
                               r"\bstandard\s+operating\s+procedures?\b", r"\bsops?\b"),
    "requirements": _rx(r"\brequirements?\b", r"\buser\s+stor(?:y|ies)\b", r"\bprds?\b", r"\bbrds?\b", r"\bspecifications?\b",
                        r"\bbacklogs?\b"),
    "prototyping": _rx(r"\bprototyp(?:e|es|ed|ing)\b", r"\bmvps?\b", r"\bproofs?[-\s]of[-\s]concept\b", r"\bpocs?\b",
                       r"\bwirefram(?:e|es|ing)\b", r"\bmock[-\s]?ups?\b"),
    "testing": _rx(r"\btesting\b", r"\btest\s+(?:cases?|plans?|scripts?|scenarios?)\b", r"\bquality\s+assurance\b",
                   r"\bregression\b", r"\bdry\s+runs?\b"),
    "uat": _rx(r"\buat\b", r"\buser\s+acceptance\b", r"\bacceptance\s+(?:testing|criteria|tests?)\b"),
    "kpi_governance": _rx(r"\bkpis?\b", r"\bkey\s+performance\s+indicators?\b", r"\bokrs?\b",
                          r"\b(?:performance|success)\s+metrics\b", r"\bmetrics?\s+(?:framework|definitions?|reviews?)\b"),
    "dashboards": _rx(r"\bdashboards?\b", r"\btableau\b", r"\bpower\s?bi\b", r"\blooker\b"),
    "cross_functional_delivery": _rx(r"\bcross[-\s](?:functional|team)\b", r"\bstakeholders?\b", r"\bagile\b", r"\bscrum\b",
                                     r"\bsprints?\b", r"\bjira\b", r"\bend[-\s]to[-\s]end\b"),
    "office": _rx(r"\b(?:microsoft|ms)\s+office\b", r"\boffice\s+365\b", r"\bmicrosoft\s+365\b", r"\bexcel\b", r"\bpowerpoint\b",
                  r"\b(?:microsoft|ms)\s+(?:word|tools|suite|teams|outlook|applications?|apps)\b"),
    # (d) finance as a domain ("trade finance", "consumer banking"), not a department ("work with the finance team")
    "financial_products": _rx(r"\bfinancial\s+(?:products?|services|platforms?)\b", r"\bbanking\s+products?\b",
                              r"\bpayments?\b", r"\bwallets?\b", r"\bfintech\b", r"\bdigital\s+bank(?:s|ing)?\b",
                              r"\bremittances?\b", r"\b(?:card|cards|deposit|deposits)\s+products?\b",
                              r"\b(?:trade|consumer|retail|corporate|sme|embedded|digital|personal|supply[-\s]chain)\s+finance\b",
                              r"\bfinance\s+products?\b",
                              r"\b(?:retail|corporate|digital|online|mobile|transaction|investment|private|consumer)\s+banking\b"),
    "trading_investing": _rx(r"\btrading\b", r"\btraders?\b", r"\binvest(?:ing|ment|ments|ors?)\b", r"\bbrokerage\b",
                             r"\bwealth\b", r"\bcrypto(?:currenc(?:y|ies))?\b", r"\bdigital\s+assets?\b",
                             r"\b(?:crypto|digital\s+asset|stock)\s+exchanges?\b"),
    "lending_liquidity": _rx(r"\blending\b", r"\bloans?\b", r"\bliquidity\b", r"\btreasury\b", r"\bmortgages?\b",
                             r"\bbnpl\b", r"\bbuy\s+now,?\s+pay\s+later\b",
                             r"\bcredit\s+(?:cards?|products?|risk|lines?|facilit(?:y|ies)|limits?)\b"),
    "compliance": _rx(r"\bcompliance\b", r"\bregulat(?:ory|ion|ions)\b", r"\bkyc\b", r"\baml\b", r"\brisk\s+(?:management|controls?)\b"),
    "product_management": _rx(r"\bproduct\s+(?:management|managers?|owners?|ownership|roadmaps?|discovery|lifecycle)\b",
                              r"\bproduct[-\s]owner\b", r"\broadmaps?\b"),
    "product_adoption": _rx(r"\badoption\b", r"\bactivation\b", r"\bonboarding\b", r"\bretention\b", r"\bconversion\b",
                            r"\buser\s+growth\b", r"\bnew\s+users\b"),
    "customer_analysis": _rx(r"\bcustomer\s+(?:analysis|analytics|insights?|segmentation|research|profiling|data|needs)\b",
                             r"\bsegmentation\b", r"\bcohorts?\b", r"\buser\s+research\b"),
    # (c) user growth, trading or transaction volume and money figures are commercial results too
    "commercial_impact": _rx(r"\brevenue\b", r"\bcommercial\b", r"\bp&l\b", r"\bprofitab(?:le|ility)\b", r"\bmoneti[sz](?:e|ed|ation)\b",
                             r"\bgmv\b", r"\baum\b", r"\btvl\b", r"\bbusiness\s+impact\b", r"\bunit\s+economics\b",
                             r"\bmarket\s+share\b", r"\bcost\s+savings?\b",
                             r"\b(?:trading|transaction|trade|payment|deposit|loan|lending)\s+volumes?\b",
                             r"\b\d[\d,.]*\s*[kmb]?\+?\s+(?:new\s+|active\s+|paying\s+)?(?:users|customers|clients|traders|"
                             r"merchants|members|sign-?ups|downloads|transactions)\b",
                             r"\buser\s+growth\b", r"\bnew\s+users\b",
                             r"(?:\b(?:s|us|a|hk)\$|[$€£¥])\s?\d"),
    "growth_marketing": _rx(r"\bmarketing\b", r"\bcampaigns?\b", r"\bgrowth\b", r"\bseo\b", r"\bsem\b", r"\bsocial\s+media\b",
                            r"\bbrand(?:ing)?\b", r"\bcontent\b", r"\bperformance\s+marketing\b"),
    # (a) business-development context only: "partners" alone (suppliers, logistics partners) is not partnerships
    "partnerships": _rx(r"\bpartnerships?\b", r"\balliances?\b", r"\bbusiness\s+development\b", r"\baffiliates?\b",
                        r"\bpartner\s+(?:programs?|programmes?|networks?|channels?|ecosystems?|management|acquisition|"
                        r"onboarding|referrals?|integrations?|deals?)\b",
                        r"\breferral\s+(?:programs?|programmes?|partners?|schemes?|campaigns?)\b", r"\bkols?\b",
                        r"\binfluencers?\b"),
    "experimentation": _rx(r"\bexperiment(?:s|ation|ing)?\b", r"\ba/b\s+test(?:s|ing)?\b"),
}
# Stored registry tags that already carry a specific meaning (the coarse planning tags stay as they are).
STORED_TO_SPECIFIC: dict[str, str] = {
    "requirements": "requirements", "acceptance": "uat", "uat": "uat", "testing": "testing", "prototype": "prototyping",
    "kpi": "kpi_governance", "dashboard": "dashboards", "cross_functional": "cross_functional_delivery",
    "crypto": "trading_investing", "fintech": "financial_products", "adoption": "product_adoption",
    "segment": "customer_analysis", "customer_profiling": "customer_analysis", "growth": "growth_marketing",
    "performance_marketing": "growth_marketing", "content": "growth_marketing", "partnerships": "partnerships",
    "referral": "partnerships", "outreach": "partnerships", "experimentation": "experimentation",
    "tool:Microsoft Office": "office",
}
# What each family values, with weights. The weight-3 tags are its core tags (see `core_tags`).
FAMILY_PRIORITY: dict[str, dict[str, float]] = {
    "ai_product": {"ai_assisted_development": 3, "workflow_automation": 3, "digital_innovation": 2, "process_improvement": 2,
                   "prototyping": 2, "requirements": 2, "testing": 2},
    "financial_products": {"financial_products": 3, "trading_investing": 3, "lending_liquidity": 3, "product_adoption": 2,
                           "customer_analysis": 2, "commercial_impact": 2, "dashboards": 1, "compliance": 1},
    "product_delivery": {"requirements": 3, "uat": 3, "kpi_governance": 3, "product_management": 2, "dashboards": 2,
                         "cross_functional_delivery": 2, "testing": 2, "office": 2, "prototyping": 1},
    "growth_marketing": {"growth_marketing": 3, "partnerships": 3, "product_adoption": 2, "customer_analysis": 2,
                         "commercial_impact": 2, "experimentation": 2, "dashboards": 1},
}
# The section that leads, by family; a registry may name career ids in `projects_first_families` to decide instead.
PROJECTS_FIRST = {"ai_product": True, "product_delivery": True, "financial_products": False, "growth_marketing": False}
# The role family whose approved projects heading a career uses when the registry has none for the career itself.
HEADING_FAMILY = {"ai_product": "analytics_ai", "product_delivery": "product", "financial_products": "product",
                  "growth_marketing": "marketing_growth"}

# ---- the career classifier ---------------------------------------------------------------------------------------
_TITLE = {
    "ai_product": (4.0, re.compile(r"\bai\b|\bartificial\s+intelligence\b|\bgen(?:erative)?\s?ai\b|\bmachine\s+learning\b"
                                   r"|\bautomation\b|\bdigital\s+(?:innovation|transformation)\b|\binnovation\b|\bllms?\b",
                                   re.IGNORECASE)),
    # (d) finance words in a title count toward financial products ("trade finance", "banking", "payments", ...)
    "financial_products": (3.0, re.compile(r"\bfinanc(?:e|ial)\b|\btrading\b|\btreasury\b|\blending\b|\bliquidity\b"
                                           r"|\bwealth\b|\binvest(?:ing|ment|ments|or|ors)?\b|\bbanking\b|\bpayments?\b"
                                           r"|\bfintech\b|\bdigital\s+assets?\b|\bcrypto\w*\b|\bdeposits?\b|\bloans?\b",
                                           re.IGNORECASE)),
    "growth_marketing": (3.0, re.compile(r"\bmarketing\b|\bgrowth\b|\bbrand\w*\b|\bcontent\b|\bsocial\s+media\b|\bcampaigns?\b"
                                         r"|\bcommunity\b|\bpartnerships?\b|\bbusiness\s+development\b|\bcrm\b|\bacquisition\b"
                                         r"|\bsales\b", re.IGNORECASE)),
    "product_delivery": (2.0, re.compile(r"\bproduct\b|\bprojects?\b|\bdelivery\b|\bbusiness\s+analys\w+\b|\bprogram(?:me)?\b"
                                         r"|\boperations\b|\bstrategy\b|\bscrum\b|\bagile\b", re.IGNORECASE)),
}
# How much each JD-specific tag says about each family (per unit of tag strength).
TAG_CAREER: dict[str, dict[str, float]] = {
    "ai_assisted_development": {"ai_product": 1.0}, "workflow_automation": {"ai_product": 1.0},
    "digital_innovation": {"ai_product": 1.0},
    "prototyping": {"ai_product": 0.5, "product_delivery": 0.5}, "process_improvement": {"ai_product": 0.5, "product_delivery": 0.5},
    "testing": {"product_delivery": 0.5, "ai_product": 0.5},
    "requirements": {"product_delivery": 1.0}, "uat": {"product_delivery": 1.0}, "kpi_governance": {"product_delivery": 1.0},
    "product_management": {"product_delivery": 0.5, "ai_product": 0.25},
    "cross_functional_delivery": {"product_delivery": 1.0}, "office": {"product_delivery": 0.25},
    "dashboards": {"product_delivery": 0.5, "financial_products": 0.25, "growth_marketing": 0.25},
    "financial_products": {"financial_products": 1.0}, "trading_investing": {"financial_products": 1.0},
    "lending_liquidity": {"financial_products": 1.0}, "compliance": {"financial_products": 0.5},
    "product_adoption": {"financial_products": 0.5, "growth_marketing": 0.5},
    "customer_analysis": {"financial_products": 0.5, "growth_marketing": 0.5},
    "commercial_impact": {"financial_products": 0.5, "growth_marketing": 0.5},
    "growth_marketing": {"growth_marketing": 1.0}, "partnerships": {"growth_marketing": 1.0},
    "experimentation": {"growth_marketing": 0.5, "ai_product": 0.25},
}
_INDUSTRY = {"digital assets": ("financial_products", 3.0), "fintech and payments": ("financial_products", 3.0),
             "banking and capital markets": ("financial_products", 3.0)}
_ROLE_FAMILY = {"analytics_ai": ("ai_product", 1.0), "product": ("product_delivery", 1.0),
                "marketing_growth": ("growth_marketing", 1.0), "bd_partnerships": ("growth_marketing", 1.0),
                "sales": ("growth_marketing", 1.0), "strategy_ops": ("product_delivery", 1.0),
                "consulting": ("product_delivery", 1.0)}
TOP_TAGS = 4          # the JD's top tags: the strongest JD-specific tags, at most this many
# (e) Title intent: a title that names AI, or finance, decides the family unless the JD body clearly outweighs it.
_INTENT = {
    "ai_product": re.compile(r"\bai\b|\bgen\s?ai\b|\bgenerative\s+ai\b|\bllms?\b|\blarge\s+language\s+models?\b"
                             r"|\bmachine\s+learning\b|\bartificial\s+intelligence\b", re.IGNORECASE),
    "financial_products": re.compile(r"\bfinanc(?:e|ial)\b|\bbanking\b|\bpayments?\b|\blending\b|\bliquidity\b"
                                     r"|\binvest(?:ing|ment|ments|or|ors)?\b|\btrading\b|\btreasury\b|\bwealth\b|\bfintech\b"
                                     r"|\bcrypto\w*\b|\bdigital\s+assets?\b", re.IGNORECASE),
}
CLEAR_MARGIN = 4.0    # the body outweighs a title's intent when another family's tag points are double its own and 4 more


@dataclass(frozen=True)
class Positioning:
    """The posting's career family, its JD-specific tags (tag -> strength) and how the family was decided."""

    career: str
    jd_tags: Mapping[str, float] = field(default_factory=dict)
    basis: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.career not in CAREERS:
            raise ValueError(f"unknown career family {self.career!r}")
        unknown = sorted(set(self.jd_tags) - set(SPECIFIC_TAGS))
        if unknown:
            raise ValueError(f"unknown JD-specific tags: {', '.join(unknown)}")

    @property
    def label(self) -> str:
        return CAREER_LABELS[self.career]

    @property
    def top_tags(self) -> tuple[str, ...]:
        order = list(SPECIFIC_TAGS)
        ranked = sorted((t for t, v in self.jd_tags.items() if v >= 1.0), key=lambda t: (-self.jd_tags[t], order.index(t)))
        return tuple(ranked[:TOP_TAGS])

    def as_dict(self) -> dict[str, Any]:
        return {"career": self.career, "jd_tags": dict(sorted(self.jd_tags.items())), "basis": list(self.basis)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Positioning:
        return cls(str(data["career"]), {str(k): float(v) for k, v in dict(data.get("jd_tags") or {}).items()},
                   tuple(str(x) for x in data.get("basis") or ()))


def tags_in(text: str) -> frozenset[str]:
    """The JD-specific tags a text shows."""
    return frozenset(t for t, pats in SPECIFIC_TAGS.items() if any(p.search(text) for p in pats))


def entry_tags(text: str, stored: Iterable[str]) -> frozenset[str]:
    """A registry entry's specific tags: read from its own text, plus those its stored tags already carry."""
    return tags_in(text) | {STORED_TO_SPECIFIC[t] for t in stored if t in STORED_TO_SPECIFIC}


def jd_tags(title: str, description: str | None, employer: str | None = None) -> dict[str, float]:
    """Tag strengths for one posting: each requirement clause that shows a tag counts 1 (a preferred one 0.5), at most
    3; the title adds 2. Company boilerplate ("about") does not count. Deterministic."""
    clauses = [(s.text, 0.5 if is_preferred(s) else 1.0) for s in iter_statements(description, employer)
               if s.section != "about"] if (description or "").strip() else []
    out: dict[str, float] = {}
    for tag, pats in SPECIFIC_TAGS.items():
        n = min(3.0, sum(w for text, w in clauses if any(p.search(text) for p in pats)))
        n += 2.0 if any(p.search(title) for p in pats) else 0.0
        if n > 0:
            out[tag] = round(n, 2)
    return dict(sorted(out.items()))


def classify_career(title: str, tags: Mapping[str, float], *, family: str = "general",
                    industry: str | None = None) -> tuple[str, tuple[str, ...]]:
    """The career family for a posting, with the basis of the decision. Always one of the four.

    Points come from the title (4 for an AI or innovation title, 3 for a domain or growth title, 2 for a generic
    product or delivery title), from the JD-specific tags (strength times the tag's weight for the family), from the
    industry (3 for a financial industry) and from the role family (1). The highest total wins; a tie goes to the
    title's points, then the tags' points, then the order of CAREERS.

    Title intent comes first: a title that names AI (AI, GenAI, generative AI, LLM, machine learning) decides AI
    Product & Digital Innovation, and one that names finance (finance, banking, payments, lending, liquidity,
    investing, trading, treasury, wealth) decides Financial Products, unless the JD body clearly outweighs it: another
    family's tag points at least double the intended family's and at least 4 more. A title naming both goes to the
    one with more points."""
    title_pts = {c: w if rx.search(title) else 0.0 for c, (w, rx) in _TITLE.items()}
    tag_pts = dict.fromkeys(CAREERS, 0.0)
    for tag, v in tags.items():
        for c, w in TAG_CAREER.get(tag, {}).items():
            tag_pts[c] += v * w
    extra = dict.fromkeys(CAREERS, 0.0)
    if industry in _INDUSTRY:
        c, w = _INDUSTRY[industry]
        extra[c] += w
    if family in _ROLE_FAMILY:
        c, w = _ROLE_FAMILY[family]
        extra[c] += w
    total = {c: round(title_pts[c] + tag_pts[c] + extra[c], 2) for c in CAREERS}

    def key(c: str) -> tuple[float, float, float, int]:
        return (total[c], title_pts[c], tag_pts[c], -CAREERS.index(c))

    best = max(CAREERS, key=key)
    intent = [c for c, rx in _INTENT.items() if rx.search(title)]
    why = "highest points"
    if intent:
        lead = max(intent, key=key)
        body = round(tag_pts[lead], 2)
        over = [c for c in CAREERS if c != lead and tag_pts[c] >= max(2 * body, body + CLEAR_MARGIN)]
        if over:
            best = max(over, key=key)
            why = f"the title names {lead}, but the JD body clearly outweighs it ({best} {tag_pts[best]:g} against {body:g})"
        else:
            best = lead
            why = f"title intent: the title names {lead}; no other family's JD body clearly outweighs it"
    basis = (f"career {best} ({CAREER_LABELS[best]}): {why}",
             "points " + ", ".join(f"{c} {total[c]:g}" for c in CAREERS),
             "title " + ", ".join(f"{c} {title_pts[c]:g}" for c in CAREERS if title_pts[c]),
             f"industry {industry or 'none'}; role family {family}")
    return best, basis


def positioning_for(title: str, description: str | None, *, employer: str | None = None, family: str = "general",
                    industry: str | None = None) -> Positioning:
    """The positioning of one posting, from its title and JD (screening has read and verified the JD)."""
    tags = jd_tags(title, description, employer)
    career, basis = classify_career(title, tags, family=family, industry=industry)
    return Positioning(career, tags, basis)


def core_tags(career: str) -> frozenset[str]:
    """The family's core tags: an achievement that shows one is core for every posting of the family."""
    return frozenset(t for t, w in FAMILY_PRIORITY[career].items() if w >= 3)


# A target without a recorded JD positioning (an older state, or a caller with the title only) takes its career from
# the role family the screening decided, when that family maps to one; otherwise the title decides.
FAMILY_CAREER = {"product": "product_delivery", "analytics_ai": "ai_product", "marketing_growth": "growth_marketing",
                 "bd_partnerships": "growth_marketing", "sales": "growth_marketing", "strategy_ops": "product_delivery",
                 "consulting": "product_delivery"}


def fallback_positioning(title: str, family: str, terms: Mapping[str, float] | None = None) -> Positioning:
    """The positioning when no JD positioning was recorded: the career from the role family, else from the title; the
    JD-specific tags from the title and from the planning terms that carry a specific meaning (scaled to at most 3)."""
    tags = jd_tags(title, None)
    theme = {k: v for k, v in (terms or {}).items() if not k.startswith("tool:")}
    top = max(theme.values(), default=0.0)
    for term, v in theme.items():
        tag = STORED_TO_SPECIFIC.get(term)
        if tag and top > 0:
            tags[tag] = max(tags.get(tag, 0.0), round(3.0 * v / top, 2))
    tags = dict(sorted(tags.items()))
    if family in FAMILY_CAREER:
        career = FAMILY_CAREER[family]
        why = (f"career {career} ({CAREER_LABELS[career]}) from the role family {family}; "
               "no JD positioning was recorded")
        return Positioning(career, tags, (why,))
    career, basis = classify_career(title, tags, family=family)
    return Positioning(career, tags, (*basis, "no JD positioning was recorded: title only"))

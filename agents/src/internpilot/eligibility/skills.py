"""Curated, deterministic skill/tool vocabulary applied to job requirement statements (no model, no free-form keywords).

Only skills that (a) are in the vocabulary below and (b) appear in a requirement / responsibility statement of the job
description (or the title) are listed — nothing is invented, generic English and employer names can never appear.
Each listed skill is either evidenced by a profile fact (with that fact's trust tier) or "not evidenced in the profile",
which never means the candidate lacks it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from internpilot.eligibility.tiers import Tier, fact_tier
from internpilot.eligibility.types import Fact

Level = Literal["required", "example", "preferred", "responsibility", "title"]

# canonical skill → alias patterns (case-insensitive, word-bounded). Kept short and specific on purpose.
VOCABULARY: dict[str, tuple[str, ...]] = {
    "SQL": (r"\bsql\b", r"\bpostgres(ql)?\b", r"\bmysql\b", r"\bbigquery\b"),
    "Python": (r"\bpython\b", r"\bpandas\b", r"\bnumpy\b"),
    "R": (r"\bR\s+(programming|language|studio)\b", r"\brstudio\b", r"\btidyverse\b"),
    "Excel / spreadsheets": (r"\bexcel\b", r"\bgoogle\s+sheets\b", r"\bspreadsheets?\b"),
    "Financial modelling": (r"\bfinancial\s+model(l)?ing\b", r"\bfinancial\s+models?\b", r"\bdcf\b", r"\bvaluation\b"),
    "Accounting / financial analysis": (r"\baccounting\b", r"\bfinancial\s+(analysis|statements|reporting)\b", r"\breconciliation\b"),
    "Tableau": (r"\btableau\b",),
    "Power BI": (r"\bpower\s*bi\b",),
    "Looker": (r"\blooker\b",),
    "Metabase": (r"\bmetabase\b",),
    "Databricks / Spark": (r"\bdatabricks\b", r"\b(apache\s+)?spark\b", r"\bpyspark\b"),
    "Snowflake / dbt": (r"\bsnowflake\b", r"\bdbt\b"),
    "Dashboards / data visualisation": (r"\bdashboards?\b", r"\bdata\s+visuali[sz]ation\b"),
    "Data analysis": (r"\bdata\s+analy(sis|tics)\b", r"\banaly[sz]e\s+data\b", r"\bquantitative\s+analysis\b"),
    "Statistics": (r"\bstatistic(s|al)\b", r"\bregression\b", r"\bhypothesis\s+test"),
    "Experimentation / A/B testing": (r"\ba/b\s+test", r"\bab\s+test", r"\bexperiment(s|ation)?\b", r"\bsplit\s+test"),
    "Product analytics / funnels": (r"\bproduct\s+analytics\b", r"\bfunnel(s)?\b", r"\bcohort\s+analysis\b", r"\bretention\s+analysis\b"),
    "Product management": (r"\bproduct\s+management\b", r"\bproduct\s+requirements?\b", r"\bprd\b", r"\broadmap(s)?\b", r"\bbacklog\b"),
    "Go-to-market / product launches": (r"\bgo[-\s]to[-\s]market\b", r"\bgtm\b", r"\bproduct\s+launch(es)?\b"),
    "Growth / performance marketing": (r"\bgrowth\s+marketing\b", r"\bperformance\s+marketing\b", r"\bpaid\s+(acquisition|media|social)\b", r"\buser\s+acquisition\b"),
    "Lifecycle / CRM marketing": (r"\blifecycle\s+marketing\b", r"\bcrm\s+(marketing|campaigns?)\b", r"\bemail\s+marketing\b", r"\bbraze\b"),
    "CRM tools (Salesforce / HubSpot)": (r"\bsalesforce\b", r"\bhubspot\b", r"\bcrm\b"),
    "SEO / SEM": (r"\bseo\b", r"\bsem\b", r"\bsearch\s+engine\s+(optimi[sz]ation|marketing)\b"),
    "Google Analytics": (r"\bgoogle\s+analytics\b", r"\bga4\b"),
    "Market research / competitive analysis": (r"\bmarket\s+research\b", r"\bcompetitive\s+(analysis|landscape|intelligence)\b", r"\bmarket\s+sizing\b"),
    "User research": (r"\buser\s+research\b", r"\bux\s+research\b", r"\busability\s+test"),
    "Stakeholder management": (r"\bstakeholder\s+management\b", r"\bcross[-\s]functional\b", r"\bstakeholders?\b"),
    "Project management": (r"\bproject\s+management\b", r"\bjira\b", r"\basana\b"),
    "Machine learning": (r"\bmachine\s+learning\b", r"\bml\b", r"\bdeep\s+learning\b", r"\bscikit[-\s]learn\b", r"\bpytorch\b", r"\btensorflow\b"),
    "Generative AI / LLMs": (r"\bgenerative\s+ai\b", r"\bgenai\b", r"\bllms?\b", r"\blarge\s+language\s+models?\b", r"\bprompt\s+engineering\b"),
    "NLP": (r"\bnlp\b", r"\bnatural\s+language\s+processing\b"),
    "Java": (r"\bjava\b(?!script)",),
    "JavaScript / TypeScript": (r"\bjavascript\b", r"\btypescript\b", r"\bnode(\.js)?\b", r"\breact\b"),
    "Go": (r"\bgolang\b", r"\bgo\s+(language|programming)\b"),
    "C / C++": (r"\bc\+\+", r"\bc\s+programming\b"),
    "Cloud (AWS / GCP / Azure)": (r"\baws\b", r"\bamazon\s+web\s+services\b", r"\bgcp\b", r"\bgoogle\s+cloud\b", r"\bazure\b"),
    "Kubernetes / Docker": (r"\bkubernetes\b", r"\bk8s\b", r"\bdocker\b"),
    "Terraform / infrastructure as code": (r"\bterraform\b", r"\binfrastructure\s+as\s+code\b"),
    "Git": (r"\bgit\b", r"\bgithub\b", r"\bversion\s+control\b"),
    "Payments / fintech": (r"\bpayments?\b", r"\bfintech\b", r"\bdigital\s+assets?\b", r"\bcrypto(currency)?\b"),
    "Fraud / risk analysis": (r"\bfraud\b", r"\brisk\s+(analysis|management|modelling|modeling)\b"),
    "Figma / design tools": (r"\bfigma\b", r"\bsketch\s+app\b"),
}

# "need" counts only as a verb ("you need", "needs to", "is needed"): the noun ("business needs") asks nothing of the
# candidate (report 55, finding 3)
REQUIRED_CUES = re.compile(r"\b(require[sd]?|requirements?|must|(?:you|candidates?|applicants?|interns?|we|will|would|must|should|do|does|did|also)\s+need(?:s|ed)?|"
                           r"(?:you|we)(?:'ll|’ll)\s+need|need(?:s|ed)?\s+to|needed|should\s+have|proficien\w*|experience\s+(?:\w+\s+){0,2}?(?:with|in|using)|"
                           r"experience\s+(?:coding|programming|writing|building|working|developing)|familiar(ity)?\s+with|knowledge\s+of|qualifications?|you\s+have|"
                           r"strong\s+\w+\s+skills|skills?\s+in|degree\s+in|comfortable\s+(?:with|using)|ability\s+to\s+(?:code|program|write|use|query))\b", re.IGNORECASE)
PREFERRED_CUES = re.compile(r"\b(nice\s+to\s+have|bonus|preferred|a\s+plus|plus\s+if|ideally|desirable|advantageous)\b", re.IGNORECASE)
# a responsibility statement addresses the candidate's role, or is an imperative bullet ("Build dashboards …");
# a sentence describing the company ("Millions of businesses use X to accept payments") is not one
RESPONSIBILITY_CUES = re.compile(r"\b(you\s+will|you'll|you\s+would|in\s+this\s+role|the\s+role\s+(involves|includes)|responsibilit\w+|your\s+(day|work|role))\b", re.IGNORECASE)
IMPERATIVE_START = re.compile(r"^[\s\-•–*·]*(join|build|analy[sz]e|develop|design|own|run|support|work|use|create|manage|drive|deliver|conduct|partner|collaborate|help|lead|define|write|research|prepare|monitor|track|automate|implement|improve|identify|evaluate|assist)\b", re.IGNORECASE)
BOILERPLATE = re.compile(r"\b(equal\s+opportunit\w*|benefits?|we\s+offer|perks|about\s+(us|the\s+company)|our\s+mission|founded\s+in|headquartered|privacy\s+(policy|notice)|accommodation|applicants?\s+will\s+be\s+considered|e-?verify|salary\s+range|compensation)\b", re.IGNORECASE)
# D4: non-requirement context. A learning outcome ("gain experience in X"), the team's own stack ("we work mostly in X",
# "technologies like X") or a description of the team ("The X team ensures …") never makes X a candidate requirement.
OUTCOME_CUES = re.compile(r"\b(?:gain(?:ing)?|get|getting|build(?:ing)?\s+(?:up\s+)?your|develop(?:ing)?\s+your|grow(?:ing)?\s+your)\s+(?:\w+\s+){0,2}?(?:experience|exposure|skills?|knowledge|expertise)"
                          r"(?:\s+(?:in|with|of|using|across))?|\byou(?:'ll|\s+will)\s+(?:learn|gain|develop|get\s+to)\b|\bopportunit(?:y|ies)\s+to\b|\blearn\s+(?:about|how|to)\b|\bexposure\s+to\b", re.IGNORECASE)
CONTEXT_CUES = re.compile(r"\bwe\s+(?:work|build|code|write)\s+(?:mostly|mainly|primarily|largely)?\s*(?:in|with)\b|\bour\s+(?:tech(?:nology)?\s+)?stack\b|\btechnologies\s+(?:like|such\s+as|including)\b|"
                          r"\b(?:languages|tools|tooling|frameworks),?\s+including\b|\b(?:recent|past|previous|example|sample)\s+(?:intern\s+)?projects?\s+(?:include|have\s+included)\b|\bopen[-\s]source\s+technologies\b", re.IGNORECASE)
TEAM_DESC_START = re.compile(r"^(?:the|our)\s+(?:[\w&/-]+\s+){0,5}?team\s+(?:ensures|is|builds|owns|works|supports|helps|manages|operates|runs|drives|partners|focuses|powers)\b", re.IGNORECASE)
EXAMPLE_CUES = re.compile(r"\b(?:such\s+as|for\s+example|for\s+instance|including|like)\b|\be\.g\.", re.IGNORECASE)
ABBREVIATIONS = ("e.g.", "i.e.", "etc.", "vs.", "incl.", "approx.", "E.g.", "I.e.")
SPLIT_RE = r"(?<=[.!?;])\s+|\n+|\s+[•\-–*]\s+"
_DOT = "\u2024"  # one-dot leader: placeholder so abbreviations do not end a statement (D5)

@dataclass(frozen=True)
class SkillRequirement:
    skill: str
    level: Level
    excerpt: str
    evidenced_by: tuple[tuple[str, Tier], ...]  # (fact_id, tier) for facts mentioning the skill, usable tiers only
    best_tier: Tier

    @property
    def evidenced(self) -> bool:
        return self.best_tier != "unknown"


def split_pieces(description: str) -> list[str]:
    """Statement pieces of a description; 'e.g.', 'i.e.', 'etc.' never end a statement (D5)."""
    protected = description
    for a in ABBREVIATIONS:
        protected = protected.replace(a, a.replace(".", _DOT))
    return [raw.strip(" •-–*\t").replace(_DOT, ".") for raw in re.split(SPLIT_RE, protected)]


def _statements(title: str, description: str | None) -> list[tuple[Level, str]]:
    """Candidate statements (title + every non-boilerplate piece ≥ 8 chars). The level is decided per skill mention."""
    out: list[tuple[Level, str]] = [("title", title)]
    if not description:
        return out
    for s in split_pieces(description):
        if len(s) < 8 or BOILERPLATE.search(s):
            continue
        out.append(("responsibility", s))  # placeholder level; see mention_level
    return out


def _mask(piece: str, pattern: re.Pattern[str]) -> str:
    return pattern.sub(lambda m: " " * len(m.group(0)), piece)


def _in_example_list(between: str) -> bool:
    """True when the text between a required cue and the mention opens an example list that is still open
    ("such as Java, C++, Python"); a closed parenthetical "(e.g., Python, git) and data visualization" is not."""
    last = None
    for m in EXAMPLE_CUES.finditer(between):
        last = m
    if last is None:
        return False
    tail = between[last.end():]
    return between[: last.start()].count("(") <= between[: last.start()].count(")") or ")" not in tail


def mention_level(piece: str, start: int) -> tuple[Level | None, str]:
    """(level or None, reason) for a skill mentioned at `start` in `piece`. None = context, not a requirement.

    The nearest cue BEFORE the mention decides (learning outcomes are masked first, so "gain experience in X" is never
    "experience in X"); with no cue before it, a piece that describes the team is context, otherwise a cue later in the
    piece decides (preferred > required > responsibility). A required statement that introduces examples ("such as X")
    makes X an example of the requirement, not individually mandatory."""
    cues: list[tuple[int, int, str]] = []
    for kind, pat in (("outcome", OUTCOME_CUES), ("context", CONTEXT_CUES)):
        cues += [(m.start(), m.end(), kind) for m in pat.finditer(piece)]
    masked = _mask(_mask(piece, OUTCOME_CUES), CONTEXT_CUES)
    for kind, pat in (("preferred", PREFERRED_CUES), ("required", REQUIRED_CUES), ("responsibility", RESPONSIBILITY_CUES)):
        cues += [(m.start(), m.end(), kind) for m in pat.finditer(masked)]
    if IMPERATIVE_START.search(masked):
        cues.append((0, 0, "responsibility"))  # an imperative bullet covers the whole statement
    before = [c for c in cues if c[1] <= start]
    if before:
        _s, e, kind = max(before, key=lambda c: (c[1], c[0]))
        if kind == "outcome":
            return None, "learning outcome, not a requirement"
        if kind == "context":
            return None, "team / stack context, not a requirement"
        if kind == "required" and PREFERRED_CUES.search(masked):
            return "preferred", "statement marked as preferred / nice to have"
        if kind == "required" and _in_example_list(masked[e:start]):
            return "example", "example given for a required statement"
        return kind, f"{kind} cue before the mention"  # type: ignore[return-value]
    if TEAM_DESC_START.search(piece):
        return None, "describes the team, not a requirement"
    after = {c[2] for c in cues if c[0] >= start}
    for kind in ("preferred", "required", "responsibility"):
        if kind in after:
            return kind, f"{kind} cue later in the statement"  # type: ignore[return-value]
    return None, "no requirement cue"


def _mentions(text: str, aliases: tuple[str, ...]) -> re.Match[str] | None:
    for a in aliases:
        m = re.search(a, text, flags=re.IGNORECASE if not a.startswith(r"\bR\s") else 0)
        if m:
            return m
    return None


def _all_mentions(text: str, aliases: tuple[str, ...]) -> list[re.Match[str]]:
    out: list[re.Match[str]] = []
    for a in aliases:
        out += list(re.finditer(a, text, flags=re.IGNORECASE if not a.startswith(r"\bR\s") else 0))
    return sorted(out, key=lambda m: m.start())


LEVEL_RANK: dict[Level, int] = {"required": 0, "example": 1, "preferred": 2, "responsibility": 3, "title": 4}
TIER_RANK: dict[Tier, int] = {"confirmed": 3, "owner_attested": 2, "reported": 1, "unknown": 0}


def extract_skill_requirements(title: str, description: str | None, facts: list[Fact]) -> list[SkillRequirement]:
    """Deterministic: vocabulary order, strongest level per skill, facts in id order."""
    stmts = _statements(title, description)
    found: dict[str, tuple[Level, str]] = {}
    for skill, aliases in VOCABULARY.items():
        for kind, s in stmts:
            for m in _all_mentions(s, aliases):
                level: Level | None = "title" if kind == "title" else mention_level(s, m.start())[0]
                if level is None:
                    continue
                if skill not in found or LEVEL_RANK[level] < LEVEL_RANK[found[skill][0]]:
                    a, b = max(0, m.start() - 50), m.end() + 50
                    found[skill] = (level, s[a:b].strip()[:120])
    reqs: list[SkillRequirement] = []
    for skill, aliases in VOCABULARY.items():
        if skill not in found:
            continue
        level, excerpt = found[skill]
        ev: list[tuple[str, Tier]] = []
        for f in sorted(facts, key=lambda x: x.id):
            t = fact_tier(f)
            if t != "unknown" and _mentions(f.claim, aliases):
                ev.append((f.id, t))
        best: Tier = max((t for _, t in ev), key=lambda t: TIER_RANK[t], default="unknown")
        reqs.append(SkillRequirement(skill, level, excerpt, tuple(ev), best))
    return reqs

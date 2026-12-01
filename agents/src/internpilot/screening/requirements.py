"""What a posting requires, checked against the candidate's recorded constraints. Deterministic; nothing is inferred.

Each check returns pass, fail or unknown.
- fail: a hard conflict. It always overrides the score and no override can shortlist the role.
- unknown, blocking: the posting says something only the owner can settle. No CV is created automatically.
- unknown, not blocking: a condition carried to the owner for review before applying. Work authorisation and school
  approval are always of this kind: the system never answers them and never treats them as satisfied.
UNKNOWN is never read as a pass.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Literal

from internpilot.eligibility.location import REMOTE_RE, assess_location
from internpilot.eligibility.posting import (
    WORK_AUTH_PATTERNS,
    parse_cohort,
    parse_duration,
    parse_window,
)
from internpilot.eligibility.roles import classify_role
from internpilot.eligibility.skills import IMPERATIVE_START, mention_level
from internpilot.screening.statements import (
    clip,
    has_mandatory_cue,
    is_negated,
    is_preferred,
    iter_statements,
    strip_marker,
)

Outcome = Literal["pass", "fail", "unknown"]
DegreeLevel = Literal["bachelor", "master", "phd"]
SkillStrength = Literal["mandatory", "expected", "example", "preferred"]
YM = tuple[int, int]

# Tools and technical skills a posting can name. A requirement is met only by an entry on the verified record;
# experience at an employer or a degree never implies one.
TECHNICAL: dict[str, tuple[str, ...]] = {
    "SQL": (r"\bsql\b", r"\bpostgres(?:ql)?\b", r"\bmysql\b", r"\bbigquery\b"),
    "Python": (r"\bpython\b", r"\bpandas\b", r"\bnumpy\b"),
    "R": (r"\bR\s+(?:programming|language|studio)\b", r"\brstudio\b"),
    "Excel": (r"\bexcel\b", r"\bspreadsheets?\b", r"\bgoogle\s+sheets\b"),
    "VBA": (r"\bvba\b", r"\bexcel\s+macros?\b"),
    "Tableau": (r"\btableau\b",),
    "Power BI": (r"\bpower\s*bi\b",),
    "Looker": (r"\blooker\b",),
    "Metabase": (r"\bmetabase\b",),
    "Databricks": (r"\bdatabricks\b",),
    "Spark": (r"\b(?:apache\s+)?spark\b", r"\bpyspark\b"),
    "Snowflake / dbt": (r"\bsnowflake\b", r"\bdbt\b"),
    "Alteryx": (r"\balteryx\b",),
    "Statistical modelling": (r"\bstatistical\s+model", r"\bregression\s+(?:analysis|model)", r"\bhypothesis\s+test"),
    "Machine learning": (r"\bmachine\s+learning\b", r"\bdeep\s+learning\b", r"\bpytorch\b", r"\btensorflow\b"),
    "Java": (r"\bjava\b(?!script)",),
    "JavaScript / TypeScript": (r"\bjavascript\b", r"\btypescript\b", r"\bnode\.js\b", r"\breact(?:\.js)?\b"),
    "Solidity / smart contracts": (r"\bsolidity\b", r"\bsmart[-\s]contract\s+(?:development|programming|audit\w*)\b"),
    "Cloud (AWS / GCP / Azure)": (r"\baws\b", r"\bgcp\b", r"\bgoogle\s+cloud\b", r"\bazure\b"),
    "Git": (r"\bgit\b", r"\bgithub\b"),
    "Figma": (r"\bfigma\b",),
    "Adobe Creative Suite": (r"\badobe\b", r"\bphotoshop\b", r"\billustrator\b", r"\bpremiere\b", r"\bafter\s+effects\b"),
    "Canva": (r"\bcanva\b",),
    "Google Analytics": (r"\bgoogle\s+analytics\b", r"\bga4\b"),
    "Salesforce": (r"\bsalesforce\b",),
    "HubSpot": (r"\bhubspot\b",),
    "PowerPoint": (r"\bpowerpoint\b",),
    "Microsoft Office": (r"\bmicrosoft\s+office\b", r"\bms\s+office\b", r"\boffice\s+365\b"),
    "Financial modelling": (r"\bfinancial\s+model(?:l)?ing\b", r"\bdcf\b"),
    # each AI product is its own entry: using one never counts as using another (ChatGPT is not Copilot)
    "ChatGPT": (r"\bchatgpt\b",),
    "Gemini": (r"\bgemini\b",),
    "Claude": (r"\bclaude\b",),
    "Microsoft Copilot": (r"\bcopilot\b",),
    "Generative AI tools": (r"\bgenerative\s+ai\b", r"\bgen\s?ai\b", r"\bai[-\s]powered\s+tools\b", r"\bai\s+tools\b"),
    # building with models is a technical skill of its own; it is not implied by using AI tools
    "LLM development / prompt engineering": (r"\bllms?\b", r"\blarge\s+language\s+models?\b", r"\bprompt\s+engineering\b",
                                             r"\bfine[-\s]tun(?:e|ed|ing)\b", r"\bretrieval[-\s]augmented\b"),
    "Jira": (r"\bjira\b",),
}
_ADVANCED = re.compile(r"\b(?:advanced|expert|expert[-\s]level|highly\s+proficient)\b", re.IGNORECASE)
_LEVEL_RANK = {"basic": 0, "intermediate": 1, "advanced": 2, "expert": 3}

_DEGREE: dict[DegreeLevel, str] = {
    "bachelor": (r"\bbachelor(?:'s|’s|s)?\b|\bundergraduates?\b|\bundergrads?\b|\bpenultimate\b"
                 r"|\b(?:second|third|final|2nd|3rd|4th)[-\s]year\b|\byear\s+[1-4]\b"),
    "master": (r"\bmaster(?:'s|’s|s)?\b|\bpostgraduates?\b|\bpost[-\s]graduates?\b|\bgraduate\s+students?\b"
               r"|\bm\.?sc\b|\bmba\b"),
    "phd": r"\bph\.?\s?d\b|\bdoctoral\b|\bdoctorate\b",
}
_STUDY_CUE = re.compile(
    r"\b(?:pursuing|studying|enrolled|enrolment|enrollment|students?|undergraduates?|undergrads?|postgraduates?"
    r"|penultimate|year\s+of\s+study|reading\s+for|working\s+towards?|matriculated|candidates?\s+(?:in|from))\b"
    r"|\b(?:second|third|final|2nd|3rd|4th)[-\s]year\b|\byear\s+[1-4]\b", re.IGNORECASE)
_ONLY = re.compile(r"\b(?:only|exclusively|strictly)\b", re.IGNORECASE)
_NOT_OPEN = re.compile(r"\bnot\s+(?:open|available|eligible|applicable|suitable)\s+(?:to|for)\b|\bcannot\s+(?:accept|consider)\b"
                       r"|\bunable\s+to\s+(?:accept|consider)\b", re.IGNORECASE)
_ANY_LEVEL = re.compile(r"\ball\s+(?:levels|years|degree\s+levels)\b|\bany\s+(?:level|year)\s+of\s+study\b"
                        r"|\bregardless\s+of\s+(?:year|level|degree)\b|\ball\s+students\b", re.IGNORECASE)
# school conditions, in two groups (report 55, finding 1): a credit-bearing condition can be settled by the owner's
# recorded credit-bearing status; an endorsement letter or a leave of absence always waits for the owner's own check
_SCHOOL_CREDIT = re.compile(r"\bcredit[-\s]bearing\b|\bfor\s+academic\s+credit\b", re.IGNORECASE)
_SCHOOL_ENDORSE = re.compile(r"\bschool[-\s]endorsed\b|\b(?:endorsement|support)\s+letter\b"
                             r"|\bletter\s+of\s+(?:support|endorsement)\b|\bendors\w+\s+(?:by|from)\s+(?:your|the)\s+(?:school|university)\b"
                             r"|\bleave\s+of\s+absence\b", re.IGNORECASE)
_ACADEMIC = re.compile(r"\b(?:c?gpa|grade\s+point\s+average)\b|\b(?:first|second)[-\s]class\b|\bsecond\s+upper\b"
                       r"|\bminimum\s+(?:grade|score)\b", re.IGNORECASE)
_CLEARANCE = re.compile(r"\bsecurity\s+clearance\b", re.IGNORECASE)
_YEARS = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(?:\d{1,2}\s*)?\+?\s*years?(?:'|’)?\s+(?:of\s+)?"
                    r"(?:(?:relevant|prior|working|work|professional|industry|full[-\s]time)\s+){0,2}experience", re.IGNORECASE)
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class Programme:
    """An employer's internship programme, recorded from the employer's own posting text (never assumed)."""

    employer: str
    title_contains: str
    source_url: str
    source_quote: str


@dataclass(frozen=True)
class CandidateConstraints:
    """Owner-provided facts the checks compare against. Nothing here is derived from a CV or an employer name."""

    availability_start: date
    availability_end: date
    degree_level: DegreeLevel                              # the programme being pursued now
    degrees_held: frozenset[DegreeLevel] = frozenset()
    expected_graduation: YM | None = None
    verified_languages: frozenset[str] = frozenset()
    verified_skills: frozenset[str] = frozenset()          # keys of TECHNICAL
    skill_levels: Mapping[str, str] = field(default_factory=dict)   # e.g. {"Excel": "intermediate"}
    not_held_skills: frozenset[str] = frozenset()          # keys of TECHNICAL recorded as not held
    remote_ok: bool = False
    school_approval: Literal["owner_reported", "documented", "unknown"] = "unknown"
    # whether the owner's own internship counts as credit-bearing (an owner statement or a document); unknown by default
    credit_bearing: Literal["owner_confirmed", "documented", "unknown"] = "unknown"
    internship_programmes: tuple[Programme, ...] = ()
    experience_years: int | None = None                    # owner-recorded full years of work experience (a floor)

    def __post_init__(self) -> None:
        if self.availability_end < self.availability_start:
            raise ValueError("availability_end is before availability_start")
        unknown = (set(self.verified_skills) | set(self.not_held_skills) | set(self.skill_levels)) - set(TECHNICAL)
        if unknown:
            raise ValueError(f"unknown skill keys: {sorted(unknown)}")
        if set(self.verified_skills) & set(self.not_held_skills):
            raise ValueError("a skill cannot be both verified and recorded as not held")


@dataclass(frozen=True)
class Check:
    id: str
    name: str
    outcome: Outcome
    blocking: bool
    reason: str
    excerpt: str | None = None
    action: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name, "outcome": self.outcome, "blocking": self.blocking,
                "reason": self.reason, "excerpt": self.excerpt, "action": self.action}


@dataclass(frozen=True)
class SkillNeed:
    skill: str
    strength: SkillStrength
    met: bool
    recorded_not_held: bool
    excerpt: str
    note: str = ""
    group: str = ""          # an OR group ("one or more of: A, B"): met when any member is on the verified record

    def as_dict(self) -> dict[str, object]:
        out: dict[str, object] = {"skill": self.skill, "strength": self.strength, "met": self.met,
                                  "recorded_not_held": self.recorded_not_held, "excerpt": self.excerpt, "note": self.note}
        if self.group:
            out["group"] = self.group
        return out


def _ym(d: date) -> YM:
    return (d.year, d.month)


def _fmt(ym: YM) -> str:
    return f"{_MONTHS[ym[1] - 1]} {ym[0]}"


def _whole_months(c: CandidateConstraints) -> tuple[bool, bool]:
    last = calendar.monthrange(c.availability_end.year, c.availability_end.month)[1]
    return c.availability_start.day == 1, c.availability_end.day == last


TIMING = "TIMING CONFLICT: "


def period_check(description: str | None, c: CandidateConstraints, title: str = "") -> Check:
    """Stated internship window and minimum duration against the availability, at month granularity. The title is read
    too: "Intern, Operations (Jan - Jun 2027)" states its period there."""
    name, cid = "Internship period", "R-PERIOD"
    if not (description or "").strip():
        return Check(cid, name, "unknown", True, "job description not available", None, "Read the official posting")
    text = f"{title}\n{description}" if title.strip() else str(description)
    win, dur = parse_window(text), parse_duration(text)
    a0, a1 = _ym(c.availability_start), _ym(c.availability_end)
    avail = f"{_fmt(a0)} to {_fmt(a1)}"
    weeks = ((c.availability_end - c.availability_start).days + 1) / 7
    too_long = (f"{TIMING}the posting asks for at least {dur.min_weeks:g} weeks; your availability ({avail}) is about {weeks:.0f} weeks"
                if dur.status == "stated" and dur.min_weeks is not None and dur.min_weeks > weeks + 1 else None)
    ask = "Decide whether to ask the employer about the dates or to skip this role"
    if win.status == "conflicting":
        return Check(cid, name, "unknown", True, "the posting states conflicting internship dates", win.excerpt, ask)
    if win.status == "vague":
        return Check(cid, name, "unknown", True, "the posting's timing is vague (no explicit months)", win.excerpt,
                     "Confirm the exact start and end months with the employer")
    if win.status == "stated" and win.start is not None and win.end is not None:
        span = f"{_fmt(win.start)} to {_fmt(win.end)}"
        if win.end < a0 or win.start > a1:
            return Check(cid, name, "fail", True, f"{TIMING}the stated period ({span}) does not overlap your availability ({avail})",
                         win.excerpt, "Nothing to do unless your availability changes")
        if win.start >= a0 and win.end <= a1:
            whole_start, whole_end = _whole_months(c)
            if (win.start == a0 and not whole_start) or (win.end == a1 and not whole_end):
                return Check(cid, name, "unknown", True, f"the stated period ({span}) uses a month you are only partly available in",
                             win.excerpt, "Confirm the exact dates with the employer")
            if too_long:
                return Check(cid, name, "unknown", True, too_long, dur.excerpt, ask)
            return Check(cid, name, "pass", False, f"the stated period ({span}) lies inside your availability ({avail})", win.excerpt)
        sides = [s for s, bad in (("starts before", win.start < a0), ("ends after", win.end > a1)) if bad]
        return Check(cid, name, "unknown", True, f"{TIMING}the stated period ({span}) {' and '.join(sides)} your availability ({avail})",
                     win.excerpt, ask)
    if win.status == "stated" and win.start is not None:
        if win.start > a1:
            return Check(cid, name, "fail", True, f"{TIMING}the stated start ({_fmt(win.start)}) is after your availability ({avail})",
                         win.excerpt, "Nothing to do unless your availability changes")
        if win.start < a0:
            return Check(cid, name, "unknown", True, f"{TIMING}the stated start ({_fmt(win.start)}) is before your availability ({avail})",
                         win.excerpt, ask)
        if too_long:
            return Check(cid, name, "unknown", True, too_long, dur.excerpt, ask)
        return Check(cid, name, "unknown", False, f"start stated ({_fmt(win.start)}); the end date is not stated", win.excerpt,
                     "Confirm the end date with the employer before applying")
    if too_long:
        return Check(cid, name, "unknown", True, too_long, dur.excerpt, ask)
    return Check(cid, name, "unknown", False, "the posting does not state the internship dates (intake unknown)", None,
                 "Confirm the intake and dates with the employer before applying")


def _levels_in(text: str) -> set[DegreeLevel]:
    return {lv for lv, pat in _DEGREE.items() if re.search(pat, text, re.IGNORECASE)}


def degree_check(title: str, description: str | None, c: CandidateConstraints, employer: str | None = None) -> Check:
    """Degree-level wording. A posting that names only another level of study is uncertain, never assumed open."""
    name, cid = "Degree level", "R-DEGREE"
    lv = c.degree_level
    study: dict[DegreeLevel, str] = {}
    hold: dict[DegreeLevel, str] = {}
    any_level: str | None = None
    statements = [title, *(s.text for s in iter_statements(description, employer) if s.section != "about")]
    for text in statements:
        found = _levels_in(text)
        if _ANY_LEVEL.search(text):
            any_level = any_level or clip(text)
        if not found:
            continue
        if _NOT_OPEN.search(text) and lv in found:
            return Check(cid, name, "fail", True, f"the posting says it is not open to {lv}'s-level students", clip(text),
                         "Nothing to do unless the employer changes the requirement")
        if _ONLY.search(text) and lv not in found and _STUDY_CUE.search(text):
            return Check(cid, name, "fail", True,
                         f"the posting is restricted to {', '.join(sorted(found))} students only", clip(text),
                         "Nothing to do unless the employer changes the requirement")
        target = study if _STUDY_CUE.search(text) else hold
        for f in found:
            target.setdefault(f, clip(text))
    if any_level:
        return Check(cid, name, "pass", False, "the posting is open to all levels of study", any_level)
    if lv in study:
        return Check(cid, name, "pass", False, f"the posting names {lv}'s-level students", study[lv])
    if study:
        named = ", ".join(sorted(study))
        return Check(cid, name, "unknown", True,
                     f"the posting's wording names {named} students; it does not say whether {lv}'s students are accepted",
                     next(iter(study.values())), f"Ask the employer whether {lv}'s students are accepted")
    not_met = sorted(set(hold) - set(c.degrees_held))
    if not_met:
        return Check(cid, name, "unknown", True,
                     f"the posting asks for a {', '.join(not_met)} degree, which is not on your record as completed",
                     hold[not_met[0]], "Check with the employer whether a degree in progress is accepted")
    if hold:
        return Check(cid, name, "pass", False, f"the posting asks for a {', '.join(sorted(hold))} degree, which you hold",
                     next(iter(hold.values())))
    return Check(cid, name, "pass", False, "no degree-level restriction is stated")


_LEARN_ALTERNATIVE = re.compile(
    r"\bor\s+(?:an?\s+|the\s+)?(?:\w+\s+){0,2}?(?:willing(?:ness)?|eager(?:ness)?|keen(?:ness)?|readiness|desire|ability|openness)"
    r"\s+to\s+learn\b|\bor\s+(?:be\s+)?(?:willing|eager|keen|open)\s+to\s+learn\b",
    re.IGNORECASE,
)


# report 55, finding 3: using LLM tools is tool use; building, training, prototyping or deploying with models is
# development. A bare "LLM(s)" mention is tool use only when a usage cue comes before it and no development cue does;
# otherwise it stays development, as before.
LLM_DEV_KEY, GENAI_KEY = "LLM development / prompt engineering", "Generative AI tools"
_LLM_BARE = re.compile(r"\bllms?\b|\blarge\s+language\s+models?\b", re.IGNORECASE)
_LLM_USE = re.compile(r"\b(?:use\s+of|using|uses?|hands[-\s]on\s+(?:use|experience)|familiar(?:ity)?\s+with"
                      r"|experience\s+(?:with|using|in\s+using)|comfortable\s+(?:with|using)|leverag\w*|working\s+with)\b",
                      re.IGNORECASE)
_LLM_DEV = re.compile(r"\b(?:build\w*|develop\w*|train\w*|fine[-\s]?tun\w*|deploy\w*|prompt\s+engineer\w*|retrieval[-\s]augmented"
                      r"|rag|architect\w*|implement\w*|prototyp\w*|engineer\w*|evaluat\w*\s+(?:llms?|models?))\b", re.IGNORECASE)
# report 55, finding 4: alternatives after a requirement ("familiarity with one or more of: A, B, C") form one group
_ALT_CUE = re.compile(r"\b(?:one\s+or\s+more\s+of|at\s+least\s+one\s+of|any\s+(?:one\s+)?of|either)\b", re.IGNORECASE)


def _llm_use(text: str, start: int) -> bool:
    """True when a usage cue and no development cue come before a bare LLM mention in its statement."""
    before = text[:start]
    return bool(_LLM_USE.search(before)) and not _LLM_DEV.search(before)


def _mentions(text: str) -> list[tuple[str, re.Match[str]]]:
    """(skill key, first match) for every technical skill the statement names, with LLM tool use re-keyed."""
    out: list[tuple[str, re.Match[str]]] = []
    for skill, aliases in TECHNICAL.items():
        m = next((x for a in aliases if (x := re.search(a, text, re.IGNORECASE))), None)
        if m is None:
            continue
        if skill == LLM_DEV_KEY and _LLM_BARE.fullmatch(m.group(0)) and _llm_use(text, m.start()):
            skill = GENAI_KEY
        out.append((skill, m))
    return out


def technical_needs(title: str, description: str | None, c: CandidateConstraints,
                    employer: str | None = None) -> tuple[SkillNeed, ...]:
    """Every tool or technical skill the posting names, with how strongly it asks and whether the record meets it.

    A responsibility (an imperative bullet or a duty in a responsibilities section) never makes a skill mandatory; a
    statement under a requirements heading still does. Alternatives after a requirement form one group (finding 4)."""
    rank = {"mandatory": 0, "expected": 1, "example": 2, "preferred": 3}
    best: dict[str, SkillNeed] = {}
    for st in iter_statements(description, employer):
        if st.section == "about" or is_negated(st.text):
            continue
        duty = st.section == "responsibility" or (st.section != "required" and bool(IMPERATIVE_START.search(strip_marker(st.text))))
        found: list[tuple[re.Match[str], SkillNeed]] = []
        for skill, m in _mentions(st.text):
            level = mention_level(st.text, m.start())[0]
            strength: SkillStrength
            if is_preferred(st) or level == "preferred":
                strength = "preferred"
            elif level == "example":
                strength = "example"
            elif has_mandatory_cue(st.text) or level == "required" or st.section == "required":
                strength = "mandatory"
            elif level is None and st.section == "none":
                continue  # context ("our stack is ..."), not something asked of the candidate
            else:
                strength = "expected"
            if strength == "mandatory" and duty:
                strength = "expected"   # a duty of the role, not a qualification asked of the candidate
            if strength in ("mandatory", "expected") and _LEARN_ALTERNATIVE.search(st.text):
                strength = "preferred"  # "basic SQL or a clear willingness to learn": the posting accepts either
            met, note = skill in c.verified_skills, ""
            if met and _ADVANCED.search(st.text):
                have = c.skill_levels.get(skill)
                if have is not None and _LEVEL_RANK.get(have, 0) < _LEVEL_RANK["advanced"]:
                    met, note = False, f"the posting asks for an advanced level; your record shows {have}"
            found.append((m, SkillNeed(skill, strength, met, skill in c.not_held_skills, st.excerpt, note)))
        for need in _grouped(st.text, found):
            cur = best.get(need.skill)
            if cur is None or rank[need.strength] < rank[cur.strength]:
                best[need.skill] = need
    return tuple(best[k] for k in TECHNICAL if k in best)


def _grouped(text: str, found: list[tuple[re.Match[str], SkillNeed]]) -> list[SkillNeed]:
    """Apply an OR group: the skills named after an alternatives cue are one requirement. Met when any member is on the
    verified record (the others become alternatives, as examples); otherwise every member stays required, in one group."""
    alt = _ALT_CUE.search(text)
    if alt is None:
        return [n for _, n in found]
    members = [n for m, n in found if m.start() >= alt.end() and n.strength in ("mandatory", "expected")]
    names = list(dict.fromkeys(n.skill for n in members))
    if len(names) < 2:
        return [n for _, n in found]
    label = "one of: " + ", ".join(names)
    any_met = any(n.met for n in members)
    out: list[SkillNeed] = []
    for _, n in found:
        if n not in members:
            out.append(n)
        elif any_met and not n.met:
            out.append(replace(n, strength="example", group=label,
                               note="an alternative in a group your verified record already meets"))
        else:
            out.append(replace(n, group=label))
    return out


def skill_check(needs: tuple[SkillNeed, ...]) -> Check:
    """Mandatory skills against the verified record. An OR group counts once: met when any member is met."""
    name, cid = "Mandatory technical skills", "R-SKILL"
    mandatory = [n for n in needs if n.strength == "mandatory"]
    if not mandatory:
        return Check(cid, name, "pass", False, "the posting names no mandatory tool or technical skill")
    groups: dict[str, list[SkillNeed]] = {}
    for n in mandatory:
        if n.group:
            groups.setdefault(n.group, []).append(n)
    single = [n for n in mandatory if not n.group and not n.met]
    open_groups = [(g, ns) for g, ns in groups.items() if not any(x.met for x in ns)]
    if not single and not open_groups:
        return Check(cid, name, "pass", False,
                     "mandatory in the posting and on your verified record: " + ", ".join(n.skill for n in mandatory if n.met))
    parts = [n.skill + (" (recorded as not held)" if n.recorded_not_held else f" ({n.note})" if n.note else " (not on your record)")
             for n in single]
    parts += [f"{g} (none on your record)" for g, _ in open_groups]
    first = single[0] if single else open_groups[0][1][0]
    return Check(cid, name, "unknown", True, "mandatory in the posting and not met by your verified record: " + ", ".join(parts),
                 first.excerpt, "Decide whether to apply; nothing is added to a CV unless you verify the skill")


def statement_checks(description: str | None, c: CandidateConstraints) -> tuple[Check, ...]:
    """Work authorisation, school approval, academic criteria, graduation cohort and clearance statements."""
    text = description or ""
    out: list[Check] = []
    auth = next((m for p in WORK_AUTH_PATTERNS if (m := re.search(p, text, re.IGNORECASE))), None)
    if auth:
        out.append(Check("R-AUTH", "Work authorisation", "unknown", True,
                         "the posting states a citizenship, residency, work-pass or sponsorship condition",
                         clip(text[max(0, auth.start() - 60): auth.end() + 60]),
                         "Review the condition yourself; the system never answers work-authorisation questions"))
    else:
        out.append(Check("R-AUTH", "Work authorisation", "unknown", False,
                         "work authorisation and employer declarations are always reviewed by you before applying", None,
                         "Answer the employer's work-authorisation questions yourself"))
    endorse, credit = _SCHOOL_ENDORSE.search(text), _SCHOOL_CREDIT.search(text)
    if endorse:
        # an endorsement letter or a leave of absence is never settled by a recorded status, whatever else is known
        out.append(Check("R-SCHOOL", "School approval", "unknown", True,
                         "the posting asks for school endorsement or a leave of absence"
                         + (", and a credit-bearing internship" if credit else ""),
                         clip(text[max(0, endorse.start() - 60): endorse.end() + 60]),
                         "Check the condition with your programme office before applying"))
    elif credit:
        excerpt = clip(text[max(0, credit.start() - 60): credit.end() + 60])
        if c.credit_bearing == "unknown":
            out.append(Check("R-SCHOOL", "School approval", "unknown", True,
                             "the posting asks for a credit-bearing internship; your credit-bearing status is not recorded",
                             excerpt, "Check the condition with your programme office before applying"))
        else:
            basis = {"owner_confirmed": "confirmed by you (an owner statement, not a document)",
                     "documented": "recorded with a document"}[c.credit_bearing]
            out.append(Check("R-SCHOOL", "School approval", "unknown", False,
                             f"the posting asks for a credit-bearing internship; your internship's credit-bearing status is "
                             f"{basis}. The internship's duration is checked separately and is not implied by this",
                             excerpt, "Keep your programme office's confirmation ready in case the employer asks for it"))
    else:
        basis = {"owner_reported": "your programme's approval is recorded as reported by you, not as a document",
                 "documented": "your programme's approval is recorded with a document",
                 "unknown": "your programme's approval is not recorded"}[c.school_approval]
        out.append(Check("R-SCHOOL", "School approval", "unknown", c.school_approval == "unknown", basis, None,
                         "Keep the school's confirmation ready in case the employer asks for it"))
    academic = _ACADEMIC.search(text)
    if academic:
        out.append(Check("R-ACADEMIC", "Academic criteria", "unknown", True, "the posting states an academic-results criterion",
                         clip(text[max(0, academic.start() - 60): academic.end() + 60]),
                         "Check the criterion against your own records"))
    cohort = parse_cohort(description)
    if cohort.status == "stated":
        g = c.expected_graduation
        inside = g is not None and any(lo <= g <= hi for lo, hi in cohort.ranges)
        if inside:
            assert g is not None
            out.append(Check("R-COHORT", "Graduation cohort", "pass", False,
                             f"your expected graduation ({_fmt(g)}) is inside the stated cohort", cohort.excerpt))
        else:
            why = ("your expected graduation is not recorded" if g is None
                   else f"your expected graduation ({_fmt(g)}) is outside the stated cohort ({cohort.expression})")
            out.append(Check("R-COHORT", "Graduation cohort", "unknown", True, why, cohort.excerpt,
                             "Ask the employer whether your graduation date is accepted"))
    elif cohort.status == "condition_only":
        out.append(Check("R-COHORT", "Graduation cohort", "unknown", True,
                         "the posting states a year-of-study condition (" + ", ".join(cohort.conditions) + ")", cohort.excerpt,
                         "Ask the employer whether your programme stage is accepted"))
    clearance = _CLEARANCE.search(text)
    if clearance:
        out.append(Check("R-CLEARANCE", "Security clearance", "unknown", True, "the posting requires a security clearance",
                         clip(text[max(0, clearance.start() - 60): clearance.end() + 60]), "Review the requirement yourself"))
    return tuple(out)


def programme_for(employer: str | None, title: str, c: CandidateConstraints | None) -> Programme | None:
    if c is None or not employer:
        return None
    emp, t = employer.strip().lower(), title.lower()
    return next((p for p in c.internship_programmes if p.employer.strip().lower() == emp and p.title_contains.lower() in t), None)


def role_check(title: str, description: str | None, stored_type: str = "unknown", employer: str | None = None,
               c: CandidateConstraints | None = None) -> Check:
    sig = classify_role(title, description, stored_type)
    name, cid = "Role type", "R-ROLE"
    if sig.kind == "internship":
        return Check(cid, name, "pass", False, sig.reason, sig.excerpt)
    if sig.kind == "non_internship":
        return Check(cid, name, "fail", True, sig.reason, sig.excerpt, "Not an internship; excluded from the search")
    prog = programme_for(employer, title, c) if sig.basis in ("no_signal", "stored_internship_without_signal") else None
    if prog is not None:
        return Check(cid, name, "pass", False,
                     f"the title names '{prog.title_contains}', which the employer's own posting text describes as an internship "
                     f"programme (recorded with its source: {prog.source_url})", clip(prog.source_quote))
    return Check(cid, name, "unknown", True, sig.reason, sig.excerpt, "Open the posting and check whether it is an internship")


_REMOTE_STMT = re.compile(
    r"\bremote[-\s]first\b|\bfully\s+remote\b|\bremote\s+(?:role|position|internship|work(?:ing)?|arrangement|basis|option|setup)\b"
    r"|\bwork(?:ing)?[-\s]from[-\s]home\b|\(\s*remote\s*\)",
    re.IGNORECASE,
)
_TZ_ALIGN = re.compile(
    r"\b\w{2,20}[-\s]aligned\s+(?:schedule|hours|working\s+hours|time\s*zone)\b"
    r"|\b(?:overlap|align)\w*\s+with\s+(?:the\s+)?[\w ]{2,30}?\s+(?:time\s*zone|working\s+hours|business\s+hours)\b",
    re.IGNORECASE,
)
_BASED_ELSEWHERE = re.compile(r"\bbased\s+in\s+(?:the\s+)?(?!singapore\b)\w[\w .]{1,30}?\s+or\s+(?:be\s+)?able\s+to\s+work\b",
                              re.IGNORECASE)


def _around(text: str, m: re.Match[str]) -> str:
    start = max(text.rfind("\n", 0, m.start()) + 1, m.start() - 120)
    end = text.find("\n", m.end())
    return text[start: end if end != -1 else min(len(text), m.end() + 120)]


def location_check(location: str | None, signal: str, title: str, description: str | None,
                   c: CandidateConstraints, employer: str | None = None) -> Check:
    """Singapore listed (alone or among other locations) is acceptable; remote work counts only when the posting says so
    for this role (the employer's general "remote-first" boilerplate does not move a role abroad to Singapore); a base
    or working hours tied to another place is carried as a condition."""
    name, cid = "Location", "R-LOCATION"
    loc = assess_location(location, signal, title, description)
    text = description or ""
    remote_role = bool(REMOTE_RE.search(location or "")) or signal == "remote_unspecified" or any(
        _REMOTE_STMT.search(st.text) for st in iter_statements(text, employer) if st.section != "about")
    align = _BASED_ELSEWHERE.search(text) or _TZ_ALIGN.search(text)
    notes = [f"the posting asks for a base or working hours tied to another location: '{clip(_around(text, align))}'"] if align else []
    sg_listed = loc.kind == "multi_location" and "singapore" in loc.places_in_field
    if loc.kind == "singapore" and not notes:
        return Check(cid, name, "pass", False, loc.reason, loc.excerpt)
    confirm = "Confirm the Singapore hiring entity and any location or working-hours condition with the employer"
    if loc.kind == "singapore" or sg_listed:
        parts = [loc.reason] if loc.kind == "singapore" else [
            "Singapore is one of the listed locations (also " + ", ".join(p for p in loc.places_in_field if p != "singapore")
            + "); the hiring entity and contract for Singapore are not confirmed"]
        if remote_role:
            parts.append("the role is described as remote" + (", which is recorded as possible for you" if c.remote_ok else ""))
        return Check(cid, name, "unknown", False, "; ".join(parts + notes), loc.excerpt, confirm)
    if remote_role and c.remote_ok:
        return Check(cid, name, "unknown", False,
                     "remote role: remote-first internships are recorded as possible for you; the hiring entity and any "
                     "location restriction are not confirmed" + "".join("; " + n for n in notes), loc.excerpt,
                     "Check the employer's contracting arrangement and location restrictions before applying")
    if loc.kind == "elsewhere":
        return Check(cid, name, "fail", True, loc.reason, loc.excerpt,
                     "Not a Singapore or remote posting; nothing to do unless the employer offers one")
    return Check(cid, name, "unknown", True, loc.reason, loc.excerpt, "Confirm the work location with the posting or the employer")


_YEAR_RANGE = re.compile(r"\b(\d{1,2})\s*(?:\+|(?:-|–|—|to)\s*(\d{1,2}))?\s*\+?\s*years?(?:'|’)?\s+(?:of\s+)?"
                         r"(?:(?:relevant|prior|working|work|professional|industry|full[-\s]time)\s+){0,2}experience", re.IGNORECASE)
_UP_TO = re.compile(r"\b(?:up\s+to|no\s+more\s+than|less\s+than|under|at\s+most|maximum(?:\s+of)?)\s*$", re.IGNORECASE)
_SOFT_YEARS = re.compile(r"\b(?:preferred|preferably|ideally|typically|a\s+plus|an\s+advantage|advantageous|nice\s+to\s+have|bonus"
                         r"|or\s+equivalent|flexible)\b", re.IGNORECASE)
# the employer's own words that the range is not a limit (evidence for a different reading of the range)
_MORE_WELCOME = re.compile(
    r"\b(?:candidates?|applicants?|those|people)\s+with\s+more\s+experience\s+(?:are\s+)?(?:also\s+)?(?:welcome|encouraged)"
    r"|\bmore\s+experienced\s+(?:candidates?|applicants?)\s+(?:are\s+)?(?:also\s+)?(?:welcome|encouraged)"
    r"|\ball\s+experience\s+levels\s+(?:are\s+)?welcome|\bregardless\s+of\s+(?:years\s+of\s+)?experience\b", re.IGNORECASE)
MISMATCH = "EXPERIENCE RANGE MISMATCH: "


def experience_check(description: str | None, c: CandidateConstraints, employer: str | None = None) -> Check | None:
    """R-EXPERIENCE: the years of experience a requirement statement asks for, against the owner's recorded experience.
    Company descriptions, duties and nice-to-haves are not requirements. None when the posting states no range.

    An explicit range the record falls outside of (above the maximum or below the minimum) is an EXPERIENCE RANGE
    MISMATCH: it blocks automatic work and the role waits for the owner, whatever the score. It becomes an open point only
    when the employer's own wording supports another reading ("preferred", "ideally", "or equivalent", or a statement that
    more experienced candidates are welcome). An unrecorded experience cannot be compared and also waits for the owner.
    The system never shortens or hides experience to fit a range."""
    name, cid = "Experience range", "R-EXPERIENCE"
    found: tuple[int, int | None, bool, str] | None = None
    welcome: str | None = None
    for st in iter_statements(description, employer):
        if st.section == "about":
            continue
        if welcome is None and _MORE_WELCOME.search(st.text):
            welcome = clip(st.text)
        if found is not None or st.section in ("preferred", "responsibility"):
            continue
        m = _YEAR_RANGE.search(st.text)
        if m:
            low, high = int(m.group(1)), int(m.group(2)) if m.group(2) else None
            if high is None and _UP_TO.search(st.text[max(0, m.start() - 20): m.start()]):
                low, high = 0, low
            found = (low, high, bool(_SOFT_YEARS.search(st.text)), clip(st.text))
    if found is None:
        return None
    low, high, soft, excerpt = found
    asked = f"{low}–{high} years" if high is not None else f"at least {low} years"
    years = c.experience_years
    if years is None:
        return Check(cid, name, "unknown", True,
                     f"EXPERIENCE NOT RECORDED: the posting asks for {asked} of experience and your profile does not record "
                     "your experience, so it cannot be compared", excerpt, "Record your experience in the screening profile")
    outside = (high is not None and years > high) or years < low
    if not outside:
        return Check(cid, name, "pass", False,
                     f"the posting asks for {asked} of experience" + (" (preferred)" if soft else "")
                     + f"; your record shows at least {years}", excerpt)
    if soft or welcome:
        basis = "the range is worded as a preference" if soft else f"the employer states: '{welcome}'"
        return Check(cid, name, "unknown", False,
                     f"the posting mentions {asked} of experience and your record shows at least {years}; {basis} (your decision)",
                     excerpt, "Decide whether to apply; the system does not shorten or hide your experience")
    return Check(cid, name, "unknown", True,
                 f"{MISMATCH}the posting asks for {asked} of experience; your record shows at least {years} years",
                 excerpt, "Decide whether to apply. No CV is prepared automatically, and the system never shortens or hides "
                          "your experience to fit a range")


def years_asked(description: str | None) -> tuple[int, str] | None:
    """The largest 'N years of experience' the posting asks for, with its excerpt (used for scope fit only)."""
    best: tuple[int, str] | None = None
    for m in _YEARS.finditer(description or ""):
        n = int(m.group(1))
        if best is None or n > best[0]:
            best = (n, clip((description or "")[max(0, m.start() - 40): m.end() + 40]))
    return best


def run_checks(*, title: str, description: str | None, location: str | None, location_signal: str, stored_type: str,
               c: CandidateConstraints, employer: str | None = None) -> tuple[tuple[Check, ...], tuple[SkillNeed, ...]]:
    """All requirement checks, always evaluated in full so every open point is explained."""
    needs = technical_needs(title, description, c, employer)
    checks = (role_check(title, description, stored_type, employer, c),
              location_check(location, location_signal, title, description, c, employer),
              period_check(description, c, title), degree_check(title, description, c, employer), skill_check(needs),
              *statement_checks(description, c))
    experience = experience_check(description, c, employer)
    if experience is not None:
        checks = (*checks, experience)
    return checks, needs

"""Conservative, deterministic extraction of posting facts from job-description text (R1, R3, R6).

Only explicit expressions are recognised. A vague phrase ("Summer 2027", "Q1", "early next year") is reported as
vague and never converted into dates; two different explicit values make the fact `conflicting`. Everything else is
`not_specified`. Nothing here decides eligibility — gates compare these facts with verified candidate evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], start=1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9
MONTH_RE = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
YEAR_RE = r"(20\d{2})"
WORD_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
            "thirteen": 13, "sixteen": 16, "twenty": 20, "twenty-four": 24, "twenty four": 24, "twenty-six": 26}
NUM_RE = r"(\d{1,2}|" + "|".join(sorted((re.escape(w) for w in WORD_NUM), key=len, reverse=True)) + r")"

Status = Literal["stated", "not_specified", "vague", "conflicting"]


def _num(s: str) -> int:
    return int(s) if s.isdigit() else WORD_NUM[s.lower()]


def _weeks(n: int, unit: str) -> float:
    return float(n) if unit.lower().startswith("week") else round(n * 52 / 12, 1)


def _ex(text: str, m: re.Match[str]) -> str:
    return text[max(0, m.start() - 40): m.end() + 40].strip()[:160]


# ---- sentence context (F1) ------------------------------------------------------------------------------------------
# A date range or duration only describes the internship when its sentence is about the internship; sentences about the
# hiring process (applications, interviews, deadlines, assessments) or employment terms (probation, notice) are ignored.
NON_INTERNSHIP_CONTEXT = re.compile(
    r"\b(appl(?:y|ies|ied|ication|icants?)|interview\w*|deadline|recruit\w*|assessment\w*|clos(?:e|es|ed|ing)|shortlist\w*|"
    r"hiring\s+process|selection|online\s+test|career\s+fair|webinar|info(?:rmation)?\s+session|open\s+house|probation|notice\s+period|onboarding\s+session)\b", re.IGNORECASE)
INTERNSHIP_CONTEXT = re.compile(
    r"\b(intern(?:ship)?s?|placement|attachment|programme|program|traineeship|(?:the|this)\s+(?:role|position)|start\w*|commenc\w*|"
    r"runs?|running|duration|period|lasts?|lasting|weeks?|months?|tenure|stint)\b", re.IGNORECASE)


def _sentence(text: str, m: re.Match[str]) -> str:
    start = max(text.rfind(".", 0, m.start()), text.rfind("!", 0, m.start()), text.rfind("?", 0, m.start()), text.rfind("\n", 0, m.start())) + 1
    ends = [i for i in (text.find(".", m.end()), text.find("!", m.end()), text.find("?", m.end()), text.find("\n", m.end())) if i != -1]
    return text[start: min(ends) if ends else len(text)]


def _about_internship(text: str, m: re.Match[str]) -> bool:
    s = _sentence(text, m)
    return not NON_INTERNSHIP_CONTEXT.search(s) and bool(INTERNSHIP_CONTEXT.search(s))


# ---- duration -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class DurationFact:
    status: Status
    min_weeks: float | None = None
    max_weeks: float | None = None  # None with min set = "at least"
    excerpt: str | None = None
    source: Literal["structured", "description", "none"] = "none"


_NOT_EXPERIENCE = r"(?!\s+(?:of\s+)?(?:relevant\s+|prior\s+|work\s+|working\s+|industry\s+)?(?:experience|notice))"
DURATION_PATTERNS: tuple[tuple[str, str], ...] = (
    ("range", NUM_RE + r"\s*(?:-|–|to)\s*" + NUM_RE + r"[\s-]*(month|week)s?\b" + _NOT_EXPERIENCE),
    ("minimum", r"\b(?:minimum|min\.?|at\s+least)\s+(?:of\s+)?(?:a\s+)?" + NUM_RE + r"[\s-]*(month|week)s?\b" + _NOT_EXPERIENCE),
    ("exact", r"\b" + NUM_RE + r"[\s-]*(month|week)s?\b(?:'|’)?\s+(?:paid\s+|full[-\s]time\s+|part[-\s]time\s+)?(?:internship|placement|attachment|contract|programme|program|traineeship)\b"),
    ("exact", r"\b(?:duration|period|length)\s*(?:of\s+(?:the\s+)?(?:internship|placement)\s*)?(?:is\s+|of\s+|:\s*)?" + NUM_RE + r"[\s-]*(month|week)s?\b"),
    ("exact", r"\b(?:internship|placement|attachment)\s+(?:of|for|lasting)\s+" + NUM_RE + r"[\s-]*(month|week)s?\b"),
)


def parse_duration(text: str | None) -> DurationFact:
    if not text:
        return DurationFact("not_specified")
    found: list[tuple[float, float | None, str]] = []
    for kind, pat in DURATION_PATTERNS:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            if NON_INTERNSHIP_CONTEXT.search(_sentence(text, m)):
                continue  # e.g. "the application process takes 4-6 weeks", "a 3-6 month probation"
            g = m.groups()
            if kind == "range":
                lo, hi = _weeks(_num(g[0]), g[2]), _weeks(_num(g[1]), g[2])
                if lo > hi:
                    lo, hi = hi, lo
                found.append((lo, hi, _ex(text, m)))
            elif kind == "minimum":
                found.append((_weeks(_num(g[0]), g[1]), None, _ex(text, m)))
            else:
                w = _weeks(_num(g[0]), g[1])
                found.append((w, w, _ex(text, m)))
    if not found:
        return DurationFact("not_specified")
    distinct = {(lo, hi) for lo, hi, _ in found}
    if len(distinct) > 1:
        # a range plus an exact value inside it, or the same value twice, is consistent; anything else conflicts
        ranges = sorted(distinct, key=lambda t: (t[0], t[1] or 999))
        widest = max(ranges, key=lambda t: ((t[1] or 999) - t[0]))
        if all(lo >= widest[0] and (widest[1] is None or (hi is not None and hi <= widest[1])) for lo, hi in distinct):
            return DurationFact("stated", widest[0], widest[1], next(e for lo, hi, e in found if (lo, hi) == widest), "description")
        return DurationFact("conflicting", None, None, " | ".join(e for _, _, e in found[:3])[:300], "description")
    first_lo, first_hi, first_ex = found[0]
    return DurationFact("stated", first_lo, first_hi, first_ex, "description")


# ---- window ---------------------------------------------------------------------------------------------------------

YM = tuple[int, int]  # (year, month)


@dataclass(frozen=True)
class WindowFact:
    status: Status
    start: YM | None = None
    end: YM | None = None
    excerpt: str | None = None
    source: Literal["structured", "description", "none"] = "none"


VAGUE_PATTERNS = (
    r"\b(summer|winter|spring|autumn|fall)\s+(?:of\s+)?(?:20\d{2}|term|semester|break|vacation|holidays?)\b",
    r"\bq[1-4]\s*20\d{2}\b", r"\b(early|mid|late)\s+20\d{2}\b", r"\b(next|this)\s+(year|summer|semester)\b", r"\b(h1|h2)\s+20\d{2}\b",
    r"\b[12]h\s?20\d{2}\b",
)
RANGE_PATTERN = MONTH_RE + r"\.?\s*(?:" + YEAR_RE + r")?\s*(?:-|–|to|until|through|till)\s*" + MONTH_RE + r"\.?\s+" + YEAR_RE
# P4.1 (real postings): exact-day ranges, "4 January 2027 - 9 July 2027" and "January 4, 2027 to July 9, 2027". Month
# granularity is kept (WindowFact); the day only anchors the match.
DAY_RE = r"(\d{1,2})(?:st|nd|rd|th)?"
_SEP = r"\s*(?:-|–|—|to|until|through|till)\s*"
DMY_RANGE_PATTERN = (r"\b" + DAY_RE + r"\s+" + MONTH_RE + r"\.?,?\s*(?:" + YEAR_RE + r")?" + _SEP + DAY_RE + r"\s+" + MONTH_RE
                     + r"\.?,?\s+" + YEAR_RE)
MDY_RANGE_PATTERN = (MONTH_RE + r"\.?\s+" + DAY_RE + r"(?:,?\s*" + YEAR_RE + r")?" + _SEP + MONTH_RE + r"\.?\s+" + DAY_RE
                     + r",?\s+" + YEAR_RE)
START_PATTERN = r"\b(?:start(?:ing|s)?|commenc\w*|from|beginning|begins?)\s+(?:date\s*:?\s*)?(?:in\s+|on\s+)?(?:\d{1,2}(?:st|nd|rd|th)?\s+)?(?:early\s+|mid[-\s]?|late\s+)?" + MONTH_RE + r"\.?\s+" + YEAR_RE


def parse_window(text: str | None) -> WindowFact:
    if not text:
        return WindowFact("not_specified")
    windows: list[tuple[YM, YM | None, str]] = []
    for m in re.finditer(RANGE_PATTERN, text, flags=re.IGNORECASE):
        if not _about_internship(text, m):
            continue  # interview / application windows, or a bare range with no internship context → not specified
        m1, y1, m2, y2 = m.group(1), m.group(2), m.group(3), m.group(4)
        sm, em, ey = MONTHS[m1.lower()[:3]], MONTHS[m2.lower()[:3]], int(y2)
        sy = int(y1) if y1 else (ey if sm <= em else ey - 1)
        if (sy, sm) <= (ey, em):
            windows.append(((sy, sm), (ey, em), _ex(text, m)))
    for pattern, order in ((DMY_RANGE_PATTERN, "dmy"), (MDY_RANGE_PATTERN, "mdy")):
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            if not _about_internship(text, m):
                continue
            if order == "dmy":
                _d1, m1, y1, _d2, m2, y2 = m.groups()
            else:
                m1, _d1, y1, m2, _d2, y2 = m.groups()
            sm, em, ey = MONTHS[m1.lower()[:3]], MONTHS[m2.lower()[:3]], int(y2)
            sy = int(y1) if y1 else (ey if sm <= em else ey - 1)
            if (sy, sm) <= (ey, em):
                windows.append(((sy, sm), (ey, em), _ex(text, m)))
    if not windows:
        for m in re.finditer(START_PATTERN, text, flags=re.IGNORECASE):
            if NON_INTERNSHIP_CONTEXT.search(_sentence(text, m)):
                continue
            windows.append(((int(m.group(2)), MONTHS[m.group(1).lower()[:3]]), None, _ex(text, m)))
    if windows:
        distinct = {(s, e) for s, e, _ in windows}
        if len(distinct) > 1:
            return WindowFact("conflicting", None, None, " | ".join(x for _, _, x in windows[:3])[:300], "description")
        s, e, ex = windows[0]
        return WindowFact("stated", s, e, ex, "description")
    for p in VAGUE_PATTERNS:
        for vm in re.finditer(p, text, flags=re.IGNORECASE):
            sentence = _sentence(text, vm)
            if GRADUATION_CONTEXT.search(sentence) or NON_INTERNSHIP_CONTEXT.search(sentence):
                continue  # D1: "graduate in late 2027" is a cohort condition, never an internship date
            return WindowFact("vague", None, None, _ex(text, vm), "description")
    return WindowFact("not_specified")


def add_months(ym: YM, months: int) -> YM:
    y, m = ym
    t = y * 12 + (m - 1) + months
    return (t // 12, t % 12 + 1)


def parse_graduation(note: str | None, structured: str | None) -> YM | None:
    """Expected graduation from a structured 'YYYY-MM' field, else an explicit 'Month YYYY' in the E8 note."""
    if structured and re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", structured):
        return (int(structured[:4]), int(structured[5:]))
    if note:
        m = re.search(MONTH_RE + r"\.?\s+" + YEAR_RE, note, flags=re.IGNORECASE)
        if m:
            return (int(m.group(2)), MONTHS[m.group(1).lower()[:3]])
    return None


# ---- work authorisation / residency (R3), shared by G1 and G9 ------------------------------------------------------

WORK_AUTH_PATTERNS = (
    r"singaporeans?\s+only", r"singapore\s+citizens?", r"permanent\s+residents?", r"\bprs?\s+only\b", r"\bsingaporean\s*(?:/|or)\s*pr\b",
    r"open\s+only\s+to\s+singapore", r"must\s+be\s+a\s+singapore\s+citizen",
    r"\bright\s+to\s+work\b", r"\b(?:authori[sz]ed|eligible|entitled|permitted)\s+to\s+work\b", r"\blegally\s+(?:authori[sz]ed|eligible|entitled|able)\b",
    r"\bwork\s+authori[sz]ation\b", r"\bvalid\s+(?:work\s+)?(?:pass|permit|visa)\b",
    r"\b(?:no|not\s+(?:able|in\s+a\s+position)\s+to\s+(?:offer|provide)|unable\s+to\s+(?:offer|provide)|without)\s+(?:\w+\s+)?(?:visa|work\s+pass|employment\s+pass|immigration)?\s*sponsorship\b",
    r"\bdo(?:es)?\s+not\s+(?:offer|provide)\s+(?:\w+\s+)?sponsorship\b", r"\bsponsorship\s+(?:is\s+)?not\s+(?:available|provided|offered)\b",
    r"\blocal\s+candidates?\b", r"\blocals?\s+only\b", r"\bsingapore[-\s]based\s+candidates?\b",
    r"\bmust\s+(?:currently\s+)?(?:reside|be\s+residing|be\s+resident|live)\s+in\s+singapore\b", r"\bresidents?\s+of\s+singapore\b",
    r"\bemployment\s+pass\b", r"\bwork\s+pass\b", r"\bdependant'?s?\s+pass\b", r"\bletter\s+of\s+consent\b",
)

ACADEMIC_CRITERIA_PATTERNS = (
    r"\b(?:c?gpa|grade\s+point\s+average)\b", r"\b(?:first|second)[-\s]class\b", r"\bsecond\s+upper\b", r"\bhonou?rs\s+degree\b",
    r"\b(?:bachelor'?s?|master'?s?|phd|doctoral|undergraduate|postgraduate)\s+(?:degree|student|programme|program)\b",
    r"\bdegree\s+in\b", r"\bcurrently\s+pursuing\b", r"\bpursuing\s+a\s+(?:bachelor|master|degree|phd)\b",
)
COHORT_PATTERNS = (
    r"\bgraduating\s+(?:in|between|by)\s+20\d{2}\b", r"\bclass\s+of\s+20\d{2}\b", r"\b20\d{2}\s+graduates?\b",
    r"\bexpected\s+(?:to\s+)?graduat\w*\s+(?:date\s+)?(?:in|between|by)?\s*(?:\w+\s+)?20\d{2}\b", r"\bpenultimate\b", r"\bfinal[-\s]year\b",
    # D1: further explicit cohort phrasings
    r"\b(?:planning|plan|plans|expect(?:s|ed|ing)?|anticipat\w+|due|scheduled|set|on\s+track)\s+to\s+graduate\b",
    r"\bgraduat(?:e|es|ing|ion)\s+(?:date\s+)?(?:in|between|by|during|from)\s+(?:(?:early|mid|late|the\s+\w+\s+of)\s+|" + MONTH_RE + r"\.?\s+)?20\d{2}\b",
    r"\bfinal\s+internship\b", r"\blast\s+internship\s+before\s+graduat\w*",
)

# ---- graduation cohort (D1) ---------------------------------------------------------------------------------------
# A posting's graduation-cohort condition ("planning to graduate in late 2027 or 2028", "class of 2028") restricts WHO may
# apply. It is never an internship start/end date and is never converted into one.
GRADUATION_CONTEXT = re.compile(r"\b(graduat\w*|class\s+of|cohort)\b", re.IGNORECASE)
_QUAL = r"(?:(early|mid|late|spring|summer|fall|autumn|winter)\s+(?:of\s+)?)?"
_POINT = _QUAL + r"(?:" + MONTH_RE + r"\.?\s+)?" + YEAR_RE
COHORT_EXPR = re.compile(
    r"\b(?:graduat(?:e|es|ing|ion)(?:\s+date)?|class)\s+(in|between|by|during|from|of)\s+(" + _POINT + r"(?:\s*(?:,|/|or|and|to|through|-|–)\s*(?:" + _POINT + r"))*)",
    re.IGNORECASE)
SEASON_MONTHS = {"early": (1, 4), "mid": (5, 8), "late": (9, 12), "spring": (1, 5), "summer": (5, 8), "fall": (8, 12), "autumn": (8, 12), "winter": (11, 12)}
COHORT_CONDITION = re.compile(r"\b(penultimate|final[-\s]year|final\s+internship|last\s+internship\s+before\s+graduat\w*)\b", re.IGNORECASE)


@dataclass(frozen=True)
class CohortFact:
    status: Literal["stated", "condition_only", "not_specified"]
    ranges: tuple[tuple[YM, YM], ...] = ()  # allowed graduation months (inclusive), month granularity
    expression: str | None = None  # the posting's own words for the cohort, bounded
    conditions: tuple[str, ...] = ()  # non-date conditions: final year / final internship / penultimate
    excerpt: str | None = None
    approximate: bool = False  # True when a season / early-mid-late qualifier set the months


def _points(expr: str) -> list[tuple[YM, YM, bool]]:
    out: list[tuple[YM, YM, bool]] = []
    for m in re.finditer(_POINT, expr, flags=re.IGNORECASE):
        qual, mon, year = m.group(1), m.group(2), int(m.group(3))
        if mon:
            mm = MONTHS[mon.lower()[:3]]
            out.append(((year, mm), (year, mm), False))
        elif qual:
            a, b = SEASON_MONTHS[qual.lower()]
            out.append(((year, a), (year, b), True))
        else:
            out.append(((year, 1), (year, 12), False))
    return out


def parse_cohort(text: str | None) -> CohortFact:
    """Explicit graduation-cohort condition in the posting, or not_specified. Deterministic; unions for 'A or B',
    a continuous range for 'between A and B' / 'A to B', everything up to the end of the year for 'by YYYY'."""
    if not text:
        return CohortFact("not_specified")
    conds = tuple(dict.fromkeys(c.group(1).lower() for c in COHORT_CONDITION.finditer(text)))
    m = COHORT_EXPR.search(text)
    if not m:
        cm = COHORT_CONDITION.search(text)
        return CohortFact("condition_only", (), None, conds, _ex(text, cm)) if cm else CohortFact("not_specified")
    prep, expr = m.group(1).lower(), m.group(2)
    pts = _points(expr)
    approx = any(a for _, _, a in pts)
    if prep == "by":
        ranges: tuple[tuple[YM, YM], ...] = (((1900, 1), pts[-1][1]),)
    elif prep == "between" or re.search(r"\b(to|through)\b|[-–]", expr) and len(pts) == 2:
        ranges = ((pts[0][0], pts[-1][1]),)
    else:
        ranges = tuple((s, e) for s, e, _ in pts)
    return CohortFact("stated", ranges, expr.strip()[:80], conds, _ex(text, m), approx)


def cohort_contains(c: CohortFact, ym: YM) -> bool:
    return any(s <= ym <= e for s, e in c.ranges)

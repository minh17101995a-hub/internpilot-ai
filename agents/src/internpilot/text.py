"""Untrusted text handling: HTML → plain text, hashing, evidence-based internship classification.

Job descriptions are DATA. Nothing here interprets instructions found in them.
"""

from __future__ import annotations

import hashlib
import html
import re
from html.parser import HTMLParser

_BLOCK = {
    "p",
    "div",
    "br",
    "li",
    "ul",
    "ol",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "tr",
    "section",
    "article",
    "header",
    "footer",
    "table",
}


class _Stripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def decode_entities(s: str) -> str:
    """Greenhouse returns entity-encoded HTML (sometimes doubly). Decode at most twice."""
    for _ in range(2):
        if "&lt;" in s or "&amp;" in s or "&gt;" in s or "&#" in s:
            s = html.unescape(s)
        else:
            break
    return s


def html_to_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    s = decode_entities(raw)
    p = _Stripper()
    p.feed(s)
    p.close()
    return normalize_ws("".join(p.parts))


def normalize_ws(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t\f\v ]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def sha256_text(s: str | None) -> str | None:
    if s is None:
        return None
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


_INTERN = re.compile(
    r"\b(intern|interns|internship|internships|trainee|traineeship)\b", re.IGNORECASE
)
_PERMANENT = re.compile(r"\b(full[- ]time|permanent|fulltime)\b", re.IGNORECASE)


def classify_internship(title: str, commitment: str | None = None) -> str:
    """'internship' only on explicit evidence in the title or commitment field; 'non_internship' only when the
    commitment field explicitly says full-time/permanent without any intern signal; otherwise 'unknown'."""
    if _INTERN.search(title or "") or _INTERN.search(commitment or ""):
        return "internship"
    if commitment and _PERMANENT.search(commitment) and not _INTERN.search(commitment):
        return "non_internship"
    return "unknown"


# ---- discovery-only helpers (not eligibility, not fit scoring: P3 owns those) ----------------------------------

_SG_WORD = re.compile(r"\bsingapore\b", re.IGNORECASE)
_SG_CODE = re.compile(r"\bSG\b")
_REGIONAL = re.compile(
    r"\bAPAC\b|\bAsia[\s-]*Pacific\b|\bSouth[\s-]*East\s+Asia\b|\bSoutheast\s+Asia\b|\bAsia\b",
    re.IGNORECASE,
)
_REMOTE = re.compile(r"\bremote\b|\banywhere\b", re.IGNORECASE)


def normalize_location(raw: str | None) -> str | None:
    """Whitespace-normalised location text, or None when absent. Never invents a place."""
    if raw is None:
        return None
    s = " ".join(str(raw).split())
    return s[:200] or None


def location_signal(location: str | None) -> str:
    """Coarse, explicit-evidence Singapore signal for prioritising discovery work.

    singapore          — the text names Singapore (or the code 'SG')
    regional           — names APAC / Asia-Pacific / Southeast Asia / Asia, but not Singapore
    remote_unspecified — says remote/anywhere without a region
    unknown            — no location given (kept; never assumed to be Singapore)
    elsewhere          — a location that is none of the above
    """
    loc = normalize_location(location)
    if loc is None:
        return "unknown"
    if _SG_WORD.search(loc) or _SG_CODE.search(loc):
        return "singapore"
    if _REGIONAL.search(loc):
        return "regional"
    if _REMOTE.search(loc):
        return "remote_unspecified"
    return "elsewhere"


LOCATION_RANK = {
    "singapore": 0,
    "regional": 1,
    "remote_unspecified": 2,
    "unknown": 2,
    "elsewhere": 3,
}

_EARLY_CAREER = re.compile(
    r"\bgraduate\b|\bnew[\s-]*grad\b|\bearly[\s-]*career\b|\buniversity\b|\bcampus\b|\bapprentice(ship)?\b"
    r"|\brotational\b|\bfellow(ship)?\b|\bassociate product manager\b|\bAPM\b",
    re.IGNORECASE,
)
_RELEVANT = re.compile(
    r"\bartificial intelligence\b|\bmachine learning\b|\bgen[\s-]?ai\b|\bLLMs?\b|\binnovation\b|\bstrateg(y|ic|ist)\b"
    r"|\bgrowth\b",
    re.IGNORECASE,
)
_AI_ML = re.compile(r"\bAI\b|\bML\b")
_SENIOR = re.compile(
    r"\bsenior\b|\bsr\.?\b|\bstaff\b|\bprincipal\b|\blead\b|\bhead\b|\bdirector\b|\bmanager\b|\bvp\b"
    r"|\bvice president\b|\bchief\b|\bdistinguished\b|\barchitect\b",
    re.IGNORECASE,
)


def detail_priority(title: str) -> int:
    """Order for fetching individual descriptions when only a listing is available. Lower is earlier.

    0 explicit internship evidence in the title
    1 early-career (graduate, new grad, APM, …) or AI / innovation / strategy / growth without seniority markers
    2 AI / innovation / strategy / growth with seniority markers (kept reachable, fetched after tiers 0–1)
    3 everything else — stored as a listing-only record, description not fetched in fallback mode
    """
    t = title or ""
    if classify_internship(t) == "internship":
        return 0
    if _EARLY_CAREER.search(t):
        return 1
    if _RELEVANT.search(t) or _AI_ML.search(t):
        return 2 if _SENIOR.search(t) else 1
    return 3
